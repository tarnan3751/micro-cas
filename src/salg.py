#@L 2
# Step-by-step working (docs/notes/STEPS.md; sdiff.py describes the scheme) of an equation: linear,
# factorable, quadratic. sexp has the equations with exponentials and logarithms, slim the limits.
import node as K
import alg as A
import parse as P
import run as R


def add(out, title, a, b):                                      #@L 4
    """One step: its title and the line a=b (ids). K.UNDEF as a: b alone; as b: the entry's
    answer. An empty title is a check, not a step: b must print as the entry's answer."""
    R.STEPS.append(title)
    out.append(a)
    out.append(b)


def call(name, args):                                           #@L 4
    return K.mk((K.CALL, K.sym(name)) + tuple(args))


def frac(f):                                                    #@L 4
    # f as (numerator, denominator): the factors with a negative integer power go below
    t = K.N[f]
    top, bot = [], []
    for j in range(2, len(t), 2) if t[0] == K.MUL else ():
        w = K.N[t[j + 1]]
        if w[0] == K.NUM and not w[2] and w[1] < 0:
            bot.append((t[j], K.neg_(t[j + 1])))
        else:
            top.append((t[j], t[j + 1]))
    return (K.mul_(t[1], top), K.mul_(K.ONE, bot)) if t[0] == K.MUL else (f, K.ONE)


def mul(a, b):                                                  #@L 4
    return K.mul_(K.ONE, [(a, K.ONE), (b, K.ONE)])


def kernels(e, x):                                              #@L 3
    """The exponentials b^p of e with x in p, as (b, p), and the logarithms with x, as (id, 0)."""
    ks = []
    for n in A.postorder(e):
        t = K.N[n]
        if t[0] == K.LN and not K.free_of(n, x):
            ks.append((n, 0))
        for j in range(2, len(t), 2) if t[0] == K.MUL else ():
            if K.free_of(t[j], x) and not K.free_of(t[j + 1], x) and (t[j], t[j + 1]) not in ks:
                ks.append((t[j], t[j + 1]))
    return ks


def dec(e):                                                     #@L 4
    """e as a line of a decimal input: 6/5 is 1.2 again, 1/3 stays. Equal to e, and only printed
    (mk does not fold a decimal into a product)."""
    new = {}
    for n in A.postorder(e):
        t = K.N[n]
        if t[0] == K.NUM and not t[2] and 1 < t[3] <= 1000000 and not 1000000 % t[3]:
            new[n] = K.flt(t[1] / t[3])                         #@float-ok
        elif t[0] >= K.COMP:
            c = list(t)
            for j in range(1, len(t)):          # x^(1/2) keeps its exponent
                if t[0] != K.MUL or j < 3 or not j & 1 or K.N[t[j]][0] != K.NUM:
                    c[j] = new.get(t[j], t[j])
            if tuple(c) != t:
                if t[0] == K.ADD or t[0] == K.MUL:          # the pairs in their order (DESIGN 5.7)
                    ps = []
                    for j in range(2, len(c), 2):
                        ps.append((K.H[c[j]], c[j], c[j + 1]))
                    ps.sort()
                    c = c[:2]
                    for h, b, w in ps:
                        c += [b, w]
                new[n] = K.mk(tuple(c))
    return new.get(e, e)


def g_walk(args, ctx):                                          #@L 2
    """The steps, then the entry's own answer as the last one: LST(lhs1, rhs1, ...) for
    printer.steps. No title (no walk) or no step is the message 'No steps'."""
    R.need('norm')
    out = []
    S = R.STEPS
    lhs = K.UNDEF
    if S[0] == 'solve':
        t = yield g_solve(args, ctx, out)
    else:
        t = yield R.need('inf').g_limit(args, ctx, out)
        lhs = call('limit', args)
    if not t or not out:
        raise K.CasError(R.M_NOSTEPS)
    if ctx[P.X_APPROX]:                 # a decimal in the input: exact lines, written with it
        t = mtext(0) if t == 'Simplify' else t
        for j in range(len(out)):
            if not S[(j >> 1) + 1]:
                out[j] = P.approx(out[j])           # a check: the answer is a decimal
            elif S[(j >> 1) + 1] != mtext(1):
                out[j] = dec(out[j])
        lhs = dec(lhs)
    add(out, t, lhs, K.UNDEF)
    ctx[P.X_APPROX] = 0                 # the lines stay as they are
    yield K.mk((K.LST,) + tuple(out))


def disc(a, b, c):                                              #@L 3
    return K.add_([K.mul_(K.ONE, [(b, K.TWO)]), K.mul_(K.num(-4), [(a, K.ONE), (c, K.ONE)])])


def root(a, b, d, s):                                           #@L 3
    # (-b + s*sqrt(d))/(2*a)
    return K.mul_(K.ONE, [(K.add_([K.neg_(b), K.mul_(s, [(d, K.HALF)])]), K.ONE),
                          (K.mul_(K.TWO, [(a, K.ONE)]), K.MONE)])


def g_solve(args, ctx, out):                                    #@L 2
    """solve(eq, [x]) for one polynomial equation. Yields the title of the answer step, or
    None for no steps (systems, inequalities, other equations)."""
    e = args[0]
    t = K.N[e]
    if t[0] == K.LST or K.NE <= t[0] <= K.LE or len(args) > 1 and K.N[args[1]][0] != K.SYM:
        yield None
        return
    f = K.add_([t[1], K.neg_(t[2])]) if t[0] == K.EQ else e
    if len(args) > 1:
        x = args[1]
    else:
        v = R.MODS['diff'].variables(f)
        x = v[0] if len(v) == 1 else K.sym('x')
    ctx[P.X_MV] = x
    if 'diff(' in R.HIST[R.FORMINDEX][0] and t[0] == K.EQ:      # solve(diff(f,x)=0,x): what it solves
        add(out, mtext(7), t[1], t[2])
    if kernels(f, x):                   # one exponential or logarithm: inverse operations
        t = yield R.need('exp').g_solve(t[1] if t[0] == K.EQ else e, t[2] if t[0] == K.EQ else K.ZERO, x, ctx, out)
        yield t
        return
    if t[0] == K.EQ and t[2] != K.ZERO:
        add(out, mtext(8), f, K.ZERO)
    n = R.MODS['norm'].normal(f)
    t = K.N[n]
    if t[0] == K.MUL:                   # k*N/D = 0 is N = 0
        top = []
        den = False
        for j in range(2, len(t), 2):
            w = K.N[t[j + 1]]
            if w[0] == K.NUM and not w[2] and w[1] < 0:
                den = den or not K.free_of(t[j], x)
            elif not K.free_of(t[j], x):
                top.append((t[j], t[j + 1]))
        n = K.mul_(K.ONE, top)
        if den:
            add(out, mtext(11), n, K.ZERO)
        else:                           # no denominator: the equation keeps its coefficients
            n = f
    n = R.MODS['norm'].normal(n, 1)
    d = A.degree(n, x)
    if d == 1:
        ab = A.linear(n, x)
        if ab is None:
            yield None
            return
        add(out, mtext(9), K.mul_(K.ONE, [(ab[0], K.ONE), (x, K.ONE)]),
               K.neg_(ab[1]))
        yield 'Answer' if ab[0] == K.ONE else mtext(12)
        return
    if d < 2:
        yield None
        return
    FA = R.need('fact')
    fa = yield FA.g_factor((n,), ctx)
    t = K.N[fa]
    bases = []
    k = 0
    if t[0] == K.MUL:
        for j in range(2, len(t), 2):
            w = K.N[t[j + 1]]
            if not K.free_of(t[j], x):
                bases.append(t[j])
                k += w[1] if w[0] == K.NUM and not w[2] and w[3] == 1 and w[1] > 0 else 1
    if k > 1:
        for b in bases if d > 2 else ():     # a cubic or higher: one rational root first
            ab = A.linear(b, x)
            if ab is not None and ab[0] != K.ZERO:
                add(out, mtext(14), x, K.neg_(K.mul_(K.ONE, [(ab[1], K.ONE), (ab[0], K.MONE)])))
                NO = R.MODS['norm']
                add(out, mtext(15), n, mul(b, NO.normal(NO.normal(K.mul_(K.ONE, [(n, K.ONE), (b, K.MONE)])), 1)))
                break
        add(out, 'Factor', n, fa)
        for b in bases[:6]:
            add(out, mtext(13), b, K.ZERO)
        yield mtext(10)
        return
    q = A.quadratic(n, x) if d == 2 else None
    if q is None:
        yield None
        return
    # the formula in the letters a, b, c, then with the equation's numbers
    a, b, c = K.sym('a'), K.sym('b'), K.sym('c')
    add(out, mtext(2), n, K.ZERO)
    add(out, mtext(3), K.UNDEF, K.mk((K.LST, K.mk((K.EQ, a, q[0])),
                                                 K.mk((K.EQ, b, q[1])), K.mk((K.EQ, c, q[2])))))
    t = disc(a, b, c)
    add(out, mtext(1), x, root(a, b, t, K.ONE))
    a, b, c = q
    d = disc(a, b, c)
    add(out, mtext(4), t, d)
    add(out, mtext(5), x, root(a, b, d, K.ONE))
    add(out, mtext(6), x, root(a, b, d, K.MONE))
    yield 'Simplify'


def mtext(k):                                                   #@L 7
    """Message k of g_solve and g_walk, from one packed string: in MicroPython 1.12 each string
    literal is a str object of its own, with its own copy at every use."""
    return ('Approximate|Quadratic formula|Standard form|Read off a, b, c|Discriminant|'
            'With these numbers|And with the other sign|Work out the derivative|'
            'Move all terms to one side|Isolate the variable term|Solve each equation|'
            'Multiply by the denominator|Divide both sides|A factor is zero|Rational root test|'
            'Divide by the factor').split('|')[k]
