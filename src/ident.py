#@L 2
# CVIDENT: identity rule sets (strings, DESIGN 9.1-9.2), the rewriter that applies them (9.7)
# and the simplify command. A family of its own: a generator that rewrites calls
# R.need('ident'), so a command without such a rewrite leaves this code in the archive. A set is (measure, lhs, rhs, guard, lhs, rhs,
# guard, ...); rules.rset('name') compiles the tuple NAME. The measure strictly decreases at
# every fire (tests/test_rules.py); the device never reads it. Every rewrite is an identity
# under the branch policy of 8.3. Rule strings write every '*'. A guard is one relation or a
# comma list of relations that must all hold; a leading '~' lets a symbolic difference pass
# (rules.guard_ok).
import node as K
import alg as A
import parse as P
import tmpl as TP
import run as R

MAXPASS = 8         # rewrite passes (10.7)

TC = ('count', K.TAN, K.SEC, K.CSC, K.COT)
TAN2SINCOS = (
    TC,
    'tan(U)', 'sin(U)/cos(U)', '',
    'sec(U)', '1/cos(U)', '',
    'csc(U)', '1/sin(U)', '',
    'cot(U)', 'cos(U)/sin(U)', '')
# giac trigsin / trigcos: tan, sec, csc, cot to sin and cos, then every power >= 2 of cos
# (trigsin) or sin (trigcos) through cos^2 = 1-sin^2 in one step: an even power p becomes
# (1-sin^2)^(p/2), an odd one (1-sin^2)^((p-1)/2)*cos
TRIGSIN = (('lex', TC, ('pow', K.COS)),) + TAN2SINCOS[1:] + (
    'cos(U)^P*R', '(1-sin(U)^2)^(P/2)*R', 'P>=2,floor(P/2)=P/2',
    'cos(U)^P*R', '(1-sin(U)^2)^((P-1)/2)*cos(U)*R', 'P>=3,floor(P/2)<P/2')
TRIGCOS = (('lex', TC, ('pow', K.SIN)),) + TAN2SINCOS[1:] + (
    'sin(U)^P*R', '(1-cos(U)^2)^(P/2)*R', 'P>=2,floor(P/2)=P/2',
    'sin(U)^P*R', '(1-cos(U)^2)^((P-1)/2)*sin(U)*R', 'P>=3,floor(P/2)<P/2')
# the zero-test basis (8.6 step 2): sin, cos and sin to the power 0 or 1 only. Apply it to an
# expanded form; rules.lnsplit is its ln step.
ZBASIS = TRIGCOS
# giac tlin: products and powers of sin and cos to sums of single sines and cosines, one
# factor pair per fire (a product of sums needs expand between passes)
TLIN = (
    ('excess', K.SIN, K.COS),
    'sin(U)*cos(V)*R', '(sin(U+V)+sin(U-V))/2*R', '',
    'sin(U)*sin(V)*R', '(cos(U-V)-cos(U+V))/2*R', '',
    'cos(U)*cos(V)*R', '(cos(U-V)+cos(U+V))/2*R', '',
    'sin(U)^P*R', '(1-cos(2*U))/2*sin(U)^(P-2)*R', 'P>=2',
    'cos(U)^P*R', '(1+cos(2*U))/2*cos(U)^(P-2)*R', 'P>=2')
# Pythagorean sums, with any equal coefficients (a repeated N must bind the same number)
PYTH = (
    ('count', K.SIN, K.COS, K.TAN, K.SEC, K.CSC, K.COT, K.SINH, K.COSH),
    'N*sin(U)^2+N*cos(U)^2+R', 'N+R', '',
    'N*cosh(U)^2-N*sinh(U)^2+R', 'N+R', '',
    'N*sec(U)^2-N*tan(U)^2+R', 'N+R', '',
    'N*csc(U)^2-N*cot(U)^2+R', 'N+R', '')
# ln a + ln b = ln(a*b) (8.3): symbolic arguments are positive wherever the input is real
# ('~'); constant ones must be proved positive, and the coefficients real
LNCOLLECT = (
    ('count', K.LN),
    'N*ln(U)+M*ln(V)+R', 'ln(U^N*V^M)+R', '~U>0,V>0,N^2>=0,M^2>=0')
# ln(a*b) = ln a + ln b, ln(u^n) = n*ln u (8.3): the input is also real for a, b < 0, so the
# positivity of the arguments must be proved (no '~': only constants qualify)
LNEXPAND = (
    ('split', K.LN),
    'ln(U*R)', 'ln(U)+ln(R)', 'U>0,R>0,R!=1',
    'ln(U^N)', 'N*ln(U)', 'U>0,N^2>=0,N!=1')
# 2^x*3^x = 6^x (positive numeric bases; e^a*e^b is merged by the constructors)
EXPMERGE = (
    ('size',),
    'M^W*N^W*R', '(M*N)^W*R', 'M>0,N>0')


def g_rewrite(root, rs, x, budget):                             #@L 2
    # Rewrite to a fixpoint with the rule set rs (a name or rset's dict) and the focus
    # variable x (0 or None: none) (9.7): bottom-up passes over postorder(root); a node whose
    # child changed is rebuilt, then the first rule of its bucket fires that matches with a
    # binding whose guard holds and whose result is a different node (a result that the
    # constructors fold back to the node is no fire). A rule tries at most MAXALT bindings in
    # the matcher's order. Each pass keeps only its result. Stops at a fixpoint, a repeated
    # root or MAXPASS passes; more than budget fires in one pass is a soft failure. Yields
    # TICK after each pass that changed the root, then the result.
    RU = R.MODS['rules']
    if type(rs) is str:
        rs = RU.rset(rs)
    if not x:
        x = 0
    env = [0] * P.NSLOT
    env[P.XSLOT] = x
    seen = [root]
    for npass in range(MAXPASS):
        m0 = K.NN
        new = {}
        fired = 0
        for n in A.postorder(root):
            m = A.rebuild(n, new)
            for p, rhs, guard in rs.get(K.N[m][0], rs[RU.VIEW]):
                r = m
                k = 0
                while r == m and k < RU.MAXALT and R.MODS['rulesb'].match(p, m, env, x, k):
                    ok = RU.guard_ok(guard, env)
                    if type(ok) is tuple:       # constant and near 0: the exact test (L2)
                        ok = R.MODS['norm'].normal(ok[2]) == K.ZERO and (
                            ok[1] == K.EQ or ok[1] == K.LE)
                    if ok:
                        r = TP.fill(TP.post(rhs), env)
                    env = [0] * P.NSLOT
                    env[P.XSLOT] = x
                    k += 1
                if r != m:
                    m = r
                    fired += 1
                    break
            if m != n:
                new[n] = m
        if fired > budget:
            raise K.CasSoft('Too many rewrites')
        r = K.keep(m0, new.get(root, root))         # drop this pass's garbage
        if r == root or r in seen:                  # a fixpoint or a cycle
            break
        seen.append(r)
        root = r
        yield R.TICK                                # let the driver poll [clear]
    yield root


def g_simplify(args, ctx):                                      #@L 2
    r = yield R.MODS['normb'].g_simp(args[0], 1)
    yield r
