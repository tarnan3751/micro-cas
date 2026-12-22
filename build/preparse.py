"""Pre-parse the constant templates and rules of the device modules (manifest TEMPLATES).

Rule sets, the integral table, the derivative table, the inverse table of solve and the reduction
templates are infix strings in src/. The engine reads them through ``tmpl.fill(tmpl.post(s), env)``;
post lexes and parses s, which on the calculator would keep the lexer and the shunting-yard in
memory during every computation. ``convert`` runs post at build time instead: it writes the
compact code (bytes) in the place of each string and drops the call, so the packs need neither
(manifest DESKTOP names the functions that are left out). A string that post cannot write, or a
call whose argument has not been converted, stops the build.
"""
import ast
import importlib
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def codec(src=ROOT / 'src'):
    """A private copy of src/tmpl.py (with its node, alg and parse), whatever sys.modules holds."""
    names = ('nodeb', 'node', 'alg', 'parse', 'tmpl')
    saved = dict((n, sys.modules.pop(n, None)) for n in names)
    sys.path.insert(0, str(src))
    try:
        return importlib.import_module('tmpl')
    finally:
        sys.path.remove(str(src))
        for n in names:
            sys.modules.pop(n, None)
            if saved[n] is not None:
                sys.modules[n] = saved[n]


def is_template(text, code):
    """Is the string constant text of a listed table (code: of a listed function) a template?
    In a table only the measure names of the identity sets ('count', 'lex'; read by the tests
    alone) are not; in a function, runtime keys and messages have no parenthesis."""
    if code:
        return '(' in text
    return bool(text) and (text == 'pi' or len(text) == 1 or not text.isidentifier())


class Convert(ast.NodeTransformer):
    def __init__(self, module, names, post):
        self.module, self.names, self.post = module, set(names), post
        self.code = None                # inside a listed name: False in a table, True in a function
        self.found = set()
        self.count = 0

    def _listed(self, node, name, code):
        listed = name in self.names
        if listed:
            self.found.add(name)
            self.code = code
        self.generic_visit(node)
        if listed:
            self.code = None
        return node

    def visit_FunctionDef(self, node):
        return self._listed(node, node.name, True)

    def visit_Assign(self, node):
        if self.code is None and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            return self._listed(node, node.targets[0].id, False)
        return self.generic_visit(node)

    def visit_Constant(self, node):
        if self.code is None or type(node.value) is not str or \
                not is_template(node.value, self.code):
            return node
        self.count += 1
        return ast.copy_location(ast.Constant(self.post(node.value)), node)

    def visit_Call(self, node):
        self.generic_visit(node)
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr == 'post' and len(node.args) == 1:
            return node.args[0]
        return node


def convert(sources, man, post=None):
    """({device module: source} with codes for the strings, number of strings converted)."""
    post = post or codec().post
    out, total = dict(sources), 0
    rows = man.rows()
    calls = [d for d in sources if d != rows['tmpl'][1] and '.post(' in sources[d]]
    listed = dict((rows[src][1], names) for src, names in man.TEMPLATES.items())
    for d in sorted(set(calls) | set(listed)):
        tree = ast.parse(sources[d], filename=d + '.py')
        conv = Convert(d, listed.get(d, ()), post)
        tree = conv.visit(tree)
        missing = conv.names - conv.found
        if missing:
            raise ValueError('%s: TEMPLATES names no table or function %s' % (d, sorted(missing)))
        total += conv.count
        # Line by line as before: the pack line map counts the statements' source lines.
        out[d] = _splice(sources[d], tree)
    return out, total


def _splice(source, tree):
    """The source with each changed top-level statement unparsed, padded to its old line count
    (the line map of the release names device lines)."""
    old = ast.parse(source).body
    lines = source.splitlines()
    out = []
    at = 0
    for a, b in zip(old, tree.body):
        first = min([a.lineno] + [d.lineno for d in getattr(a, 'decorator_list', ())]) - 1
        out += lines[at:first]
        text = lines[first:a.end_lineno]
        if ast.dump(a) != ast.dump(b):
            new = ast.unparse(b).splitlines()
            if len(new) > len(text):
                raise ValueError('a converted statement has more lines than before')
            text = new + [''] * (len(text) - len(new))
        out += text
        at = a.end_lineno
    return '\n'.join(out + lines[at:]) + '\n'
