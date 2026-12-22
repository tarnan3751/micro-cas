"""CVPARSE: lexer, TI input passes, classifier hook, shunting-yard and builders (DESIGN 7).

T1.3: the token passes lex (stage 3), ti_rewrite (stage 4), ti_implicit (stage 5), classify
and its hook, rpn (stage 7), and untok. T1.5: tokens (stages 3-6), expand_names (stage 6),
tcode and inst (templates and rule patterns), g_eval (user input), exact and approx (floats).

A token is the flat tuple (kind, value, start, end, flags); start and end are source offsets.
Tokens made by a pass (an implicit '*', the parentheses of sin x) have start == end, or span
the blanks they replace, so untok can rebuild the text (docs/notes/T1.3.md).
"""
import math

import node as K
import alg as A

# token kinds (DESIGN 7.2)
K_NUM = 0           # value (p, 1) for an integer, a float for a decimal (D8)
K_NAME = 1          # value: the name ('pi' for the pi glyph, 'theta' for the theta glyph)
K_OP = 2            # + - * / ^ = != < <= > >= => := |
K_LP = 3            # (
K_RP = 4            # )
K_LB = 5            # [ or {
K_RB = 6            # ] or }
K_COMMA = 7
K_POST = 8          # postfix ! or '

# token flags
F_IMPL = 1          # a '*' inserted by stage 4 or 5 (drawn as a thin gap)
F_CALL = 2          # a name whose '(' opens a call

# name classes (DESIGN 7.3; FlowCE TI_NAME_*)
C_UNK = 0
C_VAL = 1
C_FN = 2
C_KEY = 3
C_UFN = 4

MAXNEST = 32        # open brackets in rpn
MAXCUT = 32         # longer unknown names are never cut (FlowCE IM_MAXCUT)

LET = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
DIG = '0123456789'
ALNUM = LET + DIG
PI_CH = chr(0x3c0)
TH_CH = chr(0x3b8)

# -- the classifier tables (DESIGN 7.3) -------------------------------------------------------
# FUNCTION: the function names the builder knows, plus O and purge. Commands, aliases and
# macros come from the session hook.
FNAMES = {'sin', 'cos', 'tan', 'sec', 'csc', 'cot', 'asin', 'acos', 'atan', 'asec', 'acsc',
          'acot', 'sinh', 'cosh', 'tanh', 'asinh', 'acosh', 'atanh', 'ln', 'log', 'log10',
          'exp', 'sqrt', 'surd', 'abs', 'sign', 'floor', 'ceil', 'O', 'purge', 'approx',
          'evalf'}
# VALUE: constants and the Riemann methods (so that mid is not cut into m*i*d)
VNAMES = {'pi', 'e', 'i', 'oo', 'inf', 'infinity', 'undef', 'theta', 'true', 'false',
          'left', 'right', 'mid', 'trap'}
# FUNCTION before a '(' only: the everyday functions of src/number.py, each with its case letter.
# One string, so that none of the words is an interned name (docs/notes/EVERYDAY.md).
EV = (' gcd:a lcm:b mod:c nCr:d ncr:d nPr:e npr:e min:f max:g round:h re:i real:i im:j imag:j '
      'conj:k arg:l angle:l ')
KWORDS = set()      # KEYWORD: none in v1 (no programming)
# The classify hook: the module (run) whose CMDS, ALIAS, MACROS (FUNCTION), VARS (VALUE) and
# FUNCS (USERFN) tables classify reads at call time. None: no session.
SESS = None

# -- ti_rewrite tables (FlowCE src/tiinput.cc) ---------------------------------------------------
# unary functions that may be written without parentheses or with a power; longest first, the
# first prefix match wins
FNT = ('asinh', 'acosh', 'atanh', 'log10', 'sinh', 'cosh', 'tanh', 'asin', 'acos', 'atan',
       'sqrt', 'sin', 'cos', 'tan', 'sec', 'csc', 'cot', 'exp', 'abs', 'log', 'ln')
INV = {'sin': 'asin', 'cos': 'acos', 'tan': 'atan', 'sec': 'asec', 'csc': 'acsc',
       'cot': 'acot', 'sinh': 'asinh', 'cosh': 'acosh', 'tanh': 'atanh'}
# Greek names stay whole (FlowCE im_greek)
GREEK = {'alpha', 'beta', 'gamma', 'delta', 'epsilon', 'zeta', 'eta', 'theta', 'iota',
         'kappa', 'lambda', 'mu', 'nu', 'xi', 'omicron', 'rho', 'sigma', 'tau', 'upsilon',
         'phi', 'chi', 'psi', 'omega'}
CALL1 = ('f', 'g', 'h')                 # call letters (DESIGN 7.5)

# -- rpn tables (DESIGN 7.7) --------------------------------------------------------------------
PREC = {'=>': 1, ':=': 1, '|': 2, ' or ': 2, '=': 3, '!=': 3, '<': 3, '<=': 3, '>': 3,
        '>=': 3, '+': 4, '-': 4, '*': 5, '/': 5, 'neg': 6, '^': 7}
PAIR = {'(': ')', '[': ']', '{': '}'}
OP2 = ('!=', '<=', '>=', '=>', ':=')
CH1 = "|+-*/^=<>()[]{},!'"             # the one-character tokens, and their kinds
CHK = (K_OP, K_OP, K_OP, K_OP, K_OP, K_OP, K_OP, K_OP, K_OP, K_LP, K_RP, K_LB, K_RB, K_LB,
       K_RB, K_COMMA, K_POST, K_POST)

# -- builder tables (DESIGN 7.6, 7.8, 9.2) --------------------------------------------------------
# ctx, the evaluation context: the list [deg, mainvar, approx, inert]. g_eval sets X_APPROX when
# the input has a float; command generators receive the same list (DESIGN 15.1).
X_DEG = 0           # 1: degree mode (6.5)
X_MV = 1            # the main variable id for the printer, or None (12.3); g_eval leaves it
X_APPROX = 2        # 1: the input had a float: exact() on input, approx() on the result (6.3)
X_INERT = 3         # 1: inert mode (forms, the round trip): commands build CALL nodes, no simplify
# registry flags (the fifth field of R.CMDS entries, DESIGN 15.1); bits apart from F_IMPL/F_CALL
F_NOAUTO = 4        # skip the default simplify path
F_ALWAYSAUTO = 8    # always run it
F_SOLN = 16         # the result is a solution list (the printer's sentinel messages)
MAXEXP = 256        # stage 6: expansions per line (64 refused x+x+... with 70 terms)
MAXDEF = 16         # stage 6: nested expansions
M_ARGS = 'Wrong number of arguments'
M_DEEP = 'Definition too deeply nested'
M_SYNTAX = 'Syntax error'
M_ASSIGN = 'Invalid assignment'
M_PRIME = "Invalid use of '"
M_PURGE = 'Invalid use of purge'
# one-argument functions -> op codes (5.2)
ONEARG = {'sin': K.SIN, 'cos': K.COS, 'tan': K.TAN, 'sec': K.SEC, 'csc': K.CSC, 'cot': K.COT,
          'asin': K.ASIN, 'acos': K.ACOS, 'atan': K.ATAN, 'sinh': K.SINH, 'cosh': K.COSH,
          'tanh': K.TANH, 'ln': K.LN, 'abs': K.ABS, 'sign': K.SIGN, 'floor': K.FLOOR,
          'ceil': K.CEIL}
INVAUX = {'asec': K.ACOS, 'acsc': K.ASIN, 'acot': K.ATAN}     # asec(u) = acos(1/u), ...
# the other builder functions: name -> (min, max) arguments
FARGS = {'sqrt': (1, 1), 'exp': (1, 1), 'log': (1, 2), 'log10': (1, 1), 'surd': (2, 2),
         'O': (1, 1), 'asinh': (1, 1), 'acosh': (1, 1), 'atanh': (1, 1)}
CONSTS = {'pi': K.PI, 'e': K.E, 'i': K.I, 'oo': K.OO, 'inf': K.OO, 'infinity': K.OO,
          'undef': K.UNDEF, 'true': K.TRUE, 'false': K.FALSE}
RELOPS = {'=': K.EQ, '!=': K.NE, '<': K.LT, '<=': K.LE, '>': K.GT, '>=': K.GE}
D180 = (0, 1, 0, 180)               # the NUM tuple 1/180: a degree is pi/180 (6.5)
R180 = (0, 180, 0, 1)
# rule letters (DESIGN 9.2): letter -> (slot, constraint). inst makes (WILD, slot, constraint)
# leaves in pattern mode. x is the focus variable, bound by the engine before matching; T is
# the right-hand-side slot of the solve inverse table (9.3).
W_ANY = 0
W_FREE = 1
W_NUMB = 2
W_INT = 3
W_LIN = 4
W_QUAD = 5
W_REST = 6
WSLOT = {'U': (0, 0), 'V': (1, 0), 'W': (2, 0), 'A': (3, 1), 'B': (4, 1), 'C': (5, 1),
         'K': (6, 1), 'M': (7, 2), 'N': (8, 2), 'P': (9, 3), 'L': (10, 4), 'Q': (11, 5),
         'R': (12, 6), 'x': (13, 0), 'T': (14, 0)}
XSLOT = 13
TSLOT = 14
NSLOT = 15
# macros whose expansion depends on the argument count (R.MACROS entry with template None)
AMAC = {'arclen': ('integrate(sqrt(1+diff(#1,#2)^2),#2,#3,#4)',
                   'integrate(sqrt(diff(#1,#3)^2+diff(#2,#3)^2),#3,#4,#5)')}
NOSES = {}          # VARS, FUNCS and MACROS when there is no session


# -- classifier -----------------------------------------------------------------------------------

def classify(name):                                             #@L 7
    """FlowCE's five classes for a name (DESIGN 7.3): C_UNK, C_VAL, C_FN, C_KEY or C_UFN."""
    if name in KWORDS:
        return C_KEY
    if name in VNAMES:
        return C_VAL
    S = SESS
    if S is not None:
        if name in S.VARS:
            return C_VAL
        if name in S.FUNCS:
            return C_UFN
    if name in FNAMES or ' ' + name + ':' in EV:
        return C_FN
    # D9: the alias d is a call only with 2+ arguments (iscall), never by class
    if S is not None and name != 'd' and (name in S.CMDS or name in S.ALIAS or
                                          name in S.MACROS):
        return C_FN
    return C_UNK


def iscall(v, c, ode, w, q):                                    #@L 7
    """True if the name v, of class c, opens a call with the '(' at w[q] (DESIGN 7.2, 7.5;
    FlowCE lcall). ode: the line contains desolve, so y, y', y'' and u are call letters."""
    if c == C_FN or c == C_UFN:
        return True
    if c != C_UNK:
        return False
    if v in CALL1 or ode and (v == 'u' or v == 'y'):
        return True
    if len(v) > 1 and v[1] != "'":
        return True                     # an uncut unknown name before '(' is a call
    if v == 'd':                        # D9: d(f,x) is diff only with a top-level comma
        d = 0
        for j in range(q, len(w)):
            k = w[j][0]
            if k == K_LP or k == K_LB:
                d += 1
            elif k == K_RP or k == K_RB:
                d -= 1
                if d == 0:
                    return False
            elif k == K_COMMA and d == 1:
                return True
    return False


def desolve(v, w, q):                                           #@L 7
    """iscall for a name on a line with desolve: None unless v is p, p' or p'', the function of an
    equation such as p'=p(1-p). Then p(t) is a call, and so is p(a) = ... at the start of an item, an
    initial condition (a number, or anything after a comma). The rest are products: p(1-p),
    1.2p(1-p), k*p(600-p) (docs/notes/T3.md)."""
    p = ''
    for t in w:
        k = t[0]
        if v[1:2] in "'" and (k == K_NAME and t[1][:2] == v[0] + "'" or k == K_POST and p == v[0]):
            n = len(w)
            d = 1
            j = q + 1
            a = 0                       # the argument has a name
            while j < n:
                k = w[j][0]
                d += (k == K_LP) - (k == K_RP)
                if not d:
                    break
                a = a or k == K_NAME and w[j][1] not in CONSTS
                j += 1
            k = w[q - 2][0] if q > 1 and w[q - 1][1] == v else K_NUM    # (not the y of xy)
            return bool(j == q + 2 and a and w[q + 1][1] != v[0] or j + 1 < n and
                        w[j + 1][1] == '=' and (k == K_COMMA or not a and (k == K_LP or k == K_LB)))
        p = t[1][-1] if k == K_NAME else ''
    return None


# -- stage 3: lex ---------------------------------------------------------------------------------

def numval(t, pos, fl):                                         #@L 7
    """The value of the number text t: (p, 1), or a float if fl (a '.' or an exponent)."""
    if not fl:
        return (int(t), 1)
    v = float(t)
    if v - v != 0:                      # inf
        raise K.CasError('Number too large', pos)
    return v


def lex(s):                                                     #@L 6
    """Text -> tokens (DESIGN 7.2). Sets F_CALL on the names whose '(' opens a call."""
    toks = []
    n = len(s)
    i = 0
    ode = 0
    while i < n:
        c = s[i]
        j = i + 1
        if c == ' ' or c == '\t':
            i = j
            continue
        if c in DIG or c == '.' and j < n and s[j] in DIG:
            j = i
            while j < n and s[j] in DIG:
                j += 1
            fl = 0
            if j < n and s[j] == '.':
                fl = 1
                j += 1
                while j < n and s[j] in DIG:
                    j += 1
            if j < n and s[j] == 'E':           # D14: only E (the EE key) starts an exponent
                k = j + 1
                if k < n and (s[k] == '+' or s[k] == '-'):
                    k += 1
                if k < n and s[k] in DIG:
                    fl = 1
                    j = k + 1
                    while j < n and s[j] in DIG:
                        j += 1
            toks.append((K_NUM, numval(s[i:j], i, fl), i, j, 0))
        elif c in LET:
            while j < n and s[j] in ALNUM:
                j += 1
            if j == i + 1 and (ode or c == 'y'):
                while j < n and s[j] == "'":    # y', y''; after desolve any letter (p')
                    j += 1
            v = s[i:j]
            if 'desolve' in v or v == 'dsolve':
                ode = 1
            fl = K_NAME
            if s[i - 1:j + 1] == ' or ':        # x<2 or x>3 (ineq): an operator
                v = ' or '
                fl = K_OP
            toks.append((fl, v, i, j, 0))
        elif c == PI_CH:
            toks.append((K_NAME, 'pi', i, j, 0))
        elif c == TH_CH:
            toks.append((K_NAME, 'theta', i, j, 0))
        elif s[i:i + 2] in OP2:
            j = i + 2
            toks.append((K_OP, s[i:j], i, j, 0))
        elif c in CH1:
            toks.append((CHK[CH1.index(c)], c, i, j, 0))
        else:
            raise K.CasError('Invalid character', i)
        i = j
    for k in range(len(toks) - 1):
        t = toks[k]
        if t[0] == K_NAME and toks[k + 1][0] == K_LP:
            c = classify(t[1])
            n = desolve(t[1], toks, k + 1) if ode and c == C_UNK else None
            if n or n is None and iscall(t[1], c, ode, toks, k + 1):
                toks[k] = (K_NAME, t[1], t[2], t[3], F_CALL)
    return toks


# -- stage 4: ti_rewrite --------------------------------------------------------------------------

def fnpre(v, k):                                                #@L 7
    """Length of the first FNT name that v[k:] starts with; 0 if none (FlowCE im_fnprefix)."""
    for f in FNT:
        if v[k:k + len(f)] == f:
            return len(f)
    return 0


def fnin(v):                                                    #@L 7
    """Where a function name starts after letters inside the name v (xsinx: 1); len(v) if
    nowhere (FlowCE im_fnin)."""
    n = len(v)
    k = 1
    while k < n and v[k - 1] in LET:
        for f in FNT:
            if v[k:k + len(f)] == f:
                return k
        k += 1
    return n


def mclose(w, k):                                               #@L 7
    """Index of the ')' that closes the '(' at w[k]; len(w) if it is not closed."""
    d = 0
    n = len(w)
    while k < n:
        if w[k][0] == K_LP:
            d += 1
        elif w[k][0] == K_RP:
            d -= 1
            if d == 0:
                return k
        k += 1
    return n


def cutname(u, c):                                              #@L 7
    """The name token u cut after c characters: (left piece, right piece)."""
    v = u[1]
    return ((K_NAME, v[:c], u[2], u[2] + c, 0), (K_NAME, v[c:], u[2] + c, u[3], u[4]))


def scan(w, k, cm, run):                                        #@L 7
    """FlowCE powend (run=0: the exponent that starts at w[k], right after a '^') and runend
    (run=1: the bare argument of sin x that starts at w[k]). cm maps a name to (class, prefix,
    fnin). Returns (j, c): the end is before w[j], or inside the name w[j] after c characters."""
    n = len(w)
    j = k
    pw = not run                        # an exponent comes next
    while j < n:
        t = w[j]
        if (j > k or pw) and t[2] != w[j - 1][3]:
            break                       # a blank ends it
        if pw:
            pw = False
            if t[0] == K_LP:
                d = 0
                while j < n:
                    if w[j][0] == K_LP:
                        d += 1
                    elif w[j][0] == K_RP:
                        d -= 1
                        if d == 0:
                            break
                    j += 1
                j = j + 1 if j < n else n
            elif t[0] == K_NUM:
                j += 1
            elif t[0] == K_NAME:
                x = cm[t[1]]
                if x[0] != C_UNK and x[0] != C_VAL:
                    pw = True           # sin^sin(x): a function is no exponent (FlowCE
                    break               # takes it, and a second pass then differs)
                if x[0] == C_UNK and x[2] < len(t[1]):
                    return (j, x[2])    # x^xsinx: the function is not the exponent's
                j += 1
            else:
                pw = True
                break
            if not run:
                return (j, 0)
            continue
        if t[0] == K_NUM:
            j += 1
        elif t[0] == K_NAME:
            x = cm[t[1]]
            if x[0] == C_KEY or x[0] == C_FN or x[0] == C_UFN or x[1]:
                break                   # the next function: sin x cos x
            if x[0] == C_UNK and x[2] < len(t[1]):
                return (j, x[2])        # ... or one inside the name: sin xcosx
            j += 1
        elif t[0] == K_OP and t[1] == '^' and j > k:
            pw = True
            j += 1
        else:
            break
    if pw and run:
        j -= 1                          # a '^' with no exponent is not part of the run
    return (j, 0)


def ti_rewrite(toks):                                           #@L 6
    """Stage 4: paper notation (DESIGN 7.4; FlowCE ti_rewrite, cat 5.5) on a token list.
    f(x)=... -> f(x):=..., xsinx -> x*sin(x), sin2x -> sin(2x), sin^2x -> sin(x)^2,
    sin^-1(x) -> asin(x), sin x+1 -> sin(x)+1. FlowCE's recursion on the argument of sin^2(...)
    is a splice: the argument goes back on the work list, ahead of the rest of the line."""
    cm = {}                             # name -> (class, FNT prefix, fnin)
    for t in toks:
        if t[0] == K_NAME and t[1] not in cm:
            cm[t[1]] = (classify(t[1]), fnpre(t[1], 0), fnin(t[1]))
    w = list(toks)
    out = []
    n = len(w)
    deq = None                          # rule 0: the '=' of f(x)=... becomes ':='
    p = 0
    if n > 1 and w[0][0] == K_NAME and w[1][0] == K_LP and w[1][2] == w[0][3] and \
            cm[w[0][1]][0] != C_FN and cm[w[0][1]][0] != C_KEY:
        j = 2
        while j < n and w[j][0] == K_NAME:
            j += 1
            if j < n and w[j][0] == K_COMMA:
                j += 1
                continue
            if j + 2 < n and w[j][0] == K_RP and w[j + 1][0] == K_OP:
                o = w[j + 1]
                if o[1] == '=' and not (w[j + 2][0] == K_OP and w[j + 2][1] == '=' and
                                        w[j + 2][2] == o[3]):
                    deq = o
                if deq is not None or o[1] == ':=':     # f(x):=... too, so that a second
                    t = w[0]                            # pass changes nothing
                    out.append((K_NAME, t[1], t[2], t[3], F_CALL))   # never rewritten
                    p = 1
            break
    while p < len(w):
        t = w[p]
        if t is deq:
            out.append((K_OP, ':=', t[2], t[3], 0))
            p += 1
            continue
        if t[0] != K_NAME:
            out.append(t)
            p += 1
            continue
        v = t[1]
        L = len(v)
        c, f, fi = cm[v]
        if c != C_FN and c != C_UNK:
            f = 0
        n = len(w)
        nx = None                       # the next token, when no blank comes first
        if p + 1 < n and w[p + 1][2] == t[3]:
            nx = w[p + 1]
        seg = None                      # tokens that go back on the work list ...
        q = p + 1                       # ... in place of w[p:q]
        rest = None
        if f == 0:
            # rule 1: letters times a function in one name (xsinx, 2xlnx)
            # before a '(' only a whole function after at most three letters, or after a product
            # with a known value in it: 2pirsin(x), but texpand(x) and versin(x) stay whole
            if c == C_UNK and fi < L and not (nx and nx[0] == K_OP and nx[1] == ':=') and \
                    not (p + 1 < n and w[p + 1][0] == K_LP and (
                        v[fi:] not in FNAMES and classify(v[fi:]) != C_UFN or
                        (fi > 3 or fi == 3 and v[:3] in 'arc Arc ver') and 'pi' not in v[:fi] and 'theta' not in v[:fi] and
                        classify(v[:fi]) != C_VAL)):
                a, b = cutname(t, fi)
                out.append(a)
                out.append((K_OP, '*', a[3], a[3], F_IMPL))
                seg = [b]
        elif c == C_UNK:
            # rule 2: a function glued to its argument (sinx, sin2x, ln2, sinx^2)
            if not (nx and nx[0] == K_LP):
                k = f
                while k < L and not (v[k] in LET and fnpre(v, k)):
                    k += 1
                if k > f:
                    s0 = t[2]
                    seg = []
                    a = f
                    while a < k:                # the letters and digits after the name
                        b = a + 1
                        if v[a] in DIG:
                            while b < k and v[b] in DIG:
                                b += 1
                            fl = 0
                            if b + 1 < k and v[b] == 'E' and v[b + 1] in DIG:
                                fl = 1
                                b += 2
                                while b < k and v[b] in DIG:
                                    b += 1
                            seg.append((K_NUM, numval(v[a:b], s0 + a, fl), s0 + a, s0 + b, 0))
                        else:
                            while b < k and v[b] in ALNUM:
                                b += 1
                            seg.append((K_NAME, v[a:b], s0 + a, s0 + b, 0))
                        a = b
                    if k < L:
                        rest = (K_NAME, v[k:], s0 + k, t[3], t[4])
                    elif nx and nx[0] == K_OP and nx[1] == '^':
                        e, ec = scan(w, p + 2, cm, 0)
                        if e > p + 2 or ec:
                            seg.extend(w[p + 1:e])
                            q = e
                            if ec:
                                a, rest = cutname(w[e], ec)
                                seg.append(a)
                                q = e + 1
                    out.append((K_NAME, v[:f], s0, s0 + f, F_CALL))
                    out.append((K_LP, '(', s0 + f, s0 + f, 0))
                    z = seg[-1][3]
                    seg.append((K_RP, ')', z, z, 0))
        elif f == L:
            if nx and nx[0] == K_OP and nx[1] == '^':
                # rule 3: sin^2(x), sin^2x, sin^-1(x)
                a = p + 2
                inv = 0
                if a + 1 < n:
                    m = w[a]
                    o = w[a + 1]
                    inv = m[0] == K_OP and m[1] == '-' and m[2] == nx[3] and \
                        o[0] == K_NUM and o[1] == (1, 1) and o[2] == m[3] and o[3] == o[2] + 1
                if inv:
                    e = a + 2
                    ec = 0
                    nm = INV.get(v)
                else:
                    e, ec = scan(w, a, cm, 0)
                    nm = v
                if nm is not None and not ec and e > a:
                    zo = None
                    if e < n and w[e][0] == K_LP:
                        m = mclose(w, e)
                        seg = w[e + 1:m]
                        st = w[e][3]
                        if m < n:
                            zo = w[m]
                        q = m + 1
                    else:
                        r, rc = scan(w, e, cm, 1)
                        if r > e or rc:
                            seg = w[e:r]
                            q = r
                            if rc:
                                a, rest = cutname(w[r], rc)
                                seg.append(a)
                                q = r + 1
                            st = seg[0][2]
                    if seg is not None:
                        out.append((K_NAME, nm, t[2], t[3], F_CALL))
                        out.append((K_LP, '(', t[3], st, 0))
                        z = seg[-1][3] if seg else st
                        if zo is not None:
                            z = zo[2]
                        seg.append((K_RP, ')', z, zo[3] if zo is not None else z, 0))
                        if not inv:
                            seg.extend(w[p + 1:e])  # the power goes after the argument
            elif not (nx and nx[0] == K_LP):
                # rule 4: sin x, sin 2x, sin x^2, sin x+1
                r, rc = scan(w, p + 1, cm, 1)
                if r > p + 1 or rc:
                    seg = w[p + 1:r]
                    q = r
                    if rc:
                        a, rest = cutname(w[r], rc)
                        seg.append(a)
                        q = r + 1
                    out.append((K_NAME, v, t[2], t[3], F_CALL))
                    out.append((K_LP, '(', t[3], seg[0][2], 0))
                    z = seg[-1][3]
                    seg.append((K_RP, ')', z, z, 0))
        if seg is None:
            out.append(t)
            p += 1
            continue
        if rest is not None:
            seg.append(rest)
        for u in seg:
            if u[0] == K_NAME and u[1] not in cm:
                cm[u[1]] = (classify(u[1]), fnpre(u[1], 0), fnin(u[1]))
        w = seg + w[q:]
        p = 0
    n = len(out)
    for k in range(n):                  # a name keeps F_CALL only before a '('
        t = out[k]
        if t[0] == K_NAME and t[4] & F_CALL and (k + 1 == n or out[k + 1][0] != K_LP):
            out[k] = (K_NAME, t[1], t[2], t[3], t[4] & ~F_CALL)
    return out


# -- stage 5: ti_implicit -------------------------------------------------------------------------

def ti_implicit(toks, cut=1):                                   #@L 6
    """Stage 5: cut unknown names and insert implicit '*' (DESIGN 7.5; FlowCE
    ti_implicit_mult with im_cut, cat 5.6). Only '*' tokens (F_IMPL) are inserted, besides the
    pieces of cut names, so the pass is idempotent. Sets or clears F_CALL on every name.
    cut=0 keeps unknown names whole (FlowCE split_unknown = false)."""
    w = toks
    n = len(w)
    ode = 0
    asgn = 0
    for t in w:
        if t[0] == K_NAME and ('desolve' in t[1] or t[1] == 'dsolve'):
            ode = ode or t[3] + 1       # true, and where the first one ends
        elif t[0] == K_OP and t[1] == ':=':
            asgn = 1
    out = []
    lk = 0                              # previous token: 0 none, 1 number, 2 name, 3 =>, 4 other
    lend = False                        # it ends a value
    lcall = False                       # it is a name, and a '(' after it opens a call
    i = -1
    while i + 1 < n:
        i += 1
        t = w[i]
        k = t[0]
        if k == K_NUM:
            if lend and lk != 1:
                e = out[-1][3]
                out.append((K_OP, '*', e, e, F_IMPL))
            out.append(t)
            lk = 1
            lend = True
            lcall = False
            continue
        if k != K_NAME:
            if k == K_LP and lend and not lcall:
                e = out[-1][3]
                out.append((K_OP, '*', e, e, F_IMPL))
            out.append(t)
            lend = k == K_RP or k == K_RB and t[1] == ']' or \
                k == K_POST and t[1] == '!' and lend
            lk = 3 if k == K_OP and t[1] == '=>' else 4
            lcall = False
            continue
        v = t[1]
        c = classify(v)
        if lend and c != C_KEY:
            e = out[-1][3]
            out.append((K_OP, '*', e, e, F_IMPL))
        q = i + 1
        paren = q < n and w[q][0] == K_LP
        if c == C_FN and not paren and ' ' + v + ':' in EV:
            c = C_UNK                   # re^(2x) is r*e^(2x)
        dfn = False                     # a definition f(x):=...
        if paren and asgn:
            m = mclose(w, q)
            dfn = m + 1 < n and w[m + 1][0] == K_OP and w[m + 1][1] == ':='
        asg = q < n and w[q][0] == K_OP and w[q][1] == ':='
        L = len(v)
        x = v                           # the last piece and its class
        xc = c
        ok = 0
        # a name that starts with a function name (lncos, expi) is not cut: stage 4 left it
        # whole on purpose, and pieces would make a second stage 4 read ln lncos(x) differently
        if cut and c == C_UNK and not dfn and not asg and lk != 3 and 2 <= L <= MAXCUT and \
                v not in GREEK and not fnpre(v, 0):
            ok = 1
            for ch in v:
                if ch not in LET:
                    ok = 0
                    break
        if ok:
            # im_cut: the fewest pieces; a piece is a letter, a VALUE name, or (last, before
            # '(') a USERFN name or a FUNCTION that is not a command (nsolve( is no n*solve();
            # ties go to the longest first piece
            cnt = [0] * (L + 1)
            nxt = [0] * (L + 1)
            a = L - 1
            while a >= 0:
                best = 255
                bn = a + 1
                b = L if a else L - 1   # the whole name is never a piece
                while b > a:
                    if cnt[b] + 1 < best:
                        good = b == a + 1
                        if not good:
                            sub = v[a:b]
                            if sub != 'oo' and sub != 'inf':
                                tc = classify(sub)
                                good = tc == C_VAL or paren and b == L and \
                                    (tc == C_UFN or tc == C_FN and sub in FNAMES and
                                     sub not in ('approx', 'evalf', 'purge'))
                        if good:
                            best = cnt[b] + 1
                            bn = b
                    b -= 1
                cnt[a] = best
                nxt[a] = bn
                a -= 1
            # never a product: three or more plain letters before a '(', re( and im( (Re, Im), and any
            # letters but d (D9) before an argument list with a comma, cr(5,2). (Strings of over
            # 10 characters: a shorter one costs an interned name)
            if cnt[0] > 3 or paren and cnt[0] == L and (L > 2 or v in 're im Re Im'):
                ok = 0
            elif paren:
                a = 0
                while nxt[a] < L:
                    a = nxt[a]
                if v[a:] != 'd' and classify(v[a:]) < C_FN and iscall('d', C_UNK, 0, w, q):
                    ok = 0
        if ok:
            s0 = t[2]
            a = 0
            while True:
                b = nxt[a]
                if b >= L:
                    break
                out.append((K_NAME, v[a:b], s0 + a, s0 + b, 0))
                out.append((K_OP, '*', s0 + b, s0 + b, F_IMPL))
                a = b
            x = v[a:]
            s0 += a
            e0 = t[3]
            while (x[0] == 'y' or 0 < ode <= s0 + 1) and q < n and w[q][0] == K_POST and \
                    w[q][1] == "'" and w[q][2] == e0:
                x += "'"                # xy' is x*y', as lex reads y' (DESIGN 7.2)
                e0 = w[q][3]
                q += 1
                i += 1
            paren = q < n and w[q][0] == K_LP
            xc = classify(x)
        else:
            s0 = t[2]
            e0 = t[3]
        lk = 2
        lend = xc == C_VAL or xc == C_UNK
        lcall = desolve(x, w, q) if ode and paren and xc == C_UNK else None
        if dfn or lcall is None:
            lcall = dfn or iscall(x, xc, ode, w, q)
        out.append((K_NAME, x, s0, e0, F_CALL if lcall and paren else 0))
    return out


# -- stage 7: rpn ---------------------------------------------------------------------------------

def rpn(toks):                                                  #@L 7
    """Tokens -> an RPN list (DESIGN 7.7). Items: ('n', value, ti) number, ('s', name, ti),
    ('o', op, ti) operator ('neg' for prefix minus), ('F', name, nargs, ti) call,
    ('L', n, ti) list (ti -1: a bare top-level list), ('P', ti) parenthesized group."""
    out = []
    ops = []
    argc = []
    top = 1                             # items of a bare top-level list
    val = False
    n = len(toks)
    for i in range(n):
        tk = toks[i]
        k = tk[0]
        if k == K_NUM or k == K_NAME:
            if val:
                raise K.CasError('Missing operator', tk[2])
            if k == K_NAME and tk[4] & F_CALL:
                if i + 1 == n or toks[i + 1][0] != K_LP:
                    raise K.CasError('Missing (', tk[3])
                ops.append(('f', tk[1], i))
                continue
            out.append(('n' if k == K_NUM else 's', tk[1], i))
            val = True
        elif k == K_LP or k == K_LB:
            if val:
                raise K.CasError('Missing operator', tk[2])
            if len(argc) >= MAXNEST:
                raise K.CasError('Too deeply nested', tk[2])
            ops.append(('(', tk[1], i))
            argc.append(1)
        elif k == K_COMMA or k == K_RP or k == K_RB:
            while ops and ops[-1][0] == 'o':
                out.append(ops.pop())
            if k == K_COMMA and (not ops or ops[-1][0] == '('):
                if not val:
                    raise K.CasError('Empty argument', tk[2])
                if ops:
                    argc[-1] += 1
                else:
                    top += 1                    # a top-level comma: the line is a list
                val = False
                continue
            if not ops or ops[-1][0] != '(':
                raise K.CasError('Unbalanced brackets', tk[2])
            o = ops.pop()
            m = argc.pop()
            if PAIR[o[1]] != tk[1]:
                raise K.CasError('Mismatched bracket', tk[2])
            if not val:                         # () [] f(), but not (a+) or f(a,)
                if o[2] != i - 1:
                    raise K.CasError('Empty argument' if m > 1 else 'Missing operand', tk[2])
                m = 0
            if o[1] != '(':
                out.append(('L', m, i))
            elif ops and ops[-1][0] == 'f':
                out.append(('F', ops.pop()[1], m, i))
            elif m == 1:
                out.append(('P', i))
            elif m > 1:
                out.append(('L', m, i))
            else:
                raise K.CasError('Empty ()', tk[2])
            val = True
        elif k == K_POST:
            if not val:
                raise K.CasError('Missing operand', tk[2])
            out.append(('o', tk[1], i))
        else:
            o = tk[1]
            if not val:
                if o == '-':
                    ops.append(('o', 'neg', i))
                elif o != '+':
                    raise K.CasError('Missing operand', tk[2])
                continue
            p = PREC[o]
            while ops and ops[-1][0] == 'o':
                q = PREC[ops[-1][1]]
                if q > p or q == p and o != '^' and o != '=>' and o != ':=':
                    out.append(ops.pop())
                else:
                    break
            ops.append(('o', o, i))
            val = False
    e = toks[-1][3] if toks else 0
    while ops:
        o = ops.pop()
        if o[0] != 'o':
            raise K.CasError('Missing )', e)
        out.append(o)
    if not val and toks:
        raise K.CasError('Missing operand', e)
    if top > 1:
        out.append(('L', top, -1))      # bare top-level list (solutions)
    return out


# -- tokens -> text -------------------------------------------------------------------------------

def untok(toks, s=None):                                        #@L 7
    """Tokens -> text: the golden tests, and the body text of a definition (DESIGN 7.1, 7.9).
    With the source s, numbers keep their typed form and blanks are kept, so that
    untok(lex(s), s) == s when s has no pi or theta glyph."""
    if s is not None and not toks and not s.strip(' \t'):
        return s                        # a blank line
    out = []
    pe = 0                              # the largest end offset so far
    pt = ''                             # the previous token's text
    pk = -1
    run = 0                             # tokens written since the last blank
    ode = 0                             # after desolve every letter takes primes (lex)
    p2 = None                           # (kind, text) of the token before the previous one
    p3 = None                           # ... and of the one before that
    if s is not None and toks and not s[:toks[0][2]].strip(' \t'):
        out.append(s[:toks[0][2]])
    for t in toks:
        k = t[0]
        v = t[1]
        if k != K_NUM:
            x = v
        elif s is not None and t[2] < t[3]:
            x = s[t[2]:t[3]]
        elif type(v) is tuple:
            x = '%d' % v[0] if v[1] == 1 else '%d/%d' % v
        else:
            x = repr(v).replace('e', 'E')       #@float-ok  (no source: tests only)
        if pt:
            g = ''
            if s is not None and pe < t[2]:
                g = s[pe:t[2]]
                if g.strip(' \t'):
                    g = ''              # not blanks: tokens were moved or dropped there
            if g:
                out.append(g)
                run = 0
            elif k == K_NAME and (pk == K_NAME and pt[-1] != "'" or pk == K_NUM and
                                  x[0] == 'E' and len(x) > 1 and x[1] in DIG and
                                  'E' not in pt) or \
                    k == K_NUM and x[0] in DIG and (pk == K_NUM or pk == K_NAME and
                                                    pt[-1] != "'") or \
                    k == K_NUM and pk == K_NUM and '.' not in pt and 'E' not in pt or \
                    len(pt) == 1 and pt + x[0] in OP2 or \
                    x == "'" and pk == K_NAME and (pt[0] == 'y' or ode) and len(pt.rstrip("'")) == 1 or \
                    k == K_NUM and x[0] in DIG and run >= 3 and pk == K_OP and \
                    (pt == '+' or pt == '-') and p2 == (K_NAME, 'E') and \
                    p3[0] == K_NUM and 'E' not in p3[1]:
                out.append(' ')         # these would lex as one token (the last: 2E-3)
                run = 0
        out.append(x)
        ode = ode or k == K_NAME and ('desolve' in x or x == 'dsolve')
        run += 1
        p3 = p2
        p2 = (pk, pt)
        pt = x
        pk = k
        if t[3] > pe:
            pe = t[3]
    if s is not None and toks and not s[pe:].strip(' \t'):
        out.append(s[pe:])
    return ''.join(out)


# -- stages 3-6 and stage 6: expand_names (T1.5) ---------------------------------------------------

def tokens(text, ctxt=1):                                       #@L 3
    """Stages 3-6 (DESIGN 7.1): lex, ti_rewrite, ti_implicit, then expand_names unless ctxt is
    0 (the answer path: F5 forms and the round trip re-parse answer text without the session)."""
    t = ti_implicit(ti_rewrite(lex(text)))
    if ctxt:
        t = expand_names(t)
    return t


def hides(v, hid):                                              #@L 6
    for h in hid:
        if v in h[0]:
            return True
    return False


def bars(toks):                                                 #@L 6
    """Substitutions (docs/notes/T1.3.md): E | x=2, y=3 becomes (E)|[x,(2),y,(3)], in every
    bracket. A condition ends at the next '|', at a comma or at its bracket; after a comma comes
    the next condition, except in a call or a list, where the comma ends the argument. The '('
    of E carries the names as its flags: expand_names leaves their stored values out of E. The
    names and the '|' get the flag F_IMPL, so a second pass changes nothing."""
    out = []
    st = [[0, 0, -1, []]]               # per bracket: start of E, a call or list, start of the
    pc = 0                              # condition (-1: none yet), names
    for t in list(toks) + [None]:
        k = K_RP if t is None else t[0]
        bar = k == K_OP and t[1] == '|' and not t[4]
        fr = st[-1]
        if not (bar or k == K_COMMA or k == K_RP or k == K_RB):
            out.append(t)
            if k == K_LP or k == K_LB:
                st.append([len(out), k == K_LB or pc, -1, []])
            pc = k == K_NAME and t[4] & F_CALL
            continue
        pc = 0
        c = fr[2]
        more = bar or k == K_COMMA and c >= 0 and not fr[1]
        if c >= 0:                      # the end of a condition: name = value
            u = out[c:]
            if len(u) > 3 and u[0][0] == K_LP and u[2][0] == K_RP:
                u = [u[1]] + u[3:]      # (x)=2, from a definition's or a template's argument
            for v in u:
                if v[1] == ' or ':
                    u = ()
            if len(u) < 3 or u[0][0] != K_NAME or u[0][4] or u[1][1] != '=' or \
                    u[0][1] in fr[3] or u[0][1] in CONSTS or classify(u[0][1]) > C_VAL:
                raise K.CasError('Use | name=value')
            v = u[0]
            s = v[2]
            e = u[-1][3]
            fr[3].append(v[1])
            out[c:] = [(K_NAME, v[1], s, v[3], F_IMPL), (K_COMMA, ',', s, s, 0),
                       (K_LP, '(', s, s, 0)] + u[2:] + [(K_RP, ')', e, e, 0)]
            if more:
                out.append((K_COMMA, ',', e, e, 0))
            else:
                out.append((K_RB, ']', e, e, 0))
                c = fr[0]
                out[c] = (K_LP, '(', out[c][2], out[c][3], tuple(fr[3]))
                fr[2] = -1
                fr[3] = []
        elif bar:
            s = t[2]
            if len(out) == fr[0]:
                raise K.CasError('Missing operand', s)
            e = out[fr[0]][2]
            out.insert(fr[0], (K_LP, '(', e, e, 0))
            out.append((K_RP, ')', s, s, 0))
            out.append((K_OP, '|', s, t[3], F_IMPL))
            out.append((K_LB, '[', s, s, 0))
        if more:
            fr[2] = len(out)
            continue
        if t is None:
            return out
        out.append(t)
        if k != K_COMMA:
            if len(st) > 1:             # (an extra closer: rpn reports it)
                st.pop()
        elif fr[1]:
            fr[0] = len(out)


def putin(code):                                                #@L 6
    """The RPN with its substitutions done where no command takes part: in (E)|[x,(v),...] the
    code of v takes the place of every x of E, so sqrt(x^2)|x=i is sqrt(i^2) and x/x|x=0 is
    undefined. The same for a parameter of the commands named below: sum(r^k,k,0,oo)|r=2 must not
    put 2 into 1/(1-r). Where E or v has another command, or the substitution meets a command's
    variable (the names in its second argument, kept as item 4 of the call), the '|' stays, and
    g_eval substitutes into the value of E. Refused there: the derivative of a step function
    (mod and round too), which is 0 between its steps, a complex value where E has abs, norm, re,
    im, conj or arg (conj(x) is x for a symbol, not for i), and a number for a parameter of a
    definite integral, tangent, quo or rem, whose value in a need not hold for it (only a limit
    of integration inside a derivative may take one: the fundamental theorem), or for the order
    of a derivative.
    The variables of diff are its second argument and the later ones that its function holds
    (the others are orders: diff(x^5,x,n)|n=2), and every name of an equation."""
    S = SESS
    out = []
    st = []                             # where the code of each operand starts
    ls = st                             # ... and of each item of the last list
    for it in code:
        k = it[0]
        n = it[1]
        if k == 'n' or k == 's':
            st.append(len(out))
        elif k == 'o' and n == '|':
            b = st.pop()
            a = st[-1]
            cmd = step = cx = 0
            bn = dn = ()                # the variables of the commands, of the derivatives of E
            fr = []                     # the parameters of its definite integrals
            for j in range(a, len(out)):
                u = out[j]
                if u[0] == 'F':
                    f = S.ALIAS.get(u[1], u[1])
                    d = f in ('diff', 'grad', 'div', 'curl')
                    c = (EV.split(' ' + f + ':') + [' '])[1][0]     # c, h: mod, round; i on: re
                    cx |= c > 'h' or f == 'abs' or f == 'norm'
                    if c == 'c' or c == 'h' or f == 'floor' or f == 'ceil' or f == 'sign':
                        step = 1
                    elif j < b and len(u) > 4:
                        bn += u[4]
                        if d:
                            dn += u[4]
                        if f == 'diff':
                            e, fr = fr, []
                            for c in e:
                                if c[0] < j - u[6] or c[2]:
                                    fr.append(c)
                        for c in u[5]:
                            if c[0] not in u[4]:
                                fr.append((j,) + c)
                    elif f in S.CMDS or f == 'O':
                        cmd |= 1 + d    # (O: A.given drops the remainder of a series in Ans)
                elif j >= b and u[0] == 's':
                    cx |= 2 * (u[1] == 'i')
                    cmd |= u[1] in bn and 1 + (u[1] in dn)
            if cmd > 1 and step or cmd and cx > 2:
                raise K.CasError('Cannot substitute here')
            ls.append(len(out) - 1)
            if cmd and fr:
                for j in range(0, len(ls) - 1, 2):
                    step = 1            # the value is a number, as far as the code shows
                    for u in out[ls[j + 1]:ls[j + 2]]:
                        if u[0] == 's' and u[1] not in CONSTS:
                            step = 0
                        elif u[0] == 'F' and S.ALIAS.get(u[1], u[1]) in S.CMDS:
                            step = 1
                    for c in fr:
                        if step and c[1] == out[ls[j]][1]:
                            raise K.CasError('Cannot substitute here')
            if not cmd:
                new = {}
                for j in range(0, len(ls) - 1, 2):
                    new[out[ls[j]][1]] = out[ls[j + 1]:ls[j + 2]]
                e = out[a:b - 1 if out[b - 1][0] == 'P' else b]
                del out[a:]
                for u in e:
                    if u[0] == 's' and u[1] in new:
                        out.extend(new[u[1]])
                        continue
                    if len(u) > 5:      # the parameters of a put-in value, for an outer '|'
                        for c in list(u[5]):
                            for v in new.get(c[0], ()):
                                if v[0] == 's':
                                    u[5].append((v[1], c[1]))
                    out.append(u)
                continue
        elif k == 'o':
            if n != 'neg' and n != '!' and n != "'":
                st.pop()
        elif k != 'P':
            n = len(st) - (it[2] if k == 'F' else n)
            if k == 'L':
                ls = st[n:]
            elif it[1] in ('dot', 'cross', 'norm') or it[2] == (2 if it[1] in ('quo', 'rem') else 1) \
                    and it[1] in ('simplify', 'expand', 'together', 'quo', 'rem'):
                it += ((), ())
            elif it[2] > 1 and S.ALIAS.get(it[1], it[1]) in (
                    'integrate', 'sum', 'limit', 'solve', 'diff', 'tangent', 'csquare', 'quo',
                    'rem', 'grad', 'div', 'curl'):
                f = S.ALIAS.get(it[1], it[1])
                fr = []                 # (name, in the integrand)
                bn = e = ()             # e: the names of the first argument
                for j in range(st[n], len(out)):
                    u = out[j][1]
                    a = j < st[n + 1]
                    if a and f == 'diff' and u == '=':
                        bn = e          # an implicit derivative: y depends on x
                    if out[j][0] != 's':
                        continue
                    if a:
                        e += (u,)
                        a = 0
                    elif it[2] > 2 and j >= st[n + 2]:
                        a = f in ('quo', 'rem') or f == 'diff' and u in e   # diff(f,x,y,2), or
                    else:                                                   # the order n
                        a = f not in ('quo', 'rem') and not (bn and it[2] == 2 and out[-1][1] == '=')
                    if a:
                        bn += (u,)      # (limit(f,x=a): x only)
                    if it[2] == 4 and f == 'integrate' or f in ('tangent', 'quo', 'rem') or (
                            f == 'diff' and u not in e and not a):
                        fr.append((u, j < st[n + 1] or f != 'integrate'))
                it += (bn, fr, len(out) - st[n])
            del st[n + 1:]
            if n == len(st):
                st.append(len(out))     # f() or []
        out.append(it)
    return out


def expand_names(toks):                                         #@L 5
    """Stage 6 (DESIGN 7.6), one loop over a work list:
    1. sum( and riemann( whose second argument is the bare letter i: every name i in the call
       becomes the first of k, j, m that the call does not use and that is not stored;
    2. a stored variable (SESS.VARS) becomes ( lex(text) );
    3. a user function call f(a1, ...) (SESS.FUNCS[f] = (params, body text)) becomes
       ( body ), with each parameter name replaced by (ai);
    4. a macro call (SESS.MACROS[m] = (min, max, template with #1 .. #9)) likewise; a template
       None takes AMAC[m][count - min]. nderiv(f,x,a), the derivative at a point, is a template
       too. A name that a substitution gives a value (bars) is not expanded inside it.
    A splice goes back on the work list, so names inside it expand too. At most MAXEXP
    expansions and MAXDEF nested ones (M_DEEP). Never expanded: the name after '=>', a name
    before ':=', and the arguments of purge(...). Spliced tokens take the offsets of the name
    they replace."""
    S = SESS
    VS = NOSES if S is None else S.VARS
    FS = NOSES if S is None else S.FUNCS
    MS = NOSES if S is None else S.MACROS
    ND = 'nderiv(diff(#1,#2)|#2=#3'     # not an identifier: no name for the calculator's pool
    w = bars(toks)
    out = []
    hid = []                            # per open substitution: its names, the tokens left after
    ends = []                           # per open expansion: the tokens left after it
    cnt = 0
    p = 0
    while p < len(w):
        while ends and len(w) - p <= ends[-1]:
            ends.pop()
        while hid and len(w) - p <= hid[-1][1]:
            hid.pop()
        t = w[p]
        q = p + 1
        if t[0] != K_NAME:
            if t[0] == K_LP and t[4]:
                hid.append((t[4], len(w) - mclose(w, p)))
            out.append(t)
            p = q
            continue
        v = t[1]
        seg = None
        if t[4] & F_CALL and (v == 'purge' or v == 'sum' or v == 'riemann' or v in FS or
                              v in MS or ND.startswith(v + '(')):
            m = mclose(w, q)
            if v == 'purge':            # names to forget, never their values
                while p <= m and p < len(w):
                    out.append(w[p])
                    p += 1
                continue
            args = []                   # the argument token lists (top-level commas)
            cur = []
            d = 0
            for j in range(q + 1, m):
                u = w[j]
                k = u[0]
                if k == K_LP or k == K_LB:
                    d += 1
                elif k == K_RP or k == K_RB:
                    d -= 1
                if k == K_COMMA and d == 0:
                    args.append(cur)
                    cur = []
                else:
                    cur.append(u)
            if m > q + 1:
                args.append(cur)
            n = len(args)
            if v == 'sum' or v == 'riemann':
                a = args[1] if n > 1 else ()
                if a and a[0][0] == K_NAME and a[0][1] == 'i' and (
                        len(a) == 1 or a[1][0] == K_OP and a[1][1] == '='):
                    used = set()
                    for j in range(q + 1, m):
                        if w[j][0] == K_NAME:
                            used.add(w[j][1])
                    nm = None
                    for c in ('k', 'j', 'm'):
                        if nm is None and c not in used and c not in VS:
                            nm = c
                    for j in range(q + 1, m):
                        u = w[j]
                        if nm is not None and u[0] == K_NAME and u[1] == 'i' and \
                                not u[4] & F_CALL:
                            w[j] = (K_NAME, nm, u[2], u[3], u[4])
            elif v in FS:
                ps, body = FS[v]
                if n != len(ps):
                    raise K.CasError(M_ARGS)
                seg = []
                for u in lex(body):
                    j = -1
                    if u[0] == K_NAME and not u[4] & F_CALL:
                        for c in range(n):
                            if ps[c] == u[1]:
                                j = c
                    if j < 0:
                        seg.append((u[0], u[1], t[2], t[3], u[4]))
                    else:
                        seg.append((K_LP, '(', t[2], t[3], 0))
                        seg.extend(args[j])
                        seg.append((K_RP, ')', t[2], t[3], 0))
                q = m + 1
            else:
                lo, hi, tx = MS[v] if v in MS else (3, 4, ND[7:])   # (4: the step of nDeriv)
                if n < lo or n > hi:
                    raise K.CasError(M_ARGS)
                if tx is None:
                    tx = AMAC[v]
                    if n - lo >= len(tx):
                        raise K.CasError(M_ARGS)
                    tx = tx[n - lo]
                pcs = tx.split('#')
                seg = []
                for c in range(len(pcs)):
                    s = pcs[c]
                    if c:
                        seg.append((K_LP, '(', t[2], t[3], 0))
                        seg.extend(args[ord(s[0]) - 49])
                        seg.append((K_RP, ')', t[2], t[3], 0))
                        s = s[1:]
                    for u in lex(s):
                        seg.append((u[0], u[1], t[2], t[3], u[4]))
                q = m + 1
        elif v in VS and not t[4] and not hides(v, hid) and not (out and out[-1][0] == K_OP and
                                                     out[-1][1] == '=>') and \
                not (q < len(w) and w[q][0] == K_OP and w[q][1] == ':='):
            seg = []
            for u in lex(VS[v]):
                seg.append((u[0], u[1], t[2], t[3], u[4]))
        if seg is None:
            out.append(t)
            p += 1
            continue
        cnt += 1
        if cnt > MAXEXP or len(ends) >= MAXDEF:
            raise K.CasError(M_DEEP)
        ends.append(len(w) - q)
        seg = bars(seg)
        seg.insert(0, (K_LP, '(', t[2], t[3], 0))
        seg.append((K_RP, ')', t[2], t[3], 0))
        seg.extend(w[q:])
        w = seg
        p = 0
    return out


# -- builders (T1.5, DESIGN 7.8) ------------------------------------------------------------------

def exact(v):                                                   #@L 5
    """The rational of the float v's 15-significant-digit decimal (DESIGN 6.3): 0.25 -> 1/4,
    0.1 -> 1/10, 2.5E-3 -> 1/400. Integers only (frexp is exact), so every platform agrees."""
    if v == 0.0:
        return K.ZERO
    m, ex = math.frexp(v)
    p = int(m * 9007199254740992.0)     # v = p * 2^(ex - 53) exactly
    ex -= 53
    q = 1
    if ex >= 0:
        p *= 2 ** ex
    else:
        q = 2 ** (-ex)
    s = 1
    if p < 0:
        s = -1
        p = -p
    e = len(str(p)) - len(str(q))       # 10^e <= p/q < 10^(e+1), or e is one too big
    if e >= 0:
        if p < q * 10 ** e:
            e -= 1
    elif p * 10 ** (-e) < q:
        e -= 1
    k = 14 - e                          # p/q ~ m / 10^k with 15 digits in m
    if k >= 0:
        d = q
        m, r = divmod(p * 10 ** k, q)
    else:
        d = q * 10 ** (-k)
        m, r = divmod(p, d)
    if 2 * r >= d:                      # half-up
        m += 1
    if k >= 0:
        return K.num(s * m, 0, 10 ** k)
    return K.num(s * m * 10 ** (-k))


def tcode(s):                                                   #@L 5
    """A template or rule string -> RPN (DESIGN 7.8, 9.4): lex and rpn only, so rule strings
    write every '*'. Keep only the most recent template: rule patterns already
    have compiled nodes, so their RPN must not accumulate in the small heap."""
    c = K.TCACHE.get(s)
    if c is None:
        K.TCACHE.clear()
        c = rpn(lex(s))
        K.TCACHE[s] = c
    return c


def inst(code, env):                                            #@L 4
    """The general form of tmpl.fill, on the desktop only (manifest DESKTOP): the reference that
    tests/test_preparse.py compares fill with, string by string. Builds tcode RPN with the constructors (DESIGN 7.8, 9.6). env None: pattern mode, and
    each rule letter of WSLOT becomes the leaf (WILD, slot, constraint); x is the slot XSLOT,
    which the matcher binds first. env a slot list (NSLOT ids): template mode, and a letter is
    its bound id (0: CasError). Lowercase names are literal: constants or symbols. Functions:
    ONEARG, sqrt, exp, log; any other call is CALL(SYM(name), args). No angle mode, no
    commands, no floats."""
    st = []
    for it in code:
        k = it[0]
        if k == 'n':
            v = it[1]
            x = K.num(v[0], 0, v[1])
        elif k == 's':
            v = it[1]
            w = WSLOT.get(v)
            if w is None:
                x = CONSTS.get(v)
                if x is None:
                    x = K.sym(v)
            elif env is None:
                x = K.mk((K.WILD, w[0], w[1]))
            else:
                x = env[w[0]]
                if not x:
                    raise K.CasError('rule letter %s is unbound' % v)
        elif k == 'o':
            o = it[1]
            b = st.pop()
            if o == 'neg':
                x = K.add_([b], K.MONE)
            elif o == '!':
                x = K.fn_(K.FACT, b)
            else:
                a = st.pop()
                if o == '+':
                    x = K.add_([a, b])
                elif o == '-':
                    x = K.add_([a, K.add_([b], K.MONE)])
                elif o == '*':
                    x = K.mul_(K.ONE, [(a, K.ONE), (b, K.ONE)])
                elif o == '/':
                    x = K.mul_(K.ONE, [(a, K.ONE), (b, K.MONE)])
                elif o == '^':
                    x = K.mul_(K.ONE, [(a, b)])
                else:
                    x = K.rel_(RELOPS[o], a, b)
        elif k == 'F':
            n = it[2]
            a = st[len(st) - n:]
            del st[len(st) - n:]
            f = it[1] if n == 1 else ''
            op = ONEARG.get(f)
            if op is not None:
                x = K.fn_(op, a[0])
            elif f == 'sqrt':
                x = K.mul_(K.ONE, [(a[0], K.HALF)])
            elif f == 'exp':
                x = K.mul_(K.ONE, [(K.E, a[0])])
            elif f == 'log':
                x = K.mul_(K.ONE, [(K.fn_(K.LN, a[0]), K.ONE), (K.LN10, K.MONE)])
            else:
                x = K.mk((K.CALL, K.sym(it[1])) + tuple(a))
        elif k == 'L':
            n = it[1]
            x = K.mk((K.LST,) + tuple(st[len(st) - n:]))
            del st[len(st) - n:]
        else:
            continue                    # 'P': a group
        st.append(x)
    return st[-1]


def fnb(f, a, deg):                                             #@L 4
    """The node of the function call f(a[0], ...) for g_eval (DESIGN 7.8), or 0 if f is not a
    builder function. log(u) = ln(u)/ln(10), log(u,b) = ln(u)/ln(b), exp(u) = e^u,
    sqrt(u) = u^(1/2), surd(u,n) = u^(1/n), O(u) = BIGO(u), asec(u) = acos(1/u) (acsc, acot
    likewise), asinh/acosh/atanh by their logarithms. deg (6.5): a trig argument u becomes
    u*pi/180, term by term over a sum, and an inverse-trig result is multiplied by 180/pi."""
    op = ONEARG.get(f)
    g = INVAUX.get(f)
    if op is None and g is None and f not in FARGS:
        return 0
    r = FARGS.get(f, (1, 1))
    if len(a) < r[0] or len(a) > r[1]:
        raise K.CasError(M_ARGS)
    u = a[0]
    if g is not None:
        op = g
        u = K.mul_(K.ONE, [(u, K.MONE)])
    if op is not None:
        if deg and K.SIN <= op <= K.COT:
            t = K.N[u]
            if t[0] == K.ADD:
                lst = [K.mul_(K.nmul(K.N[t[1]], D180), [(K.PI, K.ONE)])]
                for j in range(2, len(t), 2):
                    lst.append(K.mul_(K.nmul(K.N[t[j + 1]], D180),
                                      [(t[j], K.ONE), (K.PI, K.ONE)]))
                u = K.add_(lst)
            else:
                u = K.mul_(D180, [(u, K.ONE), (K.PI, K.ONE)])
        r = K.fn_(op, u)
        if deg and K.ASIN <= op <= K.ATAN:
            r = K.mul_(R180, [(r, K.ONE), (K.PI, K.MONE)])
        return r
    if f == 'O':
        K.chk(u)
        return K.mk((K.BIGO, u))
    k = K.ONE                           # the result is k * prod(ps)
    if f == 'sqrt':
        ps = [(u, K.HALF)]
    elif f == 'exp':
        ps = [(K.E, u)]
    elif f == 'log' or f == 'log10':
        r = K.LN10 if len(a) == 1 else K.fn_(K.LN, a[1])
        ps = [(K.fn_(K.LN, u), K.ONE), (r, K.MONE)]
    elif f == 'surd':
        ps = [(u, K.mul_(K.ONE, [(a[1], K.MONE)]))]
    elif f == 'atanh':                  # ln((1+u)/(1-u))/2
        r = K.mul_(K.ONE, [(K.add_([K.ONE, u]), K.ONE), (K.add_([K.ONE, K.neg_(u)]), K.MONE)])
        k = K.HALF
        ps = [(K.fn_(K.LN, r), K.ONE)]
    else:                               # ln(u+sqrt(u^2+-1))
        r = K.add_([K.mul_(K.ONE, [(u, K.TWO)]), K.ONE if f == 'asinh' else K.MONE])
        return K.fn_(K.LN, K.add_([u, K.mul_(K.ONE, [(r, K.HALF)])]))
    return K.mul_(k, ps)


def issent(x):                                                  #@L 7
    """True for a result sentinel (DESIGN 10.5): TRUE, FALSE, DNE, DIVG, HOLD."""
    return x == K.TRUE or x == K.FALSE or K.DNE <= K.N[x][0] <= K.HOLD


def approx(e):                                                  #@L 3
    """giac evalf (DESIGN 6.3): every constant subexpression of e (numbers, pi, e, and sums,
    products and functions of them) becomes a FLT, through A.nprog/A.nrun. Exact stay: the
    real rational exponent of a non-constant base (x^2), a NUM or e base under a non-constant
    exponent (2^x, e^x), the coefficients 1 and -1, a zero constant term, the sentinels, and a
    constant that does not evaluate (Undefined, overflow). So 1/2+x -> 0.5+x, sqrt(2)*x ->
    1.41421356237*x, x^2/3 -> 0.333333333333*x^2, 1/3 -> 0.333333333333."""
    N = K.N
    ev = {}                             # id -> a constant that nrun can evaluate
    nw = {}                             # id -> its image, for the other ids
    fv = {}                             # constant id -> its FLT (or itself)
    for n in A.postorder(e):
        t = N[n]
        op = t[0]
        if op < K.COMP:
            c = op <= K.FLT or n == K.PI or n == K.E
            nw[n] = n
        else:
            c = op == K.ADD or op == K.MUL or K.FN0 <= op <= K.FACT
            j = 1
            while c and j < len(t):
                c = ev[t[j]]
                j += 1
        ev[n] = c
        if n != e and (c or op < K.COMP):
            continue                    # a leaf, or a constant that its parent converts
        if op < K.COMP and not c:
            break
        todo = []
        cn = K.ONE
        if c:
            todo.append(n)
        elif op == K.MUL:
            cp = []
            for j in range(2, len(t), 2):
                b = t[j]
                x = t[j + 1]
                if ev[b] and ev[x]:
                    cp.append((b, x))
                    continue
                if ev[x] and not (N[x][0] == K.NUM and not N[x][2]):
                    todo.append(x)
                if ev[b] and not ev[x] and N[b][0] != K.NUM and b != K.E:
                    todo.append(b)
            cn = K.mul_(t[1], cp) if cp else t[1]
            if cn != K.ONE and cn != K.MONE:
                todo.append(cn)
        elif op == K.ADD:
            if t[1] != K.ZERO:
                todo.append(t[1])
            for j in range(2, len(t), 2):
                if ev[t[j]]:
                    todo.append(t[j])
                if t[j + 1] != K.ONE and t[j + 1] != K.MONE:
                    todo.append(t[j + 1])
        elif op < K.DNE or op > K.HOLD:
            for j in range(1, len(t)):
                if ev[t[j]]:
                    todo.append(t[j])
        for x in todo:
            if x not in fv:
                y = x
                if N[x][0] != K.FLT:
                    try:
                        v = A.nrun(A.nprog(x, ()), ())
                        if type(v) is complex:
                            y = K.flt(v.real, v.imag)
                        else:
                            y = K.flt(v)
                    except (ArithmeticError, ValueError, K.CasSoft, K.CasError):
                        y = x
                fv[x] = y
        if c:
            break
        if op == K.ADD:
            lst = [K.ZERO if t[1] == K.ZERO else fv[t[1]]]
            for j in range(2, len(t), 2):
                k = t[j + 1]
                b = fv[t[j]] if ev[t[j]] else nw[t[j]]
                lst.append(K.mul_(k if k == K.ONE or k == K.MONE else fv[k], [(b, K.ONE)]))
            r = K.add_(lst)
        elif op == K.MUL:
            pr = []
            for j in range(2, len(t), 2):
                b = t[j]
                x = t[j + 1]
                if ev[b] and ev[x]:
                    continue
                if not ev[b]:
                    b = nw[b]
                elif N[b][0] != K.NUM and b != K.E:
                    b = fv[b]                   # (a constant base: x is not constant)
                if not ev[x]:
                    x = nw[x]
                elif not (N[x][0] == K.NUM and not N[x][2]):
                    x = fv[x]
                pr.append((b, x))
            cn = fv[cn] if cn in fv else cn
            if N[cn][0] > K.FLT:              # a constant that stayed exact (2^100000)
                pr.append((cn, K.ONE))
                cn = K.ONE
            r = K.mul_(cn, pr)
        elif K.FN0 <= op:
            r = K.fn_(op, nw[t[1]])
        elif K.DNE <= op <= K.HOLD:
            r = n
        else:
            u = [op]
            for j in range(1, len(t)):
                u.append(fv[t[j]] if ev[t[j]] else nw[t[j]])
            if K.EQ <= op <= K.LE:
                r = K.rel_(op, u[1], u[2])
            else:
                r = K.mk(tuple(u))
        nw[n] = r
    return fv[e] if ev[e] else nw[e]


def g_eval(code, ctx):                                          #@L 2
    """Evaluates the RPN of user input (DESIGN 7.8); ctx is [deg, mainvar, approx, inert].
    - numbers: K.num; a float sets ctx[X_APPROX] and is built through exact() (in inert mode
      it stays a FLT);
    - names: CONSTS, else a symbol (theta, left, mid, ... too);
    - operators: the constructors; '-' is add_([a, add_([b], -1)]), neg is add_([a], -1);
      a relation with a sentinel operand is built as it stands (no fold), except that true<b
      after a relation, as in 1<2<b, compares the two numbers; '|' substitutes into
      the value of its left side (A.given; putin did the substitutions without a command);
    - an operator other than a relation on a list: grad.vec, the vector arithmetic;
    - functions: fnb, in the angle mode; approx/evalf: approx() at once;
    - a command (SESS.CMDS, through SESS.ALIAS): r = yield its generator(args, ctx), after
      SESS.need loaded its module; a None result fails g_eval too (bare return). integrate, sum,
      riemann, limit and taylor of a list: grad.g_apply, entry by entry. In inert mode
      a command is CALL(SYM(name), args), like any other unknown call;
    - lists: LST.
    Then the default result path, unless inert: when the last item is a command with
    F_ALWAYSAUTO, or is not one with F_NOAUTO and A.simplify_candidate(r) holds,
    r = yield norm.g_autosimp(r) (a None result keeps r). Last, approx(r) if ctx[X_APPROX]."""
    S = SESS
    deg = ctx[X_DEG]
    inert = ctx[X_INERT]
    st = []
    m = (-1, 0)                         # the last relation: where it is in st, its right side
    for it in code:
        k = it[0]
        if k == 'P':
            continue
        fl = 0
        if k == 'n':
            v = it[1]
            if type(v) is not float:
                x = K.num(v[0], 0, v[1])
            elif inert:
                x = K.flt(v)
            else:
                ctx[X_APPROX] = 1
                x = exact(v)
        elif k == 's':
            x = CONSTS.get(it[1])
            if x is None:
                x = K.sym(it[1])
        elif k == 'o':
            o = it[1]
            if o == "'":
                raise K.CasError(M_PRIME)
            b = st.pop()
            a = b if o == 'neg' or o == '!' else st.pop()
            if not inert and S and o not in RELOPS and o != '|' and (
                    K.LST in (K.N[a][0], K.N[b][0])):
                x = S.need('grad').vec(o, a, b)                         #@calls 3
            elif o == 'neg':
                x = K.add_([b], K.MONE)
            elif o == '!':
                x = K.fn_(K.FACT, b)
            else:
                if o == '+':
                    x = K.add_([a, b])
                elif o == '-':
                    x = K.add_([a, K.add_([b], K.MONE)])
                elif o == '*':
                    x = K.mul_(K.ONE, [(a, K.ONE), (b, K.ONE)])
                elif o == '/':
                    x = K.mul_(K.ONE, [(a, K.ONE), (b, K.MONE)])
                elif o == '^':
                    x = K.mul_(K.ONE, [(a, b)])
                elif o == ' or ':           # a flat call: the solutions of an inequality
                    u = K.N[a]
                    x = A.given(K.mk((K.LST, K.mk((u if u[0] == K.CALL and K.N[u[1]][1] == o else
                                                   (K.CALL, K.sym(o), a)) + (b,)))))
                elif o == '|':
                    r, m = A.given(a, b, S.CMDS), (-1, 0)
                    x = A.given(A.subst(r[0], r[1], r[2]))
                else:
                    r = RELOPS.get(o)
                    if r is None:
                        raise K.CasError(M_ASSIGN)          # => or := inside an expression
                    if m[0] == len(st) and r >= K.LT and a in (K.TRUE, K.FALSE):
                        x = a if a == K.FALSE else K.rel_(r, m[1], b)   # 1<2<3: 1<2 and 2<3
                    elif issent(a) or issent(b):
                        if r >= K.GT:
                            a, b = b, a
                            r -= K.GT - K.LT
                        x = K.mk((r, a, b))
                    else:
                        x = K.rel_(r, a, b)
                    m = (len(st), b)
        elif k == 'F':
            f, n = it[1:3]
            a = st[len(st) - n:]
            del st[len(st) - n:]
            m = m if m[0] < len(st) else (-1, 0)
            x = fnb(f, a, deg)
            if not x:
                nm = f
                ent = None
                if S is not None:
                    nm = S.ALIAS.get(f, f)
                    ent = S.CMDS.get(nm)
                if inert:
                    ent = None
                elif nm == 'approx' or nm == 'evalf':
                    if n != 1:
                        raise K.CasError(M_ARGS)
                    x = approx(a[0])
                    fl = F_NOAUTO
                elif nm == 'purge':
                    raise K.CasError(M_PURGE)
                if x:
                    pass
                elif ent is not None:
                    if n < ent[2] or n > ent[3]:
                        raise K.CasError(M_ARGS)
                    if K.N[a[0]][0] == K.LST and ent[0] in ('int', 'lim', 'sum', 'ser'):
                        M = S.need('grad')                              #@calls 3
                        x = yield M.g_apply(it, a, ctx)                  #@calls 2
                    elif nm == 'integrate' and n == 4 and ent[1] == 'g_integrate':
                        # The primitive first, with the search as its only code: CASDEF
                        # loads after the strategies leave (docs/notes/FASTBOOT.md).
                        M = S.need('int')                               #@calls 3
                        x = yield M.g_prim(tuple(a))                    #@calls 2
                        M = None
                        S.drop(('int', 'int2b', 'int2', 'int3', 'int3b', 'fact'))   #@calls 3
                        M = S.need('def')                               #@calls 3
                        x = yield M.g_defint(tuple(a), x)               #@calls 2
                    else:
                        M = S.need(ent[0])                              #@calls 3
                        x = yield getattr(M, ent[1])(tuple(a), ctx)     #@calls 2
                    if x is None:
                        return
                    fl = ent[4]
                elif S is not None and not inert and ' ' + f + ':' in EV:
                    M = S.need('real')                                  #@calls 3
                    x = yield M.g_fun(f, tuple(a), ctx)                 #@calls 2
                    if x is None:
                        return
                else:
                    x = K.mk((K.CALL, K.sym(nm)) + tuple(a))
        elif k == 'L':
            n = it[1]
            x = K.mk((K.LST,) + tuple(st[len(st) - n:]))
            del st[len(st) - n:]
        elif not k:
            x = it[1]                   # an argument from grad.g_apply
        else:
            raise K.CasError(M_SYNTAX)
        st.append(x)
    if len(st) != 1:
        raise K.CasError(M_SYNTAX)
    r = st[0]
    if not inert and S is not None and (
            fl & F_ALWAYSAUTO or not fl & F_NOAUTO and A.simplify_candidate(r)):
        M = S.need('norm')                                              #@calls 3
        x = yield M.g_autosimp(r)                                       #@calls 2
        if x is not None:
            r = x
    if ctx[X_APPROX] and not inert:
        r = approx(r)
    yield r
