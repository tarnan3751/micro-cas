#@L 2
# The steps of a differential equation, the last part (sode.py): the constant from the initial
# condition, the sign of abs(u) from it, y alone, and a letter from a second condition.
import node as K
import alg as A
import run as R


def g_end(x, y, conds, out, ex, g, h, F, G, k, u, V, w):       #@L 2
    """After F(y)=G(x)+C: F is k*ln(abs(u)), shown as V, when u is not None; w: (p, q, a1, b1,
    a2, b2) of u=p/q with p=a1*y+b1 and q=a2*y+b2. Yields the title of the answer step."""
    NO, SQ = R.MODS['norm'], R.MODS['desolve']
    C = SQ.letter(2, g, x, y, conds)
    name = K.N[C][1]
    a, b = conds[:2]
    if w:
        p, q, a1, b1, a2, b2 = w
    if u:
        e = NO.normal(A.subst(u, y, b))         # u at the condition: its sign is u's for good
        i = yield SQ.g_sign(e)
        c = SQ.mul(k, SQ.ln(K.neg_(e) if i < 0 else e))
        j = SQ.typed(b)
        if w:
            j = SQ.mul(SQ.show(p, y, j, 1) or A.subst(p, y, j), SQ.show(q, y, j, 1) or A.subst(q, y, j), K.MONE)
        else:
            j = SQ.show(u, y, j, 0) or A.subst(u, y, j)
        j = SQ.left(k, j)
    else:
        c = A.subst(F, y, b)
        j = A.subst(F, y, SQ.typed(b))
    SQ.add(out, 'Use the initial condition', j, K.add_([A.subst(G, x, SQ.typed(a)), C]))
    c = SQ.sub(c, A.subst(G, x, a))
    SQ.real(c)
    SQ.add(out, 'Solve for %s' % name, C, c)
    if h == K.ONE and len(conds) < 3:
        yield 'Put %s back in' % name
        return
    SQ.add(out, 'Put %s back in' % name, F, K.add_([G, c]))
    ki = SQ.mul(K.ONE, k, K.MONE)
    name = K.N[y][1]
    j = None                                    # the letter that a second condition fixes
    if len(conds) > 2:
        for t in A.postorder(g):
            if K.N[t][0] == K.SYM and t != x and t != y:
                if j or len(conds) > 4 or not K.free_of(h, t):
                    SQ.stop()
                j = t
        if not j:
            SQ.stop()
        if not u and h != K.ONE and (K.N[h][0] != K.MUL or len(K.N[h]) > 4 or K.N[h][2] != y
                                     or (yield SQ.g_sign(b)) * (yield SQ.g_sign(conds[3])) < 1):
            SQ.stop()
    if not u:
        v = A.split_const(F, y)[1]
        t = K.N[v]
        c = K.add_([G, c])
        if v != F and t[0] != K.ADD:
            F, c = v, SQ.times(c, ki)
            SQ.add(out, 'Isolate the %s term' % name, F, c)
        v = 'Solve for %s' % name if ex > 0 else 'Answer'
        if ex > 0 and t[0] == K.MUL and len(t) == 4 and t[2] == y and t[3] == K.TWO:
            i = yield SQ.g_sign(b)
            if i:
                v = ('Square root, %s>0' if i > 0 else 'Square root, %s<0') % name
        if j:
            SQ.add(out, 'Use the other condition', A.subst(F, y, SQ.typed(conds[3])), A.subst(c, x, SQ.typed(conds[2])))
            F = A.subst(SQ.sub(F, c), (x, y), tuple(conds[2:]))
    else:
        if k != K.ONE:
            SQ.add(out, 'Isolate the logarithm', SQ.left(K.ONE, V),
                SQ.times(K.add_([G, c]), ki))
        G = SQ.times(G, ki)
        v = SQ.expo(G, 1)
        SQ.add(out, 'Exponentiate', K.fn_(K.ABS, V),
            SQ.mul(SQ.mul(K.fn_(K.ABS, e), A.subst(v, x, a), K.MONE), v))
        t = SQ.expo(G, 0)
        i = ('Sign from the condition: ' + '+-'[i < 0] if i and t == v else
             'Signs from the condition')
        v = SQ.mul(SQ.mul(e, A.subst(t, x, a), K.MONE), t)
        if u == y and not j and ex > 0:
            yield i
            return
        SQ.add(out, i, V if w else u, v)
        if w:
            SQ.add(out, 'Multiply by the denominator', p, SQ.times(q, v))
            i = SQ.mul(K.ONE, v, K.MONE)           # (b2-b1/v)/(a1/v-a2), without the fractions
            v = K.neg_(SQ.mul(K.ONE, a2, K.MONE))  # of numbers: 300/(97*e^(-x/5)+3)
            t = SQ.mul(SQ.mul(a1, v), i)
            z = K.N[K.N[t][1]] if K.N[t][0] == K.MUL else K.Q1
            z = K.num(z[3])
            v = SQ.mul(SQ.times(SQ.sub(b2, SQ.mul(b1, i)), SQ.mul(v, z)), K.add_([z, SQ.mul(t, z)]), K.MONE)
        elif u == h and A.linear(h, y):
            v = SQ.times(SQ.sub(v, A.linear(h, y)[1]), k)
        else:
            v = None
        if v and u != y and (j or ex < 1):
            SQ.add(out, 'Solve for %s' % name, y, v)
        if j:
            if not v:
                SQ.stop()
            c, b = conds[2:]
            SQ.add(out, 'Use the other condition', b, A.subst(v, x, c))
            v = NO.normal(SQ.mul(A.subst(u, y, b), e, K.MONE))
            if (yield SQ.g_sign(v)) < 1:
                SQ.stop()
            F = NO.normal(SQ.sub(A.subst(G, x, c), A.subst(G, x, a)))
            SQ.add(out, 'Isolate the exponential', K.mul_(K.ONE, [(K.E, F)]), v)
            v = SQ.ln(v)
            SQ.add(out, 'Take logarithms', F, v)
            F = K.add_([F, K.neg_(v)])
        v = 'Solve for %s' % name if ex > 0 else 'Answer'
    if j:
        n = A.linear(NO.normal(F), j)
        if n is None or n[0] == K.ZERO:
            SQ.stop()
        name = K.N[j][1]
        SQ.add(out, 'Solve for %s' % name, j, K.neg_(SQ.mul(n[1], n[0], K.MONE)))
        v = 'Put %s back in' % name
        t = R.HIST[R.FORMINDEX]                 # k as the answer has it: ln(2) for -ln(1/4)/2
        t = (t[5][0][1] if t[5] else t[1]).split(',' + name + '=')
        if t[1:]:                               # (printer.steps leaves out the same line again)
            SQ.add(out, 'Approximate' if '.' in t[1] else 'Simplify', j, K.sym(t[1]))
    yield v
