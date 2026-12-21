#@L 2
# sint family: trig identities/reductions, radicals/trig-sub, hyperbolics and half-angle sub.
# Never invokes g_int/int3 while this pack is live; defers heavy checks to sint.
import node as K
import alg as A
import run as R


def g_trig(v, x, out, work):                                    #@L 2
    SI, NO = R.MODS['sint'], R.MODS['norm']
    t = K.N[v]
    if t[0] in (K.TAN, K.COT, K.TANH) and t[1] == x and len(R.STEPS) <= SI.MAXSTEPS - 6:
        SI.prw(out, work, mtext(0) if t[0] != K.TANH else mtext(1), v,
               SI.div(K.fn_(K.SIN, x), K.fn_(K.COS, x)) if t[0] == K.TAN else
               SI.div(K.fn_(K.COS, x), K.fn_(K.SIN, x)) if t[0] == K.COT else
               SI.div(K.fn_(K.SINH, x), K.fn_(K.COSH, x)), x)
        yield True
        return
    r = R.MODS['int'].recip(v, x)
    if r != v:
        SI.prw(out, work, mtext(0), v, r, x)
        yield True
        return
    pairs = t[2:] if t[0] == K.MUL else (v, K.ONE)
    if len(pairs) == 4:
        b0, p0, b1, p1 = pairs
        for sa, pa, ta, pt in ((b0, p0, b1, p1), (b1, p1, b0, p0)):
            os, ot = K.N[sa][0], K.N[ta][0]
            if pa == K.ONE and pt == K.TWO and K.N[sa][1] == x and K.N[ta][1] == x and (
                    (os == K.SEC and ot == K.TAN) or (os == K.CSC and ot == K.COT)):
                SI.prw(out, work, mtext(2), v, K.add_([SI.pw(sa, K.num(3)), K.neg_(sa)]), x)
                yield True
                return
    angle, cnt, ok = None, [0, 0], True
    for j in range(0, len(pairs), 2):
        b, p = K.N[pairs[j]], K.N[pairs[j + 1]]
        if b[0] not in (K.SIN, K.COS) or p[0] != K.NUM or p[2] or p[3] != 1 or not 0 <= p[1] <= 12 or (
                angle is not None and angle != b[1]):
            ok = False
            break
        angle = b[1]
        cnt[0 if b[0] == K.SIN else 1] += p[1]
    if ok and angle is not None and A.linear(angle, x) is not None and 2 <= cnt[0] + cnt[1] <= 12:
        m, n = cnt
        PO = R.MODS['poly']
        cs = PO.pmul(PO.ppow([-1, 0, 1], m), PO.ppow([1, 0, 1], n))
        ts, den = [], 2 ** (m + n)
        for j in range(m + n, len(cs)):
            k, c = j - m - n, cs[j] * (-1 if (m // 2) & 1 else 1)
            if c:
                ts.append(K.mk(K.nnorm(c, 0, den)) if not k else
                          K.mul_(K.nnorm(2 * c, 0, den),
                                 [(K.fn_(K.SIN if m & 1 else K.COS, K.mul_(K.num(k), [(angle, K.ONE)])), K.ONE)]))
        rw = K.add_(ts)
        if rw != v:
            SI.prw(out, work, mtext(3) if not (m & 1) and not (n & 1) else mtext(0), v, rw, x)
            yield True
            return
    if len(pairs) == 2 and K.N[pairs[0]][0] in (K.TAN, K.COT, K.SEC, K.CSC) and K.N[pairs[0]][1] == x:
        op, p = K.N[pairs[0]][0], K.N[pairs[1]]
        if p[0] == K.NUM and not p[2] and p[3] == 1 and 2 <= p[1] <= 12:
            n, b = p[1], pairs[0]
            if op in (K.SEC, K.CSC) and n == 3:
                tn = K.fn_(K.TAN if op == K.SEC else K.COT, x)
                vp = tn if op == K.SEC else K.neg_(tn)
                ua, vb = (K.sym('u'), K.sym('v')) if x not in (K.sym('u'), K.sym('v')) else (K.sym('p'), K.sym('q'))
                lhs, isc, sv = SI.call('integrate', (v, x)), SI.call('integrate', (b, x)), SI.mul(b, vp)
                st2 = SI.mul(b, SI.pw(tn, K.TWO))
                SI.add(out, mtext(4), K.UNDEF, SI.pair(ua, b, SI.call('diff', (vb, x)), SI.pw(b, K.TWO)))
                SI.add(out, mtext(5), K.UNDEF, SI.pair(SI.call('diff', (ua, x)), sv, vb, vp))
                SI.add(out, mtext(6), lhs, K.add_([sv, K.neg_(SI.call('integrate', (st2, x)))]))
                SI.add(out, mtext(2), st2, K.add_([v, K.neg_(b)]))
                SI.add(out, mtext(7), lhs, K.add_([sv, K.neg_(lhs), isc]))
                SI.add(out, mtext(8), SI.mul(K.TWO, lhs), K.add_([sv, isc]))
                r0 = K.fn_(K.LN, K.fn_(K.ABS, K.add_([b, tn])))
                r0 = K.neg_(r0) if op == K.CSC else r0
                SI.add(out, mtext(9), isc, r0)
                SI.add(out, mtext(10), lhs, K.mul_(K.HALF, [(K.add_([sv, r0]), K.ONE)]))
                yield True
                return
            lo = SI.pw(b, K.num(n - 2))
            if op in (K.TAN, K.COT) and n <= 4:
                SI.prw(out, work, mtext(2), v,
                       K.add_([SI.mul(lo, SI.pw(K.fn_(K.SEC if op == K.TAN else K.CSC, x), K.TWO)), K.neg_(lo)]), x)
                yield True
                return
            if op in (K.TAN, K.COT) or n >= 4:
                sg = K.ONE if op in (K.TAN, K.SEC) else K.MONE
                if op in (K.TAN, K.COT):
                    trm, rem = (K.mul_(sg, [(b, K.num(n - 1)), (K.num(n - 1), K.MONE)]),
                                K.neg_(SI.call('integrate', (lo, x))))
                else:
                    trm = K.mul_(sg, [(b, K.num(n - 2)), (K.fn_(K.TAN if op == K.SEC else K.COT, x), K.ONE),
                                      (K.num(n - 1), K.MONE)])
                    rem = K.mul_(K.num(n - 2, 0, n - 1), [(SI.call('integrate', (lo, x)), K.ONE)])
                SI.add(out, mtext(11), SI.call('integrate', (v, x)), K.add_([trm, rem]))
                work += ['I', lo, x, 0]
                yield True
                return
    if t[0] == K.MUL:
        for j in range(2, len(t), 2):
            if K.N[t[j]][0] in (K.SIN, K.COS):
                rw = yield R.scoped(R.MODS['rules'].g_rewrite(v, 'tlin', x, 48))
                if rw is not None and rw != v:
                    rw = NO.normal(rw, 1)
                    if K.N[rw][0] == K.ADD:
                        SI.prw(out, work, mtext(12), v, rw, x)
                        yield True
                        return
                break
    yield False


def g_rad(v, x, used, out, work):                               #@L 2
    SI, NO = R.MODS['sint'], R.MODS['norm']
    t = K.N[v]
    for j in range(2, len(t), 2) if t[0] == K.MUL else ():
        q, p = t[j], K.N[t[j + 1]]
        if p[0] != K.NUM or p[2] or p[3] != 2 or p[1] not in (-1, 1):
            continue
        abc = A.quadratic(q, x)
        if abc is None:
            continue
        a, b, c = abc
        other = NO.normal(SI.div(v, SI.pw(q, t[j + 1])), 1)
        deg = A.degree(other, x)
        if not 0 <= deg <= 6:
            continue
        if a == K.ZERO and b != K.ZERO:
            w = SI.fresh(v, used)
            qw = NO.normal(SI.div(SI.mul(A.subst(other, x, SI.div(K.add_([w, K.neg_(c)]), b)),
                                         SI.pw(w, t[j + 1])), b), 1)
            if K.free_of(qw, x):
                yield ('rad', 0, w, q, b, qw, 0)
                return
        if a == K.ZERO or K.V[a] or K.V[b] or K.V[c]:
            continue
        if b != K.ZERO:
            w, sh = SI.fresh(v, used), SI.div(b, SI.mul(K.TWO, a))
            u = K.add_([x, sh])
            d = NO.normal(K.add_([c, K.neg_(SI.div(SI.pw(b, K.TWO), SI.mul(K.num(4), a)))]))
            qw = SI.mul(NO.normal(A.subst(other, x, K.add_([w, K.neg_(sh)])), 1),
                        SI.pw(K.add_([SI.mul(a, SI.pw(w, K.TWO)), d]), t[j + 1]))
            yield ('rad', 1, w, u, K.ONE, qw, (q, K.add_([SI.mul(a, SI.pw(u, K.TWO)), d])))
            return
        av, cv = A.nev(a), A.nev(c)
        if av < 0 and cv <= 0:
            continue
        if K.N[other][0] == K.ADD:
            rw = NO.normal(v, 1)
            if K.N[rw][0] == K.ADD:
                SI.add(out, 'Expand', SI.call('integrate', (v, x)), SI.call('integrate', (rw, x)))
                work += ['I', rw, x, 0]
                yield True
                return
        if deg == 0 and p[1] == -1 and av < 0 and cv > 0:
            w, k = SI.fresh(v, used), NO.normal(SI.pw(SI.div(K.neg_(a), c), K.HALF))
            u = SI.mul(k, x)
            qw = NO.normal(SI.div(other, SI.mul(SI.pw(K.neg_(a), K.HALF),
                                                SI.pw(K.add_([K.ONE, K.neg_(SI.pw(w, K.TWO))]), K.HALF))))
            yield ('rad', 0, w, u, k, qw, 0)
            return
        if deg == 0 or (deg == 2 and (p[1] == -1 or av < 0)):
            w = SI.fresh(v, used)
            sc = SI.pw(c if cv > 0 else K.neg_(c), K.HALF)
            rr = NO.normal(SI.div(sc, SI.pw(a if av > 0 else K.neg_(a), K.HALF)))
            fn = (K.fn_(K.SIN, w), K.fn_(K.COS, w), K.fn_(K.COS, w)) if av < 0 else (
                 (K.fn_(K.TAN, w), SI.pw(K.fn_(K.SEC, w), K.TWO), K.fn_(K.SEC, w)) if cv > 0 else
                 (K.fn_(K.SEC, w), SI.mul(K.fn_(K.SEC, w), K.fn_(K.TAN, w)), K.fn_(K.TAN, w)))
            sub, dx, sr = SI.mul(rr, fn[0]), SI.mul(rr, fn[1]), SI.mul(sc, fn[2])
            qw = NO.normal(SI.mul(SI.mul(A.subst(other, x, sub), SI.pw(sr, K.num(p[1]))), dx))
            yield ('rad', 1, w, sub, 0, qw, (mtext(13), K.UNDEF, SI.pair(x, sub, SI.call('diff', (x, w)), dx)))
            return
    hyp, ang, funcs = [], None, []
    for n in A.postorder(v):
        z = K.N[n]
        if K.SINH <= z[0] <= K.TANH and not K.free_of(n, x):
            hyp.append(n)
        if K.SIN <= z[0] <= K.COT and not K.free_of(z[1], x):
            if ang is not None and ang != z[1]:
                ang = 0
            elif ang != 0:
                ang = z[1]
                funcs.append(n)
    if hyp:
        new = []
        for n in hyp:
            z = K.N[n]
            ep, em = SI.pw(K.E, z[1]), SI.pw(K.E, K.neg_(z[1]))
            s, c = K.add_([ep, K.neg_(em)]), K.add_([ep, em])
            new.append(SI.div(s, c) if z[0] == K.TANH else K.mul_(K.HALF, [(s if z[0] == K.SINH else c, K.ONE)]))
        yield ('hyp', A.subst(v, tuple(hyp), tuple(new)))
        return
    ab = A.linear(ang, x) if ang else None
    if ab is not None and ab[0] != K.ZERO:
        w = SI.fresh(v, used)
        den = K.add_([K.ONE, SI.pw(w, K.TWO)])
        sn, cs = K.mul_(K.TWO, [(w, K.ONE), (den, K.MONE)]), SI.div(K.add_([K.ONE, K.neg_(SI.pw(w, K.TWO))]), den)
        q = v
        for n in funcs:
            op = K.N[n][0]
            q = A.subst(q, n, SI.div(sn, cs) if op == K.TAN else SI.div(cs, sn) if op == K.COT else
                        SI.pw(cs if op == K.SEC else sn, K.MONE) if op in (K.SEC, K.CSC) else
                        sn if op == K.SIN else cs)
        if K.free_of(q, x):
            u = K.fn_(K.TAN, K.mul_(K.HALF, [(ang, K.ONE)]))
            q = NO.normal(K.mul_(K.TWO, [(q, K.ONE), (ab[0], K.MONE), (den, K.MONE)]))
            yield ('rad', 0, w, u, 0, q, (mtext(14), w, u))
            return
    yield False


def mtext(k):                                                   #@L 7
    """Message k of g_rad and g_trig, from one packed string: in MicroPython 1.12 each string
    literal is a str object of its own, with its own copy at every use."""
    return ('Trig identity|Hyperbolic identity|Pythagorean identity|Power-reduction|Choose parts|'
            'Differentiate and integrate|Integration by parts|Substitute identity|'
            'Collect the integral|Known integral|Solve for the integral|Reduction formula|'
            'Product-to-sum|Trig substitution|Half-angle substitution').split('|')[k]
