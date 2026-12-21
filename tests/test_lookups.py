"""Every lookup by a name held in data resolves in the renamed release (build/shrink.py).

The release renames identifiers and pools their spellings. A name that code reaches only through
a string (a registry row, a command entry, a rule set) must still name the same function or
table afterwards. build/micro_smoke.py's lookups suite walks each of them through the run pack's
own need() and rules.rset; here it runs on the renamed pack sources (host) and, when
CAS_EVO_MICROPYTHON names a v1.12 runtime, on the compiled packs (native).
"""
import ast
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
DIST = Path(os.environ.get('CAS_EVO_DIST', ROOT / 'dist'))
ARCHIVE = Path(os.environ.get('CAS_EVO_ARCHIVE', DIST / 'archive'))
SPEC = importlib.util.spec_from_file_location('micro_smoke', ROOT / 'build/micro_smoke.py')
MS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MS)

# Reflective lookups with a computed name, and what covers each (file: receiver text).
COVERED = {
    'integ.py': 'mod',                          # for key, name in EXTRA: getattr(need(key), name)
    'parse.py': 'M',                            # CMDS[name]: getattr(need(ent[0]), ent[1])
    'rules.py': "R.MODS[WHERE.get(name, 'ident')]",     # rset: getattr(m, name.upper())
    'sint.py': 'R.need(key)',                   # for key, way, title in WAYS
    'run.py': 'm',                              # unload: setattr(m, k, None) for k in dir(m)
}
NATIVE = ('time', 'gc', 'TS', 'sys.modules[n]', 'sys.modules[name]')


def computed_lookups():
    out = []
    for path in sorted((ROOT / 'src').glob('*.py')):
        for node in ast.walk(ast.parse(path.read_text('utf-8'))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
                    node.func.id in ('getattr', 'hasattr', 'setattr', 'delattr') and \
                    len(node.args) >= 2:
                receiver = ast.unparse(node.args[0])
                if receiver in NATIVE:
                    continue
                if isinstance(node.args[1], ast.Constant):
                    out.append((path.name, receiver, 'literal ' + node.args[1].value))
                else:
                    out.append((path.name, receiver, 'computed'))
    return out


def test_every_computed_lookup_in_src_is_covered_by_the_lookups_suite():
    found = computed_lookups()
    assert sorted((f, r) for f, r, kind in found if kind == 'computed') == sorted(COVERED.items())
    # A literal name on a project module is rewritten with the rename (build/shrink.py) and
    # would need its own row here.
    assert [x for x in found if x[2] != 'computed'] == []
    covered = {(src, table) for src, table, _, _ in MS.REGISTRIES}
    assert covered == {('run', 'CMDS'), ('integ', 'EXTRA'), ('sint', 'WAYS')}


def test_rule_sets_are_the_upper_case_tables_the_source_names():
    sets = MS.rule_sets()
    assert {'itab', 'tlin', 'zbasis', 'trigsin', 'trigcos', 'lncollect', 'expmerge'} <= set(sets)
    tables = set()
    for src in MS.RULESETS:
        for node in ast.parse((ROOT / 'src' / (src + '.py')).read_text('utf-8')).body:
            if isinstance(node, ast.Assign):
                tables.update(t.id for t in node.targets if isinstance(t, ast.Name))
    assert all(s.upper() in tables for s in sets)


def release_meta():
    path = DIST / 'release.json'
    if not path.is_file():
        pytest.skip('build the release first: python build/release.py')
    return json.loads(path.read_text('ascii'))


def test_lookups_suite_compiles_for_the_release():
    source = MS.lookups_ui(release_meta())
    ast.parse(source, feature_version=(3, 4))
    compile(source, 'lookups.py', 'exec')
    assert 'LOOKUPS PASS' in source


def test_renamed_release_sources_resolve_every_lookup(tmp_path):
    meta = release_meta()
    for name in meta['files']:
        if name != 'CAS.py':
            shutil.copyfile(DIST / name, tmp_path / name)
    (tmp_path / 'ti_system.py').write_text(MS.SYSTEM.replace('@NAMES@', repr(tuple(
        meta['names'].get(n, n) for n in ('BALLAST', 'R', 'shed', 'AUX')))), 'ascii')
    (tmp_path / 'ti_draw.py').write_text(MS.GRAPHICS, 'ascii')
    (tmp_path / 'lookups.py').write_text(MS.lookups_ui(meta), 'ascii')
    result = subprocess.run([sys.executable, '-s', 'lookups.py'], cwd=tmp_path,
                            capture_output=True, text=True, timeout=600)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'LOOKUPS PASS' in result.stdout


def test_compiled_packs_resolve_every_lookup(tmp_path):
    runtime = os.environ.get('CAS_EVO_MICROPYTHON')
    if not runtime:
        pytest.skip('set CAS_EVO_MICROPYTHON to a v1.12 micropython-cas32 to run the native check')
    if not (ARCHIVE / 'archive.json').is_file():
        pytest.skip('build the archive package first')
    result = subprocess.run([sys.executable, str(ROOT / 'build/micro_smoke.py'), '--dist', str(DIST),
                             '--archive', str(ARCHIVE), '--output', str(tmp_path / 'smoke'),
                             '--run', runtime, '--heap', '400000', '--suite', 'lookups'],
                            capture_output=True, text=True, timeout=900)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'LOOKUPS PASS' in result.stdout
