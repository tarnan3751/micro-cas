#@L 2
# CVSOLVE part b: one factor of an equation (DESIGN 11.2 steps 4-8). A polynomial in one kernel
# is solved by formula (degree 1, 2, and P(t^e) through s = t^e) or numerically (nroots, approx);
# its roots go through the kernel's inverse: the template table INV (9.3; one period [0, 2pi)
# for trig, D2, or [0, 360) in degree mode), exponentials b^u = T (u = ln T/ln b) and radicals
# u^(1/q) = T (u = T^q). Several kernels: a radical sqrt(A), abs(u) or sin(u) next to cos(u)
# is squared away; tan, sec, csc, cot and sin powers are rewritten to sin and cos (trigcos,
# trigsin); the rest is solved numerically. Guards with symbols hold (the generic
# solution, as giac).
import node as K
import alg as A
import run as R


def g_poly(cs):                                                 #@L 2
    # the values of t with sum(cs[i]*t^i) = 0 (the cs free of the unknown, cs[-1] != 0): in
    # s = t^e (e the exponent gcd) by formula for degree 1 and 2 (a negative discriminant has
    # no real root, D3; a symbolic one gives both roots, as giac), numerically (floats, approx) for
    # constant coefficients; then t = s^(1/e), +- for an even e (none for s < 0).
    NO = R.MODS['norm']
    e = 0
    for i in range(1, len(cs)):
        g = i if cs[i] != K.ZERO else 0
        while g:
            e, g = g, e % g
    d = []
    for i in range(0, len(cs), e):
        d.append(cs[i])
    ss = []
    if len(d) == 2:
        ss.append(K.add_([R.MODS['solvee'].tdiv(d[0], d[1])], K.MONE))
    elif len(d) == 3:
        D = NO.normal(K.add_([K.mul_(K.ONE, [(d[1], K.TWO)]),
                              K.mul_(K.num(-4), [(d[0], K.ONE), (d[2], K.ONE)])]))
        s = R.MODS['solvee'].nv(D, 1)
        q = K.mul_(K.ONE, [(D, K.HALF)])
        for u in (() if s == -1 else ((d[1],) if s == 0 else (K.add_([d[1], q]),
                                                                K.add_([d[1], K.neg_(q)])))):
            ss.append(K.mul_(K.num(-1, 0, 2), [(u, K.ONE), (d[2], K.MONE)]))
    else:
        fs = []
        for c in d:
            t = K.N[c]
            v = t[1]
            if t[0] != K.NUM or t[2] or t[3] != 1:
                v = R.MODS['solvee'].nv(c)
                if v is None:
                    raise K.CasSoft('Cannot solve')
                R.MODS['solved'].SEARCH[0] |= 8
            fs.append(v)
        R.MODS['solved'].SEARCH[0] |= 16
        a = fs
        fs = R.MODS['factd'].nroots(a)
        if fs is None:                      # floats overflow
            raise K.CasSoft('Cannot solve')
        if not R.MODS['solved'].SEARCH[0] & 8:      # integers: Sturm's count proves the list
            PO = R.MODS['poly']
            n = len(fs)
            b = PO.pderiv(a)
            if len(a) > 33:                 # too long: unproved
                n += 99
                b = 0
            while b:
                if (len(a) - len(b)) & 1:
                    n += 1 if (a[-1] < 0) != (b[-1] < 0) else -1
                a, b = b, PO.pdivrem(a, b)[1]
                g = -PO.pcont(b)
                for i in range(len(b)):
                    b[i] //= g
            if n and not fs and n < 99:     # it has roots, and none was found
                raise K.CasSoft('Cannot solve')
            if n:
                R.MODS['solved'].SEARCH[0] |= 8
        for v in fs:
            ss.append(K.flt(v))
    out = []
    for s in ss:
        if e > 1:                   # a constant as a sum: denest finds sqrt(2-sqrt(3))
            try:
                s = NO.normal(s, 0 if K.V[s] else 1)
            except K.CasError:
                pass
        g = 1 if e == 1 else R.MODS['solvee'].nv(s, 1)
        if e & 1 or g == 0:
            out.append(s if e == 1 or g == 0 else K.mul_(K.ONE, [(s, K.num(1, 0, e))]))
        elif g != -1:
            q = K.mul_(K.ONE, [(s, K.num(1, 0, e))])
            if e == 2 and R.MODS['rules'].hasadd(q):    # else denest changes nothing
                q = R.need('identb').denest(q)
            out.append(K.neg_(q))
            out.append(q)
    yield out


def g_fac(G, ks, x, dep, md):                                   #@L 2
    # the candidate roots of the factor G (a polyc dict over the kernels ks) in x: a tuple,
    # K.TRUE, or a soft failure (see the module comment)
    FA = R.MODS['fact']
    SO = R.MODS['solve']
    nk = len(ks)
    use = [0] * nk
    for z in G:                                                 #@unordered-ok
        for i in range(nk):
            use[i] |= z[i]
    dp = []
    trig = 1
    for i in range(nk):
        if use[i] and not K.free_of(ks[i], x):
            dp.append(i)
            trig = trig and K.SIN <= K.N[ks[i]][0] <= K.COT
    if not dp:
        yield ()
        return
    if len(dp) == 1:
        j = dp[0]
        k = K.N[ks[j]]
        if k[0] == K.MUL and len(k) == 4 and K.free_of(k[2], x):
            a = []                      # P((b^u)^g) = 0 in the kernel b^(g*u), which is positive:
            for z in G: a.append(z[j])  # e^(4*k) = 3/2, not e^k = (3/2)^(1/4)  #@unordered-ok
            g = R.MODS['poly'].pcont(a)
            use[j] = max(a) // g
            E = {}
            for z in G: E[z[:j] + (z[j] // g,) + z[j + 1:]] = G[z]              #@unordered-ok
            G = E
            ks = ks[:j] + [K.mul_(K.ONE, [(ks[j], K.num(g))])] + ks[j + 1:]
        if use[j] > 4096:             # x^(2^64) = 1: no dense coefficient list holds it
            raise K.CasSoft(SO.M_CANT)
        cs = []
        for c in R.MODS['polyc'].mcoef(G, j):
            cs.append(FA.mkpoly(c, ks, 1) if c else K.ZERO)
        ts = yield g_poly(cs)
        if ts is None or ks[j] == x:
            yield None if ts is None else tuple(ts)
            return
        out = []
        for T in ts:
            v = yield R.scoped(R.MODS['solvee'].g_inv(ks[j], T, x, dep + 1, md))
            if v is None or v == K.TRUE:
                out = v
                break
            out.extend(v)
        if out is not None:         # else: no inverse (x^x, floor(x), ...): numeric below
            yield out if out == K.TRUE else tuple(out)
            return
    u = K.N[ks[dp[0]]]
    f = 0                           # 1 a kernel is no logarithm, 2 two angles differ
    for j in dp:
        t = K.N[ks[j]]
        f |= (t[0] != K.LN) | (t[1] != u[1]) << 1
    if (f == 2 or f == 3 and trig) and K.V[FA.mkpoly(G, ks, 1)] == K.V[x]:
        # ln(x)+ln(x-1), sin(2x) and cos(x): one logarithm, one angle
        h = R.need('int2d').combine(G, ks, dp, x)
        R.drop(('int2d',))
        if h:                           # taken only when no step was numeric (25): the search
            s = R.MODS['solved'].SEARCH     # below sees every root of G itself
            f = s[0]
            s[0] = 0
            v = yield R.scoped(SO.g_eq(h, x, dep + 1, md))
            if u[0] == K.LN and type(v) is tuple:       # a root is proved where every
                out = []                                # logarithm is of a positive number
                for T in v:
                    g = 0
                    for j in dp:
                        try:
                            c = R.MODS['solvee'].nv(A.subst(K.N[ks[j]][1], x, T), 1)
                        except K.CasSoft:
                            c = 0
                        g |= 1 if c is None else (c < 1) << 1
                    if g < 2:
                        out.append(T)
                        s[0] |= g
                v = tuple(out)
            if not s[0] & 25 and v is not None and v != K.TRUE:
                s[0] |= f               # (the period bits of its trig roots stay)
                yield v
                return
            s[0] = f
    for j in dp:                    # a radical r: sqrt(a), abs(u) (a = u^2), sin(u) next to
        k = K.N[ks[j]]              # cos(u) (a = 1-cos(u)^2): G = E+r*O, E, O in a = r^2;
        a = 0                       # square: E^2-a*O^2 = 0 (g_ok drops the extra roots)
        if k[0] == K.ABS:
            a = K.mul_(K.ONE, [(k[1], K.TWO)])
        elif k[0] == K.MUL and len(k) == 4 and k[3] == K.HALF:
            a = k[2]
        elif k[0] == K.SIN:
            c = K.fn_(K.COS, k[1])
            if c in ks and ks.index(c) in dp:
                a = K.add_([K.ONE, K.mul_(K.MONE, [(c, K.TWO)])])
        if a:
            E = {}
            O = {}
            for z in G:                                         #@unordered-ok
                w = list(z)
                w[j] = z[j] >> 1
                (O if z[j] & 1 else E)[tuple(w)] = G[z]
            k2 = ks[:j] + [a] + ks[j + 1:]
            E = FA.mkpoly(E, k2, 1) if E else K.ZERO
            if O:
                E = K.add_([K.mul_(K.ONE, [(E, K.TWO)]), K.mul_(K.MONE, [(a, K.ONE), (
                    FA.mkpoly(O, k2, 1), K.TWO)])])
            v = yield R.scoped(SO.g_eq(E, x, dep + 1, md))
            if v == K.TRUE and O:       # the square is an identity, G is not (abs(x) = x):
                raise K.CasSoft(SO.M_CANT)      # true on part of the line, which no list says
            yield v
            return
    g = FA.mkpoly(G, ks, 1)
    if trig and not md & 2 and R.MODS['normb'].tfire(g):         # sin, cos and tan powers of one argument: one kernel
        for nm in ('trigcos', 'trigsin'):
            h = yield R.need('ident').g_rewrite(g, nm, 0, 64)
            if h is not None and h != g:
                v = yield R.scoped(SO.g_eq(h, x, dep + 1, md | 2))
                if v is not None:
                    yield v
                    return
    if K.V[g] != K.V[x]:
        raise K.CasSoft(SO.M_CANT)
    w = 360.0 if md & 1 else R.MODS['solvee'].TWOPI
    out = []
    for v in R.MODS['solved'].nsolve(g, x, 0.0 if trig else -10.0, w if trig else 10.0, not trig):
        out.append(K.flt(v))
    if trig:
        R.MODS['solved'].SEARCH[0] |= 2
    yield tuple(out)
