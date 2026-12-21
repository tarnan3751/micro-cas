"""Safe universal identifier shrinking, dynamic dispatch and physical line maps."""
import ast
import pathlib
import sys
import textwrap
import types

import pytest

BUILD = pathlib.Path(__file__).resolve().parents[1] / 'build'
if str(BUILD) not in sys.path:
    sys.path.insert(0, str(BUILD))
import shrink


def source(text):
    return textwrap.dedent(text).lstrip('\n')


def load(sources, monkeypatch):
    modules = {name: types.ModuleType(name) for name in sources}
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    for name, text in sources.items():
        exec(compile(text, '<shrink-' + name + '>', 'exec'), modules[name].__dict__)
    return modules


def example():
    return {
        'shcore': source('''
            SHARED_COUNTER = 0
            def increment_counter(amount):
                global SHARED_COUNTER
                SHARED_COUNTER += amount
                return SHARED_COUNTER
            def g_emit_value(value):
                yield increment_counter(value)
            '''),
        'shloader': source('''
            import shcore as CORE
            MODS = {'core': CORE}
            REGISTRY = {'command': ('core', 'g_emit_value')}
            def need(key):
                return MODS[key]
            '''),
        'shclient': source('''
            import shcore as CORE
            import shloader as LOADER
            def g_dispatch(value):
                module = LOADER.need('core')
                entry = LOADER.REGISTRY.get('command')
                yield getattr(module, entry[1])(value)
            def direct_read():
                alias = LOADER.MODS['core']
                return alias.increment_counter(3), getattr(CORE, 'SHARED_COUNTER')
            ''')}


def test_multimodule_mutation_registry_dispatch_and_local_alias(monkeypatch):
    sources = example()
    outputs, names = shrink.shrink_sources(sources)
    for name in ('SHARED_COUNTER', 'increment_counter', 'g_emit_value', 'g_dispatch', 'direct_read'):
        assert name in names
    modules = load(outputs, monkeypatch)
    client, core = modules['shclient'], modules['shcore']
    assert getattr(client, names['direct_read'])() == (3, 3)
    outer = getattr(client, names['g_dispatch'])(4)
    inner = next(outer)
    assert isinstance(inner, types.GeneratorType)
    assert next(inner) == 7
    with pytest.raises(StopIteration):
        next(inner)
    with pytest.raises(StopIteration):
        next(outer)
    assert getattr(core, names['SHARED_COUNTER']) == 7
    assert "'core'" in outputs['shloader'] and "'command'" in outputs['shloader']


def test_reuse_preserves_cross_module_mutation_and_dynamic_dispatch(monkeypatch):
    sources = example()
    outputs, names = shrink.shrink_sources(sources, reuse=True)
    assert len(set(names.values())) < len(names)
    modules = load(outputs, monkeypatch)
    client = modules['shclient']
    assert getattr(client, names['direct_read'])() == (3, 3)
    assert next(next(getattr(client, names['g_dispatch'])(4))) == 7
    assert getattr(modules['shcore'], names['SHARED_COUNTER']) == 7
    reverse, other = shrink.shrink_sources(dict(reversed(list(sources.items()))), reuse=True)
    assert other == names and reverse == outputs


def test_reuse_keeps_parameters_closures_and_globals_distinct(monkeypatch):
    sources = {
        'shone': 'left_value=11\ndef read_value(right_value):\n def inner():\n  return left_value+right_value\n return inner()\n',
        'shtwo': 'right_value=20\nthird_value=30\n',
    }
    outputs, names = shrink.shrink_sources(sources, reuse=True)
    modules = load(outputs, monkeypatch)
    assert names['left_value'] != names['right_value']
    assert getattr(modules['shone'], names['read_value'])(4) == 15


def test_reuse_includes_extra_entry_scopes_and_avoids_capture():
    sources = {'shone': 'first_value=1\n', 'shtwo': 'second_value=2\n'}
    extra = 'aa=40\nfirst_value=1\nsecond_value=2\nanswer=aa+first_value+second_value\n'
    _, names = shrink.shrink_sources(sources, reuse=True, extra_sources=(extra,))
    assert names['first_value'] != names['second_value']
    assert 'aa' not in names.values()
    ns = {}
    exec(shrink.transform(extra, names, allow_reuse=True), ns)
    assert ns['answer'] == 43


def test_reuse_rejects_collisions_in_one_lexical_namespace():
    with pytest.raises(shrink.ShrinkError, match='lexical'):
        shrink.transform('first_value=1\nsecond_value=2\n',
                         {'first_value': 'aa', 'second_value': 'aa'}, allow_reuse=True)


def test_reuse_keeps_exception_binding_separate_from_global(monkeypatch):
    inputs = {'shone': 'first_value=1\n',
              'shtwo': 'second_value=2\ndef read_result():\n try:\n  pass\n except Exception as first_value:\n  pass\n return second_value\n'}
    outputs, names = shrink.shrink_sources(inputs, reuse=True)
    modules = load(outputs, monkeypatch)
    assert getattr(modules['shtwo'], names['read_result'])() == 2


@pytest.mark.parametrize('write', ('B.first_value=3', 'setattr(B,"first_value",3)'))
def test_reuse_keeps_new_receiver_bindings_separate(monkeypatch, write):
    inputs = {'shone': 'first_value=1\n', 'shtwo': 'second_value=2\n',
              'shthree': 'import shtwo as B\n' + write + '\nresult=B.second_value\n'}
    outputs, names = shrink.shrink_sources(inputs, reuse=True)
    modules = load(outputs, monkeypatch)
    assert getattr(modules['shthree'], names['result']) == 2


def test_reuse_preserves_missing_reflected_attributes(monkeypatch):
    inputs = {'shone': 'first_value=1\n', 'shtwo': 'second_value=2\n',
              'shthree': 'import shtwo as B\nresult=hasattr(B,"first_value")\n'}
    outputs, names = shrink.shrink_sources(inputs, reuse=True)
    modules = load(outputs, monkeypatch)
    assert getattr(modules['shthree'], names['result']) is False


def test_reuse_preserves_explicit_reservations():
    _, names = shrink.shrink_sources({'shone': 'long_value=1\n'},
                                    reserved=('aa', 'ab'), reuse=True)
    assert names['long_value'] == 'ac'


def test_local_names_preserve_extra_probe_expectations():
    inputs = {'shone': 'def read_result():\n oscillates=True\n return oscillates\n'}
    extra = "expected='oscillates'\n"
    outputs, names = shrink.shrink_sources(inputs, reuse=True, local_names=True,
                                          extra_sources=(extra,))
    assert 'oscillates' not in names
    assert shrink.transform(extra, names, allow_reuse=True) == extra


def test_local_names_keep_keywords_and_exception_aliases(monkeypatch):
    inputs = {'shone': source('''
        def calculate_result(long_parameter, keyword_parameter=2):
            local_value = long_parameter + keyword_parameter
            try:
                raise ValueError('bad')
            except ValueError as caught_error:
                local_value += len(str(caught_error))
            return local_value
        result = calculate_result(4, keyword_parameter=3)
        ''')}
    outputs, names = shrink.shrink_sources(inputs, reuse=True, local_names=True)
    assert {'long_parameter', 'local_value', 'caught_error'} <= names.keys()
    assert 'keyword_parameter' not in names
    modules = load(outputs, monkeypatch)
    assert getattr(modules['shone'], names['result']) == 10


def test_mapping_deterministic_unique_fresh_and_profitable():
    sources = example()
    sources['shother'] = 'aa=1\nab=2\nac=3\nlong_counter=4\ndef local_user(long_counter):\n return long_counter+aa\n'
    first = shrink.make_mapping(sources)
    second = shrink.make_mapping(dict(reversed(list(sources.items()))))
    assert first == second
    assert len(set(first.values())) == len(first)
    assert not {'aa', 'ab', 'ac'} & set(first.values())
    assert all(len(short) < len(long) for long, short in first.items())
    original_tokens = {n.id for value in sources.values() for n in ast.walk(ast.parse(value)) if isinstance(n, ast.Name)}
    assert not original_tokens & set(first.values())


def test_same_word_local_global_and_closure_remain_consistent(monkeypatch):
    inputs = {'shscope': source('''
        long_value = 11
        def calculate_result(long_value):
            def nested_call():
                return long_value * 2
            return nested_call()
        ''')}
    outputs, names = shrink.shrink_sources(inputs)
    module = load(outputs, monkeypatch)['shscope']
    assert getattr(module, names['calculate_result'])(7) == 14
    assert getattr(module, names['long_value']) == 11


def test_preserves_native_attributes_imports_keyword_arguments_and_class_methods():
    inputs = {'shnative': source('''
        import math as native_math
        import json
        def append(value):
            return value
        def native_attribute(value):
            return value
        def keyword_value(value):
            return value
        def class_method(value):
            return value
        class NativeUser:
            def class_method(self):
                return 1
        def exercise(external):
            external.native_attribute()
            native_math.sin(0)
            return json.dumps([], keyword_value=2)
        ''')}
    names = shrink.make_mapping(inputs)
    assert not {'append', 'native_attribute', 'keyword_value', 'class_method', 'native_math', 'json'} & names.keys()
    assert 'exercise' in names


def test_user_strings_errors_runtime_keys_and_templates_remain_unchanged():
    inputs = {'shstrings': source('''
        def descriptive_method():
            return 1
        def g_generate():
            yield 2
        MESSAGES = {'descriptive_method': 'descriptive_method', 'user': 'g_generate(x)+1'}
        REGISTRY = {'command': ('shstrings', 'g_generate')}
        ERROR = 'descriptive_method'
        ''')}
    outputs, names = shrink.shrink_sources(inputs)
    assert 'descriptive_method' not in names
    assert 'g_generate' in names
    assert "'g_generate(x)+1'" in outputs['shstrings']
    assert "'descriptive_method': 'descriptive_method'" in outputs['shstrings']
    assert "'shstrings'" in outputs['shstrings']


def test_line_count_comments_newlines_and_python34_grammar():
    text = '# comment long_function\r\nlong_state = 1\r\ndef long_function(value):\r\n    return (long_state +\r\n            value) # long_state\r\n'
    outputs, names = shrink.shrink_sources({'shline': text})
    result = outputs['shline']
    assert result.count('\n') == text.count('\n')
    assert result.count('\r\n') == text.count('\r\n')
    assert '# comment long_function' in result and '# long_state' in result
    ast.parse(result, feature_version=(3, 4))
    original = ast.parse(text)
    rewritten = ast.parse(result)
    assert [n.lineno for n in ast.walk(original) if hasattr(n, 'lineno')] == [n.lineno for n in ast.walk(rewritten) if hasattr(n, 'lineno')]


def test_computed_uppercase_lookup_preserves_data_names(monkeypatch):
    inputs = {
        'shrules': 'TRIGRULES=(1,2)\ndef a_long_function():\n return 3\n',
        'shreader': 'import shrules as RULES\ndef read_rules(name):\n return getattr(RULES,name.upper())\n'}
    outputs, names = shrink.shrink_sources(inputs)
    assert 'TRIGRULES' not in names
    assert 'a_long_function' in names
    modules = load(outputs, monkeypatch)
    assert getattr(modules['shreader'], names['read_rules'])('trigrules') == (1, 2)


def test_ambiguous_reflection_and_runtime_eval_disable_unsafe_renames():
    for dynamic in ('getattr(obj, name)', 'eval(name)', 'globals()[name]'):
        inputs = {'shdynamic': 'long_value=3\ndef long_reader(obj,name):\n return ' + dynamic + '\n'}
        assert shrink.make_mapping(inputs) == {}


def test_native_reflection_string_collision_reserves_word():
    inputs = {'shnative': 'def long_attribute():\n return 1\ndef use(obj):\n return getattr(obj,"long_attribute")\n'}
    assert 'long_attribute' not in shrink.make_mapping(inputs)


def test_concatenated_registry_string_is_reserved():
    inputs = {'shconcat': "def g_sample():\n yield 1\nREGISTRY=(('module','g_' 'sample'),)\n"}
    assert 'g_sample' not in shrink.make_mapping(inputs)


def test_module_alias_cleared_after_use_and_session_injection(monkeypatch):
    inputs = {
        'shsession': 'def long_answer():\n return 42\nMODS={}\ndef need(key):\n return MODS[key]\n',
        'shparser': 'SESSION=None\ndef parse_answer():\n S=SESSION\n M=S.need("active")\n out=M.long_answer()\n M=None\n return out\n',
        'shboot': 'import shsession as S\nimport shparser as P\nS.MODS["active"]=S\nP.SESSION=S\n'}
    outputs, names = shrink.shrink_sources(inputs)
    assert 'long_answer' in names
    module = load(outputs, monkeypatch)['shparser']
    assert getattr(module, names['parse_answer'])() == 42


def test_explicit_seed_marks_a_session_injected_from_outside(monkeypatch):
    # The launcher that sets SESSION is not shrunk with the modules, so the seed is given.
    inputs = {
        'shsession': 'def long_answer():\n return 42\nMODS={}\ndef need(key):\n return MODS[key]\n',
        'shparser': 'SESSION=None\ndef parse_answer():\n S=SESSION\n M=S.need("active")\n out=M.long_answer()\n M=None\n return out\n'}
    assert 'long_answer' not in shrink.make_mapping(inputs)
    outputs, names = shrink.shrink_sources(inputs, seeds={'shparser': {'SESSION'}})
    assert 'long_answer' in names
    loaded = load(outputs, monkeypatch)
    session, parser = loaded['shsession'], loaded['shparser']
    getattr(session, names['MODS'])['active'] = session
    setattr(parser, names['SESSION'], session)
    assert getattr(parser, names['parse_answer'])() == 42


def test_alias_shadowing_reserves_affected_attribute():
    inputs = {'shcore': 'def long_method():\n return 1\n',
              'shshadow': 'import shcore as M\ndef use(M):\n return M.long_method()\n'}
    assert 'long_method' not in shrink.make_mapping(inputs)


def test_explicit_reservations_and_mapping_validation():
    assert 'long_value' not in shrink.make_mapping({'shx': 'long_value=1\n'}, reserved={'long_value'})
    with pytest.raises(shrink.ShrinkError):
        shrink.transform('hello=1\n', {'hello': 'if'})
    with pytest.raises(shrink.ShrinkError):
        shrink.transform('hello=1\n', {'hello': 'aa', 'world': 'aa'})


def test_real_source_mapping_has_useful_savings_and_compiles():
    root = pathlib.Path(__file__).resolve().parents[1]
    inputs = {path.stem: path.read_text(encoding='utf-8') for path in (root / 'src').glob('*.py')}
    outputs, names = shrink.shrink_sources(inputs)
    assert len(names) > 100
    assert sum(len(inputs[key]) - len(outputs[key]) for key in inputs) > 4000
    for name, text in outputs.items():
        compile(text, name, 'exec')
        assert text.count('\n') == inputs[name].count('\n')


def test_clearing_every_attribute_from_dir_constrains_no_spelling():
    inputs = {'shcore': 'long_value = 1\ndef long_method():\n return long_value\n',
              'shrun': 'import shcore as M\ndef unload(m):\n for k in dir(m):\n'
                       '  if k[:2] != "__":\n   setattr(m, k, None)\n'
                       'def use():\n return M.long_method()\n'}
    mapping = shrink.make_mapping(inputs)
    assert 'long_value' in mapping and 'long_method' in mapping
    computed = dict(inputs, shrun=inputs['shrun'].replace('setattr(m, k, None)', 'setattr(m, k, 1)'))
    assert 'long_method' not in shrink.make_mapping(computed)   # any other value: reflection


def test_closed_program_reserves_only_spelled_rule_tables(monkeypatch):
    inputs = {
        'shrules': 'TRIGRULES=(1,2)\nOTHER_TABLE=(3,)\ndef a_long_function():\n return OTHER_TABLE\n',
        'shreader': 'import shrules as RULES\ndef read_rules(name):\n return getattr(RULES,name.upper())\n'
                    'def use():\n return read_rules("trigrules")\n'}
    outputs, names = shrink.shrink_sources(inputs, reuse=True, closed=True)
    assert 'TRIGRULES' not in names and 'OTHER_TABLE' in names
    modules = load(outputs, monkeypatch)
    assert getattr(modules['shreader'], names['use'])() == (1, 2)
    # The same program, not declared closed, keeps every upper-case name.
    assert 'OTHER_TABLE' not in shrink.shrink_sources(inputs, reuse=True)[1]


def test_import_call_and_tuple_assignment_are_module_values(monkeypatch):
    inputs = {
        'shsoft': 'def soft_function():\n return 5\n',
        'shuser': "def call_soft():\n return __import__('shsoft').soft_function()\n"
                  "def pair():\n first_mod,second_mod=(__import__('shsoft'),__import__('shsoft'))\n"
                  " return second_mod.soft_function()\n"}
    outputs, names = shrink.shrink_sources(inputs, reuse=True, local_names=True)
    assert 'soft_function' in names
    modules = load(outputs, monkeypatch)
    assert getattr(modules['shuser'], names['call_soft'])() == 5
    assert getattr(modules['shuser'], names['pair'])() == 5
    # An unpacking of an unknown value is not a module value.
    inputs['shuser'] += 'def odd(v):\n first_mod,second_mod=v\n return second_mod.soft_function()\n'
    assert 'soft_function' not in shrink.shrink_sources(inputs, reuse=True, local_names=True)[1]


def test_writes_into_a_known_module_share_spellings_safely(monkeypatch):
    inputs = {
        'shstate': 'STATE_ONE=0\nSTATE_TWO=0\ndef read_state():\n return STATE_ONE+STATE_TWO\n',
        'shwriter': 'import shstate as ST\ndef write_state():\n ST.STATE_ONE=3\n ST.STATE_TWO=4\n'
                    'def other_function():\n return 1\n'}
    outputs, names = shrink.shrink_sources(inputs, reuse=True)
    targets = [names[n] for n in ('STATE_ONE', 'STATE_TWO', 'read_state')]
    assert len(set(targets)) == 3
    modules = load(outputs, monkeypatch)
    getattr(modules['shwriter'], names['write_state'])()
    assert getattr(modules['shstate'], names['read_state'])() == 7


def test_pairs_only_take_a_spelling_already_in_use(monkeypatch):
    inputs = {'shpairs': 'def long_function(qq):\n return qq+1\ndef other_long(zz):\n return zz\n'}
    outputs, names = shrink.shrink_sources(inputs, reuse=True, local_names=True, pairs=True)
    used = {v for k, v in names.items() if len(k) > 2}
    assert all(names[k] in used for k in ('qq', 'zz') if k in names)
    assert all(len(v) <= len(k) for k, v in names.items())
    modules = load(outputs, monkeypatch)
    assert getattr(modules['shpairs'], names['long_function'])(1) == 2
    with pytest.raises(shrink.ShrinkError):
        shrink.shrink_sources(inputs, pairs=True)
