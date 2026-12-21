#@L 2
# The steps of a differential equation (sode.py), from y'=g to F(y)=G(x)+C: g as a product of
# a function of x and one of y, both integrals; or the integrating factor.
import node as K
import alg as A
import run as R


def whole(h, y):                                                #@L 3
    """(c, h', factored) with h=c*h': a polynomial of degree 1 or 2 with rational numbers gets
    whole ones, and with two rational roots it becomes two factors."""
    SQ = R.MODS['desolve']
    q = A.quadratic(h, y)
    m, d = 0, 1
    for c in q or ():
        t = K.N[c]
        if t[0] != K.NUM or t[2]:
            return K.ONE, h, False
        d *= t[3]
    for c in q or ():
        a, b = m, abs(K.N[c][1] * (d // K.N[c][3]))
        while b:
            a, b = b, a % b
        m = a
    if not m:
        return K.ONE, h, False
    a, b, c = q
    if a != K.ZERO:
        r = K.mul_(K.ONE, [(SQ.sub(SQ.mul(b, b), SQ.mul(K.num(4), SQ.mul(a, c))), K.HALF)])
        t = K.N[r]
        if t[0] == K.NUM and not t[2] and t[1]:
            ps = []
            for s in (r, K.neg_(r)):
                t = K.N[SQ.mul(SQ.sub(s, b), SQ.mul(K.TWO, q[0]), K.MONE)]
                ps.append(SQ.sub(SQ.mul(K.num(t[3]), y), K.num(t[1])))
                a = SQ.mul(a, K.num(1, 0, t[3]))
            return a, SQ.mul(ps[0], ps[1]), True
    return K.num(m, 0, d), K.add_([h], K.num(d, 0, m)), False


def g_split(g, x, y):                                           #@L 2
    """g as (c, h, factored): c free of y, h free of x; 0 when g does not separate. A
    product stays as it was typed."""
    NO, SQ = R.MODS['norm'], R.MODS['desolve']
    c, h = A.split_const(g, y)
    lone = K.N[h][0] == K.ADD
    free = K.free_of(h, x)
    for v in (K.ZERO, K.ONE, K.TWO) if not free or lone and K.V[h] & ~K.V[y] else ():
        try:
            k = NO.normal(A.subst(h, y, v))
            r = h if k == K.ZERO else NO.normal(SQ.mul(h, k, K.MONE))
        except K.CasSoft:
            continue
        if K.free_of(r, x) and (not free or not K.V[r] & ~K.V[y]) and r != h:
            a, r, v = whole(r, y)               # x*y+x: x*(y+1); 600*k-k*y: k*(600-y)
            yield NO.normal(SQ.mul(c, SQ.mul(k, a))), r, v
            return
    if not free:
        yield 0
        return
    if lone and A.degree(h, y) == 2:
        a, r, v = whole(h, y)
        if v:
            yield SQ.mul(c, a), r, v
            return
    yield c, h, False


def factors(h, y):                                              #@L 3
    """h=p*q with p, q linear in y: (p, a1, b1, q, a2, b2); or None."""
    t = K.N[h]
    if t[0] != K.MUL or len(t) != 6 or t[3] != K.ONE or t[5] != K.ONE:
        return None
    p, q = A.linear(t[2], y), A.linear(t[4], y)
    return None if p is None or q is None else (t[2],) + p + (t[4],) + q


def g_first(g, x, y, yp, conds, out, ex):                       #@L 2
    """y'=g. Yields the title of the answer step."""
    NO, SQ = R.MODS['norm'], R.MODS['desolve']
    C = SQ.letter(2, g, x, y, conds)
    a, b = conds[:2] if conds else (None, None)
    s = yield g_split(g, x, y)
    if not s:                                   # y'=r*y+q: the integrating factor
        s = A.linear(NO.normal(g, 1), y)
        if s is None or len(conds) > 2:
            SQ.stop()
        p = K.neg_(s[0])
        SQ.add(out, 'Standard form', K.add_([yp, SQ.mul(p, y)]), s[1])
        m = SQ.expo((yield SQ.g_prim(p, x)), 0)
        SQ.add(out, 'Integrating factor', K.mul_(K.ONE, [(K.E, SQ.call('integrate', (p, x)))]), m)
        q = NO.normal(SQ.mul(m, s[1]))
        u = SQ.mul(m, y)
        SQ.add(out, 'Multiply by the factor', SQ.call('diff', (u, x)), q)
        G = yield SQ.g_prim(q, x)
        SQ.add(out, 'Integrate both sides', u, K.add_([G, C]))
        if not conds:
            yield 'Divide, C1: any constant'
            return
        SQ.add(out, 'Use the initial condition', A.subst(u, (x, y), (SQ.typed(a), SQ.typed(b))),
            K.add_([A.subst(G, x, SQ.typed(a)), C]))
        c = NO.normal(A.subst(SQ.sub(u, G), (x, y), (a, b)))
        SQ.real(c)
        SQ.add(out, 'Solve for %s' % K.N[C][1], C, c)
        SQ.add(out, 'Put %s back in' % K.N[C][1], u, K.add_([G, c]))
        yield 'Divide by the factor'
        return
    c, h, f = s
    if f:
        SQ.add(out, 'Factor the right side', yp, SQ.mul(c, h))
    t = K.N[h]
    if t[0] == K.MUL and t[1] != K.ONE:         # the factors only
        c = SQ.mul(c, t[1])
        h = SQ.mul(h, t[1], K.MONE)
    w = factors(h, y)
    n = A.linear(h, y)
    ps = [w[0], w[3]] if w else [h]
    for j in range(len(ps)) if K.negfirst(c) and (w or n) else ():
        p = ps[j]                               # k*(600-y), not -k*(y-600), when 600 is above y
        t = K.N[A.linear(p, y)[1]]
        if SQ.show(p, y, y, 0) and t[1] < 0 and (not conds or (yield SQ.g_sign(A.subst(p, y, b))) < 0):
            c = K.neg_(c)
            ps[j] = K.neg_(p)
            break
    if w:
        p, q = ps if ps[1] != y else (y, ps[0])
        z, t, v = whole(p, y)                   # 100/(y*(100-y)), not 1/(y*(1-y/100))
        d, q, v = whole(q, y)
        p, d = t, SQ.mul(K.ONE, SQ.mul(z, d), K.MONE)
        a1, b1 = A.linear(p, y)
        a2, b2 = A.linear(q, y)
        P1, Q1 = SQ.show(p, y, y, 1) or p, SQ.show(q, y, y, 1) or q
        i = SQ.mul(P1, Q1)
        if K.N[P1][0] == K.N[Q1][0] == K.SYM:   # y before its partner
            i = K.sym('(' + K.N[P1][1] + '*' + K.N[Q1][1] + ')')
        i = SQ.mul(d, i, K.MONE)
    else:
        h = ps[0]
        n = A.linear(h, y)
        i = SQ.mul(K.ONE, n and SQ.show(h, y, y, 1) or h, K.MONE)
    t = K.N[c]
    if t[0] == K.MUL and len(t) == 4 and t[3] == K.ONE:
        c = SQ.times(t[2], t[1])                   # 1/5-x/50, not -(x-10)/50
    if h == K.ONE:
        SQ.add(out, 'Undo the derivative', y, SQ.call('integrate', (c, x)))
    else:
        if conds and NO.normal(A.subst(h, y, b)) == K.ZERO:     # a constant solution
            if len(conds) > 2 or ex < 1:
                SQ.stop()
            if A.degree(h, y) < 1:              # sin(y) at pi: the only solution, h' is finite there
                NO.normal(A.subst((yield R.MODS['diff'].g_deriv(h, y)), y, b))
            t = A.subst(g, y, SQ.typed(b))      # (sin(pi) is 0 already)
            SQ.add(out, 'Rate at the condition', yp if K.N[t][0] in (K.SYM, K.NUM) else t, K.ZERO)
            yield 'The rate is 0: y is constant'
            return
        SQ.add(out, 'Separate variables', SQ.call('integrate', (i, y)), SQ.call('integrate', (c, x)))
    G = yield SQ.g_prim(c, x)
    # the left side F: k*ln(abs(u)) for a linear h or two linear factors, a power, or any other
    u = k = V = None
    if w:
        t = NO.normal(SQ.sub(SQ.mul(a1, b2), SQ.mul(a2, b1)))
        if t == K.ZERO:
            SQ.stop()
        k = SQ.mul(d, t, K.MONE)
        A1, B1 = SQ.letter(0, g, x, y, conds), SQ.letter(1, g, x, y, conds)
        a0, b0 = SQ.mul(a1, k), K.neg_(SQ.mul(a2, k))
        SQ.add(out, 'Set up partial fractions', i, K.add_([SQ.mul(A1, P1, K.MONE), SQ.mul(B1, Q1, K.MONE)]))
        SQ.add(out, 'Solve for the coefficients', K.UNDEF,
            K.mk((K.LST, K.mk((K.EQ, A1, a0)), K.mk((K.EQ, B1, b0)))))
        SQ.add(out, 'Partial fractions', i, K.add_([SQ.mul(a0, P1, K.MONE), SQ.mul(b0, Q1, K.MONE)]))
        SQ.add(out, 'Integrate both sides', SQ.sub(SQ.left(k, SQ.show(p, y, y, 0) or p), SQ.left(k, SQ.show(q, y, y, 0) or q)),
            K.add_([G, C]))
        u, V = SQ.mul(p, q, K.MONE), SQ.mul(P1, Q1, K.MONE)
    elif n is not None and n[0] != K.ZERO:
        u, k = h, SQ.mul(K.ONE, n[0], K.MONE)
        V = SQ.show(h, y, y, 0) or h
    if u:                                       # V: u as it is shown
        F = SQ.left(k, V)
    else:
        F = y if h == K.ONE else (yield SQ.g_prim(i, y))
        k, u = A.split_const(F, y)
        t = K.N[u]
        u = None
        if t[0] == K.LN:
            t = t[1]
            V = u = K.N[t][1] if K.N[t][0] == K.ABS else t
    SQ.add(out, 'Combine the logarithms' if w else 'Integrate both sides', F, K.add_([G, C]))
    if not conds:
        if u:
            G = SQ.times(G, SQ.mul(K.ONE, k, K.MONE))
            SQ.add(out, 'Exponentiate', K.fn_(K.ABS, V), SQ.mul(
                K.mul_(K.ONE, [(K.E, SQ.mul(C, k, K.MONE))]), SQ.expo(G, 1)))
            if u != y:
                D = SQ.letter(3, g, x, y, conds)
                SQ.add(out, 'Write %s for the constant' % K.N[D][1], V if w else u, SQ.mul(D, SQ.expo(G, 0)))
        if ex < 0:
            SQ.add(out, 'Constant solutions', h, K.ZERO)
        yield 'Answer, C1: any constant'
        return
    yield (yield R.MODS['join'].g_end(x, y, conds, out, ex, g, h, F, G, k, u, V, w and (p, q, a1, b1, a2, b2)))
