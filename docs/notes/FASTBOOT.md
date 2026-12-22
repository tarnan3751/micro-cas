# Fast boot and packed engine (2026-10-11)

## Device report that started this

The v1 package (236 archived `.8mp2` libraries plus two RAM launchers) took
**5 min 30 s** on the user's EVO before failing with:

```
File "CVP00051.py", line 123, in aQ
File "CVP00051.py", line 64, in aZ
TypeError: function takes 1 positional arguments but 3 were given
```

Line 64 of the CVP00051 initializer is `G.setColor(*COLORS['BG'])`, the first
drawing call of `ui.redraw` reached from `ui.boot`. **`ti_graphics.setColor`
takes one positional argument on the EVO.** The desktop shim accepted
`setColor(r, g, b)`, and PROBE7 (which would have settled the signature) was
never run, so every ti_graphics call in the UI was an unverified assumption.

## Where the time went (measured, native MicroPython v1.12)

| run | archive imports | notes |
| --- | --- | --- |
| boot to first key | 51 | 62,087 bytecode bytes; host compute about 10 ms |
| `2+3` | 25 | function pages |
| one definite integral | 332 to 882 | CVF pages evict each other on every import |
| seven UI calculus cases | 2,806 | 169 distinct files |

Host compute for boot is about 10 ms; the EVO runs the same 20,000-iteration
loop about 75 times slower than an Apple M3 host (66 ms versus 0.89 ms), so
extrapolating that loop suggests about one second of boot computation. Amortizing
the reported 330 s across 51 imports gives about **6.5 s per archive import**;
this is an inference, not a measurement of each import. One device run cannot
separate fixed import overhead, per-byte loading and lookup costs that grow
with the number of files. The replacement reduces files, imports and total
bytes; its actual boot time still needs an EVO measurement.

Function paging (`build/function_pages.py`) made every call to a paged function
an `__import__`, and importing a page deleted every other page from
`sys.modules`, so alternating calls re-imported pages continuously. Each
trampoline step also purged all pages and ran `gc.collect()`.

## Initial 32-bit heap measurements (2026-10-11)

A local 32-bit MicroPython v1.12 (unix port compiled to wasm32 with emscripten,
Asyncify register scanning for the GC) reproduces the CI numbers: CVTEST on the
v1 package ends with 66,768 bytes free at a 173,360-byte heap (CI recorded
66,704). Whole, unpaged modules cost (bytes of heap, 32-bit):

| module | heap | module | heap |
| --- | --- | --- | --- |
| node | 29,696 | rules + rulesb | 4,240 |
| alg | 16,224 | poly + polyb + polyc | 6,128 |
| parse | 23,136 | ident | 3,664 |
| printer | 13,760 | norm + normb + normc | 7,488 |
| run | 16,912 | diff | 2,960 |
| draw | 10,576 | itab + integ | 4,208 |
| ui | 7,488 | | |

Identifier shrinking saves only about 3 % (for the packs before CASBIG, 191,506 to 185,367
archive bytes); bytecode, not names, dominates.
The namespace-dictionary initializers used by v1 add 10 to 20 % to heap and
bytecode. Whole modules with the old eager UI leave 41,648 bytes free after boot
and fail heavy commands, so the memory manager has to evict at pack granularity.

## Architecture

1. **UI first.** `CAS` (called `CASEVO` until the QPL changes) imports only the UI pack and draws immediately. The
   engine loads when it is first needed (first ENTER, or a menu that needs it),
   with a status line showing what is loading and how long it took.
2. **Graphics through `ti_draw`** with the semantics CalcPlex documents from the
   device: 320 x 210 pixels, `get_screen_dim()` returns `[319, 209]`;
   `draw_text(x, y, s)` puts ink in rows `y-17` to `y-3`; a fixed-width font of
   10 pixels per character (31 characters per line); `fill_rect(x, y, w, h)`
   fills the interior only, so an exact area is `fill_rect(x-1, y-1, w+1, h+1)`
   and width/height below 2 raise; `set_color(r, g, b)` and `clear()` are slow
   (cache the current color, paint with `fill_rect`).
3. **Packs.** Device modules are merged into a small number of real
   MicroPython modules ("packs") with plain globals. Cross-module attribute
   access inside a pack becomes a plain global; access to another pack goes
   through that pack module. Each pack is imported once and stays in
   `sys.modules` until memory is needed. There are no function pages and no
   phase payloads.
4. **Families are packs.** The run-time loader (`run.need`) loads a family by
   importing its pack. Eviction is LRU at pack granularity and happens only when
   a load needs memory. A command that fails with MemoryError evicts every
   unpinned family and is retried once.
5. **Observability.** The UI records boot and pack load times
   (`time.monotonic` / `ticks_ms`, whichever exists) and shows them, so the next
   device report contains the real import cost.

## Contracts between the parts

- `src/casevo.py` imports `ti_system` and `ui` only. It obtains the engine from
  `U.engine()` (at depth 1, before calling `R.go(job)`), so `R.go` stays at
  depth 1 and the frame budget is unchanged.
- `ui.py`, `draw.py`, `menu.py` and `menub.py` never import engine modules
  (`node`, `alg`, `parse`, `printer`, `run`, families) at module level. The UI
  works with no engine loaded (empty history, default settings).
- Pack membership lives in `build/manifest.py`. A pack is at most about 60 KB
  of compiled bytecode (TI variable limit) and has a device name
  `[A-Z][A-Z0-9]{0,7}`.

## Local package (packs-v1)

Twenty-one packs and two launchers replaced 236 libraries and two launchers; since the QPL
changes one launcher, CAS, ships and the diagnostic CVTEST is a developer build only (22 files;
26 since the four steps packs of 2026-11-14, [STEPS.md](STEPS.md)).
At the 2026-10-12 review the archive held
191,697 bytes (compiled packs plus the 6,045 bytes of launcher source); the largest pack,
CASK1, compiles to 22,121 bytes with the pinned v1.12 compiler. These are the
2026-10-12 reviewed bytes; publication remains pending (see [HISTORY.md](HISTORY.md)).

| kind | packs | role |
| --- | --- | --- |
| ui | CASUI | editor state, busy/status/panic, drawing primitives; imported at boot |
| view | CASUX | keys, screens and the 2D layout; only a computation unloads it |
| core | CASK1 (node, alg), CASK2 (parse, run) | loaded with the engine; unloaded only by the soft restart (below) |
| soft | CASIN (input parsing, `run.start`), CASPR (printer) | unloaded first when memory runs short |
| aux | CASAX (alg helpers), CASBIG (giant powers), CASNF (the numeric evaluator's function tables) | computation code that never reaches the loader; unloaded last |
| family | CASALG, CASIDN (the identity rewriter), CASFAC, CASSOL, CASINQ, CASINT, CASIN2, CASIN2B, CASIN3, CASIN3B, CASLIM, CASDEF, CASSUM, CASODE, CASODE2, CASMNU | one loader family each |

`build/packs.py` merges modules, places functions away from their home pack, renames the
few colliding names, and rejects anything it cannot prove: dynamic dispatch to a renamed or
placed name, module code that would hold a soft pack, aux code that could reach the loader,
nested closures. MicroPython's `const` keyword is renamed. Module-level aliases of another
pack bind it under the pack's own name (`import CASK2`, then `CASK2.x`): merged code may use
an old alias spelling as a local, and the identifier shrinker's alias analysis has no
scopes, so a shared spelling had made three registry lookups look dynamic and switched
shrinking off. Lazy UI aliases (`R = None`,
then `global R; import run as R` in `ui.engine`) bind the pack at run time, through the UI's
home pack, so the engine never loads at boot.

Later addition (MathPrint shrink, 2026-10-20): the UI packs are built *tight* (`TIGHT` in
`build/manifest.py`). A function that names CASUI three or more times reads it through one
local alias (3 bytes of bytecode less per use, and LOAD_FAST instead of a global lookup);
ints bound once at module level are emitted as literals; `len`, `range`, `min` and `max` are
bound as pack globals; and `mpy-cross -O3` drops the line-number tables (tracebacks from those
packs report line 1). The builtins matter for speed: MicroPython 1.12 grows a module's globals
table only when it is full, and a builtin lookup first misses the module table, probing up to
its first empty slot. CASUX's table was full (73 of 73) after MathPrint; with the bindings it
holds 77 of 97, and native mlayout of a 150-character line fell from 1,268 to 1,085 us.
`tests/test_release.py` keeps every tight pack's table off full and the view pack's at most
85% full.

Later addition (v1.0.1): the engine packs (`INLINE` kinds core, family, soft and aux) read
module-level ints as literals too, without the other tight measures, so they keep their
line-number tables and `build/linemap.py` still locates them. The rule (PACKAGING.md,
`packs.Plan.int_constant`): one module-level binding to a 31-bit small-int literal that no
code assigns again by any spelling; run's patched loader tables (`EVDICT` is 0 in run.py
and 1 on the calculator) never qualify. A `K.NUM` read was LOAD_GLOBAL plus LOAD_ATTR with
their cache bytes; a literal is one or two bytes. Compiled archive 203,965 -> 188,805 bytes
(CASK1 22,177 -> 20,852, CASK2 17,963 -> 16,647, CASALG 19,076 -> 17,263, CASPR 11,925 ->
10,569; UI packs unchanged). Native cas32 heap: 20,672 bytes free after the 95,000-byte
startup (18,768 before) and about 4,800 more after a result in the ui, ui_edit and
ui_calculus suites. Results were identical on 29,837 differential records; speed unchanged.

Later addition (1.3.0): every pack compiles with `-O3`, so the engine packs lost their line
tables too. `build/archive.py --lines` builds the packs with line numbers for debugging
(PACKAGING.md, "Reproducibility and debugging").

Later addition: a second aux pack, CASBIG, holds `nodeb` (powers too large to fold, DESIGN
6.1). `node` keeps only cheap tests and reaches it through `__import__`, so a command without a
giant power never loads it; `nodeb`'s back-reference to `node` (`K = None`, bound by node's
module body) compiles to plain references to CASK1. Keeping that code out of CASK1 holds the
initial 95,000-byte startup at 16,912 bytes free (17,360 without the feature,
13,328 with it in CASK1). The reviewed build leaves 16,192 bytes free.

### Loader changes (`src/run.py`)

- A family whose pack is already imported binds without another import.
- MicroPython 1.12 keeps a module whose body raised; `need` and `ui.engine` remove it.
- **Deleting a module from `sys.modules` frees nothing** while a stale word on the C stack
  still points at it (conservative collector; reproduced on 64-bit native and 32-bit). With
  `EVDICT` (set for the calculator), `unload` sets every global of the module to None first,
  so its code is released even when the module object survives.
- `room(phase)` loads a phase's soft pack (input, print, layout) after unpinned families and
  other soft packs give way, and retries once after freeing everything idle.
- After parsing, a command that preloads families first unloads idle soft and view packs
  when less than `SHEDAT` (64 KB) is free. Arithmetic, which loads no family, keeps the
  layout pack instead of reloading it to show the answer.
- A load that raises MemoryError frees one more thing (soft pack, LRU family, aux pack) and
  retries. An Out of memory with stale families or idle soft packs loaded reruns the
  command once on a cleaner heap.
- `node.keep` marks one rule pattern at a time, and the quadrature cache is split into
  64-slot rows: both had been single allocations that a fragmented heap could not satisfy.

### Initial measurements (2026-10-11, wasm32 MicroPython v1.12)

This table records the earlier build, not the final review below. The reviewed
UI smoke script also corrects the plus key from 95 (`< >`) to 85; its earlier
basic arithmetic result is superseded by the verified `2+3=5` run below.

Pack imports were counted inside the 32-bit runs by wrapping `builtins.__import__`; "host"
counts come from the CPython harness, whose heap never runs short.

| check | v1 | packs-v1 |
| --- | --- | --- |
| archive imports to the first key | 51 | 2 (CASUI, CASUX) |
| imports, first `2+3` after boot | 25 | 4 (two core, input, printer) |
| imports, 7 UI calculus cases (5 definite integrals) | 2,806 (host) | 29 (host); 43 at 212,000 B, 51 at 196,000 |
| imports, 10 light commands (arithmetic, expand, factor, diff, solve, simplify) | - | 24 at 185,296 B, 34 at 173,360 |
| files on the calculator | 238 | 23 |
| startup on a 95,000-byte heap | 13,520 B free | 16,912 B free |
| `2+3` UI session, 173,360-byte heap | pass | pass |
| 7 UI calculus cases, 173,360 | pass | fail (definite integrals: Out of memory) |
| 7 UI calculus cases, 189,776 | pass | pass, under 2 KB to spare |
| CVTEST 55 cases, 173,360 | 55/55 | 40/55 |
| CVTEST 55 cases, 189,776 | 55/55 | 53/55 (52 to 53 across builds) |
| CVTEST 55 cases, 196,000 / 204,000 / 212,000 | 55/55 | 54/55 / 55/55 / 55/55 |

Builds that move code around shift these counts by a case or two at the tighter heaps: the
failures are fragmentation, so the exact cases depend on where packs land.

The code a long session touches (about 160 KB of bytecode) does not fit the heap
with the core resident, so input, printer and layout packs
reload after heavy commands. The final review also found avoidable strategy eviction
inside an integration search, corrected below. Explicit phase boundaries still evict
families (`integ`, `defint`). Lowering `SHEDAT` saved few light imports and broke the heaviest
integrals, so it stays at 64 KB.

v1 fitted the heaviest cases by keeping only the executing functions resident, at the cost
of the import storm. Packs keep whole families and the full core resident, so the heaviest
definite integrals need roughly 15-40 KB more, and long sessions end in a fragmented heap
(at the failures, 25 KB was free but the largest free run was under 1.2 KB). PROBE3 measured
185,296 bytes free at program start; the 173,360 figure was taken after the probe imported
ti_plotlib, ti_graphics, ti_image and more, which this program does not import. 189,776 is
185,296 plus the 4,480 bytes the harness itself uses. Physical EVO runs decide which model
holds: CAS shows its boot and engine load times and, under Setup > About (F3 until
MATHPRINT.md 0.13), the free heap.

### Final review (2026-10-12)

Failed integration strategies now release the current generator's pin and stay
cached until memory admission needs an LRU victim. Explicit phase drops still
evict immediately. This removes repeated archive loading during nested searches
without pinning idle strategies or changing mathematical results.

| Command | Before review imports | Reviewed imports |
| --- | ---: | ---: |
| `integrate(sin(x)^21,x)` | 703 | 10 |
| `integrate(sin(x)^25,x)` | 1,664 | 9 |
| `integrate(cos(x)^30,x,0,pi/2)` | 585 | 12 |
| `desolve(y'=sin(x)^30)` | 585 | 12 |
| `integrate(e^(x^2),x)` | 12 | 10 |
| `integrate(atan(x)^5,x)` | 36 | 10 |

These counts use the same host packed-engine harness on both revisions; they
are not EVO timings. Results are unchanged, including the bounded `too long`
fallback for the power-25 case. The seven-calculus-command engine-only harness
drops from 25 to 21 imports; it omits UI loading and is not comparable to the
earlier whole-UI counts.

Exact finite sums poll CLEAR each term and stop when an accumulator coefficient
exceeds 3,300 hex digits (about 13,200 bits across numeric fields). Temporary
nodes are released and the caller retains `sum(...)` or `riemann(...)`. The
reviewed 1,000-panel rational Riemann case and large factorial/reciprocal sums
finished in 0.79–1.53 seconds on the desktop, with maximum polling gaps below
0.009 seconds. These are host measurements, not a device latency guarantee.

Giant real powers still remain exact powers when they exceed the old whole-base
integer limit. Ordinary folded integers retain their old representation.
Unsupported multi-term giant algebra and oversized non-real powers now report
`number too large` instead of giving false nonzero tests or roots. Real-only
absolute-value/power identities require proof that the base is real. A
2,422-case comparison with main found no result text/kind changes except cases
where main already returned `number too large` (67 such cases). See DESIGN.md
sections 6.1 and 11.4 for the supported bounds.

Final pinned MPY v5.3 bytecode passed these unchanged workflow budgets:

| Suite | Total harness heap | Result |
| --- | ---: | --- |
| 32-bit startup | 95,000 B | pass; 16,192 B free |
| 32-bit UI | 173,360 B | pass; `2+3=5`, normal quit |
| 32-bit UI calculus | 189,776 B | pass; seven commands, normal quit |
| 32-bit diagnostics | 212,000 B | 55/55 |
| 64-bit UI, calculus and diagnostics | 500,000 B | pass; 55/55 diagnostics |
| Extra 32-bit diagnostic stress | 189,776 B | 54/55; case 35 runs out of memory |

Case 35 is `integrate(1/(2+cos(x)),x,0,2*pi)` during the long diagnostic
session; it passes in the shorter calculus session at the same heap. The smoke
runner now requires the suite completion marker and rejects tracebacks even
when a runtime incorrectly exits with status zero. The 32-bit checks use the
local wasm32 unix harness and the 64-bit checks the native unix build; neither
emulates EVO graphics, USB, archive-import latency or its allocator exactly.

A 750-key recovery session with heavy calculations, menus, forms and later
arithmetic quits normally at the measured 185,296-byte start heap and all
tested heaps from 155,500 through 196,000 bytes. At 150,000/154,000 bytes the
instrumented driver's traceback reporting itself can exhaust the wasm runtime;
a brief error reporter recovered at 150,000. This does not establish universal
recovery below the measured device heap.

### Definite integrals (2026-11-06)

User report: on the EVO, definite integrals answered `Out of memory` while the antiderivative of
the same function passed. Reproduced natively: at 173,360 B the v1.0.3 packs failed 7 of 8 everyday
definite integrals in one session, and `2+3` still worked.

**Cause.** Not exhaustion but fragmentation. At each failure 15-30 KB was free, nearly all in runs
under 240 B, and the failing allocation was one function's bytecode (792-1,127 B), usually in a
reload of CASAX or a family pack. Live data peaks near 143 KB. A definite integral churned the heap
more than its antiderivative: CASFAC and CASSOL loaded twice to look for singularities (once on f,
once on F), CASDEF stayed resident through the primitive search, the quadrature kept every sample
as a boxed float, and the vertex of `e^(-x^2)` pulled in CASLIM as a suspected pole.

**Two routes.** What an integrand costs now depends on whether it can be shown continuous.

- *Continuous on [a, b]*: `integ.g_prim` finds F with CASDEF not yet loaded, and `defintd.g_clear`
  proves by interval arithmetic that no candidate vanishes. No solver or limits pack loads, and
  the integral costs what its antiderivative costs. The quadrature cross-check still runs: it is
  what rejects a wrong primitive.
- *Bounded, with finitely many discontinuities*: a floor or ceil integrand skips the primitive
  search, the only code it could not use, and is split at its jumps. A candidate that survives the
  exclusion goes to the solver as before. CASLIM loads only for a real pole or an infinite bound.

`g_clear` may fail to prove a true statement, which costs memory, never correctness. It must not
prove a false one: bounds only widen, and the zero test keeps a margin of 1e-9 of the largest bound
met anywhere in the expression, so cancellation between huge terms cannot hide a zero. `g_quad` now
keeps a running sum, since each level's new nodes are the odd multiples of h: no table, O(1) memory.

**Measured**, pinned 1f37194 cas32, typed through the UI, one fresh process per case. "Floor" is the
lowest heap with every 1,024 B step above it passing; a single bisection can be off by up to 6 KB,
because need is not monotonic in the heap.

| Case | v1.0.3 floor | now |
| --- | ---: | ---: |
| `integrate(x^2,x)` (for comparison; path unchanged) | 158,112 | 161,184 |
| `integrate(1/x,x,1,2)` | 175,520 | 156,064 |
| `integrate(1/x^2,x,1,2)` | 176,544 | 157,088 |
| `integrate(ln(x),x,1,2)` | 174,496 | 157,088 |
| `integrate(1/(x^2-1),x,2,3)` | 179,616 | 161,184 |
| `integrate(floor(x),x,0,3)` | 175,520 | 136,608 |
| `integrate(sqrt(1-x^2),x,0,1)` | 178,592 | 165,280 |
| `integrate(e^(-x^2),x,0,1)` | 178,592 | 164,256 |
| `integrate(sqrt(x^2+1),x,0,1)` | 183,712 | 166,304 |
| `integrate(1/(2+cos(x)),x,0,2*pi)` | 177,568 | 169,376 |
| `integrate(sin(x)/x,x,0,1)` | 175,520 | 169,376 |
| worst of 23 single commands | 183,712 | 169,376-172,448 |
| worst of 7 multi-command sessions | 185,664 | 172,352-174,400 |
| `ui_definite` (8 integrals back to back) | 184,640 | 170,304 |

Floors move by about 3 KB with the length of the run's path, which is why the two "worst" rows are
ranges. `ui_definite` over 24 path lengths: 21 of 24 pass at 173,360, 22 at 174,384, all at 175,408
and 177,456; CI runs it at 177,456. So a long session of heavy integrals can still fragment
below 175 KB. 1,531 definite-integral inputs give identical records before and after (host), and
14,659 `g_clear` proofs on random expressions met no sign change under dense sampling.

Tried and rejected: importing CASAX before the family packs so that it sits low. 1-2 KB, inside
the path noise, for an eager load on every calculus command. The remaining gap between the live
peak and the floor is layout, and closing it would take a different allocation scheme.

### Garbage between nodes (2026-12-07)

**Cause.** MicroPython allocates first-fit from the low end and collects only when a request
fails. A command's garbage therefore pushes its live nodes, strings and interned names up into the
holes that evicted packs leave. The collection that comes at last frees the garbage but not the
pins between it, so an import then finds 30-80 KB free and no run of 1-2 KB.

**Fix.** Collect before the garbage spreads.

- `node.mk` calls `node.COLLECT` (`gc.collect`, set by `ui.engine`; None on the desktop) at every
  fourth new node while the table grows past its highest id of the command, and otherwise once in 16
  nodes made. It needs nothing beyond what the EVO is known to have.
- `ui.engine` also calls `gc.threshold(16384)` (`run.LIMIT`) where the runtime has it: a collection
  after every 16 KB allocated, which covers parsing, imports, printing and layouts too. `run.go` turns
  it off while the trampoline runs, and leaves it on in the retry of a command that did not fit.
  Quitting turns it off. The pinned runtime has it. **The EVO is not verified** (`probe/PROBE5.py`
  prints it under `nogc` when it is missing), so the tables give the result without it as well.
- `ui.redraw`: an answer layout that runs out of memory evicts the idle packs (`run.evict_all`) and
  is tried once more. This was exhaustion, not fragmentation: 2-7 KB free beside cached printer,
  aux and family packs. A typed line already had such a retry.

The first version collected at every fourth id and kept the limit on throughout ("this change" in the
next two tables; what ships is under "Collecting less in loops").
Measured on the pinned cas32 with `setarch -R`: 17 heaps from 161,360 to 193,360 at 8 path lengths,
so 136 runs a suite. These are native runs, not hardware evidence. Cells are failing runs / failing
commands.

| build | `ui_long` | `ui_steps` | `ui_steps_session` | `ui_definite` | `ui_calculus` | `ui_quartic` |
| --- | --- | --- | --- | --- | --- | --- |
| 45acf1c | 85/319 | 61/257 | 20/34 | 13/26 | 19/25 | 67/83 |
| layout retry only | 47/331 | 69/304 | 9/24 | 16/38 | 18/27 | 38/76 |
| this change | 0/0 | 4/12 | 0/0 | 0/0 | 0/0 | 0/0 |
| this change without `gc.threshold` | 14/70 | 26/84 | 0/0 | 0/0 | 0/0 | 3/2 |

Over 13 path lengths 6 of 1,326 runs fail (45acf1c: 435), all `ui_steps` at or below 173,648.

**Cost.** User CPU of a whole native session at 189,776, in ms: 45acf1c / this change / without the
threshold.

| suite | 45acf1c | this change | without `gc.threshold` |
| --- | --- | --- | --- |
| `ui_edit` | 73 | 127 | 73 |
| `ui_definite` | 87 | 154 | 107 |
| `ui_calculus` | 118 | 202 | 145 |
| `ui_steps_session` | 198 | 310 | 254 |
| `ui_long` | 300 | 518 | 360 |

The EVO ran a 20,000-iteration loop in 66 ms and this host's cas32 in about 0.5 ms. If collections
scale the same way, the extra time is about 1.3 s a command in `ui_long` (0.6 s without the
threshold) and about 20 ms a key in `ui_edit`. That is an estimate; time it on the calculator.

**With the rest of 1.3.0**, still the first version (packs without line tables, the byte trig tables, no spare names): 0 of
1,326 runs fail over 13 path lengths, and 9 of 816 over 8 without `gc.threshold`. Below the grid, at 8
heaps from 136,784 to 158,288 and 8 path lengths (384 runs), 165 fail; 45acf1c fails 382.

#### Collecting less in loops

Whole sessions hid what the first version did to single commands. A loop that releases its nodes
comes back to the same id, so `sum(k^2,k,1,1000)` collected 999 times; and a limit or a quadrature
allocates 16 KB of floats again and again, with nothing live to keep together. Best of 9 runs at 189,776,
in ms; the last column has no `gc.threshold`. `!` is Out of memory.

| command or suite | 45acf1c | first version | shipped | shipped, no threshold |
| --- | --- | --- | --- | --- |
| `sum(k^2,k,1,1000)` | 33 | 203 | 81 | 82 |
| `sum(k^2,k,1,100)` | 4.2 | 18 | 7.2 | 7.4 |
| `limit((pi*e^x+x)/(e^x+1),x,oo)` | 76 | 241 | 94 | 92 |
| `integrate(x*2^(-x),x,0,oo)` | 85 | 206 | 96 | 97 |
| `integrate(sqrt(1+sin(x)^4*cos(x)^6),x,0,2)` | 194! | 626 | 405 | 186! |
| `integrate((2*x+3)/(x^2+2*x+5),x)` | 9.2 | 21 | 14 | 13 |
| `riemann(1/(1+x^2),x,0,1,1000)` | 732 | 848 | 742 | 750 |
| `ui_edit` (session CPU) | 79 | 133 | 136 | 78 |
| `ui_calculus` | 125 | 218 | 173 | 147 |
| `ui_long` | 300 | 524 | 469 | 392 |

By the same scaling `ui_long` costs about 1.1 s a command more than 45acf1c, the sum 6 s more (it was
22) and the limit 2 s more (it was 22).

The failures stay where they were. "Grid" is the 816 runs above and "low" the 384 runs at 8 heaps from
136,784 to 158,288, failing runs / failing commands. "Random" is 2,800 runs of random 14-command sessions
(half of them with steps opened) at 165,000 to 189,776, failing runs. All builds but 45acf1c have the
soft restart, and a run that restarts counts as failing in the first two columns.

| build | grid | low | random |
| --- | --- | --- | --- |
| 45acf1c | 265/744 | 382/3569 | 737 |
| every fourth id, limit always on | 0/0 | 189/471 | 46 |
| every 16 nodes, limit always on | 0/0 | 191/504 | 44 |
| growth and 16, limit off in both attempts | 0/0 | 225/604 | 59 |
| every 16 nodes, limit off in the first attempt | 8/6 | 205/597 | 45 |
| **growth and 16, limit off in the first attempt** (shipped) | 1/2 | 204/542 | 40 |
| the same without `gc.threshold` | 28/14 | 260/776 | not run |

"Every 16 nodes, limit always on" keeps the memory too, but the limit command still took 217 ms. At 13
path lengths the shipped build fails 4 of 1,326 runs, all `ui_steps` at 161,360 and 163,408. Also tried:
a limit of 24,576 or 32,768 (3 to 5 grid runs fail, the limit command takes 148-175 ms), and 32 or 64
nodes instead of 16 (0 to 2 grid runs, inside the noise; only the sum gets faster).

`ui_long` is a `build.yml` gate at 173,360. With address randomisation on, as in CI, it passed 200 of 200
runs at each of 161,360, 165,456, 169,264, 173,360, 177,456, 185,680 and 189,776.

A smaller threshold costs more and wins nothing clear: 4,096 took about three times the CPU of
45acf1c. 24,576 and above left more `ui_steps` failures (18 runs at 24,576).

Tried and rejected, all with the layout retry:

- **A reserve block** held while nodes are built and released for each import. One block that left
  4-24 KB free: 115-134 failing runs of 816 (197 with the layout retry alone). Several blocks over
  all holes: 131-231, because the imports of aux packs inside a step then fail and force the retry.
  Added to the collections, a block changed nothing.
- **Collecting only at each trampoline step**, or every 4 or 8 steps: 104-182 failing runs.
- **Interning every name of the packs first**: 20 KB less heap at the prompt and 487 failing runs.

### The soft restart (2026-12-07)

`run.go` runs a command that is out of memory once more without its stale packs. If that failed too,
the user had to quit and run CAS again to get the heap back in one piece. The launcher
(`src/casevo.py`) now does that part for the user.

1. `ui.drop(job)` puts the session's text (Ans, history, variables, functions, angle mode, an open
   working) into `ui.SAVED`, unbinds every engine alias in the UI, and unloads every pack except
   CASUI: each module's globals become None (`run.unload`, also for CASK2, which holds it).
2. `ui.engine()` loads CASK1 and CASK2 into the empty heap and puts the text back. It lives in CASUI,
   so CASUX is not below the engine (`ui.BALLAST`). The status row reads `Restarting engine...` and
   then, with the answer, `Restarted 3.2s`.
3. The launcher runs the job again, `go` still at depth 1.

**When.** Only where the old build showed `Out of memory: restart CAS` (or its steps message): after
`go`'s own retry, or when a `MemoryError` reached the entry loop from the answer's display or from a
key. An answer that was computed but could not be drawn is drawn again, not computed again. A key is
never repeated, because it may have changed the line: its restart ends in the plain screen with the
message. A key and its job get one restart together, and a key that fails right after that screen
gets none. The desktop never restarts (`run.MEMFREE` is None).

**A restart that is cut short** (out of memory, [on]) leaves the text in `SAVED`. The next key loads
the engine first, so the history is back before the key acts. `tests/test_restart.py` raises
MemoryError and KeyboardInterrupt at each line of the sequence.

**A form job** (F5) that runs out of memory puts its entry back to the exact form, so that a form that
never fits does not block the cycle. `run.FORMWAS` keeps what was there, and `ui.drop` puts it back for
the rerun; before that, the rerun went back to the first form of the cycle.

**Cost.** At least five archive imports beyond the command's families (two core, input, printer,
view), and up to four runs of the command, because the new engine's `go` has its own retry. A command
that can never fit takes about twice as long to fail (`expand((1+sqrt(2))^1000000)` at 189,776: 434 ms in
45acf1c, 876 ms now, native). Giving the new engine only the careful attempt was tried: 611 ms there, as
many failures (164 against 162 of 3,360 random runs), and not worth its extra state. The packs grow by 468 bytes and the launcher by 370
(the heap after a result is about 850 lower in `ui`).

**Measured** on cas32 with `setarch -R`, 8 path lengths, with the first collection policy; native runs,
not hardware evidence. Cells are failing commands before -> after.

| heaps | `ui_long` | `ui_steps` | `ui_steps_session` | `ui_definite` | `ui_calculus` | `ui_quartic` |
| --- | --- | --- | --- | --- | --- | --- |
| 17, 161,360 to 193,360 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 |
| the same without `gc.threshold` | 24 -> 0 | 22 -> 8 | 0 -> 0 | 0 -> 0 | 0 -> 0 | 0 -> 0 |
| 8, 136,784 to 158,288 | 635 -> 213 | 327 -> 151 | 146 -> 42 | 4 -> 0 | 36 -> 24 | 30 -> 31 |
| the same without `gc.threshold` | 825 -> 260 | 466 -> 211 | 196 -> 94 | 25 -> 8 | 68 -> 33 | 62 -> 76 |

With `gc.threshold` no run of the first grid restarts. Without it 10 jobs did, and all 10 were
rescued. The 8 commands left there are lost keys: the menu for `=` ran out of memory.

- **The display matters more than the command.** Restarting only after a failed `go` rescued nothing
  (1,178 failing commands before, 1,235 after, low heaps). Most of these sessions died because CASUX
  no longer fitted anywhere, and then every key failed, up to and including `2+3`.
- **Steps jobs restart too.** Over 24 heaps from 136,784 to 160,336, 275 of the 520 restarted steps jobs
  opened their working. For `integrate(1/(x^4+1),x)` it was 35 of 37 from 144,976 up and 1 of 61
  below, where its walk does not fit an empty heap either (the last column above; its answer counts
  as failed when the key script, in the wrong screen, deletes the row).

**Gates.** Every native suite fails when it sees `Restarting engine...`, so a restart cannot hide a
memory regression. `ui_restart` is the exception: it makes `run.MEMFREE` report an empty heap before each
ENTER, expects one restart for each of 21 jobs, and checks that the heap comes back each time.

### Room for the menu and the soft packs (2026-12-08)

The new commands of 1.3.0 made the packs 25 KB larger together, 2.4 KB of it in CASIN. The first
combined build (5c5e993) restarted the engine or lost a key in more sessions than the memory work alone (f971716).
Causes and changes, all in the build tables except the last:

- **Opening a menu** ran out of memory beside cached families, and the key after it then typed a digit. The
  catalog is data and takes 1.7 times its bytecode, and the sorted All tab about 6 KB more. `MENUMORE` adds
  10,240 bytes to the menu's `COST`. An eviction loop in the menu itself did as well but no better
  with it, and is not there.
- **Soft packs failed half-way through their import** in 35 to 40 KB of scattered memory, which costs a second import
  and every cached family. `ROOMCOST` is 1.8 times the bytecode (was 1.4), and the
  largest functions of CASIN and CASUX load first.
- **`parse.approx`** (the decimals of numeric roots) is in CASAX: in CASIN it loaded the parser in mid-solve.
- **The lexer and the shunting-yard** (`parse.lex`, `rpn`, `classify`, `iscall`, `numval`) are in CASIN, not in
  the core: rules and templates are compact codes in the packs (DESIGN 7.8), so no computation parses. CASUX
  has a second copy for `draw.layout`, which reads each answer's text after CASIN has given way.
- **The closed forms** of `integ2c` are a pack of their own, `integ2d`. The steps of `integrate(1/(x^4+1),x)`
  load the quartic at their tightest point and paid 3 KB for code they never call.

Native runs with `setarch -R`, not hardware evidence. "Random" is 2,000 sessions of 18 commands with menus
between some of them, at 165,000 to 191,000 bytes: sessions that drew an Out of memory or a restart. "Old" uses commands of 1.2.0 only.
`ui_new` is 17 heaps at 8 path lengths, `ui_quartic` 17 at 13.

| build | random, old | random, old and new | `ui_new` | `ui_quartic` |
| --- | --- | --- | --- | --- |
| f971716 (memory work, no new commands) | 61 | | | 0 of 221 |
| 5c5e993 (all commands) | 161 | 185 | 20 of 136 | 6 of 221 |
| this change | 1 | 8 | 1 of 136 | 1 of 221 |
| without the menu's 10,240 bytes and the loop | 180 | 147 | 22 of 136 | |
| with `ROOMCOST` 1.4 | 6 | 11 | 2 of 136 | |
| with `parse.approx` in CASIN | 5 | 17 | 0 of 136 | |

The last three rows still had the closed forms in `integ2c`, as did the build they are compared with (2 and 6
random sessions, 0 `ui_new`). The load order alone does not change these counts; it saves about a sixth of the failed imports.

**Cost.** 45 ordinary commands after `2+3`, at 9 heaps, take 8 to 9 percent longer than in f971716, both for the first and the second run
(5c5e993: 5 to 7). The second run is slower by 4 points because of `ROOMCOST`: more is evicted and collected. The
worst are 20 to 23 percent (`ln(e^2)` 0.80 -> 0.98 ms, `3.5*2.25` 1.8 -> 2.2 ms, `sum(1/k^2,k,1,oo)` 5.2 -> 6.3
ms), about one collection or one larger pack each. In 300 random sessions of old commands before the split of `integ2c`, a session
imported 67.7 packs (990 KB) against 71.8 (986 KB) in f971716, with 1.2 failed imports against 4.6, and imports
are what the EVO is slow at.

### The input pack late in a session (2026-12-08)

22 commands of a differential-equations worksheet, 21 with their steps, restarted the engine in 5 of 8 layouts
at 173,360 and in 4 of 32 from 177,456 to 189,776; one of those runs also answered `Out of memory`. The failing allocation was the
bytecode of `run.start`, one block of 3,618 bytes (3,331 before `dy/dx`): 65 KB were free, in runs of at
most 3.6 KB. `run.start` is now three functions (`start`, `last`, `spell`), the largest 2,130 bytes. From 177,456
up none of 32 runs restarts, and 4 of 8 still do at 173,360, each with every answer and every steps screen. 20 commands
without steps, 15 of them `desolve`, never restart from 173,360 up, as before the change of `desolve`.
The largest reloaded block is now `ui.redraw` (2,947 bytes, CASUX). Native runs, not hardware evidence.

### Moving the live objects out of the way (2026-12-22)

**What a failed session looked like.** A copy of the pinned cas32 that prints every failed allocation
(size, free bytes, largest run) and dumps the heap was run over the failing cells of 6 heavy suites. Of 56
sessions that restarted the engine, 31 failed on the largest function of the printer (1,915 or 2,249 B)
or the layout pack (1,870 or 2,947 B) with 27 to 63 KB free and no run over 2,848 B. 10 failed on a
function of CASAX (898 to 1,224 B) in the steps of a differential equation, with 15 to 18 KB free. The other
15 were steps of an integral with under 8 KB left: exhaustion, which no reload cures.

The free memory was cut up by small live objects: Ans and the texts of the history, made while packs lay
below them, the nodes of the running command, and CASAX and CASNF, which `run.room` left loaded in its last
try. Names cut it up as well, but an interned name cannot move.

**Change** (`src/run.py`).

- `squeeze()` replaces the texts of the history, Ans and every node above `K.BASE` with an equal copy.
  First fit puts the copies into the lowest holes, and the collection after it frees the originals. Code
  refers to nodes by id and to the session by name, so nothing notices. `need` calls it before each
  import, `evict_all` when the heap is empty.
- The second try of `room` is `evict_all`, so the aux packs give way too.
- The two eviction ladders of `need` are one function, `ease`, which keeps `run` inside its line budget.

No pack is dropped earlier than before and no command runs more often: `go` still has its one retry, and
the launcher its one restart.

The native suite `ui_moves` (`build/micro_smoke.py`) compares the whole session, the line being edited and
all nodes before and after every `squeeze()` of a twelve-command session, with imports failing right after.

**Measured**, plain cas32 with `setarch -R`, passing layouts of 8 (a restart counts as a failure), before ->
after. Native runs, not hardware evidence. The rows not listed passed 8 of 8 before; those run so far still do.

| suite | 144,336 | 148,432 | 152,528 | 156,624 | 160,720 | 164,816 | 168,912 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ui_steps` | | | 0 -> 8 | 7 -> 8 | 8 -> 8 | 8 -> 8 | 7 -> 8 |
| `ui_steps_session` | 7 -> 8 | 8 -> 8 | 1 -> 8 | 8 -> 8 | | | |
| `ui_long` | 0 -> 8 | 0 -> 8 | 8 -> 8 | 5 -> 8 | | | |
| `ui_calculus` | 7 -> 4 | | 8 -> 8 | 8 -> 8 | 8 -> 8 | 8 -> 8 | 8 -> 8 |
| `ui_definite` | 7 -> 8 | | | | | | |
| `ui_ode` | | | | 0 -> 1 | 6 -> 8 | 7 -> 8 | 8 -> 8 |

The one row that lost is `ui_calculus` at 144,336: the retry of `integrate(1/(2+cos(x)),x,0,2*pi)` stops with
4 KB free, so it is out of memory and not in pieces.

Archive imports per session, at the gate heaps: `ui_ode` 182 -> 161, `ui_long` 125 -> 123, `ui_steps_session` 85 ->
82, `ui_definite` 56 -> 61, `ui`, `ui_edit`, `ui_calculus` and `ui_steps` unchanged.

### Steps (2026-11-14)

Step-by-step working ([STEPS.md](STEPS.md)) adds four packs that only a steps job imports:
CASSTD 2,207 B, CASSTI 2,188 B, CASSTA 2,942 B and CASSTV 1,670 B of bytecode. The archive
grows from 22 files and 193,101 B to 26 files and 203,690 B. Of the packs every session
loads, CASK2 (resident) grows 16,756 -> 17,183 B, CASUX (view) 31,215 -> 31,500 B, CASIN
10,671 -> 11,112 B and CASPR 10,803 -> 11,172 B (both soft). What an ordinary session pays,
on the pinned 32-bit runtime, `main` at 8275dcc against this branch built at the same path
length:

| reading | `main` | `steps` |
| --- | --- | --- |
| startup at 95,000, free | 21,776 | 21,264 |
| `ui` at 173,360: boot / result, idle packs shed | 120,720 / 60,064 | 120,496 / 59,312 |
| `ui_edit` at 173,360: result, idle packs shed | 56,912 | 56,256 |
| `ui_calculus` at 189,776 / 185,680: result, idle packs shed | 69,056 / 65,024 | 68,304 / 64,272 |
| probe at 212,000: final heap | 70,272 | 69,392 |
| the ten `ui_steps` commands typed without their steps, lowest passing heap (2 KB scan) | 176,000 | 176,000 |

That is 224 B at boot and about 750 B with the engine loaded.

The steps themselves (`ui_steps`: nine commands, each followed by ENTER for its steps, a walk
through the screen and CLEAR, then the next command; the `=` of `solve` is typed through the
TEST menu):

- All nine open their steps at every heap tried from 188,000 to 198,000 in 1,000-byte steps.
- From 180,000 to 187,000 one or two of them report `Out of memory` in the status row, the
  session intact: the steps of `integrate((x+1)/(x^2-x),x)` (partial fractions) and of
  `integrate(1/(2+cos(x)),x,0,2*pi)` (the tangent half-angle substitution). Alone in a
  session (4 KB scan, an earlier build of this branch) their steps passed from about 186,000
  and 174,000, the commands themselves from about 174,000 and 170,000. About 7 KB of that
  difference is the name pool, the menu's names and the spare names that the first steps job
  takes (STEPS.md); the rest is the walk's pack and its nodes. The other seven opened at every
  heap tried down to 176,000.
- 189,776 is PROBE3's 185,296 bytes free at program start plus the harness's 4,480: the gate
  runs `ui_steps` there and 4,096 above it. The margin below the nominal heap is under 2 KB
  for the two heaviest steps; only an EVO run can say which side the calculator is on.

The measurements that led here (the printer loaded during the walk, one pack for every walk,
evicting around the screen, the name pool) are in STEPS.md.

### Audit (2026-11-15)

Two build-level savings, measured on the pinned 32-bit runtime against `main` at eda400c:
`build/packs.py` drops int constants that nothing reads once inlined (`dead_constant`; a
reflective read must take its name from a string in the sources), and `node.B` holds 16-bit
ids. With the leaner `keep` and `normal` the lowest heap from which every 1,000-byte step
passes moved: `ui_steps` 188,000 -> 182,000, `ui_definite` 171,000 -> 163,000, `ui_calculus`
177,000 -> 168,000 ([HISTORY.md](HISTORY.md)). `node.NX` as a fixed 16-bit array was tried
and made the floors worse: it costs 1.5 KB while the table is small.

### Next steps that need device data

- The cost of one archive import (fixed, or growing with the number of files). If imports
  are cheap, families can be split further for memory; if not, the current split is right.
- Free heap at CAS start, and whether the heaviest definite integrals pass in practice.
