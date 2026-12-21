#@L 2
# Compile-unit split: helpers shared by the family through R.MODS (no extra frames).
import node as K
import alg as A
import parse as P
import run as R
NS = 400
NT = 160            # samples of each tail of a wide search (nsolve far), out to FAR times
FAR = 1e5           # the window: -10..10 becomes -1e6..1e6
# What this solve has done, as bits (set with |=). The root list may be incomplete (an inequality
# refuses & 15): 1 nsolve ran, or a logarithm root is unproved; 2 trig roots x in [0, 2pi) only;
# 4 the angles of one period only; 8 decimal roots of a polynomial that no count proves, or two
# merged. 16: nroots ran (decimals; the list is complete unless 8 is set too).
SEARCH = [0]


def rkey(r):                                                    #@L 3
    # the sort key of a root: (0, re, im, H, r) for a constant; (1, v, 0.0, H, r) for a
    # symbolic root real at a fixed sample point of its symbols (value v); else
    # (2, 0 or 1, 0.0, H, r), the negated-looking one first
    xs = R.MODS['solve'].syms(r)
    vs = []
    for i in range(len(xs)):
        vs.append(0.5 + 0.618 * i)
    try:
        v = complex(A.nrun(A.nprog(r, tuple(xs)), vs))
        if not xs or not (v.imag or A.LEFTREAL[0]):
            return (1 if xs else 0, v.real, v.imag, K.H[r], r)
    except K.CasSoft:
        pass
    return (2, 0 if K.negfirst(r) else 1, 0.0, K.H[r], r)


def nchk(f, xs, vs):                                            #@L 3
    # f vanishes at the (float) values vs of xs within the propagated tolerance (A.ntol, with
    # a relative uncertainty of every leaf, the root included), at a real point
    try:
        ys = []
        for v in vs:
            t = K.N[v]
            ys.append(complex(t[1], t[2]) if t[0] == K.FLT else A.nrun(A.nprog(v, ()), ()))
        p = A.nprog(f, xs)
        r = [0.0] * len(p)
        u = A.nrun(p, ys, r)
        w = A.ntol(p, r, [0.0] * len(p))
    except K.CasSoft:
        return False
    return not A.LEFTREAL[0] and w >= 0.0 and abs(u) <= 4.0 * w + 1e-300


def rform(r):                                                   #@L 6
    # how a root is finished (g_roots, system.g_sys): 1 it holds a float (P.approx); 2 it
    # holds pi, e or a function (left as built: pi/6-y, 180-asin(1/3) in degree mode); 0 a
    # rational function of symbols and numeric radicals (normal: b/a, (sqrt(5)-1)/2)
    f = 0
    for m in A.postorder(r):
        t = K.N[m]
        f |= 1 if t[0] == K.FLT else (2 if t[0] == K.CON or t[0] >= K.FN0 else 0)
    return 1 if f & 1 else f


def g_fin(fs, ds, xs, ss):                                      #@L 2
    # the solutions ss (tuples of values of xs) of fs = 0 that pass g_ok (the ds nonzero),
    # each value finished (rform), sorted (rkey), without repeats: a list of tuples. With no
    # i in fs, a solution with a non-real constant value is dropped (real mode, D3).
    NO = R.MODS['norm']
    real = 1
    for m in A.postorder(fs):
        if K.N[m][0] <= K.FLT and K.N[m][2]:
            real = 0
    out = []
    for s in ss:
        z = []
        for w in s:
            f = rform(w)
            z.append(P.approx(w) if f == 1 else (w if f else NO.normal(w)))
        z = tuple(z)
        ok = yield R.scoped(g_ok(fs, ds, xs, z))    # 0 or 1: a region drops its nodes
        if ok and real:
            ok = R.MODS['solvee'].realat(fs, xs, z)
        k = []
        for w in z:
            k.extend(rkey(w)[:4])
            if real and k[-4] == 0 and abs(k[-2]) > 1e-9 * (1 + abs(k[-3])):
                ok = 0
        if ok and (k, z) not in out:
            out.append((k, z))
    out.sort()
    res = []
    for k, z in out:            # a solution found twice (two kernels): once. Every value is
        f = not res             # near the last one's, and a float or the same number
        for i in range(0 if f else len(z)):
            w = p[4 * i + 1]
            f = f or k[4 * i] or p[4 * i] or abs(k[4 * i + 1] - w) > 1e-10 * (1 + abs(w)) or (
                K.N[z[i]][0] != K.FLT and z[i] != res[-1][i] and
                NO.normal(K.add_([z[i], K.neg_(res[-1][i])])) != K.ZERO)
        if f:
            res.append(z)
            p = k
        for w in () if f else z:        # or two roots that floats cannot tell apart
            SEARCH[0] |= 8 if K.N[w][0] == K.FLT else 0
    yield res


def g_ok(fs, ds, xs, vs):                                       #@L 2
    # 1 when the values vs of xs (a tuple) make every f of fs zero and leave every d of ds
    # nonzero, else 0 (11.2). An undefined substitution fails. Float values are checked
    # numerically (nchk). A value with parameters left is generic: only an exact normal form
    # refutes it (a nonzero number for an f, zero for a d). Otherwise g_iszero must not say
    # NO for an f, and must say NO for a d.
    NO = R.MODS['norm']
    NB = R.MODS['normb']
    fl = 0
    for v in vs:
        if K.N[v][0] == K.FLT:
            fl = 1
    n = len(fs)
    for i in range(n + len(ds)):
        f = fs[i] if i < n else ds[i - n]
        try:
            e = A.subst(f, xs, vs)
        except K.CasSoft:
            e = 0
        if not e:
            yield 0
            return
        if fl:
            z = i >= n or nchk(f, xs, vs)
        elif K.V[e]:
            r = NO.normal(e)
            z = r != K.ZERO if i >= n else (r == K.ZERO or K.N[r][0] > K.FLT)
        else:
            v = yield NB.g_iszero(e)
            z = v == A.NO if i >= n else v != A.NO
        if not z:
            yield 0
            return
    yield 1


def nsolve(g, x, lo, hi, far=0):                                #@L 3
    # the real roots of g in x in [lo, hi), ascending floats: sign changes over NS samples,
    # refined by Illinois regula falsi; a root is kept only if g vanishes there within its
    # propagated tolerance (A.ntol), which drops the poles of tan and 1/u. A soft failure
    # when g has no numeric value (an unknown function f(x)) or vanishes on an interval.
    # far: NT more samples on each side, geometrically out to FAR*lo and FAR*hi (x*ln(x) = 100
    # has its root at 29.5). A root where g only touches zero (no sign change) is sought
    # where a sample is nearer zero than both neighbours, by parabola vertices on a shrinking
    # step; the tolerance test below decides, as for every root.
    SEARCH[0] |= 1
    try:
        p = A.nprog(g, (x,))
    except K.CasSoft:
        raise K.CasSoft('Cannot solve')
    r = [0.0] * len(p)
    out = []
    a = fa = a2 = f2 = None
    nt = NT if far else 0
    top = hi * FAR if far else hi
    for i in range(NS + 1 + 2 * nt):
        if not i & 63 and K.ESC is not None and K.ESC():
            raise K.Cancel()
        j = i - nt
        if j < 0:
            b = lo * FAR ** (-j / nt)                                   #@float-ok
        elif j <= NS:
            b = lo + (hi - lo) * j / NS                                 #@float-ok
        else:
            b = hi * FAR ** ((j - NS) / nt)                             #@float-ok
        try:
            fb = A.nrun(p, (b,), r)
            if type(fb) is complex or A.LEFTREAL[0]:
                fb = None
        except K.CasSoft:
            fb = None
        if fb == 0.0 and fa == 0.0:     # zero on an interval (floor): no isolated roots
            raise K.CasSoft('Cannot solve')
        z = b if fb == 0.0 else None
        if fb and fa and fa * fb < 0.0:
            u, fu, w, fw = a, fa, b, fb
            for k in range(100):
                z = (u * fw - w * fu) / (fw - fu)                       #@float-ok
                try:
                    v = A.nrun(p, (z,), r)
                except K.CasSoft:
                    v = None
                if type(v) is not float or not v or abs(w - u) <= 1e-15 * (abs(u) + abs(w)):
                    break
                if v * fw < 0.0:
                    u, fu = w, fw
                else:
                    fu *= 0.5
                w, fw = z, v
        elif fb and fa and f2 and abs(fa) < abs(f2) and abs(fa) < abs(fb) and fa * fb > 0.0                 and fa * f2 > 0.0:
            z = a
            w = min(a - a2, b - a)
            for k in range(5):          # the vertex of the parabola through z-w, z, z+w
                try:
                    u = A.nrun(p, (z - w,), r)
                    v = A.nrun(p, (z + w,), r)
                    d = u + v - 2.0 * A.nrun(p, (z,), r)
                except K.CasSoft:
                    d = 0.0
                if type(d) is not float or not d:
                    break
                z -= 0.5 * w * (v - u) / d                              #@float-ok
                w /= 20.0                                               #@float-ok
        if z is not None and z < top and len(out) <= 24:
            try:
                v = A.nrun(p, (z,), r)
                if abs(v) <= A.ntol(p, r, [0.0] * len(p)):
                    out.append(z)
            except K.CasSoft:
                pass
        a2, f2, a, fa = a, fa, b, fb
    return out
