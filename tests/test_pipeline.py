# SPDX-License-Identifier: GPL-3.0-or-later
"""CLI integration tests with a deterministic stand-in for llvm-profdata."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'scripts'))
import tui
from compare import load

TOOL = """#!/usr/bin/env python3
import sys
from pathlib import Path
args = sys.argv[1:]
with Path('calls').open('a') as f:
    print(args[0], Path(args[-1]).name, file=f)
if args[0] == 'show':
    print(Path(args[-1]).read_text())
elif args[0] == 'merge':
    rows = []
    for arg in args[2:-2]:
        weight, path = arg.split('=', 1)[1].split(',', 1)
        for line in Path(path).read_text().splitlines():
            name, count = line.split(': ')[1:]
            rows.append(f'Function: {name}: {int(weight)*int(count.split(",")[0])}, 0, 1 sampled lines')
    Path(args[-1]).write_text(chr(10).join(rows))
else:
    sys.exit(1)
"""


class PipelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for f in ('VERSION', 'autofdo.sh', 'defaults.conf'):
            shutil.copy(BASE/f, self.root)
        for d in ('scripts', 'presets'):
            shutil.copytree(BASE/d, self.root/d)
        self.run_dir = r = self.root/'runs'/'test run'
        for d in ('perf','analysis','profiles','logs'):
            (r/d).mkdir(parents=True)
        (r/'vmlinux.unstripped').write_text('mock')
        (r/'config.conf').write_text(
            'PRESET=development-release\nRELEASE_BALANCED_WEIGHTS="0 0 30 70 0"\n'
            'LLVM_DIR="$BASE"\nGENERATE_SUBSYSTEM_STATS=false\nGENERATE_HTML_REPORT=false\n')
        for i,n in enumerate(('kernel','llvm','schbench','desktop'),1):
            (r/'perf'/f'perf-{n}.data').write_text('mock')
            (r/'profiles'/f'{n}.afdo').write_text(
                f'Function: {n}: {i*100}, 0, 1 sampled lines\nFunction: {n}: 1, 0, 1 sampled lines\n')
            (r/'analysis'/f'perf-stats-{n}.txt').write_text('mock')
        (self.root/'bin').mkdir()
        self.exe('llvm-profdata', TOOL)
        for cmd in ('sudo','sysctl','perf','llvm-profgen'):
            self.exe(cmd, '#!/bin/sh\necho forbidden >>calls\nexit 99\n')
        (self.root/'scripts/inhibit.py').write_text('raise SystemExit(95)')
        self.calls = self.root/'calls'
        self.calls.touch()

    def exe(self, name, text):
        path = self.root/'bin'/name
        path.write_text(text)
        path.chmod(0o755)

    def cli(self, cmd='resume', *extra, expected=0):
        env = dict(os.environ, PATH=str(self.root/'bin')+':'+os.environ['PATH'])
        env.pop('HC_AUTOFDO_INHIBITED', None)
        env.pop('AUTOFDO_CONVERT_LLVM_DIR', None)
        self.calls.write_text('')
        result = subprocess.run(['./autofdo.sh',cmd,self.run_dir,*extra],cwd=self.root,
                                env=env, capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode, expected, result.stdout+result.stderr)
        return self.calls.read_text().splitlines()

    def test_new_release_merges_both_profiles(self):
        # Exercise the same all command as Guided profiling. Substitute the
        # prepared recordings for machine setup, perf and conversion.
        script = self.root/'autofdo.sh'
        src = script.read_text()
        start = src.index('new_run(){')
        end = src.index('MERGE_LABEL=$PRESET', start)
        src = src[:start] + 'RUN="$BASE/runs/test run"\n' + src[end:]
        start = src.index('pending=()')
        end = src.index('analysis(){', start)
        src = src[:start] + src[end:]
        start = src.index('if [[ $cmd == record ]]; then pending=', src.index('merge(){'))
        end = src.index('case $cmd in\n all|resume|merge)', start)
        script.write_text(src[:start]+src[end:])
        (self.root/'config.conf').write_text(
            'LLVM_DIR="$BASE"\nPERF_EVENT=test\nPERF_EVENT_OPTION=-e\n'
            'GENERATE_SUBSYSTEM_STATS=false\nGENERATE_HTML_REPORT=false\n')
        env = dict(os.environ, HC_AUTOFDO_INHIBITED='1', XDG_SESSION_TYPE='wayland', WAYLAND_DISPLAY='wayland-0')
        subprocess.run([script,'all','--preset','development-release'],
                       cwd=self.root, env=env, check=True, capture_output=True, timeout=15)
        for label, names in [('development', {'kernel','llvm','schbench','desktop'}),
                             ('balanced', {'schbench','desktop'})]:
            self.assertTrue((self.run_dir/f'hC-{label}.afdo').is_file(), label)
            self.assertTrue((self.run_dir/f'summary-{label}.txt').is_file())
            self.assertEqual(set(load(self.run_dir,label)), names)

    def test_release_and_warm_resume(self):
        calls = self.cli()
        self.assertEqual(len(calls),8)
        self.assertEqual(calls.count('show desktop.afdo'),1)
        self.assertEqual(calls.count('show schbench.afdo'),1)
        self.assertEqual(load(self.run_dir,'desktop'), {'desktop':401})
        self.assertEqual(set(load(self.run_dir,'balanced')), {'schbench','desktop'})
        self.assertEqual(self.cli(),[])
        summary = self.run_dir/'summary-balanced.txt'
        text = summary.read_text()
        summary.unlink()
        self.assertEqual(self.cli(),[])
        self.assertEqual(summary.read_text(),text)

    def test_stale_profile_and_stats(self):
        self.cli()
        (self.run_dir/'analysis/profile-stats-desktop.tsv').write_text('broken')
        self.assertEqual(self.cli(),['show desktop.afdo'])
        (self.run_dir/'profiles/desktop.afdo').write_text('Function: other: 401, 0, 1 sampled lines')
        calls = self.cli()
        self.assertEqual(sum(c.startswith('merge ') for c in calls),2)
        self.assertIn('other',load(self.run_dir,'balanced'))
        self.assertEqual(self.cli(),[])

    def test_state_and_output_recovery(self):
        self.cli()
        state = self.run_dir/'analysis/profile-stats-schbench.state.json'
        data = json.loads(state.read_text())
        data['total'] = 1
        state.write_text(json.dumps(data))
        self.assertEqual(self.cli(),['show schbench.afdo'])
        state.write_text('{')
        self.assertEqual(self.cli(),['show schbench.afdo'])
        (self.run_dir/'hC-balanced.afdo').write_text('bad')
        self.assertEqual(self.cli(),['merge hC-balanced.afdo.partial'])
        self.assertEqual(self.cli(),[])

    def test_explicit_reanalysis(self):
        self.cli()
        self.assertEqual(len(self.cli('profile-stats')),6)
        self.assertEqual(self.cli('merge','--preset','balanced'),['merge hC-balanced.afdo.partial'])

    def test_pending_recording_requires_inhibition(self):
        (self.run_dir/'perf/perf-desktop.data').unlink()
        self.assertEqual(self.cli(expected=95),[])

    def test_customized_preview(self):
        (self.root/'presets/balanced.conf').write_text(
            'WEIGHT_KERNEL=0\nWEIGHT_LLVM=0\nWEIGHT_DESKTOP=85\nWEIGHT_SCHBENCH=15\n')
        with patch.object(tui,'BASE',self.root):
            self.assertEqual(tui.preset_weights('balanced'),['0','0','15','85','0'])
            self.assertEqual(tui.preset_weights('development-release'),['46','29','10','15','0'])

    def test_partial_resume_mock_recording(self):
        self.partial_resume()

    def test_resume_saved_poll_policy(self):
        with (self.run_dir/'config.conf').open('a') as f:
            f.write('DISABLE_IDLE_POLLING=true\n')
        (self.root/'config.conf').write_text('DISABLE_IDLE_POLLING=false\n')
        self.partial_resume(disable=True)

    @unittest.skipIf(shutil.which('schbench'), 'System schbench takes priority')
    def test_resume_local_scheduler(self):
        self.partial_resume(local=True)

    def partial_resume(self, disable=False, local=False):
        script=self.root/'scripts/idle_poll.sh'
        script.write_text(script.read_text().replace('/sys/devices/system/cpu/', './'))
        state=self.root/'cpu0/cpuidle/state1'
        state.mkdir(parents=True)
        (state/'name').write_text('POLL\n')
        (state/'disable').write_text('0\n')
        r = self.run_dir
        (r/'perf/perf-schbench.data').unlink()
        (r/'profiles/schbench.afdo').unlink()
        (r/'analysis/perf-stats-schbench.txt').unlink()
        with (r/'config.conf').open('a') as f:
            f.write('MIN_FREE_GIB=0\nSCHBENCH_ARGS="-t 2"\n')
        (self.root/'scripts/inhibit.py').write_text(
            'import os,sys\nos.environ["HC_AUTOFDO_INHIBITED"]="1"\nos.execv(sys.argv[1],sys.argv[1:])')
        (self.root/'scripts/buildid.py').write_text('print("abc")')
        (self.root/'dbus.py').touch()
        self.exe('readelf','#!/bin/sh\necho "Build ID: abc"\necho ".debug_info x"')
        if local:
            binary=self.root/'.local/bin/schbench'
            binary.parent.mkdir(parents=True)
            binary.write_text('#!/bin/sh\nexit 0')
            binary.chmod(0o755)
        else:
            binary='schbench'
            self.exe('schbench','#!/bin/sh\nexit 0')
        self.exe('sudo','''#!/bin/sh
echo "sudo $*" >>calls
if [ "$2" = tee ]; then shift; exec "$@"; fi
''')
        self.exe('sysctl','#!/bin/sh\necho 2')
        self.exe('perf','''#!/bin/bash
case "$1" in
 record) cat cpu0/cpuidle/state1/disable >> flags; sleep 0.05; echo "record ${*##*-- }" >>calls
 while [[ $1 != -o ]]; do shift; done; echo data > "$2";;
 buildid-list) echo "abc kernel";;
 report) echo "TOTAL events: 10"; echo "SAMPLE events: 10";;
esac
''')
        self.exe('llvm-profgen','''#!/bin/bash
for arg; do
 if [[ $arg == --output=* ]]; then echo "Function: schbench: 21, 0, 1 sampled lines" > "${arg#*=}"; fi
done
''')
        with patch.dict(os.environ, PYTHONPATH=str(self.root)):
            calls = self.cli()
        self.assertTrue(any(s.endswith(f' -- {binary} -t 2') for s in calls))
        self.assertEqual(sum(s.startswith('record ') for s in calls),2)
        self.assertIn('sudo -n sysctl -w kernel.kptr_restrict=2 kernel.perf_event_paranoid=2',calls)
        self.assertEqual((self.root/'flags').read_text().split(),['0', '1' if disable else '0'])
        self.assertEqual((state/'disable').read_text(),'0\n')
        self.assertIn('CPUIDLE_POLL_schbench='+('Disabled' if disable else 'Enabled'),
                      (r/'metadata.txt').read_text())
        timing=r/'analysis/workload-durations.json'
        saved=timing.read_bytes()
        durations=json.loads(saved)['workloads']
        self.assertEqual(set(durations),{'schbench'})
        self.assertGreater(durations['schbench']['seconds'],0)
        self.assertEqual(load(r,'schbench'),{'schbench':21})
        self.assertIn('perf samples: 10',(r/'summary-balanced.txt').read_text())
        self.assertEqual(self.cli(),[])
        self.assertEqual(timing.read_bytes(),saved)
