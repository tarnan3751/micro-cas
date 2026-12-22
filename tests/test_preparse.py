"""The compact codes of templates and rules (src/tmpl.py, build/preparse.py).

The packs hold every constant template and rule as the code that tmpl.post makes at build time,
and the calculator builds nodes from it with tmpl.fill, without a lexer. Here every such string
is compared with what the parser makes of it: the same ids, in the same table, through the
general parse.inst(parse.tcode(s)).
"""
import ast
import os
from pathlib import Path
import sys

import pytest

import node as K
import parse as P
import tmpl as TP

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'build'))
import bundle  # noqa: E402
import preparse  # noqa: E402
sys.path.remove(str(ROOT / 'build'))

MAN = bundle.load_manifest()


def listed():
    """[(src module, name, string)] of every template in the listed tables and functions."""
    out = []
    for src in sorted(MAN.TEMPLATES):
        tree = ast.parse((ROOT / 'src' / (src + '.py')).read_text('utf-8'))
        for stmt in tree.body:
            name = getattr(stmt, 'name', None)
            if isinstance(stmt, ast.Assign):
                name = getattr(stmt.targets[0], 'id', None)
            if name not in MAN.TEMPLATES[src]:
                continue
            for n in ast.walk(stmt):
                if isinstance(n, ast.Constant) and type(n.value) is str and \
                        preparse.is_template(n.value, isinstance(stmt, ast.FunctionDef)):
                    out.append((src, name, n.value))
    return out


STRINGS = sorted(set(s for _, _, s in listed()))


def table(make, env):
    """(result, the nodes made after env, the hashes) on a fresh table."""
    K.reset()
    if env:
        env = [K.sym('v%d' % j) for j in range(P.NSLOT)]
    m = K.NN
    r = make(env)
    out = r, K.N[m:K.NN], K.H[m:K.NN], K.V[m:K.NN]
    K.reset()
    return out


@pytest.mark.no_invariants
@pytest.mark.parametrize('s', STRINGS)
def test_the_code_builds_the_nodes_of_the_parser(s):
    code = TP.post(s)
    assert type(code) is bytes and (code[0] == TP.C_SOFT) == (s[0] == '~')
    bare = s.lstrip('~')
    for env in ((1, None) if s[0] != '~' else (1,)):
        want = table(lambda e: P.inst(P.tcode(bare), e), env)
        assert table(lambda e: TP.fill(code, e), env) == want


def test_every_template_of_the_engine_is_listed():
    """The calls of tmpl.post are the known ones, and what they are given is in the tables."""
    calls = {}
    for path in sorted((ROOT / 'src').glob('*.py')):
        for n in ast.walk(ast.parse(path.read_text('utf-8'))):
            if isinstance(n, ast.Call) and \
                    getattr(n.func, 'attr', getattr(n.func, 'id', '')) in ('post', 'template'):
                a = n.args[0]
                if not isinstance(a, ast.Constant):
                    calls.setdefault(path.stem, []).append(
                        (getattr(n.func, 'attr', getattr(n.func, 'id', '')), ast.unparse(a)))
    assert dict((k, sorted(v)) for k, v in calls.items()) == {
        'diff': [('post', 'DT[op]')],
        'sdiff': [('post', 'DF.DT[op]')],
        'integ': [('post', 'rhs')],                             # rules.rset('itab')
        'integ2': [('post', 's'), ('template', 's')],           # template itself; g_trig
        'integ2b': [('template', 's'), ('template', 's')],      # g_rational
        'rules': [('post', 'data[j]'), ('post', 'guard')],  # the rule sets
        'ident': [('post', 'rhs')],                             # and their rewriter
        'solvee': [('post', 's')],                              # INV
    }
    where = set((src, name) for src, name, _ in listed())
    assert where == set((s, n) for s in MAN.TEMPLATES for n in MAN.TEMPLATES[s])
    # every rule set is a listed table (its first item is the measure)
    import ident
    assert set(MAN.TEMPLATES['ident']) == set(
        n for n in dir(ident) if n.isupper() and type(getattr(ident, n)) is tuple) - {'TC', 'ZBASIS'}
    assert ident.ZBASIS is ident.TRIGCOS


def codes_differ(out):
    """The listed modules whose bytes constants are not exactly the codes of their strings."""
    rows, bad = MAN.rows(), []
    for src in sorted(MAN.TEMPLATES):
        want = sorted(TP.post(s) for m, _, s in listed() if m == src)
        got = sorted(n.value for n in ast.walk(ast.parse(out[rows[src][1]]))
                     if isinstance(n, ast.Constant) and type(n.value) is bytes)
        if got != want:
            bad.append(src)
    return bad


def test_the_release_holds_the_codes_and_no_parser_call():
    dist = Path(os.environ.get('CAS_EVO_DIST', ROOT / 'dist'))
    if not (dist / 'device').is_dir():
        pytest.skip('build/release.py has not run')
    device = dict((p.stem, p.read_text('ascii')) for p in (dist / 'device').glob('*.py'))
    out, n = preparse.convert(device, MAN)
    assert n == len(listed())
    rows = MAN.rows()
    assert codes_differ(out) == []
    # one altered code is found
    src = sorted(MAN.TEMPLATES)[0]
    code = TP.post([s for m, _, s in listed() if m == src][0])
    bad = dict(out)
    bad[rows[src][1]] = bad[rows[src][1]].replace(repr(code), repr(code + b'+'), 1)
    assert codes_differ(bad) == [src]
    for src in list(MAN.TEMPLATES) + ['rules', 'sdiff']:
        d = rows[src][1]
        assert '.post(' not in out[d]
        assert len(out[d].splitlines()) == len(device[d].splitlines())
        strings = set(x.value for x in ast.walk(ast.parse(out[d]))
                      if isinstance(x, ast.Constant) and type(x.value) is str)
        assert not strings & (set(STRINGS) - {'x'})


def test_a_string_without_a_code_stops_the_build():
    for s in ('integrate(U,x)', 'y', '0.5*U', 'U+oo', '[U,V,W,A,B]'):
        with pytest.raises((ValueError, KeyError)):
            TP.post(s)


def test_answer_code():
    e = ['', 'x=ln(2)/3', 'ans', None, 0, None]
    assert TP.answer(e) == P.rpn(P.lex('ln(2)/3'))
    assert TP.answer(e[:5] + [[('exact', 'x=3')]]) == P.rpn(P.lex('3'))
    for s in ('x=1,x=2', 'x=1=2', 'no real x'):
        assert TP.answer(e[:1] + [s] + e[2:]) is None
