#@L 2
# Step-by-step working (docs/notes/STEPS.md) of an equation whose unknown stands in one
# exponential or logarithm, isolated by inverse operations (2*e^(4*k)=3, 2*ln(x)=5). Loaded by
# salg, whose helpers it uses. Shown only when the last value is the entry's own answer.
import node as K
import alg as A
import parse as P
import run as R


def pw(a, b):                                                   #@L 4
    return K.mul_(K.ONE, [(a, b)])


def ln(u, ls):                                                  #@L 4
    # ln(u). fn_ splits the logarithm of a fraction or of 8, which a class writes as it stands:
    # then a call named ln, only printed, with its value in the lists ls (nodes, values)
    r = K.fn_(K.LN, u)
    if K.N[r] != (K.LN, u) and K.N[u][0] == K.NUM and r != K.ZERO:
        ls[1].append(r)
        r = K.mk((K.CALL, K.sym('ln'), u))
        ls[0].append(r)
    return r


def once(e, x):                                                 #@L 4
    # x occurs once in e: every node on the way down has one child with x
    while e != x:
        c = 0
        t = K.N[e]
        for j in range(1, len(t)):
            if K.N[e][0] >= K.COMP and not K.free_of(t[j], x):
                if c:
                    return False
                c = t[j]
        if not c:
            return False
        e = c
    return True


def g_collect(l, r, x, out):                                    #@L 2
    """l=r with x in several places, all of them in one exponential or logarithm (b, p), the
    logarithm b for p = 0: the equation a*kernel=b after its lines, or None."""
    SA = R.MODS['salg']
    NO = R.MODS['norm']
    b, p = SA.kernels(K.mk((K.EQ, l, r)), x)[0]
    w = K.sym('w')
    n, d = SA.frac(l)
    m, q = SA.frac(r)
    if w == x or not K.free_of(l, w) or not K.free_of(r, w):
        yield None
        return
    if not (K.free_of(d, x) and K.free_of(q, x)):
        l, r = SA.mul(n, q), NO.normal(SA.mul(m, d), 1)
        SA.add(out, 'Multiply by the denominator', l, r)
    e = K.add_([l, K.neg_(r)])
    new = {}                                        # the kernel is w, b^(n*p) is w^n
    for n in A.postorder(e):
        t = K.N[n]
        m = w if n == b and not p else A.rebuild(n, new)
        if t[0] == K.MUL and p:
            ps = []
            for j in range(2, len(t), 2):
                q = K.ZERO
                if t[j] == b and not K.free_of(t[j + 1], x):
                    q = NO.normal(K.mul_(K.ONE, [(t[j + 1], K.ONE), (p, K.MONE)]))
                ps.append((w, q) if q != K.ZERO and K.N[q][0] == K.NUM else
                          (new.get(t[j], t[j]), new.get(t[j + 1], t[j + 1])))
            m = K.mul_(t[1], ps)
        if m != n:
            new[n] = m
    f = NO.normal(new.get(e, e), 1)
    ab = A.linear(f, w) if K.free_of(f, x) else None
    if ab is None or ab[0] == K.ZERO:
        yield None
        return
    n, m = ab[0], K.neg_(ab[1])
    if K.csign(n) < 0:
        n, m = K.neg_(n), K.neg_(m)
    l = SA.mul(n, pw(b, p) if p else b)
    SA.add(out, 'Collect the exponentials' if p else 'Collect the logarithms', l, m)
    yield (l, m)


def peel(a, b, x, out, ls):                                        #@L 3
    """a=b with x once in a, one inverse operation a line, down to x=value: the value or None."""
    SA = R.MODS['salg']
    while a != x:
        t = K.N[a]
        if t[0] == K.ADD:
            c = [t[1]]
            for j in range(2, len(t), 2):
                if K.free_of(t[j], x):
                    c.append(K.mul_(t[j + 1], [(t[j], K.ONE)]))
            c = K.neg_(K.add_(c))
            a, b = K.add_([a, c]), K.add_([b, c])
            title = 'Add to both sides' if K.csign(c) > 0 else 'Subtract from both sides'
        elif t[0] == K.LN:
            a, b, title = t[1], pw(K.E, b), 'Exponentiate both sides'
        elif t[0] == K.MUL:
            c, u, p = [], 0, 0
            for j in range(2, len(t), 2):
                if K.free_of(t[j], x) and K.free_of(t[j + 1], x):
                    c.append((t[j], t[j + 1]))
                else:
                    u, p = t[j], t[j + 1]
            c = K.mul_(t[1], c)
            if c != K.ONE:
                a, b = pw(u, p), K.mul_(K.ONE, [(b, K.ONE), (c, K.MONE)])
                c, u = SA.frac(c)                   # by 1/5 or 1/ln(10): multiply
                c = K.N[c]
                title = 'Multiply both sides' if c[0] == K.NUM and c[1] in (1, -1) and (
                    c[3] > 1 or u != K.ONE) else 'Divide both sides'
            elif p == K.MONE and b != K.ZERO:
                a, b, title = u, pw(b, p), 'Take reciprocals'
            elif K.free_of(u, x) and b != K.ZERO:
                a, b, title = p if u == K.E else SA.mul(p, ln(u, ls)), ln(b, ls), 'Take ln of both sides'
            else:
                return None
        else:
            return None
        SA.add(out, title, a, b)
    return b


def g_solve(l, r, x, ctx, out):                                 #@L 2
    """The working of l=r. Yields the title of the answer's step, or None for no steps."""
    if K.free_of(l, x):
        l, r = r, l
    if not (K.free_of(r, x) and once(l, x)):
        l = yield g_collect(l, r, x, out)
        if l is None or not once(l[0], x):
            yield None
            return
        l, r = l
    ls = ([], [])
    v = peel(l, r, x, out, ls)
    if v is None or not ctx[4]:         # (no single answer: run.last)
        yield None
        return
    z = yield P.g_eval(ctx[4], [ctx[P.X_DEG], None, 0, 1])
    v = A.subst(v, tuple(ls[0]), tuple(ls[1]))
    if K.V[v] or K.V[z]:
        ok = A.nprobe(v, z) == A.LIKELY
    else:                                           # within the rounding of a decimal answer
        try:
            u = A.nrun(A.nprog(v, ()), ())
            ok = abs(u - A.nrun(A.nprog(z, ()), ())) <= 1e-10 * (1e-9 + abs(u))
        except K.CasSoft:
            ok = False
    yield 'Simplify' if ok else None
