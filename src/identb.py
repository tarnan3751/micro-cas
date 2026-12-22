#@L 2
# CVIDENT part b: code that few commands reach, kept out of the algebra pack (norm): one-level
# denesting (DESIGN 6.2, alg 2.2) and implicit differentiation (11.3).
import node as K
import alg as A
import run as R


def isq(n):                                                     #@L 7
    # the integer square root of n >= 0 (Newton from above)
    if n < 2:
        return n
    r = 1 << (2 * len('%x' % n))
    while True:
        s = (r + n // r) // 2
        if s >= r:
            return r
        r = s


def denest(e):                                                  #@L 3
    # e with every power sqrt(p+q*sqrt(r))^k (k odd; p > 0 and q rational, r an integer)
    # denested when p^2-q^2*r = s^2 with s rational (alg 2.2, giac is_sqrtxy):
    # sqrt(p+q*sqrt(r)) = sqrt((p+s)/2)+sign(q)*sqrt((p-s)/2). The rest is rebuilt unchanged.
    N = K.N
    new = {}
    for n in A.postorder(e):
        m = A.rebuild(n, new)
        t = N[m]
        if t[0] == K.MUL:
            ps = []
            ch = 0
            for j in range(2, len(t), 2):
                b = N[t[j]]
                k = N[t[j + 1]]
                if k[0] == K.NUM and not k[2] and k[3] == 2 and b[0] == K.ADD and len(b) == 4:
                    p = N[b[1]]
                    q = N[b[3]]
                    w = N[b[2]]
                    if p[0] == K.NUM and not p[2] and p[1] > 0 and q[0] == K.NUM and \
                            not q[2] and w[0] == K.MUL and len(w) == 4 and w[1] == K.ONE and \
                            w[3] == K.HALF and N[w[2]][0] == K.NUM:
                        v = p[3] * q[3]                 # p = a/v, q*sqrt(r) = sqrt(c)/v
                        a = p[1] * q[3]
                        c = q[1] * q[1] * N[w[2]][1] * p[3] * p[3]
                        u = a * a - c
                        s = isq(u) if u > 0 else -1
                        if s >= 0 and s * s == u:
                            r = K.add_([K.mul_(K.ONE, [(K.num(a + s, 0, 2 * v), K.HALF)]),
                                        K.mul_(K.ONE if q[1] > 0 else K.MONE,
                                               [(K.num(a - s, 0, 2 * v), K.HALF)])])
                            ps.append((r, K.num(k[1])))
                            ch = 1
                            continue
                ps.append((t[j], t[j + 1]))
            if ch:
                m = K.mul_(t[1], ps)
        if m != n:
            new[n] = m
    return new.get(e, e)


def dep(args, x, xs):                                           #@L 3
    # Implicit differentiation, diff(l=r, x, [y], [n]): the dependent variable y and the
    # order. Not named: the only other variable of the equation, else y.
    y = None
    j = 2
    if len(args) > 2 and K.N[args[2]][0] == K.SYM:
        y = args[2]
        j = 3
    n = K.N[args[j]] if len(args) > j else K.N[K.ONE]
    if len(args) > j + 1 or n[0] != K.NUM or n[2] or n[3] != 1 or not 1 <= n[1] <= R.MODS['diff'].MAXORDER or y == x or K.N[x][0] != K.SYM:
        raise K.CasError(R.MODS['diff'].M_ARG)
    if y is None:
        o = list(xs)
        if x in o:
            o.remove(x)
        y = o[0] if len(o) == 1 else K.sym('y')
        if y not in o:
            raise K.CasError('Which variable? diff(eq,x,y)')
    return y, n[1]


def g_imp(e, x, y, n):                                          #@L 2
    # dy/dx of l=r with F = l-r: -F_x/F_y, the partial derivatives with the other variable
    # held. A higher order is d/dx of the last one along the curve, e_x + e_y*(dy/dx).
    # F_y = 0: y is no function of x there (x^2=4), no derivative.
    t = K.N[e]
    e = K.add_([t[1], K.neg_(t[2])])
    for j in range(n):
        fx = yield R.MODS['diff'].g_deriv(e, x)
        fy = yield R.MODS['diff'].g_deriv(e, y)
        if j:
            e = K.add_([fx, K.mul_(K.ONE, [(fy, K.ONE), (r, K.ONE)])])
        elif (yield R.MODS['normb'].g_iszero(fy)) == 2:
            raise K.CasError(R.MODS['diff'].M_ARG)
        else:
            e = K.mul_(K.MONE, [(fx, K.ONE), (fy, K.MONE)])
        if j + 1 < n:
            s = yield R.MODS['norm'].g_autosimp(e)
            if s is not None:
                e = s
        if not j:
            r = e
    yield e
