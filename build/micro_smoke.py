"""Prepare native MicroPython smoke tests of the actual multi-file release.

    python build/micro_smoke.py
    python build/micro_smoke.py --run /path/to/micropython --heap 512000

This is not an EVO emulator: native object sizes, recursion limits, graphics and
keyboard behavior differ. In particular a 64-bit Unix build cannot establish the
calculator's heap requirements. Shims allocate no framebuffer or draw transcript.
Without --run this command only writes files and prints reproducible commands.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]

# ERROR keeps the first text that no suite may draw. A soft restart (ui.drop) is one: it would hide
# a command that no longer fits its heap behind seconds of reloading. Only ui_restart wants it.
GRAPHICS = '''# Minimal native-MicroPython smoke shim for ti_draw; no framebuffer or transcript.
# fill_rect raises like the device below width/height 2 (docs/notes/FASTBOOT.md).
ERROR = None
def get_screen_dim():
    return [319, 209]
def set_color(r, g, b):
    pass
def fill_rect(x, y, w, h):
    if w < 2 or h < 2:
        raise ValueError('tidrawException')
def draw_line(x1, y1, x2, y2):
    pass
def clear():
    pass
def draw_text(x, y, text):
    global ERROR
    low = text.lower()
    if ERROR is None:
        for bad in ('internal error', 'display error', 'out of memory',
                    'expression too complex', 'interrupted', 'restarting engine'):
            if bad in low:
                ERROR = text
                break
'''

SYSTEM = '''# Replay 2+3 ENTER, then 2nd MODE; probe pages always receive ENTER.
import gc
import sys
# The runners execute with cwd set to this directory. Avoid interning the host
# checkout's absolute path once per imported page in the constrained heap.
sys.path[0]=''
KEYS = (93, 85, 94, 105, 21, 22)
BLOCK, ENGINE, SHED, AUX = @NAMES@
POS = 0
PROBE = False
class ScriptExhausted(BaseException):
    pass
def escape():
    return False
def get_key():
    return 0
def wait_key():
    global POS
    if PROBE:
        return 105
    if POS == 0 or POS == 4:
        gc.collect()
        print('heap %s: %d' % ('boot' if POS == 0 else 'result', gc.mem_free()))
        if POS == 0:
            # ui.BALLAST, the boot block: 'heap boot' counts it as used while it is held.
            u = sys.modules.get('CASUI')
            b = getattr(u, BLOCK, None) if u is not None else None
            print('boot block held: %d' % (len(b) if b is not None else 0))
        print('packs loaded: ' + ' '.join(sorted(m for m in sys.modules
                                                  if m.startswith('CAS') and m != 'CAS')))
        r = getattr(sys.modules.get('CASUI'), ENGINE, None) if POS == 4 else None
        if r is not None:
            # What is left once the idle input/printer/aux packs (a cache that room() keeps
            # while it can) give way: comparable across builds whatever stayed cached.
            while getattr(r, SHED)() or getattr(r, SHED)(None, getattr(r, AUX)):
                pass
            gc.collect()
            print('heap result, idle packs shed: %d' % gc.mem_free())
    if POS >= len(KEYS):
        raise ScriptExhausted('UI did not quit after 2nd MODE')
    key = KEYS[POS]
    POS += 1
    return key
'''

UI = '''# Import the unchanged release and run its real module-level event loop.
import gc
import ti_system as TS
import ti_draw as G
gc.collect()
print('Native MicroPython smoke; not an EVO emulator')
print('heap initial: %d' % gc.mem_free())
import CAS
assert TS.POS == len(TS.KEYS), 'key replay did not finish'
assert G.ERROR is None, G.ERROR
R = CAS.R
assert getattr(R, {ans}) == '5', ('wrong answer', getattr(R, {ans}))
assert len(getattr(R, {hist})) == 1, 'expected one evaluated input'
assert getattr(R, {hist})[0][2] == 'ans', getattr(R, {hist})[0]
print('UI PASS: 2+3 = 5; normal quit')
'''

# Typed through tests/support/keyscript.py, so the key stream follows the MathPrint editor
# (docs/notes/MATHPRINT.md 11.1): autoclosed calls, x^n boxes; tests/test_mathprint_keys.py
# checks that each command is typed back to the same text and answer.
UI_CASES = (
    ('2+3', '5'),
    ('integrate(1/(2+cos(x)),x,0,2*pi)', '2*sqrt(3)*pi/3'),
    ('integrate(integrate(x*y,y,0,x),x,0,1)', '1/8'),
    ('polararea(2*cos(t),t,0,pi)', 'pi'),
    ('paramarea(t-sin(t),1-cos(t),t,0,2*pi)', '3*pi'),
    ('arclen(x^(3/2),x,0,4)', '8*(10*sqrt(10)-1)/27'),
    ('integrate(floor(x),x,0,25)', '300.0'),
    ('integrate(floor(x^2),x,0,2)', '1.8537356301'),
    ('2+3', '5'),
)


# The everyday definite integrals, back to back in one session (docs/notes/FASTBOOT.md, "Definite
# integrals"). CI runs them at 177,456: every layout tried passes from 175,408, the session needed
# 184,640 before the two routes, and at 173,360 that build failed 7 of the 8 integrals.
DEFINITE_CASES = (
    ('integrate(1/x,x,1,2)', 'ln(2)'),
    ('integrate(ln(x),x,1,2)', '2*ln(2)-1'),
    ('integrate(1/(1+x^2),x,0,1)', 'pi/4'),
    ('integrate(x/(x^2+1),x,0,1)', 'ln(2)/2'),
    ('integrate(1/(x^2-1),x,2,3)', '-(ln(2)-ln(3))/2'),
    ('integrate(sqrt(1-x^2),x,0,1)', 'pi/4'),
    ('integrate(e^(-x^2),x,0,1)', '0.746824132812427'),
    ('integrate(floor(x),x,0,3)', '3.0'),
    ('2+3', '5'),
)


# A long session: about 20 mixed calculus commands, mostly partial fractions, back to back. 1.2.0
# reported Out of memory for 1 to 4 of them at 173,360-185,680 bytes. CI runs it at 173,360: since
# 1.3.0 every layout passes from 161,360 (docs/notes/FASTBOOT.md, "Garbage between nodes").
LONG_CASES = (
    ('integrate(1/(x^2-1),x)', 'ln(abs((x-1)/(x+1)))/2'),
    ('diff(x^3*ln(x),x)', 'x^2+3*x^2*ln(x)'),
    ('integrate((x+1)/(x^2-x),x)', '2*ln(abs(x-1))-ln(abs(x))'),
    ('integrate(x^2*e^x,x)', 'x^2*e^x-2*x*e^x+2*e^x'),
    ('integrate(1/(x^3+1),x)', 'sqrt(3)*atan(sqrt(3)*(2*x-1)/3)/3+ln(abs(x+1))/3-ln(abs(-x^2+x-1))/6'),
    ('limit(sin(3*x)/x,x,0)', '3'),
    ('integrate(x*atan(x),x)', 'x^2*atan(x)/2-x/2+atan(x)/2'),
    ('integrate((3*x+5)/(x^2+3*x+2),x)', '2*ln(abs(x+1))+ln(abs(x+2))'),
    ('solve(x^2-5*x+6=0,x)', 'x=2,x=3'),
    ('integrate(1/(x*(x+1)^2),x)', '1/(x+1)+ln(abs(x))-ln(abs(x+1))'),
    ('integrate(e^(3*x)*sin(2*x),x)', 'e^(3*x)*(3*sin(2*x)-2*cos(2*x))/13'),
    ('integrate(sec(x)^3,x)', '(sec(x)*tan(x)+ln(abs(sec(x)+tan(x))))/2'),
    ('integrate((x^2+1)/(x^3-x),x)', '-ln(abs(x))+ln(abs(x+1))+ln(abs(x-1))'),
    ('diff(sin(x^2)/x,x)', '2*cos(x^2)-sin(x^2)/x^2'),
    ('integrate(1/(x^2+2*x+5),x)', 'atan((x+1)/2)/2'),
    ('integrate(x^3/(x^2+1),x)', 'x^2/2-ln(abs(x^2+1))/2'),
    ('integrate(sqrt(4*x^2+1),x)', 'x*sqrt(4*x^2+1)/2+ln(4*abs(2*x+sqrt(4*x^2+1)))/4'),
    ('integrate(1/(x^4-1),x)', '-atan(x)/2-ln(abs(x+1))/4+ln(abs(x-1))/4'),
    ('integrate(x/(x^2+1),x,0,1)', 'ln(2)/2'),
    ('integrate((2*x+3)/(x^2+2*x+5),x)', 'atan((x+1)/2)/2+ln(abs(x^2+2*x+5))'),
    ('2+3', '5'),
)


# The commands and syntax of 1.3.0 in one session, with menus opened between them (the third entry
# of a row is typed before its command): a menu loads its pack beside the engine and the families.
NEW_CASES = (
    ('solve(x^2-5*x+6>0,x)', 'x<2 or x>3'),
    ('x^2*y|x=3', '9*y'),
    ('gcd(84,36)+lcm(4,6)', '24', '{f4}{down}{clear}'),
    ('tangent(sin(x),x,pi/3)', 'y=x/2+sqrt(3)/2-pi/6'),
    ('[1,2,3]+2*[4,5,6]', '[9,12,15]'),
    ('solve(ln(x)+ln(x-1)=ln(2),x)', 'x=2', '{f2}{right}{clear}'),
    ('csquare(2*x^2-3*x+1,x)', '2*(x-3/4)^2-1/8'),
    ('integrate(e^(-x^2),x,-oo,oo)', 'sqrt(pi)'),
    ('curl([-y,x,0],[x,y,z])', '[0,0,2]'),
    ('solve(abs(x-2)<3,x)', '-1<x<5', '{2nd,f1}{down}{down}{clear}'),
    ('diff(sin(x*y),x,2,y)', '-x*y^2*cos(x*y)-2*y*sin(x*y)'),
    ('max(sqrt(2),3/2)', '3/2'),
    ('solve(sin(2*x)=cos(x),x)', 'x=pi/6,x=pi/2,x=5*pi/6,x=3*pi/2'),
    ('quo(x^3-1,x-2,x)', 'x^2+2*x+4', '{f1}{clear}'),
    ('rem(x^3-1,x-2,x)', '7'),
    ('integrate(sin(x)^2/x^2,x,0,oo)', 'pi/2'),
    ('div([x^2,x*y,z],[x,y,z])', '3*x+1'),
    ('integrate(a*x^2,x,0,1)|a=3', '1', '{2nd,f5}{clear}'),
    ('solve(e^(2*x)-3*e^x+2>0,x)', 'x<0 or x>ln(2)'),
    ('integrate([1,2]*x,x,0,1)', '[1/2,1]'),
    ('2+3', '5', '{f2}{clear}'),
)


def long_ui(names, cases=LONG_CASES, marker='UI LONG'):
    """Type every case in one session; list each command whose answer differs, then fail."""
    sys.path.insert(0, str(ROOT / 'tests/support'))
    import keyscript
    script = ''.join(''.join(c[2:]) + c[0] + '{enter}' for c in cases) + '{2nd,mode}'
    keys = tuple(keyscript.parse(script))
    assert all(type(key) is int for key in keys)
    return '''import gc
import ti_system as TS
import ti_draw as G
TS.KEYS={keys}
import CAS
assert TS.POS==len(TS.KEYS), 'key replay did not finish'
assert G.ERROR is None,G.ERROR
history=getattr(CAS.R,{hist})
expected={expected}
commands={commands}
assert len(history)==len(expected),history
bad=0
for i in range(len(expected)):
 if history[i][2]!='ans' or history[i][1]!=expected[i]:
  bad+=1
  print('FAILED %d %s: %r' % (i+1,commands[i],history[i][1]))
gc.collect()
print('heap at end: %d' % gc.mem_free())
assert not bad,'%d of %d commands failed' % (bad,len(expected))
print({done})
'''.format(keys=repr(keys), hist=repr(names.get('HIST', 'HIST')),
           expected=repr(tuple(c[1] for c in cases)),
           commands=repr(tuple(c[0] for c in cases)),
           done=repr('%s PASS: %d commands; normal quit' % (marker, len(cases))))

def calculus_ui(names, cases=UI_CASES, marker='UI CALCULUS'):
    """Replay the heap-sensitive cases through real editing and result drawing."""
    sys.path.insert(0, str(ROOT / 'tests/support'))
    import keyscript
    script = ''.join(command + '{enter}' for command, _ in cases) + '{2nd,mode}'
    keys = tuple(keyscript.parse(script))
    assert all(type(key) is int for key in keys)
    return '''import ti_system as TS
import ti_draw as G
TS.KEYS={keys}
import CAS
assert TS.POS==len(TS.KEYS), 'key replay did not finish'
assert G.ERROR is None,G.ERROR
history=getattr(CAS.R,{hist})
expected={expected}
assert len(history)==len(expected),history
for row,want in zip(history,expected):
 assert row[2]=='ans' and row[1]==want,row
assert getattr(CAS.R,{ans})=='5'
print({done})
'''.format(keys=repr(keys), hist=repr(names.get('HIST', 'HIST')),
           ans=repr(names.get('ANS', 'ANS')), expected=repr(tuple(value for _, value in cases)),
           done=repr('%s PASS: %d commands; normal quit' % (marker, len(cases))))

# MathPrint lines typed after a first result (docs/notes/MATHPRINT.md 0.8, 5.3): with the
# engine loaded, a 2D layout that runs out of memory frees the idle families and soft packs and
# tries again, so ordinary long lines stay 2D (ED1D false) at the documented minimum heap.
EDIT_LINES = (
    'sum((k^2+1)/(k^3+2k+1),k,1,10)+integrate(sqrt(x^2+1)/(x+1),x,0,1)+diff(x^3/(x^2+1),x)+1',
    '{frac}1{down}x^2{right}{right}+' * 6,
    'sum((k^2+1)/(k^3+2k+1),k,1,10)+integrate(sqrt(x^2+1)/(x+1),x,0,1)+diff(x^3/(x^2+1),x)+1'
    '+sqrt(x^2+1)/(x+2)+x^3',
)


def edit_ui(names):
    """Type each EDIT_LINES line after 2+3 ENTER and record (len(LINE), ED1D) before CLEAR."""
    sys.path.insert(0, str(ROOT / 'tests/support'))
    import keyscript
    keys = list(keyscript.parse('2+3{enter}'))
    watch = []
    for line in EDIT_LINES:
        keys.extend(keyscript.parse(line))
        watch.append(len(keys))
        keys.extend(keyscript.parse('{clear}'))
    keys.extend(keyscript.parse('{2nd,mode}'))
    assert all(type(key) is int for key in keys)
    return '''import sys
import ti_system as TS
import ti_draw as G
TS.KEYS={keys}
WATCH={watch}
STATES=[]
_wait=TS.wait_key
def wait():
    if TS.POS in WATCH:
        u=sys.modules['CASUI']
        STATES.append((len(getattr(u,{line})),getattr(u,{flat})))
    return _wait()
TS.wait_key=wait
import CAS
assert TS.POS==len(TS.KEYS), 'key replay did not finish'
assert G.ERROR is None,G.ERROR
assert len(STATES)==len(WATCH),STATES
for n,flat in STATES:
 assert n>=70 and not flat,('a long 2D line went 1D',STATES)
assert max(n for n,flat in STATES)>=120,STATES
assert getattr(CAS.R,{ans})=='5' and len(getattr(CAS.R,{hist}))==1
print('UI EDIT PASS: %d long 2D lines stay 2D; normal quit' % len(STATES))
'''.format(keys=repr(tuple(keys)), watch=repr(tuple(watch)),
           line=repr(names.get('LINE', 'LINE')), flat=repr(names.get('ED1D', 'ED1D')),
           ans=repr(names.get('ANS', 'ANS')), hist=repr(names.get('HIST', 'HIST')))

# Step-by-step working (docs/notes/STEPS.md): each command, then ENTER on the empty line for
# its steps, a walk through the steps screen and CLEAR. (command, answer, least number of steps)
STEPS_CASES = (
    ('diff(x^2*sin(x),x)', 'x^2*cos(x)+2*x*sin(x)', 4),
    ('integrate(x*cos(x^2),x)', 'sin(x^2)/2', 6),
    ('integrate((x+1)/(x^2-x),x)', '2*ln(abs(x-1))-ln(abs(x))', 4),
    ('integrate(x*e^x,x)', 'x*e^x-e^x', 5),
    ('integrate(x/(x^2+1),x,0,1)', 'ln(2)/2', 5),
    ('integrate(1/(2+cos(x)),x,0,2*pi)', '2*sqrt(3)*pi/3', 9),
    ('solve(x^2+x-1=0,x)', 'x=-(sqrt(5)+1)/2,x=(sqrt(5)-1)/2', 6),
    ('limit((1-cos(x))/x^2,x,0)', '1/2', 4),
    ('diff(sin(x^2)/x,x)', '2*cos(x^2)-sin(x^2)/x^2', 4),
    ('2+3', '5', 0),
)

# The integrals of the 2026-11-21 EVO hardware session, back to back with their steps opened
# (docs/notes/HISTORY.md): 83acf70 ran out of memory on the third, bb64b1c passed all five on the EVO
# and on cas32 at 173,360 B with 13,904 B free at the end. A peak-RAM regression in a walk, or
# memory a steps job leaves behind for the next command, fails here before it reaches a user.
SESSION_CASES = (
    ('integrate(x^2*e^x,x)', 'x^2*e^x-2*x*e^x+2*e^x', 8),
    ('integrate(e^(3*x)*sin(2*x),x)', 'e^(3*x)*(3*sin(2*x)-2*cos(2*x))/13', 8),
    ('integrate(x*atan(x),x)', 'x^2*atan(x)/2-x/2+atan(x)/2', 8),
    ('integrate((2*x+3)/(x^2+2*x+5),x)', 'atan((x+1)/2)/2+ln(abs(x^2+2*x+5))', 13),
    ('integrate(sqrt(4*x^2+1),x)', 'x*sqrt(4*x^2+1)/2+ln(4*abs(2*x+sqrt(4*x^2+1)))/4', 13),
    ('2+3', '5', 0),
)

# Differential equations with their steps (docs/notes/STEPS.md), other commands between them.
ODE_CASES = (
    ("desolve([y'=-2(y+17),y(0)=-47],y)", 'y=-30*e^(-2*x)-17', 8),
    ('diff(x^2*sin(x),x)', 'x^2*cos(x)+2*x*sin(x)', 4),
    ("desolve([y'=y/5*(1-y/100),y(0)=3],y)", 'y=100/(97*e^(-x/5)/3+1)', 13),
    ('limit(100/(1+97/3*e^(-x/5)),x,inf)', '100', 3),
    ("desolve([y'=2y-4x,y(0)=-1],y)", 'y=2*x-2*e^(2*x)+1', 8),
    ('integrate(x*e^x,x)', 'x*e^x-e^x', 5),
    ('desolve([dp/dt=k(600-p),p(0)=200,p(2)=500],p)', 'p=600-400*2^(-t),k=ln(2)', 15),
    ('solve(600-400e^(-2k)=500,k)', 'k=ln(2)', 5),
    ('desolve([dy/dt=1.2y(1-y),y(0)=0.1],y)', 'y=1/(9*e^(-1.2*t)+1)', 13),
    ("desolve([y'=x/y,y(0)=-3],y)", 'y=-sqrt(x^2+9)', 7),
    ('2+3', '5', 0),
)


def steps_ui(names, cases=STEPS_CASES, marker='UI STEPS'):
    """Type each case's command, open its steps and record len(R.STEPS) on the screen."""
    sys.path.insert(0, str(ROOT / 'tests/support'))
    import keyscript
    keys = []
    watch = []
    for command, _, n in cases:
        keys.extend(keyscript.parse(command + '{enter}'))
        if n:
            keys.extend(keyscript.parse('{enter}'))
            watch.append(len(keys))         # the steps screen waits for this key
            keys.extend(keyscript.parse('{right}{right}{down}{up}{left}{clear}'))
    keys.extend(keyscript.parse('{2nd,mode}'))
    assert all(type(key) is int for key in keys)
    return '''import sys
import gc
import ti_system as TS
import ti_draw as G
TS.KEYS={keys}
WATCH={watch}
SEEN=[]
_wait=TS.wait_key
def wait():
    if TS.POS in WATCH:
        r=getattr(sys.modules['CASUI'],{run})
        SEEN.append(len(getattr(r,{steps}))-1)
        gc.collect()
        print('steps on screen: %d, heap %d' % (SEEN[-1], gc.mem_free()))
    return _wait()
TS.wait_key=wait
import CAS
assert TS.POS==len(TS.KEYS), 'key replay did not finish'
assert G.ERROR is None,G.ERROR
history=getattr(CAS.R,{hist})
expected={expected}
assert len(history)==len(expected),history
for row,want in zip(history,expected):
 assert row[2]=='ans' and row[1]==want,row
least={least}
assert len(SEEN)==len(least),SEEN
for got,want in zip(SEEN,least):
 assert got>=want,('steps missing',SEEN,least)
assert getattr(CAS.R,{steps})==[]
print({done} % (len(expected), len(SEEN)))
'''.format(keys=repr(tuple(keys)), watch=repr(tuple(watch)),
           run=repr(names.get('R', 'R')), steps=repr(names.get('STEPS', 'STEPS')),
           hist=repr(names.get('HIST', 'HIST')),
           expected=repr(tuple(value for _, value, _ in cases)),
           least=repr(tuple(n for _, _, n in cases if n)),
           done=repr(marker + ' PASS: %d commands, %d with steps; normal quit'))


# The soft restart (docs/notes/FASTBOOT.md) on the real runtime: before each ENTER the loaded
# engine's run.MEMFREE reports an empty heap, so the command fails twice and must pass in the next
# engine, with everything the session holds. (keys, answer or None for the steps of the last one)
RESTART_CASES = (
    ('integrate(x^2,x,0,a)', '8/3'),
    ('diff(f(x)*sin(x),x)', '(2*x+1)*cos(x)+2*sin(x)'),
    ('', None),
    ('solve(x^2-5x+6,x)', 'x=2,x=3'),
    ('integrate(x*e^x,x)', 'x*e^x-e^x'),
    ('', None),
    ('limit(sin(a*x)/x,x,0)', '2'),
)
RESTART_LEAK = 2048         # bytes the third round may have less than the second, at the least


def restart_ui(names, cases=RESTART_CASES):
    """Fail every case in its engine, in three rounds: each needs one restart, and the third
    round finds the heap of the second (the first interns names and fills the history page)."""
    cases = cases * 3
    sys.path.insert(0, str(ROOT / 'tests/support'))
    import keyscript
    keys = list(keyscript.parse('2=>a{enter}f(x)=a*x+1{enter}'))
    arm = []
    for command, answer in cases:
        keys.extend(keyscript.parse(command))
        arm.append(len(keys))               # wait_key is about to return this ENTER
        keys.extend(keyscript.parse('{enter}'))
        if answer is None:
            keys.extend(keyscript.parse('{down}{clear}'))
    keys.extend(keyscript.parse('{2nd,mode}'))
    assert all(type(key) is int for key in keys)
    return '''import sys
import gc
import ti_system as TS
import ti_draw as G
TS.KEYS={keys}
ARM={arm}
FREE=[]
DONE=[]
_wait=TS.wait_key
def empty():
    return 0
def wait():
    if G.ERROR=='Restarting engine...':
        G.ERROR=None
        DONE.append(TS.POS)
        r=getattr(sys.modules['CASUI'],{run})
        if not getattr(r,{steps}):
            getattr(r,{evict})()
            FREE.append(gc.mem_free())
            print('heap after restart %d: %d' % (len(DONE),FREE[-1]))
    if TS.POS in ARM:
        setattr(getattr(sys.modules['CASUI'],{run}),{memfree},empty)
    return _wait()
TS.wait_key=wait
import CAS
assert TS.POS==len(TS.KEYS), 'key replay did not finish'
assert G.ERROR is None,G.ERROR
assert DONE==[p+1 for p in ARM],('restarts',DONE,ARM)
rows=[r[1] for r in getattr(CAS.R,{hist})]
assert rows=={rows},rows
assert getattr(CAS.R,{vars})=={{'a':'2'}} and list(getattr(CAS.R,{funcs}))==['f']
n=len(FREE)//3
assert min(FREE[2*n:])>=min(FREE[n:2*n])-{leak},('heap lost',FREE)
print('UI RESTART PASS: %d restarts; normal quit' % len(DONE))
'''.format(keys=repr(tuple(keys)), arm=repr(tuple(arm)), leak=RESTART_LEAK,
           run=repr(names.get('R', 'R')), steps=repr(names.get('STEPS', 'STEPS')),
           evict=repr(names.get('evict_all', 'evict_all')),
           memfree=repr(names.get('MEMFREE', 'MEMFREE')), hist=repr(names.get('HIST', 'HIST')),
           vars=repr(names.get('VARS', 'VARS')), funcs=repr(names.get('FUNCS', 'FUNCS')),
           rows=repr(['2', 'f(x) defined'] + [a for _, a in cases if a is not None]))


# run.squeeze moves the live session (docs/notes/FASTBOOT.md) in the middle of commands. Every call
# is wrapped: the history, Ans, variables, functions, steps, the line being edited and all nodes
# must read the same after it as before, and the first import after every third call fails for lack
# of memory. MOVES_LINE is typed with a relocation of everything between any two keys.
MOVES_CASES = (
    ('2=>a', '2'),
    ('f(x)=a*x+1', 'f(x) defined'),
    ('integrate(x^2,x,0,a)', '8/3'),
    ('diff(f(x)*sin(x),x)', '(2*x+1)*cos(x)+2*sin(x)'),
    ('', None),
    ('solve(x^2-5x+6,x)', 'x=2,x=3'),
    ('simplify(sin(x)^2+cos(x)^2)', '1'),
    ('integrate(x*e^x,x)', 'x*e^x-e^x'),
    ('', None),
    ('x^2=>b', 'x^2'),
)
MOVES_LINE = ('f(3)+a', '9')
MOVES_LAST = ('ans()+f(a)', '14')


def moves_ui(names):
    """One session in which every relocation is compared and imports fail right after some."""
    sys.path.insert(0, str(ROOT / 'tests/support'))
    import keyscript
    keys = []
    for command, answer in MOVES_CASES:
        keys.extend(keyscript.parse(command + '{enter}'))
        if answer is None:
            keys.extend(keyscript.parse('{down}{clear}'))
    first = len(keys)
    keys.extend(keyscript.parse(MOVES_LINE[0] + '{enter}'))
    last = len(keys)
    keys.extend(keyscript.parse(MOVES_LAST[0] + '{enter}{2nd,mode}'))
    assert all(type(key) is int for key in keys)
    rows = [a for _, a in MOVES_CASES + (MOVES_LINE, MOVES_LAST) if a is not None]
    dev = dict((n, repr(names.get(n, n))) for n in (
        'R', 'HIST', 'ANS', 'VARS', 'FUNCS', 'SET', 'STEPS', 'LINE', 'CUR', 'NN', 'N',
        'squeeze', 'evict_all'))
    return '''import sys
import gc
import ti_system as TS
import ti_draw as G
TS.KEYS={keys}
CALLS=[0]*6     # relocations, with nodes, history texts moved, failed imports, while typing, restarts
ARM=[0]
SEEN=[]
_import=__import__
def fail(n,*a):
    if ARM[0]:
        ARM[0]=0
        CALLS[3]+=1
        raise MemoryError()
    return _import(n,*a)
def hook():
    u=sys.modules['CASUI']
    r=getattr(u,{R})
    if r is None or r in SEEN:
        return
    SEEN.append(r)
    k=sys.modules['CASK1']
    old=getattr(r,{squeeze})
    def text():
        h=getattr(r,{HIST})
        return repr((h,getattr(r,{ANS}),sorted(getattr(r,{VARS}).items()),
            sorted(getattr(r,{FUNCS}).items()),getattr(r,{SET}),getattr(r,{STEPS}),
            getattr(r,{LINE}),getattr(u,{LINE}),getattr(u,{CUR})))
    def nodes():
        return repr(getattr(k,{N})[:getattr(k,{NN})])
    def moved():
        h=getattr(r,{HIST})
        a=(text(),nodes())
        i=[id(e[1]) for e in h]
        old()
        assert (text(),nodes())==a,'the session changed'
        CALLS[0]+=1
        CALLS[1]+=getattr(k,{NN})>20
        CALLS[2]+=i!=[id(e[1]) for e in h]
        if CALLS[0]%3==0:
            ARM[0]=1
    setattr(r,{squeeze},moved)
    setattr(r,'__import__',fail)
_wait=TS.wait_key
def wait():
    if G.ERROR=='Restarting engine...':     # two failed imports in one command: allowed here
        G.ERROR=None
        CALLS[5]+=1
    hook()
    r=getattr(sys.modules['CASUI'],{R})
    ARM[0]=0
    if r is not None and {first}<TS.POS<{last}:
        CALLS[4]+=1
        getattr(r,{evict_all})()
        ARM[0]=0
    return _wait()
TS.wait_key=wait
import CAS
assert TS.POS==len(TS.KEYS),'key replay did not finish'
assert G.ERROR is None,G.ERROR
rows=[e[1] for e in getattr(CAS.R,{HIST})]
assert rows=={rows},rows
assert getattr(CAS.R,{VARS})=={{'a':'2','b':'x^2'}} and list(getattr(CAS.R,{FUNCS}))==['f']
print('relocations %d, with nodes %d, history texts moved %d, failed imports %d, typing %d, restarts %d' % tuple(CALLS))
assert min(CALLS[:5])>0,CALLS
print('UI MOVES PASS: the session is the same after every relocation; normal quit')
'''.format(keys=repr(tuple(keys)), first=first, last=last, rows=repr(rows), **dev)


# The interned-name pool (docs/notes/STEPS.md, "The name pool"): MicroPython allocates one block of
# 5,136 bytes when name 1,261 is interned, for good and wherever it fits, so no session may reach
# that name. This one opens a steps screen, loads every pack and interns every one-character
# string, which is more than a session can do, then counts the names still free. The shims and the
# script add about 40 names the calculator does not intern; its own count is not known.
NAMES_LEAST = 8


def names_ui(packs):
    """One steps job, every pack, every character; then at least NAMES_LEAST names are free."""
    sys.path.insert(0, str(ROOT / 'tests/support'))
    import keyscript
    keys = tuple(keyscript.parse('diff(x^2,x){enter}{enter}{clear}{2nd,mode}'))
    return '''import gc
import ti_system as TS
import ti_draw as G
TS.KEYS={keys}
import CAS
assert TS.POS==len(TS.KEYS), 'key replay did not finish'
assert G.ERROR is None,G.ERROR
for k in {packs}:
 __import__(k)
for k in range(33,127):
 chr(k)
gc.collect()
k=0
while k<999:
 f=gc.mem_free()
 getattr((),'_%d'%k,None)
 if f-gc.mem_free()>4096:
  break
 k+=1
print('names free before the 5,136-byte pool: %d'%k)
assert {least}<=k<999,'too many names, or the pool is already there'
print('NAMES PASS: %d names free'%k)
'''.format(keys=repr(keys), packs=repr(tuple(packs)), least=NAMES_LEAST)


# Every lookup that reaches code by a name held in data (docs/DESIGN.md 15, build/shrink.py):
# (source module, table, column of the module key, column of the function name). The command
# registry also names rule sets (column 5), which rules.rset reads as getattr(m, name.upper()).
REGISTRIES = (('run', 'CMDS', 0, 1), ('integ', 'EXTRA', 0, 1), ('sint', 'WAYS', 0, 1))
RULESETS = ('ident', 'itab')        # rules.rset: the modules whose upper-case tuples are rule sets


def final_name(meta, src, name):
    """(pack, spelling) of module-level name of source module src in the release."""
    dev = meta['modules'][src]
    merged = meta['renames'].get(dev + '.' + name, name)
    return (meta['place'].get(dev + '.' + name, meta['owner'][dev]),
            meta['names'].get(merged, merged))


def rule_sets(root=ROOT):
    """Every rule-set name the source spells: a string literal whose upper case is a
    module-level name of a RULESETS module (rules.rset: getattr(m, name.upper()))."""
    tables = set()
    for src in RULESETS:
        tree = ast.parse((root / 'src' / (src + '.py')).read_text('utf-8'))
        for node in tree.body:
            if isinstance(node, ast.Assign):
                tables.update(t.id for t in node.targets if isinstance(t, ast.Name))
    out = set()
    for path in sorted((root / 'src').glob('*.py')):
        for node in ast.walk(ast.parse(path.read_text('utf-8'))):
            if isinstance(node, ast.Constant) and type(node.value) is str and \
                    node.value.upper() in tables and node.value != node.value.upper():
                out.add(node.value)
    return sorted(out)


def lookups_ui(meta, root=ROOT):
    """Resolve every registry entry, command, rule set and string dispatch in the compiled
    packs, through the run pack's own need() and rules.rset (the renamed build's real paths)."""
    run = meta['owner'][meta['modules']['run']]
    tables = [(final_name(meta, src, table), kc, fc) for src, table, kc, fc in REGISTRIES]
    rules_pack, rset = final_name(meta, 'rules', 'rset')
    where = final_name(meta, 'rules', 'WHERE')[1]
    return '''import gc
import ti_system
R=__import__({run!r})
need=R.need
bad=[]
n=0
rs=set()
for (pack,name),kc,fc in {tables!r}:
 t=getattr(__import__(pack),name)
 rows=[t[k] for k in sorted(t)] if type(t) is dict else list(t)
 assert rows,name
 for e in rows:
  m=need(e[kc])
  n+=1
  if not hasattr(m,e[fc]):
   bad.append((name,e[kc],e[fc]))
  if name=={cmds!r}:
   for r in e[5]:
    rs.add(r)
  m=None
  gc.collect()
for r in {said!r}:
 rs.add(r)
for r in sorted(rs):
 ru=need('rules')
 m=need(getattr(ru,{where!r}).get(r,'ident'))
 n+=1
 if not hasattr(m,r.upper()):
  bad.append(('rule set',r))
 elif not getattr(ru,{rset!r})(r):
  bad.append(('rset',r))
 ru=m=None
 gc.collect()
assert not bad,bad
print('LOOKUPS PASS: %d lookups, %d rule sets'%(n,len(rs)))
'''.format(run=run, tables=tables, cmds=final_name(meta, 'run', 'CMDS')[1],
              said=rule_sets(root), where=where, rset=rset)


PROBE = '''# Import the unchanged self-contained release probe; auto-advance pages.
import gc
import ti_system as TS
TS.PROBE = True
gc.collect()
print('Native MicroPython smoke; not an EVO emulator')
print('heap initial: %d' % gc.mem_free())
import CVTEST
gc.collect()
print('heap final: %d' % gc.mem_free())
assert CVTEST.TOTAL == 55, ('unexpected probe count', CVTEST.TOTAL)
assert CVTEST.PASSED == CVTEST.TOTAL, ('failed probe cases', CVTEST.FAILURES)
assert not CVTEST.FAILURES, CVTEST.FAILURES
assert len(CVTEST.RESULTS) == CVTEST.TOTAL, 'incomplete probe'
for row in CVTEST.RESULTS:
    assert row[1], ('failed probe row', row)
for depth, passed in CVTEST.DEPTHS:
    assert passed, ('failed native depth probe', depth)
for name, record in CVTEST.ENGINE_MATH:
    assert 'internal error' not in record[1].lower(), (name, record)
print('PROBE PASS: 55/55')
'''

STARTUP = '''# Stop at CVTEST's first page, after the real resident engine loads.
import gc
import ti_system as TS
TS.wait_key=iter(()).__next__
try:
 import CVTEST
except StopIteration:
 gc.collect()
 print('STARTUP PASS: resident engine; %d bytes free' % gc.mem_free())
else:
 raise AssertionError('CVTEST did not reach its first diagnostic page')
'''


def prepare(dist, output, archive=None):
    """Copy immutable release bytes and validate every generated script's syntax."""
    dist, output = Path(dist).resolve(), Path(output).resolve()
    if output == dist:
        raise ValueError('smoke output must differ from the release directory')
    paths = [dist / name for name in ('CAS.py', 'release.json')]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError(str(path) + '; run python build/release.py first')
    meta = json.loads(paths[1].read_text('ascii'))
    # The developer probe CVTEST (startup and probe suites): built beside the release, shrunk
    # with its mapping, never shipped; release.json records its hash under devtools.
    probe = meta.get('devtools', {}).get('CVTEST.py')
    if probe is None or 'CVTEST.py' in meta['files']:
        raise ValueError('release.json has no developer probe, or ships it')
    probe_path = dist / probe['path']
    data = probe_path.read_bytes() if probe_path.is_file() else b''
    if len(data) != probe['bytes'] or hashlib.sha256(data).hexdigest() != probe['sha256']:
        raise ValueError('developer probe missing or changed: ' + str(probe_path))
    names = meta['names']
    scripts = {
        'ti_draw.py': GRAPHICS,
        'ti_system.py': SYSTEM.replace('@NAMES@', repr(tuple(names.get(n, n) for n in
                                                              ('BALLAST', 'R', 'shed', 'AUX')))),
        'ui.py': UI.format(ans=repr(names.get('ANS', 'ANS')),
                           hist=repr(names.get('HIST', 'HIST'))),
        'probe.py': PROBE,
        'startup.py': STARTUP,
        'ui_calculus.py': calculus_ui(names),
        'ui_definite.py': calculus_ui(names, DEFINITE_CASES, 'UI DEFINITE'),
        'ui_edit.py': edit_ui(names),
        'ui_steps.py': steps_ui(names),
        'ui_steps_session.py': steps_ui(names, SESSION_CASES, 'UI STEPS SESSION'),
        'ui_ode.py': steps_ui(names, ODE_CASES, 'UI ODE'),
        'ui_long.py': long_ui(names),
        'ui_new.py': long_ui(names, NEW_CASES, 'UI NEW'),
        'ui_restart.py': restart_ui(names),
        'ui_moves.py': moves_ui(names),
        'names.py': names_ui(sorted(name[:-3] for name in meta['files'] if name != 'CAS.py')),
        'lookups.py': lookups_ui(meta),
    }
    for name, source in scripts.items():
        ast.parse(source, filename=name, feature_version=(3, 4))
        compile(source, name, 'exec')
    output.mkdir(parents=True, exist_ok=True)
    files = {name: dist / name for name in meta['files']}
    if archive is not None:
        archive = Path(archive)
        manifest = json.loads((archive / 'archive.json').read_text('ascii'))
        if not manifest.get('runtimeCompilation') is False:
            raise ValueError('archive still requires runtime compilation')
        if {f['module'] + '.py' for f in manifest['files']} != set(files):
            raise ValueError('archive and release modules differ')
        files = {}
        for info in manifest['files']:
            name = info['name']
            if Path(name).name != name or Path(name).suffix not in ('.py', '.mpy'):
                raise ValueError('unsafe archive member: ' + name)
            path = archive / name
            data = path.read_bytes()
            if len(data) != info['bytes'] or hashlib.sha256(data).hexdigest() != info['sha256']:
                raise ValueError('archive checksum mismatch: ' + name)
            files[name] = path
            # A stale .py would silently shadow the bytecode under test.
            alternate = output / (info['module'] + ('.py' if name.endswith('.mpy') else '.mpy'))
            if alternate.is_file():
                alternate.unlink()
    files['CVTEST.py'] = probe_path
    for name, path in files.items():
        target = output / path.name
        shutil.copyfile(path, target)
        assert target.read_bytes() == path.read_bytes()
    for name, source in scripts.items():
        (output / name).write_text(source, encoding='ascii', newline='\n')
    hashes = []
    for name in sorted(files):
        hashes.append(hashlib.sha256((output / name).read_bytes()).hexdigest() + '  ' + name)
    (output / 'SHA256SUMS').write_text('\n'.join(hashes) + '\n', encoding='ascii', newline='\n')
    return output


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dist', type=Path, default=ROOT / 'dist')
    parser.add_argument('--output', type=Path, help='default: DIST/micro-smoke')
    parser.add_argument('--archive', type=Path, help='test actual MPY v5 archive files instead of source carriers')
    parser.add_argument('--run', metavar='MICROPYTHON', help='explicitly run this native executable')
    parser.add_argument('--heap', type=int, default=512000,
                        help='native MicroPython heap bytes (default 512000 = 500 KiB)')
    parser.add_argument('--suite', choices=('all', 'ui', 'ui_calculus', 'ui_definite', 'ui_edit', 'ui_steps',
                                                'ui_steps_session', 'ui_ode', 'ui_long', 'ui_new', 'ui_restart', 'ui_moves', 'names',
                                                'probe', 'startup', 'lookups'),
                        default='all')
    args = parser.parse_args(argv)
    if args.heap <= 0:
        parser.error('--heap must be a positive byte count')
    output = prepare(args.dist, args.output or args.dist / 'micro-smoke', args.archive)
    print('Prepared ' + str(output))
    print('Not an EVO emulator; native object sizes and limits differ, especially on 64-bit hosts.')
    print('No framebuffer is allocated. Each script runs in its own process.')
    scripts = (('ui.py', 'ui_calculus.py', 'ui_definite.py', 'ui_edit.py', 'ui_steps.py',
                'ui_steps_session.py', 'probe.py')
               if args.suite == 'all' else
               (args.suite + '.py',))
    executable = args.run or 'micropython'
    if args.run and Path(executable).is_file():
        executable = str(Path(executable).resolve())
    print('From the generated directory, run:')
    for script in scripts:
        command = [executable, '-X', 'heapsize=' + str(args.heap), script]
        print('  ' + shlex.join(command), flush=True)
        if args.run:
            result = subprocess.run(command, cwd=output, capture_output=True, text=True)
            print(result.stdout, end='')
            print(result.stderr, end='', file=sys.stderr)
            result.check_returncode()
            marker = script[:-3].upper().replace('_', ' ') + ' PASS:'
            if marker not in result.stdout or 'Traceback (most recent call last)' in result.stdout + result.stderr:
                raise SystemExit('Native suite did not complete: ' + script)


if __name__ == '__main__':
    main()
