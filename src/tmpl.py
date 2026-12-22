"""CVTMPL: templates and rules as compact codes (DESIGN 7.8, 9.4).

A code is bytes, one per item of the RPN of a template or rule string. build/preparse.py writes
every such string of the tables in this form, so no computation loads the lexer (parse.lex and
parse.rpn leave with the input pack); on the desktop post does it at the call.
"""
import node as K
import parse as P

FN1 = 97                            # 'a' + op - FN0: a function of one argument
C_SQRT = 115
C_LST = 114                         # + n: a list of n items (2 to 4)
C_SOFT = 126                        # the '~' of a guard (rules.guard_ok): no item
CSLOT = 65                          # 'A' + slot: a rule letter; after the slots, pi and e
C_PI = 80
C_E = 81
C_REL = 58                          # EQ, NE, LT, LE, then GT and GE
C_NEG = 44
POSTED = {}                         # desktop: string -> compact code


def post(s):                                                    #@L 5
    """The compact code of a template, or of a guard with or without its '~'. Desktop only: the
    build puts the code itself in the place of each call (manifest DESKTOP)."""
    c = POSTED.get(s)
    if c is not None:
        return c
    out = []
    if s[0] == '~':
        out.append(C_SOFT)
    for it in P.rpn(P.lex(s.lstrip('~'))):
        k = it[0]
        v = it[1]
        c = 0
        if k == 'P':
            continue
        if k == 'n':
            if type(v) is tuple:        # a number above 9 as digits, times 9, plus a digit, ...
                n = v[0]
                w = []
                while n > 9:
                    w = [57, 42, 48 + n % 9, 43] + w
                    n //= 9
                out += [48 + n] + w
                continue
        elif k == 's':
            c = {'pi': C_PI, 'e': C_E}.get(v, 0)
            if v in P.WSLOT:
                c = CSLOT + P.WSLOT[v][0]
        elif k == 'L':
            if 2 <= v <= 4:
                c = C_LST + v
        elif k == 'F':
            if it[2] == 1:
                c = C_SQRT if v == 'sqrt' else FN1 + P.ONEARG[v] - K.FN0
        elif v in P.RELOPS:
            c = P.RELOPS[v]
            c += C_REL - K.EQ if c <= K.LE else C_REL + 4 - K.GT
        else:
            c = C_NEG if v == 'neg' else 46 if v == '^' else ord(v) if v in '*/+-' else 0
        if not c:
            raise ValueError('no compact code for %r in %r' % (v, s))
        out.append(c)
    c = POSTED[s] = bytes(out)
    return c


def fill(code, env):                                            #@L 4
    """P.inst for a compact code (post): the same constructors in the same order, so the same
    nodes. env None: pattern mode, else the slot list whose ids replace the rule letters."""
    st = []
    for c in code:
        if c > 96:
            if c == C_SOFT:
                continue
            if c > C_SQRT:
                x = K.mk((K.LST,) + tuple(st[C_LST - c:]))
                del st[C_LST - c:]
            elif c == C_SQRT:
                x = K.mul_(K.ONE, [(st.pop(), K.HALF)])
            else:
                x = K.fn_(c + (K.FN0 - FN1), st.pop())
        elif c > 64:
            c -= CSLOT
            if c > P.NSLOT - 1:
                x = K.E if c > P.NSLOT else K.PI
            elif env is None:
                x = K.mk((K.WILD, c, b'\0\0\0\1\1\1\1\2\2\3\4\5\6\0\0'[c]))
            else:
                x = env[c]
                if not x:
                    raise K.CasError('Unbound rule letter')
        elif c > 47 and c < 58:
            x = K.num(c - 48)
        else:
            b = st.pop()
            if c == C_NEG:
                x = K.add_([b], K.MONE)
            else:
                a = st.pop()
                if c == 43:
                    x = K.add_([a, b])
                elif c == 45:
                    x = K.add_([a, K.add_([b], K.MONE)])
                elif c < 48:            # * / ^
                    x = K.mul_(K.ONE, [(a, b)] if c == 46 else
                               [(a, K.ONE), (b, K.ONE if c == 42 else K.MONE)])
                else:
                    x = K.rel_(c + (K.EQ - C_REL if c < C_REL + 4 else K.GT - C_REL - 4), a, b)
        st.append(x)
    return st[-1]


def answer(e):                                                  #@L 4
    """The RPN of the value in the single answer (x=3) of the history entry e, or None: made by run.last for the check of
    sexp.g_solve, while the lexer is loaded."""
    s = e[5][0][1] if e[5] else e[1]
    s = s[s.find('=') + 1:]
    try:
        return None if ',' in s or '=' in s else P.rpn(P.lex(s))
    except K.CasError:
        return None
