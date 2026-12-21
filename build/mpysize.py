"""Bytecode and name report for compiled packs (MPY v5.3, MicroPython v1.12).

    python build/mpysize.py <archive-dir-or-.mpy>... [--big 1024] [--names] [--mp <micropython>]

For each pack: every function's bytecode size (the one contiguous block the
loader allocates for it, prelude included), largest first, flagged when it is
above --big bytes; the constant table words and constant objects (strings,
bytes, big ints, floats) a load creates; and the names (qstrs) the pack
interns, by category. Static qstrs (index into the v1.12 core list) cost
nothing on load and are not counted; --mp names them from the MicroPython tree.

Names are charged as the v1.12 pool stores them: 2 hash + 1 length + text + 1
NUL, plus a 4-byte slot in the pool's pointer table. The calculator's own ROM
pool (its builtins and ti_* modules) is not known here, so a name it already
has is counted anyway; the report is an upper bound for the device.
"""
import os
import sys

BIG = 1024
QSTR_OVERHEAD = 4 + 4      # hash 2, len 1, NUL 1, pool slot 4

# Bytecode opcodes of v1.12 (py/bc0.h) that carry a qstr.
OP_QSTR = {
    0x10: 'const', 0x11: 'name', 0x12: 'name', 0x13: 'attr', 0x14: 'attr',
    0x15: 'attr', 0x16: 'name', 0x17: 'name', 0x18: 'attr', 0x19: 'name',
    0x1a: 'name', 0x1b: 'module', 0x1c: 'name',
}
CACHED = (0x11, 0x12, 0x13, 0x18)    # one extra cache byte with feature bit 0
CATS = ('function', 'argument', 'name', 'attr', 'const', 'module', 'file')


def _opsize(op, cache):
    """(format, length) of the instruction at op, mirrors py/bc.c."""
    f = (0x000003a4 >> (2 * (op >> 4))) & 3
    if f == 1:
        return f, 3 + (1 if cache and op in CACHED else 0)
    n = 1 + (1 if (op & 0x9e) == 0 else 0)
    if f == 3:
        n += 2
    return f, n


class Reader:
    def __init__(self, data):
        self.d = data
        self.i = 0

    def byte(self):
        b = self.d[self.i]
        self.i += 1
        return b

    def take(self, n):
        b = self.d[self.i:self.i + n]
        self.i += n
        return b

    def uint(self):
        v = 0
        while True:
            b = self.byte()
            v = (v << 7) | (b & 0x7f)
            if not b & 0x80:
                return v


class Func:
    def __init__(self):
        self.name = ''
        self.size = 0          # fun_data bytes (one block)
        self.consts = 0        # const table words
        self.objs = []
        self.children = []
        self.args = 0


class Pack:
    def __init__(self, path, static=None):
        self.path = path
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.static = static
        self.qstrs = []        # text of every dynamic qstr, in file order
        self.window = []
        self.uses = {}         # text -> set of categories
        with open(path, 'rb') as f:
            data = f.read()
        if data[:2] != b'M\x05':
            raise ValueError('%s: not an MPY v5 file' % path)
        self.feature = data[2]
        self.small_int_bits = data[3]
        r = Reader(data)
        r.i = 4
        self.wsize = r.uint()
        self.cache = bool(self.feature & 1)
        self.root = self._raw(r)
        self.funcs = []
        self._walk(self.root, '')

    # qstr window, as py/persistentcode.c
    def _qstr(self, r, cat):
        ln = r.uint()
        if ln == 0:
            idx = r.byte()
            text = self.static[idx] if self.static else '#%d' % idx
            return text, True
        if ln & 1:
            i = ln >> 1
            text = self.window.pop(i)
            self.window.insert(0, text)
        else:
            text = r.take(ln >> 1).decode('utf8')
            self.qstrs.append(text)
            self.window.insert(0, text)
            del self.window[self.wsize:]
        self.uses.setdefault(text, set()).add(cat)
        return text, False

    def _raw(self, r):
        fn = Func()
        kl = r.uint()
        kind = kl & 3
        if kind != 0:
            raise ValueError('%s: native code is not supported' % self.path)
        fn.size = kl >> 2
        start = r.i
        sig = r.byte()
        n_pos = sig & 3
        n_kw = 0
        n = 0
        z = sig
        while z & 0x80:
            z = r.byte()
            n_pos |= (z & 0x4) << n
            n_kw |= ((z & 0x08) >> 3) << n
            n += 1
        n_info = n_cell = 0
        n = 0
        while True:
            z = r.byte()
            n_info |= ((z & 0x7e) >> 1) << (6 * n)
            n_cell |= (z & 1) << n
            if not z & 0x80:
                break
            n += 1
        used = r.i - start
        fn.name = self._qstr(r, 'function')[0]
        self._qstr(r, 'file')
        used += 4
        skip = n_info - 4 + n_cell
        r.take(skip)
        used += skip
        while used < fn.size:
            op = r.byte()
            used += 1
            f, ln = _opsize(op, self.cache)
            ln -= 1
            if f == 1:
                self._qstr(r, OP_QSTR.get(op, 'name'))
                used += 2
                ln -= 2
            elif f == 2:
                while r.byte() & 0x80:
                    used += 1
                used += 1
            r.take(ln)
            used += ln
        n_obj = r.uint()
        n_raw = r.uint()
        fn.args = n_pos + n_kw
        for _ in range(fn.args):
            self._qstr(r, 'argument')
        for _ in range(n_obj):
            t = r.take(1)
            if t == b'e':
                fn.objs.append(('e', 0))
                continue
            b = r.take(r.uint())
            fn.objs.append((t.decode(), len(b)))
        fn.consts = fn.args + n_obj + n_raw
        fn.children = [self._raw(r) for _ in range(n_raw)]
        return fn

    def _walk(self, fn, prefix):
        full = prefix + fn.name
        self.funcs.append((full, fn))
        for c in fn.children:
            self._walk(c, full + '.')

    # summaries
    def code_bytes(self):
        return sum(fn.size for _, fn in self.funcs)

    def const_table_bytes(self):
        return 4 * sum(fn.consts for _, fn in self.funcs)

    def obj_bytes(self):
        return sum(n for _, fn in self.funcs for _, n in fn.objs)

    def obj_count(self):
        return sum(len(fn.objs) for _, fn in self.funcs)

    def names(self):
        """Distinct dynamic qstrs: {text: categories}."""
        return self.uses

    def name_bytes(self, names=None):
        names = self.uses if names is None else names
        return sum(len(t.encode('utf8')) + QSTR_OVERHEAD for t in names)


def category(cats):
    for c in CATS:
        if c in cats:
            return c
    return 'name'


def load_static(mp):
    if not mp:
        return None
    sys.path.insert(0, os.path.join(mp, 'py'))
    try:
        import makeqstrdata
    finally:
        sys.path.pop(0)
    return [None] + list(makeqstrdata.static_qstr_list)


def packs(paths, static=None):
    out = []
    for p in paths:
        if os.path.isdir(p):
            for n in sorted(os.listdir(p)):
                if n.endswith('.mpy'):
                    out.append(Pack(os.path.join(p, n), static))
        else:
            out.append(Pack(p, static))
    return out


RESIDENT = ('CASUI', 'CASUX', 'CASK1', 'CASK2')


def resident_report(plist, order=RESIDENT, w=sys.stdout.write):
    """Names each pack adds on top of the resident packs, loaded in order."""
    by = dict((p.name, p) for p in plist)
    seen = set()
    w('# new names, resident packs in boot order (cumulative)\n')
    tot = 0
    for n in order:
        if n not in by:
            continue
        new = [t for t in by[n].uses if t not in seen]
        seen.update(new)
        b = by[n].name_bytes(new)
        tot += b
        w('%-9s +%4d names %6d B  (total %d B)\n' % (n, len(new), b, tot))
    w('# new names of each other pack over the resident set\n')
    lazy = set()
    for p in sorted(plist, key=lambda p: p.name):
        if p.name in order:
            continue
        new = [t for t in p.uses if t not in seen]
        lazy.update(new)
        w('%-9s +%4d names %6d B\n' % (p.name, len(new), p.name_bytes(new)))
    w('%-9s +%4d names %6d B  (union of all other packs)\n\n' % (
        'ALL', len(lazy), sum(len(t.encode()) + QSTR_OVERHEAD for t in lazy)))


def report(plist, big=BIG, names=False, w=sys.stdout.write):
    w('# bytecode, constants and names per pack (MPY v5.3)\n')
    w('# fun = one contiguous bytecode block; ! = above %d bytes\n' % big)
    w('# consts = constant table (4 B per entry); objs = constant object payload\n')
    w('# names = distinct non-static qstrs, charged len+%d B each\n\n' % QSTR_OVERHEAD)
    w('%-9s %7s %5s %6s %7s %5s %6s %6s %5s\n' % (
        'pack', 'mpy', 'funcs', 'code', 'consts', 'objs', 'objB', 'names', 'big'))
    tot = [0] * 8
    for p in sorted(plist, key=lambda p: -p.code_bytes()):
        row = (os.path.getsize(p.path), len(p.funcs), p.code_bytes(),
               p.const_table_bytes(), p.obj_count(), p.obj_bytes(),
               p.name_bytes(),
               sum(1 for _, f in p.funcs if f.size > big))
        tot = [a + b for a, b in zip(tot, row)]
        w('%-9s %7d %5d %6d %7d %5d %6d %6d %5d\n' % ((p.name,) + row))
    w('%-9s %7d %5d %6d %7d %5d %6d %6d %5d\n\n' % (('TOTAL',) + tuple(tot)))
    resident_report(plist, w=w)
    w('# functions above %d bytes, all packs, largest first\n' % big)
    allf = [(f.size, p.name, n) for p in plist for n, f in p.funcs if f.size > big]
    for s, pn, n in sorted(allf, reverse=True):
        w('! %6d  %-8s %s\n' % (s, pn, n))
    w('\n')
    for p in sorted(plist, key=lambda p: p.name):
        w('== %s  code %d B in %d functions, consts %d B, objs %d (%d B), '
          'names %d (%d B)\n' % (p.name, p.code_bytes(), len(p.funcs),
                                 p.const_table_bytes(), p.obj_count(),
                                 p.obj_bytes(), len(p.uses), p.name_bytes()))
        for n, f in sorted(p.funcs, key=lambda t: -t[1].size):
            w('%s %6d  %s\n' % ('!' if f.size > big else ' ', f.size, n))
        if names:
            by = {}
            for t, cats in p.uses.items():
                by.setdefault(category(cats), []).append(t)
            for c in CATS:
                if c in by:
                    ts = sorted(by[c])
                    w('  names/%s %d (%d B): %s\n' % (
                        c, len(ts), p.name_bytes(ts), ' '.join(ts)))
        w('\n')


def main(argv):
    big = BIG
    names = False
    mp = None
    paths = []
    it = iter(argv)
    for a in it:
        if a == '--big':
            big = int(next(it))
        elif a == '--names':
            names = True
        elif a == '--mp':
            mp = next(it)
        else:
            paths.append(a)
    if not paths:
        sys.stderr.write(__doc__)
        return 2
    report(packs(paths, load_static(mp)), big, names)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
