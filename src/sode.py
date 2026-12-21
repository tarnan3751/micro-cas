#@L 2
# Step-by-step working of a first-order differential equation (docs/notes/STEPS.md; sdiff.py
# describes the scheme): separation of variables, else an integrating factor. The walk decides
# from the equation alone and works out every line itself; the last step is the entry's answer,
# explicit or not. Parts: sodec, the integrals; sodeb, the conditions. C is the constant of the working, C1 that of a general answer.
import node as K
import alg as A
import parse as P
import run as R


# The step titles of the walk, one packed string read by add and tname: in MicroPython 1.12 each
# string literal is a str object of its own, with its own copy at every use.
TITLES = ('Use the initial condition|Solve for %s|Put %s back in|Isolate the %s term|'
          'Answer|Square root, %s>0|Square root, %s<0|Use the other condition|'
          'Isolate the logarithm|Exponentiate|Sign from the condition: |'
          'Signs from the condition|Multiply by the denominator|Isolate the exponential|'
          'Take logarithms|Approximate|Simplify|Standard form|Integrating factor|'
          'Multiply by the factor|Integrate both sides|Divide, C1: any constant|'
          'Divide by the factor|Factor the right side|Undo the derivative|'
          'Rate at the condition|The rate is 0: y is constant|Separate variables|'
          'Set up partial fractions|Solve for the coefficients|Partial fractions|'
          'Combine the logarithms|Write %s for the constant|Constant solutions|'
          'Answer, C1: any constant|Solve for the derivative')


def add(out, title, a, b):                                      #@L 4
    R.STEPS.append(TITLES.split('|')[title] if type(title) is int else title)
    out += [a, b]


def tname(k):                                                   #@L 3
    """Step title k of TITLES."""
    return TITLES.split('|')[k]


def stop():                                                     #@L 4
    raise K.CasError(R.M_NOSTEPS)


def call(name, args):                                           #@L 4
    return K.mk((K.CALL, K.sym(name)) + args)


def mul(a, b, n=K.ONE):                                         #@L 4
    return K.mul_(K.ONE, [(a, K.ONE), (b, n)])


def sub(a, b):                                                  #@L 4
    return K.add_([a, K.neg_(b)])


def times(e, k):                                                #@L 3
    # e*k, term by term when e is a sum
    t = K.N[e]
    if t[0] != K.ADD:
        return mul(e, k)
    ts = [mul(t[1], k)]
    for j in range(2, len(t), 2):
        ts.append(mul(mul(t[j + 1], t[j]), k))
    return K.add_(ts)


def expo(u, keep):                                              #@L 3
    """e^u, with c*ln(v) in the exponent as v^c. Without keep an integer power of abs(v) is
    written with v: right up to a constant factor wherever v keeps its sign."""
    t = K.N[u]
    ts = [u, K.ONE] if t[0] != K.ADD else (K.ONE,) + t[1:]
    ps = []
    for j in range(0, len(ts), 2):
        e, c = ts[j], ts[j + 1]
        w = K.N[e]
        z = c
        if w[0] == K.MUL and len(w) == 4 and w[3] == K.ONE:
            z = mul(c, w[1])
            w = K.N[w[2]]
        if w[0] == K.LN:
            v = w[1]
            n = K.N[z]
            if K.N[v][0] == K.ABS and not keep and n[0] == K.NUM and not n[2] and n[3] == 1:
                v = K.N[v][1]
            ps.append((v, z))
        else:
            ps.append((K.E, mul(e, c)))
    return K.mul_(K.ONE, ps)


# A few lines are written as by hand where the canonical form differs (600-y, not -(y-600);
# ln(400), not 2*ln(20); 2*0+C): a symbol whose name is that text takes the part's place.
def rat(b):                                                     #@L 5
    # the text of a real rational number, or None
    t = K.N[b]
    return None if t[0] != K.NUM or t[2] else str(t[1]) + ('/' + str(t[3]) if t[3] != 1 else '')


def typed(b):                                                   #@L 4
    s = rat(b)
    return K.sym('(' + s + ')' if '-' in s or '/' in s else s) if s else b


def show(p, y, v, par):                                         #@L 4
    """The sum p=a*y+b of numbers with the symbol v for y (par: in parentheses), else 0."""
    ab = A.linear(p, y)
    a, b = ab or (K.ZERO, K.ZERO)
    s, d = rat(a), rat(b)
    if not s or not d or a == K.ZERO or b == K.ZERO or K.N[v][0] != K.SYM:
        return 0
    n = s[0] == '-'
    t = s[n:].split('/')
    s = ('' if t[0] == '1' else t[0] + '*') + K.N[v][1] + ('/' + t[1] if t[1:] else '')
    s = ('-' if n else '') + s + ('' if d[0] == '-' else '+') + d if not n or d[0] == '-' else d + '-' + s
    return K.sym('(' + s + ')' if par else s)


def ln(v):                                                      #@L 4
    # ln(v), or ln(abs(v)) for an unknown sign
    s = rat(v)
    return (K.ZERO if v == K.ONE else K.sym('ln(' + s + ')') if s and s[0] != '-' else
            K.fn_(K.LN, v if K.csign(v) > 0 else K.fn_(K.ABS, v)))


def letter(j, g, x, y, conds):                                  #@L 3
    # a constant of the working: A, B, C or D (j: 0 to 3), or a later letter when the equation
    # has that one (dC/dt=-k*C)
    for j in range(j, 16, 4):
        s = K.sym('ABCDPQRSUVWXKLMN'[j])
        if K.free_of(K.mk((K.LST, g, x, y) + tuple(conds)), s):
            return s
    stop()


def left(k, u):                                                 #@L 3
    return mul(k, K.fn_(K.LN, K.fn_(K.ABS, u)))


def real(e):                                                    #@L 3
    # no steps for a value with i in it: ln(abs(y)) is for real ones
    for n in A.postorder(e):
        n = K.N[n]
        if n[0] == K.NUM and n[2]:
            stop()


def g_sign(e):                                                  #@L 2
    # 1 or -1; 0: a value with a letter in it. A complex value stops, and one past the floats
    try:
        v = 0 if K.V[e] else A.nev(e)
    except K.Undefined:
        stop()
    if type(v) is complex:
        stop()
    yield (v > 0) - (v < 0)


def g_prim(f, x):                                               #@L 2
    r = yield R.scoped(R.MODS['int'].g_int(f, x))
    if r is None or r[1] != K.ZERO:
        stop()
    yield (yield R.scoped(R.MODS['normb'].g_polish(r[0], x, True)))


def g_walk(args, ctx):                                          #@L 2
    NO = R.need('norm')
    e = R.HIST[R.FORMINDEX]
    s = e[5][0][1] if e[5] else e[1]
    if R.STEPS[0] + '(' in s:                   # an unevaluated answer
        stop()
    t = K.N[args[0]]
    conds = list(t[2:]) if t[0] == K.LST else []
    eq = t[1] if t[0] == K.LST and len(t) > 1 else args[0]
    v = []                                      # the names; conditions may be arguments too
    for n in args[1:]:
        (conds if K.N[n][0] == K.EQ else v).append(n)
    args = v
    y = x = None
    for n in A.postorder(eq):                   # y'(t), as dy/dt is read, names the variable
        t = K.N[n]
        if t[0] == K.CALL and len(t) == 3 and K.N[t[1]][1][-1] == "'":
            if x not in (None, t[2]) or K.N[t[2]][0] != K.SYM:
                stop()
            x = t[2]
            y = K.sym(K.N[t[1]][1].rstrip("'"))
            yp = t[1]
    if y:
        eq = A.subst(eq, (K.mk((K.CALL, yp, x)), K.mk((K.CALL, y, x))), (yp, y))
        y = None
    for n in conds:
        real(n)
    real(eq)
    for n in A.postorder(eq):
        t = K.N[n]
        if t[0] == K.SYM and t[1][-1] == "'":
            if y or t[1][-2] == "'":            # an order above 1
                stop()
            y = K.sym(t[1][:-1])
            yp = n
    if y is None or args and args[-1] != y or len(args) > 1 and x not in (None, args[0]):
        stop()
    if len(args) > 1:
        x = args[0]
    elif x is None:                                       # the answer's own variable: x, else t
        w = ''
        for ch in s:
            w += ch if ch.isalpha() else ' '
        w = w.split()
        x = K.sym('t' if 't' in w and 'x' not in w else 'x')
    ctx[P.X_MV] = x
    cs = []
    for n in conds:
        t = K.N[n]
        w = K.N[t[1]] if t[0] == K.EQ else t
        if w[0] != K.CALL or len(w) != 3 or w[1] != y:
            stop()
        cs += [w[2], t[2]]
    out = []
    t = K.N[eq]
    if t[0] == K.EQ and t[1] == yp and K.free_of(t[2], yp):
        g = t[2]
    else:
        t = A.linear(NO.normal(sub(t[1], t[2]) if t[0] == K.EQ else eq, 1), yp)
        if t is None or t[0] == K.ZERO:
            stop()
        g = NO.normal(K.neg_(mul(t[1], t[0], K.MONE)))
        add(out, 35, yp, g)
    n = K.N[y][1] + '='                         # 1: an explicit answer; -1: more than one, the
    t = s.split(',' + n)                        # last a constant (not the two signs of a root)
    n = 0 if t[1:] and 'C1' in t[-1] else -1 if t[1:] else 1 if s.startswith(n) else 0
    R.need('int')
    t = yield R.MODS['split'].g_first(g, x, y, yp, cs, out, n)
    if t is None:
        stop()
    add(out, t, K.UNDEF, K.UNDEF)
    ctx[P.X_APPROX] = 0                         # a decimal in the input: the lines stay exact
    yield K.mk((K.LST,) + tuple(out))
