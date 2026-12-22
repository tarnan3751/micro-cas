#@L 3
# CVRULE: the rule-set compiler and cache, guards, the matcher's wildcard check (DESIGN
# 9.2-9.6) and the ln split of the zero test (8.6): part a of the CVRULE family; the matcher is
# part b, reached as R.MODS['rulesb'] (4.3); the rewriter lives with the identities (ident).
# Compiled sets live in K.RULECACHE, which K.keep treats as roots and K.reset clears with the
# command.
import node as K
import alg as A
import parse as P
import tmpl as TP
import run as R

VIEW = -1           # the bucket of view-aware rules (ADD, MUL or wildcard heads, 9.4)
NEAR = 2            # guard_ok: a constant difference too close to 0 to decide numerically
MAXALT = 6          # bindings a rule tries when its guard fails (3 pairs: 3*2 orders)
WHERE = {'itab': 'itab'}    # rule set name -> module key; any other set lives in ident
SA = 3              # the slots A, B, C that the binders L and Q write (parse.WSLOT)


def rset(name):                                                 #@L 3
    # The compiled rule set name (9.4): {head op: ((pattern id, rhs, guard), ...)} with the
    # bucket VIEW, cached in K.RULECACHE[name]. The strings are the tuple NAME (upper case)
    # of the set's module: (lhs, rhs, guard, ...), after a measure tuple for identity sets.
    # An ADD-, MUL- or wildcard-headed rule goes into every bucket; a new head's bucket
    # starts with the VIEW rules before it, so every bucket is in file order.
    rs = K.RULECACHE.get(name)
    if rs is not None:
        return rs
    data = getattr(R.MODS[WHERE.get(name, 'ident')], name.upper())
    m = K.NN
    rs = {VIEW: []}
    al = []
    j = 1 if type(data[0]) is tuple else 0
    while j < len(data):
        p = TP.fill(TP.post(data[j]), None)
        r = [p, data[j + 1], data[j + 2]]
        al.append(r)
        h = K.N[p][0]
        if h == K.ADD or h == K.MUL or h == K.WILD:
            for b in rs:                                        #@unordered-ok
                rs[b].append(r)
        else:
            if h not in rs:
                rs[h] = list(rs[VIEW])
            rs[h].append(r)
        j += 3
    for b in rs:                                                #@unordered-ok
        rs[b] = tuple(rs[b])
    rs[-2] = al
    K.RULECACHE[name] = rs
    K.keep(m, None)                     # drop the build garbage; the patterns are remapped
    return rs


def guard_ok(guard, env):                                       #@L 3
    # Decide a guard (9.2): '' holds; otherwise one relation or a comma list of relations
    # that must all hold, instantiated with env. A relation folds to true/false, or its
    # constant difference is decided numerically; a difference with free symbols fails, or
    # holds after a leading '~' (the branch policy, 8.3: symbolic inputs are real only where
    # the relation holds). Returns 1, 0 or (NEAR, op, d) for one constant difference d that
    # is near 0, for the calling generator to settle exactly.
    if not guard:
        return 1
    guard = TP.post(guard)
    soft = guard[0] == TP.C_SOFT
    try:
        g = TP.fill(guard, env)
    except K.CasSoft:
        return 0
    t = K.N[g]
    rel = t[1:] if t[0] == K.LST else (g,)
    near = None
    for r in rel:
        if r == K.TRUE:
            continue
        t = K.N[r]
        op = t[0]
        if op < K.EQ or op > K.LE:
            return 0
        d = K.add_([t[1], K.neg_(t[2])])
        if K.V[d]:
            if soft:
                continue
            return 0
        try:
            p = A.nprog(d, ())
            v = [0.0] * len(p)
            w = [0.0] * len(p)
            u = A.nrun(p, (), v)
            w = A.ntol(p, v, w)
        except K.CasSoft:
            return 0
        if w < 0 or type(u) is complex:
            return 0
        if u > w or u < -w:
            if op == K.EQ or (op != K.NE and u > 0):
                return 0
        elif near is None:
            near = (NEAR, op, d)
        else:
            return 0
    return near or 1


def check(c, s, env, x, trail):                                 #@L 4
    # does s satisfy the wildcard constraint c (P.W_*, 9.2)? FREE without a focus variable
    # means constant. LIN and QUAD also bind A, B (and C), on the trail so that backtracking
    # undoes them; a binder whose leading coefficient is 0 fails.
    t = K.N[s]
    if c == P.W_NUMB or c == P.W_INT:
        return t[0] == K.NUM and (c == P.W_NUMB or (not t[2] and t[3] == 1))
    if c == P.W_FREE:
        return K.free_of(s, x) if x else not K.V[s]
    if c != P.W_LIN and c != P.W_QUAD:
        return True                                             # ANY, REST
    r = None
    if x:
        r = A.linear(s, x) if c == P.W_LIN else A.quadratic(s, x)
    if r is None or r[0] == K.ZERO:
        return False
    for j in range(len(r)):
        v = env[SA + j]
        if not v:
            env[SA + j] = r[j]
            trail.append(SA + j)
        elif v != r[j]:
            return False
    return True


def lnsplit(e):                                                 #@L 3
    # e with every ln(n), n > 1 an integer with two or more prime factors, written as the sum
    # of a*ln(p) over its factorization (8.6 step 2: ln of a positive rational becomes a sum
    # of logarithms of primes; fn_ already splits quotients and perfect powers)
    N = K.N
    new = {}
    for n in A.postorder(e):
        m = A.rebuild(n, new)
        t = N[m]
        if t[0] == K.LN:
            a = N[t[1]]
            if a[0] == K.NUM and not a[2] and a[3] == 1 and a[1] > 1:
                f = K.ifac(a[1])
                if len(f) > 2:
                    ts = []
                    for j in range(0, len(f), 2):
                        ts.append(K.mul_(K.num(f[j + 1]),
                                         [(K.fn_(K.LN, K.num(f[j])), K.ONE)]))
                    m = K.add_(ts)
        if m != n:
            new[n] = m
    return new.get(e, e)


def hasadd(e):                                                  #@L 6
    # does e hold a sum? identb.denest changes only a root of one, so without a sum its caller
    # leaves that pack in the archive
    for n in A.postorder(e):
        if K.N[n][0] == K.ADD:
            return True
    return False
