# Install MicroCAS on the TI-84 EVO

This guide is for **MicroCAS 1.3.0** (package format `packs-v1`). The easiest way to
install it is the browser installer at <https://cas.connerglover.com>. The same
package is a ZIP for manual transfer: the site calls it `microcas-calculator.zip`,
and on a Release it is `microcas-v1.3.0.zip`. Releases before 1.0.2 were named cas-evo
(`cas-evo-calculator.zip`, `cas-evo-<tag>.zip`); they are the same program.
The package preserves all v1 features with **41 compiled library packs in archive**
(`CAS*.8mp2`) and **one launcher in RAM** (`CAS.8xpy2`): 42 files, well below the 3.5 MB storage allowance. `archive.json` in the ZIP
lists each file's size. Runtime Python heap is a separate, smaller budget.

This replaces the v1 package of 236 compiled libraries. On the EVO, v1 took
about 5.5 minutes to start, because it needed 51 archive imports before its
first screen and each one took seconds, and then stopped with `TypeError:
function takes 1 positional arguments but 3 were given` from a
`ti_graphics.setColor` call. The new package draws through `ti_draw`, imports
two packs before its first screen, and loads the engine on the first ENTER. It
never compiles the engine on the calculator. The launcher CAS remains a small
Python source program so it appears in the Python app.

## Install with the browser

1. Exit Python, turn on the EVO, and connect a USB data cable. Close TI Connect
   and any other calculator connection tabs.
2. Open <https://cas.connerglover.com> in desktop Chrome or Edge. Nothing else has to
   be downloaded: the page contains the package and checks it before it
   connects. Other browsers can only download the ZIP.
3. Choose **Connect your EVO**, select the calculator's serial port, then
   **Install MicroCAS**. The installer reads the calculator's file list once,
   checks space, and deletes the files of earlier MicroCAS or cas-evo versions
   that the new version no longer uses. It then sends the compiled libraries to archive,
   sends the launcher CAS to RAM, and verifies their locations. Wait for
   completion.
4. Start a fresh **Python** session, select **CAS**, and run it.
5. The screen should show `RAD` and `Ready` with the start time in seconds in
   the top row, `Press math` in the middle, an empty edit line, and the
   five bottom labels `Alg`, `Calc`, `Trig`, `More`, and `Forms`. Press **2nd**:
   the labels change to `All`, `Tmpl`, `Test`, `Setup`, and `Help`, and press it
   again to change them back. Without a
   calculator clock the top row shows only `Ready`.
6. Type `2+3` and press **ENTER**. The first ENTER loads the engine: the top row
   shows `Loading engine...`, then `Calculating...`, and the answer `5` appears
   with `Engine` and the engine load time in seconds; the top right shows the
   answer's form, `exact`. Opening a menu first also loads the engine. Later
   commands reuse it.

## Install by hand

1. Get the ZIP from **Download ZIP** on <https://cas.connerglover.com> or from the
   [latest Release](https://github.com/connerglover/micro-cas/releases), and
   extract it into a new folder. Do not mix files from different packages.
2. Remove an earlier version first; see
   [Remove an earlier version](#remove-an-earlier-version).
3. Connect the EVO as above and open [WebTILP](https://adriweb.github.io/tilibs/).
   Send every `.8mp2` library to **Archive**, then send `CAS.8xpy2` to **RAM**. Keep the
   names unchanged. Do not send the other files of the ZIP (JSON, Markdown,
   checksums), raw `.mpy` files or source files. WebTILP handles the older EVO
   7.0 compiled-module container when needed.
4. Start CAS as in steps 4 to 6 above.

## What the installer and the files do

The browser installer removes an earlier version for you. It reads the
calculator's file list once and deletes every Python file whose name belongs to
a recorded earlier release (the `legacy-*.json` files on the installer site: v1,
the first pack release and the MathPrint test builds) and is not reused by the
new version, including the source companions that the v1 installer moved to
archive and any RAM copy that would hide a new library. Files with a current
name are overwritten by the new ones. It does not read files back, so a program
of your own with one of these names (`CAS`, or a name starting with `CAS` or
`CV`) is deleted or overwritten too: rename it before installing. It does not
erase RAM, unrelated programs, or firmware.

Only CAS should appear as a launchable program. The compiled
libraries stay in archive and load on demand. Ordinary archived `.py` files
cannot replace compiled `.8mp2` libraries. Merely renaming a file does not convert
it. Imported code still occupies working heap; archive does not add RAM.
Reinstall the complete package if a library is missing.

The EVO format and archive behavior come from
[WebTILP's EVO implementation](https://github.com/adriweb/tilibs) and the
[EVO Python transfer implementation](https://github.com/Evo-Programming/evo_usb_py).

**Tested on a calculator:** version 1.3.0 passed a test of 20 inputs with their steps on a TI-84 EVO
(2026-12-08, reported by the user). Before that, recorded runs on a physical TI-84 EVO used test builds of 1.2.0 (November 2026): five
integrals with their steps back to back, and a session of 21 mixed calculus commands, ran
without a memory error. The steps of `integrate(1/(x^4+1),x)` did not fit in memory; the
answer did. The automatic tests of each release run the compiled files on a desktop build of the same
MicroPython, which is not an EVO emulator.

## Test a build that is not released

For developers. After a local build (`README.md`, "Building", then
`python build/website.py`), run `python build/serve_website.py` and open
`http://127.0.0.1:4173` in desktop Chrome or Edge; the ZIP is
`dist/microcas-calculator.zip`. `dist/microcas-packs.zip` is an internal build input,
not the calculator download.

The release workflow runs on GitHub Actions for a pushed `v*` tag: it tests and packages,
attaches the ZIP to the tag's Release and updates the website. Started by hand on a
branch it only builds, and its run page keeps two artifacts for 14 days:
`microcas-calculator` (the ZIP) and `microcas-web-installer`. Extract the second one, run
`python serve_installer.py --directory website` in that folder, and open the same
address.

## Remove an earlier version

### An earlier pack release

The first pack release and the MathPrint test builds had 23 files: the same
`CAS*` library names and two RAM launchers, `CASEVO` and the diagnostic
`CVTEST`. The launcher is now called `CAS`, and the diagnostic no longer ships
(it only took calculator memory). The browser installer replaces each library
and removes `CASEVO` and `CVTEST`.
After a manual transfer, delete `CASEVO` and `CVTEST` from RAM yourself with
TI Connect Evo; the new libraries replace the old ones of the same name.

### v1

The v1 release put **236 compiled libraries** in archive and the two launchers
`CASEVO` and `CVTEST` in RAM. The new release uses far fewer, differently named
libraries. Leftover v1 libraries are not used by the new release. Whether
removing them changes loading time on the EVO has not been measured yet.

To remove them without the browser installer, use **TI Connect Evo**: connect
the calculator, open its list of calculator files, select the files below and
delete them. Menu names can differ between TI Connect Evo versions. Deleting
cannot be undone; copy anything you are unsure about to your computer first.

| v1 files | Names |
|---|---|
| Launchers (RAM) | `CASEVO`, `CVTEST` |
| Phase libraries (archive) | `CVP00000` to `CVP00055` (56 files) |
| Function pages (archive) | `CVF00001` to `CVF00128` (128 files) |
| Engine and UI libraries (archive) | `CVALG` `CVCAT` `CVDEF` `CVDEFB` `CVDEFC` `CVDIFF` `CVDRAW` `CVFACT` `CVFACTB` `CVFACTC` `CVFACTD` `CVFORM` `CVIDENT` `CVINT` `CVINT2` `CVINT2B` `CVINT3` `CVINT3B` `CVITAB` `CVLIM` `CVLIMB` `CVLIMC` `CVMENU` `CVMENUB` `CVNODE` `CVNORM` `CVNORMB` `CVNORMC` `CVODE` `CVODEB` `CVODEC` `CVODED` `CVPARSE` `CVPH` `CVPOLY` `CVPOLYB` `CVPOLYC` `CVPRINT` `CVRULE` `CVRULEB` `CVRUN` `CVSER` `CVSERB` `CVSOLVE` `CVSOLVEB` `CVSOLVEC` `CVSOLVED` `CVSOLVEE` `CVSUM` `CVSUMB` `CVSUMC` `CVUI` (52 files) |

Earlier source-package copies of these modules can also exist as Python source
files with the same names, in RAM or archive. Remove them the same way.

- **Before installing the new release:** delete every file in the table,
  including `CASEVO` and `CVTEST`, then send the new package.
- **After installing the new release:** first compare the table with the file
  names in the new `microcas-calculator.zip`. Keep `CAS` and every file that is
  part of the new package, even when a new library reuses a v1 name. Delete
  the remaining names from the table, `CASEVO` and `CVTEST` included.

Only delete names that appear in the table. Other programs that start with `CV`
are not MicroCAS files. If you edited a MicroCAS file yourself, keep a copy before
deleting it.

## First checks

Use RAD mode for these examples. Type each expression and press **ENTER**. F1 to
F4 open the command menu on its Algebra, Calculus, Trig and More tabs; **MATH**
opens the tab you used last (Algebra at first). Type letters with **ALPHA**.
Equivalent reordered expressions are acceptable.

| Input | Expected result |
|---|---|
| `7-2*3+8/4^1` | `3`; the edit line must show exactly these characters (it checks the Evo's ÷ × − + and x^n keys) |
| `1/3+1/6` | `1/2`, drawn as a fraction |
| `expand((x+1)^3)` | `x^3+3*x^2+3*x+1` |
| `solve(x^2-5*x+6,x)` | `x=2,x=3` |
| `diff(x^3,x)` | `3*x^2` |
| `integrate(x^2,x)` | `x^3/3`, with `+ C` drawn right after it on the same row |
| `limit(sin(x)/x,x,0)` | `1` |
| `sum(k^2,k,1,10)` | `385` |
| `grad(x*y,[x,y])` | `[y,x]` |
| `solve(x^2-5*x+6>0,x)` | `x<2 or x>3`; `>` is in the relation picker (2nd MATH) |
| `solve(sin(x)=1/2,x)` | `x=pi/6,x=5*pi/6`, with `x in [0,2pi)` in the row above the edit line: the list covers one period |
| `x^2\|x=3` | `9`; `\|` is number 8 of the relation picker |
| `cross([1,2,3],[4,5,6])` | `[-3,6,-3]` |
| `tangent(x^2,x,1)` | `y=2*x-1` |
| `nCr(5,2)` | `10` (`ncr` works too) |
| `desolve([dv/dt=-2(v+17),v(0)=-47])` | `v=-30*e^(-2*t)-17`; then **ENTER** on the empty line shows 8 steps, from `Separate variables` to `Solve for v`. `desolve(` is number 4 of F4 |
| `integrate(1/(2+cos(x)),x,0,2*pi)` | `2*sqrt(3)*pi/3`; one of the heaviest commands for memory |

Then try `sqrt(2)` and press **F5** (or < >) to request its decimal form: the
label at the top right changes from `exact` to `decimal`. Press up: the last
answer is highlighted; press left to highlight its input, then **ENTER** to copy
it into the edit line. Press up again and **CLEAR** to delete that entry from the
history. While a longer calculation is running, press **CLEAR** to
cancel, then check that `2+3` still returns `5`.

## Everyday controls

| Key | Action |
|---|---|
| F1 / Y= (`Alg`) | Command menu on the Algebra tab; left/right changes tabs |
| F2 / WINDOW (`Calc`) | Command menu on the Calculus tab |
| F3 / ZOOM (`Trig`) | Command menu on the Trig tab |
| F4 / TRACE (`More`) | Command menu on the More tab |
| F5 / GRAPH (`Forms`), < > | Next available form of the highlighted or last answer (exact, decimal, ...); its name is shown at the top right. Nothing without an answer |
| MATH | Command menu on the tab used last (Algebra at first) |
| 2nd F1 (`All`) | All commands, A to Z; ALPHA letters find a command |
| 2nd F2 (`Tmpl`) | Template picker (as 2nd fraction key) |
| 2nd F3 (`Test`) | Relation picker (as 2nd MATH) |
| 2nd F4 (`Setup`), MODE | Angle mode, session clearing, About |
| 2nd F5 (`Help`) | Help for the command around the caret; ENTER inserts its example |
| VARS | Ans, stored variables, and functions |
| Up/down | Up from the edit line scrolls the history; in the history, up/down move between entries (2nd: 5 at a time). `Press up for earlier entries` at the top means older entries are hidden above |
| Left/right in the history | Left highlights the input, right the answer; a wide answer scrolls first |
| ENTER on the empty line | After a derivative, integral, limit, solved equation or differential equation, while the row above the entry reads `ENTER: steps`: show the working step by step (up/down one step, right a page, CLEAR back). The first time in a session takes longer. `No steps; the answer is OK` means the method has no steps yet; the answer is unaffected. `Steps need too much memory` means the working of this input is larger than the free memory; the answer is unaffected, and a restart helps only after a long session. After any other answer, or after CLEAR dismissed the answer, ENTER repeats the last input |
| ENTER in the history | Copy the highlighted input or answer into the edit line at the caret |
| CLEAR in the history | Delete the highlighted entry (input and answer); Ans and variables stay |
| 2nd ENTER | Recall earlier inputs into the edit line |
| Left/right | Move the caret; with an empty editor, scroll the answer |
| DEL | Backspace; `ans()` is removed as one unit |
| CLEAR | Clear the edit line, close a menu, or cancel a calculation. Down past the newest entry leaves the history |
| 2nd MATH | Relation picker: `= != < <= > >= !`, and `\|` for a substitution |
| 2nd 0 | All commands |
| Fraction key | Stacked fraction: numerator box over denominator box |
| 2nd fraction key | Template picker: square and nth root, e^x, 10^x, log base b, absolute value, integral, d/dx, nth derivative, sum, limit. Every box starts empty; optional boxes (log base, derivative order, limit direction, both integral bounds) may stay empty |
| 2nd x^n | nth root template, index box first (`surd(8,3)` is `2`) |
| 2nd MODE | Quit to Python |

Menus and the catalog list commands by the names the TI-Nspire CX II CAS uses
(Simplify, Solve, Derivative, Integral, Taylor Polynomial, Convert to Decimal,
...); ALPHA find matches the name or the command itself (`diff` finds
Derivative). A command arrives with an empty box for each argument, and the row above the edit line explains
the box the caret is in and whether it is required, for example `Expr. to
simplify (required)` or `Order (empty: 1)`, which says what an empty box means.
Optional boxes may stay empty; ENTER moves to an empty required box and shows
`Fill in the empty box`.

Starting with `+`, `-`, `*`, `/`, a power key, or STO uses the previous answer.
Use the separate **(-)** key to begin a negative number. **2nd (-)** inserts
`ans()`; **2nd .** inserts `i`; **ALPHA .** inserts the prime in `y'`. **2nd ÷**
inserts `pi`, **2nd ×** inserts `e`, and **2nd −** / **2nd +** insert `[` and `]`.
These 2nd keys follow the TI-84 Plus CE labels by key position; if a label
printed on your Evo keypad says otherwise, report the key and what it typed.

Things to know about the answers:

- A stored variable is replaced by its value before a command sees it. After `3=>y`,
  `diff(x^2*y,x,y)` is a third derivative, not a mixed partial. Type `purge(y)` first.
- A trigonometric equation lists the solutions of one period. The row above the edit line says which:
  `x in [0,2pi)`, `[0,360)` in degree mode, or `One period only`.
- `desolve` solves for `t` when you type `dy/dt`, or when the line has a t and no x; otherwise the variable is
  `x`. Any single letter can be the function. [WORKSHEET-7.md](notes/WORKSHEET-7.md) shows what to type for
  each kind of problem.
- An inequality whose solution cannot be proved complete is refused with `Cannot solve`. This includes
  trigonometric ones, parameters such as `a*x>1`, and `floor`, `gcd`, `min` or `max` of the unknown.
- A name that CAS does not know before `(` gives `Unknown function`. Between a letter and a number
  function type `*`: `x*gcd(4,6)`.

History, stored variables/functions, and settings belong to the current run.
Quit and restart starts a fresh session. Large or unsupported expressions may
remain symbolic or return a size/time/memory message. Exact finite sums that exceed the
bounded accumulator stay written as `sum(...)` or `riemann(...)`. Some combinations of
giant powers return `Number too large`; ordinary exact and complex arithmetic are retained.

## Memory

The EVO probes measured **185,296 bytes of free Python heap** at the start of a
small program and 173,360 bytes after importing `ti_plotlib`, `ti_graphics`,
`ti_image` and more, which MicroCAS does not import. The build runs the compiled
packs on native 32-bit MicroPython v1.12: startup on a 95,000-byte total heap,
`2+3` and long 2D lines at 173,360 bytes, nine commands with heavy definite integrals
at 189,776 bytes, the steps of nine commands at 189,776 bytes, and 55 diagnostic calculations
at 212,000 bytes. Steps need more memory than the answer did: the steps of the
longest integrals may show `Steps need too much memory` where their answers fit. Graphics are stubbed, so
these are not calculator measurements. **MODE > About MicroCAS** shows the free
heap. When a calculation runs out of memory, CAS restarts its engine once by itself: the top row
shows `Restarting engine...`, the history and the variables stay, the calculation runs again, and
the top row then shows `Restarted` and the time. If that does not help, it shows `Out of memory: restart
CAS`. The next command usually still works; to get all the memory back, quit (2nd MODE) and run
CAS again. The 55-case diagnostic program (`CVTEST`) is a
developer tool built and run in CI; it is not part of the package.

If CAS fails before drawing its first screen, keep the complete traceback and
any free-heap value. A traceback that names a `CVP` or `CVF` file
means v1 files are still running; see
[Remove an earlier version](#remove-an-earlier-version). Restarting Python
creates a fresh session. Small programs in `probe/` can measure device
capabilities without loading the CAS.

For a failed check, keep the expression, displayed result/error, calculator OS
version, and a screen capture. TI Connect Evo's **Capture Screen** page can save
the display. The repository's `docs/notes/UI.md` describes the implementation
and desktop coverage.
