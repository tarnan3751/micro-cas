"""Build manifest: the src -> device name map, residency, families and budgets (DESIGN 19.1).

Desktop-only data, read by build/bundle.py, tests/conftest.py (--bundled) and the M0.5 probe
generator. Changing a name here renames the device module; nothing else needs editing:

- ``bundle.py`` rewrites ``import node as K`` to ``import CVNODE as K`` and writes the device
  tables of run.py (``DEV``, ``PARTS``, ``FAMILY``, ``CLOSURE``, ``COST``, ``LINES``,
  ``PEAKB``, ``FRAG``) from this file.
- ``bundle.check_manifest`` checks the names and keeps this file in step with the lint's
  module map (tests/support/lint.py ``ALIASES``/``RESIDENT``) and FRAMELINT's runtime keys.

The numbers are provisional. The M0.5 memory gate sets FACTOR, PEAKB, LAZYMAX and the budgets
(DESIGN 18.7); T1.15 re-measures them on the real T1 bundle.
"""

# The release version (release.json and archive.json 'release'; the About screen in src/menu.py
# repeats it, tests/test_release.py keeps the two equal). Tags are v<VERSION> (docs/HOSTING.md).
VERSION = '1.3.0'

# The entry program (DESIGN 0.6): the RAM launcher CAS (src/casevo.py), which the user runs
# from the Python app; a program runs as ``from CAS import *``. No pack may share its name.
ENTRY = ('casevo', 'CAS')
ENTRY_BUDGET = (52, 2)          # max lines, KB (DESIGN 4.1); + the soft restart (FASTBOOT.md)

# One row per device module. A lazy logical module longer than LAZYMAX lines is written as
# parts (DESIGN 4.3, D17); each part is a row of its own. Device names are CV plus up to 6
# letters or digits (DESIGN 0.6). "max lines" counts minified lines (one logical line each);
# "KB budget" bounds .mpy bytes x FACTOR (the size gate, DESIGN 19.2).
# Per-source ceilings below reflect measured mpy-cross output, not simultaneous RAM.
# build/release.py phases the resident sources and reports the separate heap model.
MODULES = (
    # src         device       class  max lines  KB budget
    ('node',      'CVNODE',    'R',   1300,       30),   # 28 + the giant-power hooks (6.1), gcd-first rationals
    ('nodeb',     'CVNODEB',   'R',   320,        8),
    ('alg',       'CVALG',     'R',   885,       20),   # + given, the substitution checks (CASAX)
    ('parse',     'CVPARSE',   'R',   1425,       39),   # + desolve, bars and putin, the substitutions (CASIN)
    ('tmpl',      'CVTMPL',    'R',   105,       4),    # templates and rules as compact codes
    ('printer',   'CVPRINT',   'R',   905,       22),   # + series in powers of x-a (T1.7.md)
    ('run',       'CVRUN',     'R',   745,       28),   # + the names of other systems in start (CASIN), the loader rows of the new packs, memory-failure recovery (sweep), the steps job, the collection limit
    ('draw',      'CVDRAW',    'R',   1075,      28),   # + the MathPrint layout (MATHPRINT.md 5)
    ('ui',        'CVUI',      'R',   1446,      39),   # + the MathPrint editor and screen (MATHPRINT.md 2-7), the soft restart
    # lazy (L) and lazy UI (U) modules and parts, DESIGN 4.1 and 4.3
    ('rules',     'CVRULE',    'L',   150,       4),
    ('rulesb',    'CVRULEB',   'L',   147,       4),
    ('poly',      'CVPOLY',    'L',   149,       3),
    ('polyb',     'CVPOLYB',   'L',   129,       3),
    ('polyc',     'CVPOLYC',   'L',   138,       3),
    ('norm',      'CVNORM',    'L',   150,       5),
    ('normc',     'CVNORMC',   'L',   175,       5),
    ('normb',     'CVNORMB',   'L',   150,       5),
    ('ident',     'CVIDENT',   'L',   80,        5),   # the identity sets and their rewriter
    ('identb',    'CVIDNTB',   'L',   90,        4),   # denesting, implicit differentiation: were in ident and diff
    ('factor',    'CVFACT',    'L',   145,       4),
    ('factorb',   'CVFACTB',   'L',   141,       3),
    ('factorc',   'CVFACTC',   'L',   139,       3),
    ('factord',   'CVFACTD',   'L',   148,       4),
    ('solve',     'CVSOLVE',   'L',   158,       5),   # + one logarithm in an answer (solvee.onelog)
    ('solveb',    'CVSOLVEB',  'L',   200,       6),   # + several logarithms or angles (integ2d.combine), Sturm's count
    ('solved',    'CVSOLVED',  'L',   173,       5),   # + the wide numeric search (nsolve far)
    ('solvee',    'CVSOLVEE',  'L',   176,       7),   # + onelog
    ('system',    'CVSYS',     'L',   150,       5),   # systems (was solvec): a pack of their own
    ('ineq',      'CVINEQ',    'L',   175,       5),   # inequalities
    ('ineqb',     'CVINEQB',   'L',   110,       4),   # + the typed domain
    ('forms',     'CVFORM',    'L',   75,        3),   # + the primality proof (isprime)
    ('diff',      'CVDIFF',    'L',   165,       6),   # + implicit differentiation (dep, g_imp)
    ('grad',      'CVGRAD',    'L',   150,       5),   # vectors: list arithmetic, dot, cross, norm, grad, div, curl
    ('series',    'CVSER',     'L',   134,       4),
    ('seriesb',   'CVSERB',    'L',   139,       5),
    ('limit',     'CVLIM',     'L',   140,       5),
    ('limitb',    'CVLIMB',    'L',   150,       5),
    ('growth',    'CVGROW',    'L',   150,       5),   # was limitc: a pack of its own
    ('integ',     'CVINT',     'L',   170,       6),   # + the strategy preconditions (fits), 1/cos (recip)
    ('itab',      'CVITAB',    'L',   2,         2),
    ('integ2',    'CVINT2',    'L',   150,       5),
    ('integ2b',   'CVINT2B',   'L',   134,       5),
    ('integ2c',   'CVINT2C',   'L',   45,        3),   # x^4+p*x^2+q over R
    ('integ2d',   'CVINT2D',   'L',   180,       8),   # closed forms: whole, combine
    ('integ3',    'CVINT3',    'L',   145,       5),
    ('integ3b',   'CVINT3B',   'L',   110,       5),   # + hyperbolic functions, the changes of integ3c
    ('integ3c',   'CVINT3C',   'L',   150,       6),   # changes of variable: t = root, x^n, e^(a*x), ln(x), 1/x
    ('defint',    'CVDEF',     'L',   155,       5),   # + closed forms without a primitive (integ2d.whole)
    ('defintb',   'CVDEFB',    'L',   150,       6),
    ('defintc',   'CVDEFC',    'L',   130,       5),
    ('defintd',   'CVDEFD',    'L',   190,       5),
    ('sums',      'CVSUM',     'L',   139,       5),
    ('sumsb',     'CVSUMB',    'L',   94,        3),
    ('sumsc',     'CVSUMC',    'L',   108,       4),
    ('ode',       'CVODE',     'L',   195,       6),   # + the function and the variable of the line, decimals
    ('odeb',      'CVODEB',    'L',   155,       5),
    ('odec',      'CVODEC',    'L',   134,       6),
    ('ode2',      'CVODE2',    'L',   200,       7),   # + g_solution, the parameter of a second condition
    ('ode2b',     'CVODE2B',   'L',   175,       7),   # explicit solutions
    ('ode2c',     'CVODE2C',   'L',   160,       6),   # + g_at, the start of the solution
    ('number',    'CVNUM',     'L',   140,       6),   # gcd ... arg (notes/EVERYDAY.md)
    ('numberb',   'CVNUMB',    'L',   130,       5),
    ('sdiff',     'CVSDIFF',   'L',   155,       6),   # step-by-step working (notes/STEPS.md)
    ('tangent',   'CVTAN',     'L',   195,       7),   # tangent, csquare, quo, rem (notes/T2.md)
    ('sint',      'CVSINT',    'L',   200,       10),   # + a numeric value (one test)
    ('sintb',     'CVSINTB',   'L',   200,       10),
    ('sintc',     'CVSINTC',   'L',   200,       10),
    ('sintd',     'CVSINTD',   'L',   130,       5),   # F(b)-F(a); partial-fraction unknowns; changed bounds, a numeric value
    ('salg',      'CVSALG',    'L',   190,       7),   # + decimal input
    ('sexp',      'CVSEXP',    'L',   150,       6),   # equations with exponentials and logarithms
    ('slim',      'CVSLIM',    'L',   190,       8),   # limits
    ('sode',      'CVSODE',    'L',   200,       9),   # differential equations
    ('sodeb',     'CVSODEB',   'L',   130,       7),
    ('sodec',     'CVSODEC',   'L',   190,       8),
    ('stepview',  'CVSVIEW',   'U',   120,       4),   # the steps screen
    ('menu',      'CVMENU',    'U',   170,       7),
    ('menub',     'CVMENUB',   'U',   80,        3),
    ('catalog',   'CVCAT',     'U',   150,       10),   # + the everyday functions
    ('catalogb',  'CVCATB',    'U',   150,       4),
)

# Runtime keys (R.need, R.MODS, DEPS, STRATS, CMDS) -> src module, where they differ from the
# src name (DESIGN 4.3, 15.1). Must equal tests/support/framelint.py KEYS.
KEYS = {
    'fact': 'factor', 'factb': 'factorb', 'factc': 'factorc', 'factd': 'factord',
    'ser': 'series', 'serb': 'seriesb',
    'lim': 'limit', 'limb': 'limitb', 'int': 'integ',
    'int2': 'integ2', 'int2b': 'integ2b', 'int2c': 'integ2c', 'int2d': 'integ2d', 'int3': 'integ3', 'int3b': 'integ3b', 'int3c': 'integ3c',
    'def': 'defint', 'defb': 'defintb', 'defc': 'defintc', 'defd': 'defintd', 'sum': 'sums', 'sumb': 'sumsb', 'sumc': 'sumsc',
    'form': 'forms', 'cat': 'catalog', 'catb': 'catalogb',
    'stepv': 'stepview', 'range': 'ineqb', 'real': 'number', 'imag': 'numberb', 'exp': 'sexp', 'inf': 'slim',
    'desolve': 'sode', 'join': 'sodeb', 'split': 'sodec',
}

# Families of parts (runtime keys; DESIGN 4.3, 15.1, docs/notes/FASTBOOT.md). need() loads and
# evicts a family as a unit; the first part is the family key. On the calculator every family is
# exactly one pack (PACKS below), so a family costs one archive import. A lazy module in no tuple
# here is a one-part family.
PARTS = {
    'norm': ('norm', 'normb', 'normc', 'poly', 'polyb', 'polyc', 'rules', 'rulesb', 'diff'),
    'ident': ('ident', 'identb'),   # the identity rewriter: need('ident') where a rule may fire
    'fact': ('fact', 'factb', 'factc', 'factd', 'form'),
    'solve': ('solve', 'solveb', 'solved', 'solvee'),
    'ineq': ('ineq', 'range'),
    'int': ('int', 'itab'),   # strategies load one at a time (integ.EXTRA: need, then drop)
    'int3b': ('int3b', 'int3c'),
    'lim': ('lim', 'limb', 'ser', 'serb'),
    'def': ('def', 'defb', 'defc', 'defd'),
    'sum': ('sum', 'sumb', 'sumc'),
    'ode': ('ode', 'odeb', 'odec'),
    'ode2': ('ode2', 'ode2b', 'ode2c'),     # after the integration: conditions, the explicit form
    'real': ('real', 'imag'),       # keys that are names already (notes/EVERYDAY.md)
    'sdiff': ('sdiff', 'tangent'),      # the classroom commands need no pack of their own
    'desolve': ('desolve', 'join', 'split'),    # keys that are names already
    'menu': ('menu', 'menub', 'cat'),
}

# part key -> family key, for every part that is not its family's first (need's FAMILY.get).
# Must agree with PARTS (checked).
FAMILY = {}
for _f in PARTS:
    for _p in PARTS[_f][1:]:
        FAMILY[_p] = _f
del _f, _p

# Compiled archive libraries (docs/notes/FASTBOOT.md, build/packs.py). Each row: device name,
# members, kind. A member is a src module (its home pack, load order) or 'module.function' (a
# function placed away from its home). 'ui' loads at boot; 'core' loads with the engine and
# stays resident; 'family' packs hold exactly the parts of one family (PARTS) and are loaded and
# evicted by run.need; 'soft' packs hold no state and are evicted only when memory runs short;
# 'view' packs are soft packs that only a running computation may unload; 'aux' packs hold
# computation code that never reaches the loader and gives way last.
# A pack must compile to at most PACKMAX bytes of bytecode (one TI variable).
PACKS = (
    ('CASUI', ('draw', 'ui'), 'ui'),
    ('CASK1', ('node', 'alg'), 'core'),
    ('CASK2', ('parse', 'tmpl', 'run'), 'core'),
    # Soft packs stay cached but give way when a computation needs memory (one reload later).
    # Their largest functions come first: each is one block, and free memory is least cut up then.
    ('CASIN', ('run.start', 'run.last', 'run.spell', 'parse.ti_rewrite', 'parse.expand_names', 'parse.putin',
               'parse.ti_implicit', 'parse.fnpre', 'parse.fnin', 'parse.mclose', 'parse.cutname',
               'parse.scan', 'parse.untok', 'parse.tokens', 'parse.hides', 'parse.bars',
               'parse.desolve', 'parse.lex', 'parse.rpn', 'parse.classify', 'parse.iscall',
               'parse.numval', 'tmpl.answer', 'run.okname'), 'soft'),
    ('CASPR', ('printer',), 'soft'),
    # Computation helpers that never reach the loader (alg imports only node): loaded on first
    # use, and the last code to give way when a family needs memory.
    ('CASAX', ('alg.cpow', 'alg.cval', 'alg.degree', 'alg.linear', 'alg.nev', 'alg.nlog', 'alg.nprobe',
               'alg.nprog', 'alg.nrun', 'alg.ntol', 'alg.pco', 'alg.quadratic', 'alg.rebuild',
               'alg.size', 'alg.split_const', 'alg.subst', 'alg.given',
               # the decimals of numeric roots: in CASIN, they loaded the parser in mid-solve
               # a decimal input needs exact, then approx for its result
               'parse.approx', 'parse.exact'), 'aux'),
    # Powers too large to fold (DESIGN 5.3, 6.1): node calls it only for a giant power, or once
    # a command has built one (K.HUGE), so a session without one never loads it.
    ('CASBIG', ('nodeb',), 'aux'),
    # The function tables of the numeric evaluator and the float and complex functions only they
    # name: nrun (CASAX) reads FNUM or FCPX for a function of x, so a numeric check of a
    # polynomial, a derivative or arithmetic never loads them. Out of CASK1, where they were
    # 5.2 KB of every session. (cexp and clog in CASK1 would save two permanent names, but
    # the ui_steps break-even then rose from 160,720 to 164,816 B on the meter.)
    ('CASNF', ('alg.fsec', 'alg.fcsc', 'alg.fcot', 'alg.fsinh', 'alg.fcosh', 'alg.ftanh',
               'alg.fsign', 'alg.ffloor', 'alg.fceil', 'alg.ffact', 'alg.LANCZ', 'alg.cexp',
               'alg.clog', 'alg.csqrt', 'alg.csin', 'alg.ccos', 'alg.csinh', 'alg.ccosh',
               'alg.ctan', 'alg.ctanh', 'alg.csec', 'alg.ccsc', 'alg.ccot', 'alg.casin',
               'alg.cacos', 'alg.catan', 'alg.cbad', 'alg.FNUM', 'alg.FCPX'), 'aux'),
    # The interactive UI: keys, screens and 2D layout. A 'view' pack is unloaded only while a
    # computation runs (run.go), since menus load families from inside key(). busy, status,
    # panic and the drawing primitives stay in CASUI for use during and after a computation.
    ('CASUX', ('ui.redraw', 'ui.key', 'ui.show', 'ui.boot',
               'ui.argpos', 'ui.arghelp', 'ui.ARGPH', 'draw.ARGS', 'ui.empty_slot', 'ui.wrapped', 'draw.leaf', 'draw.row',
               'draw.frame', 'draw.large', 'draw.tree', 'draw.measure', 'draw.place',
               'draw.layout', 'draw.render', 'draw.glyph', 'ui.PLAIN', 'ui.SECOND', 'ui.ALPHA', 'ui.kmap',
               'ui.ALIAS', 'ui.tmpl', 'ui.TN',
               # the F-key row and its 2nd layer (docs/notes/MATHPRINT.md 0.13)
               'ui.tabs', 'ui.FKEYS',
               # MathPrint (docs/notes/MATHPRINT.md 9.2): the engine-free editor layout
               'ui.tidy', 'draw.TPL', 'draw.TGAP', 'draw.MPREC',
               # the MathPrint editor keys (milestone B)
               'ui.emodel', 'ui.edkey', 'ui.picker', 'ui.edins', 'ui.eddel', 'ui.edmove',
               'ui.edvert', 'ui.epaint', 'ui.paste', 'ui.empty_map', 'ui.edslot', 'ui.edterm', 'ui.leave',
               'ui.wrapend',
               'ui.put', 'ui.tput', 'ui.bmatch', 'ui.spans', 'ui.keep', 'ui.TMPL',
               'draw.MFNT', 'draw.mlayout', 'draw.mflat', 'draw.mcall', 'draw.mname', 'draw.mstop', 'draw.mlex',
               'draw.mparse', 'draw.mpush', 'draw.mshut', 'draw.mreduce', 'draw.mbox', 'draw.tleaf',
               'draw.mplace', 'draw.mmark', 'draw.mrender'), 'view'),
    ('CASALG', ('poly', 'polyb', 'polyc', 'rules', 'rulesb', 'norm', 'normb', 'normc', 'diff'),
     'family'),
    # The identity sets, their rewriter, denesting and implicit differentiation: 1 of the 20
    # typical commands (simplify) calls them, so the others leave them in the archive.
    ('CASIDN', ('ident', 'identb'), 'family'),
    ('CASVEC', ('grad',), 'family'),    # no DEPS: list arithmetic loads this pack alone
    ('CASFAC', ('factor', 'factorb', 'factorc', 'factord', 'forms'), 'family'),
    ('CASSOL', ('solve', 'solveb', 'solved', 'solvee'), 'family'),
    # Systems of equations: solve.g_solve loads them with need('system'), so a single equation
    # leaves their 2 KB of bytecode in the archive.
    ('CASSYS', ('system',), 'family'),
    ('CASINQ', ('ineq', 'ineqb'), 'family'),
    ('CASINT', ('itab', 'integ'), 'family'),
    ('CASIN2', ('integ2',), 'family'),
    ('CASIN2B', ('integ2b',), 'family'),
    ('CASIN2C', ('integ2c',), 'family'),    # loaded beside all of int: the quartic alone
    ('CASIN2D', ('integ2d',), 'family'),
    ('CASIN3', ('integ3',), 'family'),
    ('CASIN3B', ('integ3b', 'integ3c'), 'family'),
    ('CASLIM', ('series', 'seriesb', 'limit', 'limitb'), 'family'),
    # Growth, oscillation and ratio tests, the fallbacks of limit.g_lim after its fast rules:
    # loaded by need('growth') only when those fail (no limit of the test corpus but three).
    ('CASGRO', ('growth',), 'family'),
    ('CASDEF', ('defint', 'defintb', 'defintc', 'defintd'), 'family'),
    ('CASSUM', ('sums', 'sumsb', 'sumsc'), 'family'),
    ('CASODE', ('ode', 'odeb', 'odec'), 'family'),
    ('CASODE2', ('ode2', 'ode2b', 'ode2c'), 'family'),  # loaded once the integrals are found
    ('CASNUM', ('number', 'numberb'), 'family'),    # the everyday functions (docs/notes/EVERYDAY.md)
    ('CASMNU', ('catalog', 'menu', 'menub'), 'family'),
    # Step-by-step working (docs/notes/STEPS.md): one walk per pack (derivatives; integrals;
    # equations and limits), loaded only by a steps job, which loads the explained command's
    # own families through run.need; and the steps screen. Small packs, so that a walk holds
    # no code but its own beside the command's.
    ('CASSTD', ('sdiff', 'tangent'), 'family'),
    ('CASSTI', ('sint',), 'family'),
    ('CASSTB', ('sintb',), 'family'),
    ('CASSTC', ('sintc',), 'family'),
    ('CASSTF', ('sintd',), 'family'),
    ('CASSTA', ('salg',), 'family'),
    ('CASSTE', ('sexp',), 'family'),        # beside CASSTA: exponentials, limits
    ('CASSTL', ('slim',), 'family'),
    ('CASSTO', ('sode', 'sodeb', 'sodec'), 'family'),
    ('CASSTV', ('stepview',), 'family'),
)
PACKMAX = 60000
# Second copies: pack -> placed functions that this pack also gets, and calls in place of the one
# in their own pack (PACKS, one place each). draw.layout reads each answer's text after the input
# pack (CASIN) has given way, and must not load it again for that.
COPIES = {
    'CASUX': ('parse.lex', 'parse.rpn', 'parse.classify', 'parse.iscall', 'parse.numval'),
}
# Constant templates and rules, by src module: tables, and functions with templates in their code.
# build/preparse.py writes the strings of these as compact codes (tmpl.post) and removes the
# calls of post, so that no computation needs the lexer.
TEMPLATES = {
    'ident': ('TAN2SINCOS', 'TRIGSIN', 'TRIGCOS', 'TLIN', 'PYTH', 'LNCOLLECT', 'LNEXPAND', 'EXPMERGE'),
    'itab': ('ITAB',),
    'diff': ('DT',),
    'solvee': ('INV',),
    'integ2': ('g_tabular', 'g_trig'),
    'integ2b': ('g_rational',),
}
# Left out of every pack: what only the build and the desktop tests run. Code that would reach
# one of these from a pack stops the build.
DESKTOP = ('tmpl.post', 'tmpl.POSTED', 'parse.tcode', 'parse.inst', 'parse.WSLOT')
# Packs built tight (build/packs.py): a function that names a never-unloaded
# pack 3+ times reads it through a local alias, ints bound once at module level are read as
# literals, HOTBUILTINS are bound as pack globals (a builtin lookup otherwise misses the module
# dict first, and a nearly full MicroPython dict probes up to its first empty slot). The UI
# packs only. Every pack compiles with mpy-cross -O3 (build/archive.py OPT).
TIGHT = ('CASUI', 'CASUX')
# Pack kinds whose code also reads module-level ints as literals (build/packs.py int_constant: a
# name bound once to a small-int literal that no code assigns again, by any spelling; run's
# loader tables excluded). The engine packs; TIGHT covers the UI.
INLINE = ('core', 'family', 'soft', 'aux')
HOTBUILTINS = ('len', 'range', 'min', 'max')
# run.room(phase): the soft pack each phase loads, so memory is made for it first.
ROOMS = {'input': 'CASIN', 'print': 'CASPR', 'layout': 'CASUX'}
# Loader tables written into the calculator's run module (build/release.py). Heap estimates are
# bytecode bytes x factor + fixed: 32-bit measurements put packs at 1.1 to 1.6 times their
# bytecode (docs/notes/FASTBOOT.md). Below SHEDAT free bytes after parsing, idle soft packs
# unload before the computation starts. FRAG is the slack each load asks for.
PACKCOST = (1.25, 512)
# More than a soft pack takes: in 35 to 40 KB of scattered free memory its import failed half-way, and
# then everything cached had to go (docs/notes/FASTBOOT.md, "Room for the menu and the soft packs").
ROOMCOST = (1.8, 512)
# The menu pack: its catalog is data, which takes 1.7 times its bytecode, and an open menu needs about
# 6 KB more. With PACKCOST alone opening a menu ran out of memory beside cached families (FASTBOOT.md).
MENUMORE = 10240
SHEDAT = 65536
PACKFRAG = 2048

# Memory model (DESIGN 4.1, 18.1, 18.7). CALIBRATION says where the numbers come from:
# 'provisional' = the DESIGN 18 estimates, because the M0.5 device run (PRBMEM on the
# PRBL100/200/300 modules) is still pending. `python build/genprobe.py --derive FILE --apply`
# writes the measured values here (probe/README-MEM.md); T1.15 re-measures the real T1 bundle.
CALIBRATION = 'provisional'
FACTOR = 1.8      # RAM bytes per .mpy byte; set by the M0.5 gate (section 18.7)
PEAKB = 80        # compile peak in bytes per source line; set by the M0.5 gate
LAZYMAX = 200     # lines per lazy part. Was 150 while parts compiled on the calculator; packs
                  # are precompiled (FASTBOOT.md), so PACKMAX and measured heap now bind
NMAX = 768        # node slots preallocated at boot (DESIGN 5.1); set by the M0.5 gate
EVICT = 'modules'           # eviction: 'modules', 'dict' (__dict__.clear() first) or 'none'
DRAW_EVICTABLE = False      # ladder step 4 (DESIGN 18.8): CVDRAW evictable during a command
FRAG = 3072       # fragmentation allowance per import, bytes
MPYB = 12.5       # .mpy bytes per minified line [M]: COST estimate when mpy-cross is missing
