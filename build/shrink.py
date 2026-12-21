"""Conservative, line-preserving identifier shrinking for device source bundles.

``make_mapping({module_name: source})`` plans one universal word mapping. ``transform``
applies that mapping to one source without changing line breaks. ``shrink_sources`` returns
``(rewritten_sources, mapping)``. Run this before or after phase-one whitespace minification,
but before replacing source import names with device import names (or use device module keys).

Every replacement is global by identifier spelling, including locals, keyword references,
and project-module attributes. Fresh targets cannot capture an existing local. A spelling
used as an import binding, builtin/native/unknown attribute, keyword argument, class member,
or ambiguous string is reserved everywhere. Computed uppercase reflection reserves uppercase
names. These conservative exclusions are deliberate: a smaller safe map beats a broken app.

Only exact string literals proven to describe reflection or g_* registry entries are
rewritten. Runtime keys, expression templates, comments, and error messages retain their
contents. Existing grammar and physical line count are preserved; inserted identifiers and
string spellings are valid Python 3.4. No AST unparse or runtime wrapper is introduced.
"""
import ast
import builtins
import io
import keyword
import string
import tokenize


REFLECT = {'getattr', 'setattr', 'hasattr', 'delattr'}
ALPHABET = string.ascii_lowercase + string.ascii_uppercase


class ShrinkError(ValueError):
    pass


def _bindings(tree):
    """All bindings in module scope, without descending into functions or classes."""
    out = set()
    pending = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(node.name)
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            out.add(node.id)
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        pending.extend(ast.iter_child_nodes(node))
    return out


def _native_names():
    out = set(dir(builtins)) | set(keyword.kwlist)
    for value in (str, bytes, int, float, complex, list, tuple, dict, set, object, type,
                  Exception, type(iter([])), type((v for v in ()))):
        out.update(dir(value))
    return out


def _module_value(node, aliases):
    """Recognize project modules, including aliases returned by the lazy loader."""
    if isinstance(node, ast.Name):
        return node.id in aliases
    if isinstance(node, ast.Subscript):
        value = node.value
        return isinstance(value, ast.Attribute) and value.attr == 'MODS' and _module_value(value.value, aliases)
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and \
            ('attr', node.value.id, node.attr) in aliases:
        return True                 # a global of a module that only holds modules
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
            node.func.id == '__import__' and len(node.args) == 1 and not node.keywords:
        # A soft/view/aux pack reached as __import__('PACK').name (build/packs.py).
        arg = node.args[0]
        return isinstance(arg, ast.Constant) and ('__import__', arg.value) in aliases
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        value = node.func.value
        if node.func.attr == 'need':
            return _module_value(value, aliases)
        if node.func.attr == 'get' and isinstance(value, ast.Attribute) and value.attr == 'MODS':
            return _module_value(value.value, aliases)
    return False


def _aliases(tree, modules, seeds=()):
    # ('__import__', name) entries mark the project modules __import__ may return.
    aliases = set(seeds) | {('__import__', name) for name in modules}
    imports = set()
    stores = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                imports.update(name.name.split('.'))
                imports.add(name.asname or name.name.split('.')[0])
                if name.name in modules:
                    aliases.add(name.asname or name.name)
        elif isinstance(node, ast.ImportFrom):
            imports.update((node.module or '').split('.'))
            for name in node.names:
                imports.add(name.name)
                imports.add(name.asname or name.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    stores.setdefault(target.id, []).append(node.value)
                elif isinstance(target, (ast.Tuple, ast.List)):
                    # a, b = (x, y) stores x in a and y in b; any other value is unknown.
                    value = node.value
                    pair = isinstance(value, (ast.Tuple, ast.List)) and \
                        len(value.elts) == len(target.elts) and \
                        not any(isinstance(e, ast.Starred) for e in target.elts + value.elts)
                    for i, elt in enumerate(target.elts):
                        for leaf in ast.walk(elt):
                            if isinstance(leaf, ast.Name) and isinstance(leaf.ctx, ast.Store):
                                known = pair and leaf is elt
                                stores.setdefault(leaf.id, []).append(
                                    value.elts[i] if known else ast.Name(id='_unknown_unpack'))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            # A module alias shadowed by a parameter is no longer proven module-valued.
            args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            for arg in args:
                stores.setdefault(arg.arg, []).append(ast.Name(id='_unknown_parameter'))
    changed = True
    while changed:
        changed = False
        for name, values in stores.items():
            nonnull = [v for v in values if not isinstance(v, ast.Constant) or v.value is not None]
            if name not in aliases and nonnull and all(_module_value(v, aliases) for v in nonnull):
                aliases.add(name)
                changed = True
    # Imported aliases that are ever rebound to a non-module value are ambiguous globally.
    while True:
        ambiguous = {name for name in aliases if name in stores and
                     not all(_module_value(v, aliases) or isinstance(v, ast.Constant) and
                             v.value is None for v in stores[name])}
        if not ambiguous:
            break
        aliases.difference_update(ambiguous)
    return aliases, imports


def _parents(tree):
    return {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}


def _safe_literal(node, parents, aliases):
    parent = parents.get(node)
    if isinstance(parent, ast.Call) and isinstance(parent.func, ast.Name) and parent.func.id in REFLECT:
        return len(parent.args) > 1 and parent.args[1] is node and _module_value(parent.args[0], aliases)
    if not node.value.startswith('g_'):
        return False
    # Generator registry entries are container values, never command/runtime dictionary keys.
    nested = False
    while isinstance(parent, (ast.Tuple, ast.List, ast.Dict)):
        if isinstance(parent, ast.Dict) and node in parent.keys:
            return False
        nested = True
        node = parent
        parent = parents.get(node)
    return nested and isinstance(parent, (ast.Assign, ast.AnnAssign))


def _literal_is_one_token(source, node):
    segment = ast.get_source_segment(source, node)
    if segment is None:
        return False
    tokens = [t for t in tokenize.generate_tokens(io.StringIO(segment).readline)
              if t.type not in (tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER)]
    return len(tokens) == 1 and tokens[0].type == tokenize.STRING


def _registry_reference(node, tree, aliases):
    """The two device dispatch forms: registry tuple[index], and for key,name in TABLE."""
    if isinstance(node, ast.Subscript):
        base = node.value
        while isinstance(base, ast.Subscript):
            base = base.value
        if isinstance(base, ast.Attribute):
            return _module_value(base.value, aliases)
        if isinstance(base, ast.Name):
            for assignment in ast.walk(tree):
                if isinstance(assignment, ast.Assign) and any(
                        isinstance(t, ast.Name) and t.id == base.id for t in assignment.targets):
                    value = assignment.value
                    if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute):
                        owner = value.func.value
                        if isinstance(owner, ast.Attribute) and _module_value(owner.value, aliases):
                            return True
    if isinstance(node, ast.Name):
        for loop in ast.walk(tree):
            if isinstance(loop, ast.For) and isinstance(loop.target, (ast.Tuple, ast.List)):
                if any(isinstance(t, ast.Name) and t.id == node.id for t in loop.target.elts):
                    if isinstance(loop.iter, ast.Name):
                        for assignment in tree.body:
                            if isinstance(assignment, ast.Assign) and any(
                                    isinstance(t, ast.Name) and t.id == loop.iter.id for t in assignment.targets):
                                return isinstance(assignment.value, (ast.List, ast.Tuple))
    return False


def _short_names():
    # aa, ab, ... aZ, ba, ...; 2+ characters avoid tiny bindings and common Python locals.
    width = 2
    while True:
        digits = [0] * width
        while True:
            yield ''.join(ALPHABET[i] for i in digits)
            j = width - 1
            while j >= 0 and digits[j] == len(ALPHABET) - 1:
                digits[j] = 0
                j -= 1
            if j < 0:
                break
            digits[j] += 1
        width += 1


def _clears_every_name(call, parents):
    """setattr(obj, k, None) inside 'for k in dir(obj)': it reaches every attribute that
    exists at run time, whatever it is called, so it constrains no spelling (run.unload)."""
    if call.func.id != 'setattr' or len(call.args) != 3 or call.keywords:
        return False
    obj, key, value = call.args
    if not (isinstance(key, ast.Name) and isinstance(value, ast.Constant) and value.value is None):
        return False
    node = parents.get(call)
    while node is not None:
        if isinstance(node, ast.For) and isinstance(node.target, ast.Name) and \
                node.target.id == key.id and isinstance(node.iter, ast.Call) and \
                isinstance(node.iter.func, ast.Name) and node.iter.func.id == 'dir' and \
                len(node.iter.args) == 1 and ast.dump(node.iter.args[0]) == ast.dump(obj):
            return True
        if isinstance(node, (ast.FunctionDef, ast.Module)):
            return False
        node = parents.get(node)
    return False


def _str_literals(source):
    return {n.value for n in ast.walk(ast.parse(source))
            if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def make_mapping(sources, reserved=(), local_names=False, seeds=None, closed=None, pairs=False):
    """Return a stable old-name -> new-name dict; keys in sources are import module names.

    closed: None, or the extra sources (entry, probes) that complete a closed program. With a
    closed program, a computed upper-case lookup (rules.rset: getattr(m, name.upper())) can only
    name the upper case of a string literal that the program spells, as build/packs.py already
    assumes; only those upper-case names are reserved instead of every upper-case name.
    pairs: also list renamable two-character names, mapped to themselves; coalesce_mapping
    moves them onto a spelling the program already uses, or drops them."""
    trees = {name: ast.parse(source, filename=name) for name, source in sources.items()}
    candidates = set()
    for tree in trees.values():
        candidates.update(_bindings(tree))
        if local_names:
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                    candidates.add(node.id)
                elif isinstance(node, ast.arg):
                    candidates.add(node.arg)
                elif isinstance(node, ast.ExceptHandler) and node.name:
                    candidates.add(node.name)
    blocked = _native_names() | set(reserved)
    used = set(blocked)
    counts = {}
    computed_upper = False
    # A resident may receive its session module from boot(), e.g. P.SESS=R. Track that
    # attribute into the receiving module, including its initial None placeholder.
    given = seeds or {}
    seeds = {name: set(given.get(name, ())) for name in sources}
    # A module's global that always holds a project module (ui.R = __import__('CASK2')) is a
    # module value when read as an attribute of that module elsewhere (R = CASUI.R).
    for name, extra in _held_attributes(trees).items():
        seeds[name].update(extra)
    for tree in trees.values():
        aliases, imports = _aliases(tree, set(sources))
        owners = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for entry in node.names:
                    if entry.name in sources:
                        owners[entry.asname or entry.name] = entry.name
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and _module_value(node.value, aliases):
                for target in node.targets:
                    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                        owner = owners.get(target.value.id)
                        if owner is not None:
                            seeds[owner].add(target.attr)
    for name in sorted(sources):
        source, tree = sources[name], trees[name]
        aliases, imports = _aliases(tree, set(sources), seeds[name])
        blocked.update(imports)
        parents = _parents(tree)
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.NAME:
                used.add(token.string)
                counts[token.string] = counts.get(token.string, 0) + 1
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and not _module_value(node.value, aliases):
                blocked.add(node.attr)
            elif isinstance(node, ast.keyword) and node.arg:
                blocked.add(node.arg)
            elif isinstance(node, ast.ClassDef):
                blocked.update(_bindings(node))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value.isidentifier():
                    used.add(node.value)
                if node.value in candidates and not (_safe_literal(node, parents, aliases) and
                                                       _literal_is_one_token(source, node)):
                    blocked.add(node.value)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in REFLECT:
                if _clears_every_name(node, parents):
                    continue                # names come from dir() at run time: any spelling
                if len(node.args) > 1 and not isinstance(node.args[1], ast.Constant):
                    lookup = node.args[1]
                    target = lookup.func if isinstance(lookup, ast.Call) else None
                    if isinstance(target, ast.Attribute) and target.attr == 'upper' and _module_value(node.args[0], aliases):
                        computed_upper = True
                    elif not (_module_value(node.args[0], aliases) and _registry_reference(lookup, tree, aliases)):
                        blocked.update(candidates)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ('eval', 'exec', 'globals', 'locals'):
                blocked.update(candidates)
    if computed_upper and closed is not None:
        said = set()
        for text in list(sources.values()) + list(closed):
            said.update(v.upper() for v in _str_literals(text))
        blocked.update(name for name in candidates if name.isupper() and name in said)
    elif computed_upper:
        blocked.update(name for name in candidates if name.isupper())
    eligible = [name for name in candidates if name not in blocked and
                len(name) > (1 if pairs else 2) and
                name.isascii() and name.isidentifier() and not name.startswith('__')]
    eligible.sort(key=lambda name: (-(len(name) - 2) * counts.get(name, 0), name))
    mapping = {}
    shorts = _short_names()
    for name in eligible:
        short = next(shorts)
        while short in used:
            short = next(shorts)
        if len(name) == 2:
            mapping[name] = name
            continue
        if len(short) < len(name):
            mapping[name] = short
            used.add(short)
    return mapping


def _lexical_names(source):
    """Names sharing lexical namespaces; attributes belong to their receiver."""
    names = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name):
            names.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names.update(node.names)
    return names


def _module_names(tree, modules):
    """{name: module} for the names of tree that always hold one project module: an import
    (import M, import M as X), X = __import__('M') or X = Y of such a name; None is allowed.
    A name with any other store, or stores of two modules, is left out."""
    stores = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                stores.setdefault(a.asname or a.name.split('.')[0], []).append(
                    ('module', a.name) if a.name in modules else None)
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                stores.setdefault(a.asname or a.name, []).append(None)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            if not isinstance(node, ast.Lambda):
                stores.setdefault(node.name, []).append(None)
            args = node.args.posonlyargs + node.args.args + node.args.kwonlyargs
            for a in args + [x for x in (node.args.vararg, node.args.kwarg) if x]:
                stores.setdefault(a.arg, []).append(None)
        elif isinstance(node, ast.ClassDef):
            stores.setdefault(node.name, []).append(None)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            stores.setdefault(node.name, []).append(None)
        elif isinstance(node, ast.Assign) and len(node.targets) >= 1 and all(
                isinstance(t, ast.Name) for t in node.targets):
            for t in node.targets:
                stores.setdefault(t.id, []).append(node.value)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            # any other binding (for, with, unpacking, augmented, del): unknown value
            stores.setdefault(node.id, []).append(None)
    # Plain Name targets of the Assign above were also visited as Store names: drop those.
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) for t in node.targets):
            for t in node.targets:
                stores[t.id].remove(None)
    out = {}
    changed = True
    while changed:
        changed = False
        for name, values in stores.items():
            if name in out:
                continue
            found = set()
            for v in values:
                if v is None:
                    found.add(None)
                elif isinstance(v, tuple):
                    found.add(v[1])
                elif isinstance(v, ast.Constant) and v.value is None:
                    continue
                elif isinstance(v, ast.Call) and isinstance(v.func, ast.Name) and \
                        v.func.id == '__import__' and len(v.args) == 1 and not v.keywords and \
                        isinstance(v.args[0], ast.Constant) and v.args[0].value in modules:
                    found.add(v.args[0].value)
                elif isinstance(v, ast.Name) and v.id in out:
                    found.add(out[v.id])
                elif isinstance(v, ast.Name) and v.id == name:
                    continue                # P = P keeps whatever P holds
                else:
                    found.add(None)
            if len(found) == 1 and None not in found:
                out[name] = found.pop()
                changed = True
    return out


def _held_attributes(trees):
    """{module: {('attr', alias, name)}}: alias.name in module is a module value, because
    alias always is project module Q and Q's global name only ever holds a project module
    (as _module_names proves) and no code stores anything else into Q.name."""
    modules = set(trees)
    names = dict((m, _module_names(t, modules)) for m, t in trees.items())
    held = {}
    for m, tree in trees.items():
        top = set()
        for node in tree.body:
            for leaf in ast.walk(node) if isinstance(node, (ast.Assign, ast.Import)) else ():
                if isinstance(leaf, ast.Name) and isinstance(leaf.ctx, ast.Store):
                    top.add(leaf.id)
                elif isinstance(leaf, ast.alias):
                    top.add(leaf.asname or leaf.name)
        held[m] = {n for n in names[m] if n in top}
    spoiled = set()
    for m, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete, ast.For,
                                 ast.With, ast.comprehension)):
                targets = node.targets if isinstance(node, (ast.Assign, ast.Delete)) else \
                    [node.target] if not isinstance(node, ast.With) else \
                    [i.optional_vars for i in node.items if i.optional_vars is not None]
                value = node.value if isinstance(node, ast.Assign) else None
                for t in targets:
                    for leaf in ast.walk(t):
                        if not isinstance(leaf, ast.Attribute) or \
                                not isinstance(leaf.ctx, (ast.Store, ast.Del)):
                            continue
                        ok = leaf is t and value is not None and (
                            isinstance(value, ast.Constant) and value.value is None or
                            _receiver(value, names[m]) is not None or
                            isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and
                            value.func.id == '__import__' and len(value.args) == 1 and
                            isinstance(value.args[0], ast.Constant) and
                            value.args[0].value in modules)
                        if not ok:
                            spoiled.add(leaf.attr)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
                    node.func.id in ('setattr', 'delattr'):
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                    spoiled.add(node.args[1].value)
    out = {}
    for m in trees:
        for alias, q in names[m].items():
            if isinstance(alias, str):
                for a in held.get(q, ()) - spoiled:
                    out.setdefault(m, set()).add(('attr', alias, a))
    return out


def _receiver(node, held):
    """The project module an attribute receiver always is, or None if unknown."""
    if isinstance(node, ast.Name):
        return held.get(node.id)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
            node.func.id == '__import__' and len(node.args) == 1 and \
            isinstance(node.args[0], ast.Constant):
        return held.get(('__import__', node.args[0].value))
    return None


def coalesce_mapping(sources, mapping, extra_sources=(), reserved=()):
    """Reuse fresh spellings only for names that never share a module's scopes.

    MicroPython retains interned identifier strings even after code eviction.
    Coloring this conservative interference graph bounds that permanent pool.
    Attribute accesses and proven reflection still use the universal word map;
    every target namespace's own lexical bindings keep distinct spellings.
    Extra entry/probe sources participate in capture prevention too.
    """
    conflicts = {name: set() for name in mapping}
    extra_sources = tuple(extra_sources)
    unavailable = _native_names() | set(reserved)
    written = set()
    into = {}               # module -> names written into it through a known receiver
    lexical = {}
    for source in list(sources.values()) + list(extra_sources):
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.NAME:
                unavailable.add(token.string)
        tree = ast.parse(source)
        held = _module_names(tree, set(sources))
        held.update((('__import__', m), m) for m in sources)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.isidentifier():
                unavailable.add(node.value)
            elif isinstance(node, ast.Attribute) and isinstance(node.ctx, (ast.Store, ast.Del)):
                owner = _receiver(node.value, held)
                if owner is None:
                    written.add(node.attr)
                else:
                    into.setdefault(owner, set()).add(node.attr)
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in REFLECT:
                if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                    owner = _receiver(node.args[0], held)
                    if owner is None or node.func.id in ('getattr', 'hasattr'):
                        written.add(node.args[1].value)
                    else:
                        into.setdefault(owner, set()).add(node.args[1].value)
        names = _lexical_names(source) & mapping.keys()
        for name in names:
            conflicts[name].update(names - {name})
    for module, source in sources.items():
        lexical[module] = _lexical_names(source) & mapping.keys()
    # A write into a known module binds the name in that module's namespace: it must differ
    # from that module's own names and from the other names written into it.
    for module, names in sorted(into.items()):
        names = names & mapping.keys()
        space = lexical[module] | names
        for name in names:
            conflicts[name].update(space - {name})
            for other in space - {name}:
                conflicts[other].add(name)
    # Writes through a receiver this pass cannot name can introduce a binding anywhere. Keep
    # these spellings unique without assuming that every module alias is static.
    for name in written & mapping.keys():
        conflicts[name].update(mapping.keys() - {name})
        for other in mapping.keys() - {name}:
            conflicts[other].add(name)
    targets = []
    fresh = _short_names()
    result = {}
    # Two-character names (make_mapping pairs) come last and only take a spelling that is
    # already a target: they never shorten, they only share a pooled name or stay as they are.
    for name in sorted(mapping, key=lambda name: (len(name) <= 2, -len(conflicts[name]), name)):
        used = {result[other] for other in conflicts[name] if other in result}
        target = next((target for target in targets if target not in used), None)
        if len(name) <= 2:
            if target is not None and len(target) <= len(name):
                result[name] = target
            continue
        if target is None:
            target = next(fresh)
            while target in unavailable:
                target = next(fresh)
            targets.append(target)
        if len(target) >= len(name):
            raise ShrinkError('no profitable identifier for entry constraints')
        result[name] = target
    return result


def transform(source, mapping, allow_reuse=False):
    """Apply a mapping produced by make_mapping; preserve every physical line and comment."""
    if not allow_reuse and len(set(mapping.values())) != len(mapping):
        raise ShrinkError('replacement names must be unique')
    if allow_reuse:
        active = _lexical_names(source) & mapping.keys()
        if len({mapping[name] for name in active}) != len(active):
            raise ShrinkError('replacement names collide in a lexical namespace')
    for before, after in mapping.items():
        if not before.isidentifier() or not after.isidentifier() or keyword.iskeyword(after):
            raise ShrinkError('invalid replacement identifier')
    starts = [0]
    for line in source.splitlines(keepends=True):
        starts.append(starts[-1] + len(line))
    edits = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        replacement = None
        if token.type == tokenize.NAME and token.string in mapping:
            replacement = mapping[token.string]
        elif token.type == tokenize.STRING:
            value = ast.literal_eval(token.string)
            if isinstance(value, str) and value in mapping:
                replacement = ascii(mapping[value])
        if replacement is not None:
            # Strings containing newlines cannot be exact identifier strings, but reject a
            # manually supplied mapping rather than silently invalidating a source line map.
            if token.start[0] != token.end[0]:
                raise ShrinkError('cannot replace a multiline token')
            begin = starts[token.start[0] - 1] + token.start[1]
            end = starts[token.end[0] - 1] + token.end[1]
            edits.append((begin, end, replacement))
    for begin, end, replacement in reversed(edits):
        source = source[:begin] + replacement + source[end:]
    return source


def shrink_sources(sources, reserved=(), reuse=False, extra_sources=(), local_names=False,
                   seeds=None, closed=False, pairs=False):
    """Return ({module: transformed source}, mapping), deterministic across dict order.
    seeds: {module: names} that hold a project module at run time (e.g. parse.SESS).
    closed: sources plus extra_sources are the whole program (see make_mapping)."""
    extra_sources = tuple(extra_sources)
    if pairs and not reuse:
        raise ShrinkError('pairs needs reuse')
    mapping = make_mapping(sources, reserved, local_names, seeds,
                           extra_sources if closed else None, pairs)
    # Entry/probe text is transformed with the same map later. Its user-facing
    # strings are not reflection metadata and must never become identifiers.
    for source in extra_sources:
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                mapping.pop(node.value, None)
    if reuse:
        mapping = coalesce_mapping(sources, mapping, extra_sources, reserved)
    return {name: transform(source, mapping, allow_reuse=reuse)
            for name, source in sources.items()}, mapping
