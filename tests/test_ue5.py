# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated tests with real inotify and shell workflow, no root, GPU or perf."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

BASE=Path(__file__).resolve().parents[1]

class UE5Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=d=Path(tmp.name)
        for f in ('defaults.conf','autofdo.sh','VERSION'):
            shutil.copy(BASE/f,d)
        for f in ('scripts','presets','workloads'):
            shutil.copytree(BASE/f,d/f)
        self.b=d/'game with spaces'
        self.b.mkdir()
        self.launch=self.b/'Benchmark.sh'
        self.launch.write_text("""#!/bin/bash
if [[ -f crash ]]; then exit 139; fi
if [[ -f timeout ]]; then sleep 30; fi
printf 'Time,FPS\\n0,100\\n1,100\\n' >BenchmarkResultsPerFrame.csv
printf '100\\nTest GPU - Vulkan - 1920x1080\\n' >BenchmarkResults.txt
sleep 5
""")
        self.launch.chmod(0o755)
        self.config=d/'config.conf'
        self.config.write_text('UE5_DIR="$BASE/game with spaces"\nUE5_RESOLUTION=1920x1080\nUE5_TIMEOUT=2\nUE5_RUNS=2\nPERF_EVENT=test\nPERF_EVENT_OPTION=-e\nLLVM_DIR="$BASE"\nGENERATE_SUBSYSTEM_STATS=false\nXONOTIC_MIX_SECONDS=1\n')
        self.env=dict(os.environ,DISPLAY=':mock',PATH=str(d/'bin')+':'+os.environ['PATH'],HC_AUTOFDO_INHIBITED='1',WAYLAND_DISPLAY='mock',XDG_RUNTIME_DIR=str(d))
        (d/'bin').mkdir()
        self.probe=d/'bin/vulkaninfo'
        self.probe.write_text("""#!/bin/bash
[[ $1 == --summary ]] || exit 1
cat <<EOF
Devices:
========
GPU0:
    deviceName = Test GPU
    deviceUUID = mock-uuid
    deviceType = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
    driverVersion = 620.85.02
    driverInfo = NVIDIA
EOF
""")
        self.probe.chmod(0o755)
        self.cache=d/'ue5-tests/ready.json'

    def cli(self,*args,ok=True):
        result=subprocess.run(['./autofdo.sh',*args],cwd=self.d,env=self.env,text=True,capture_output=True,timeout=16)
        log=result.stdout+result.stderr
        self.assertEqual(result.returncode==0,ok,log)
        return log

    def test_probe(self):
        old=self.b/'BenchmarkResults.txt'
        old.write_text('previous')
        self.cli('test-ue5')
        self.assertEqual(old.read_text(),'previous')
        self.assertEqual(json.loads(self.cache.read_text())['gpu'],'Test GPU')
        self.launch.write_text('#!/bin/bash\nexit 0\n')
        self.cli('test-ue5',ok=False)
        self.assertFalse(self.cache.exists())
        self.assertEqual(old.read_text(),'previous')

    def test_timeout(self):
        (self.b/'timeout').touch()
        self.assertIn('timeout',self.cli('test-ue5',ok=False))
        self.assertFalse(self.cache.exists())

    def test_wrong_mode(self):
        self.launch.write_text(self.launch.read_text().replace('Vulkan','OpenGL').replace('sleep 5','exit 0'))
        self.cli('test-ue5',ok=False)
        self.assertFalse(self.cache.exists())

    def test_reject_invalid_results(self):
        original=self.launch.read_text()
        for old,new in [('Test GPU','llvmpipe'),('1,100','1,80'),('1920x1080','1280x720')]:
            with self.subTest(change=new):
                self.launch.write_text(original.replace(old,new).replace('sleep 5','exit 0'))
                self.cli('test-ue5',ok=False)
                self.assertFalse(self.cache.exists())

    def prepare(self):
        from test_pipeline import TOOL
        d=self.d
        def exe(n,s):
            p=d/'bin'/n
            p.write_text(s if s.startswith('#!') else '#!/bin/bash\n'+s+'\n')
            p.chmod(0o755)
        # Block host privileged commands. Poll discovery uses a private empty tree.
        exe('sudo','echo sudo >> sudo.log; exit 0')
        exe('sysctl','echo 2')
        exe('lscpu','echo mock')
        poll=d/'scripts/idle_poll.sh'
        poll.write_text(poll.read_text().replace('/sys/devices/system/cpu',str(d/'sys')))
        exe('readelf','echo "Build ID: abcd .debug_info x"')
        (d/'scripts/buildid.py').write_text('print("abcd")')
        (d/'dbus.py').touch()
        (d/'vmlinux.unstripped').write_text('mock')
        exe('llvm-profdata',TOOL)
        exe('llvm-profgen','''for arg in "$@"; do
 case $arg in --output=*) echo 'Function: test: 7, 0, 1 sampled lines' > "${arg#*=}";; esac
done
exit 0''')
        exe('xonotic-sdl','echo xonotic >> "$XDG_RUNTIME_DIR/xonotic.log"; sleep 20')
        exe('perf','''case "$1" in
 --version) echo mock;;
 buildid-list) echo "abcd test";;
 report) printf 'Aggregated stats:\\n TOTAL events: 52\\n SAMPLE events: 50\\n';;
 record) while [[ $# -gt 0 && $1 != -o ]]; do shift; done
 echo data >"$2"; shift 3; exec "$@";;
 *) exit 98;;
esac''')
        (d/'presets/gaming.conf').write_text('WEIGHT_KERNEL=0\nWEIGHT_LLVM=0\nWEIGHT_GAMING=100\nWEIGHT_DESKTOP=0\nWEIGHT_SCHBENCH=0\nMIN_FREE_GIB=0\n')

    def test_auto_and_strict(self):
        self.prepare()
        self.assertIn('Xonotic only, 1200s',self.cli('check','--preset','gaming'))
        self.cli('test-ue5')
        self.assertIn('UE5 2 runs',self.cli('check','--preset','gaming'))
        self.launch.touch()
        self.assertIn('Xonotic only',self.cli('check','--preset','gaming'))
        with self.config.open('a') as f: f.write('GAMING_MODE=mixed\n')
        self.cli('check','--preset','gaming',ok=False)
        self.assertFalse((self.d/'sudo.log').exists())

    def test_persistence(self):
        self.prepare()
        self.cli('test-ue5')
        key=json.loads(self.cache.read_text())['key']
        self.assertNotIn('boot',key)
        self.assertNotIn('session',key)
        self.env.update(DISPLAY=':3',WAYLAND_DISPLAY='wayland-7',XDG_SESSION_ID='fresh')
        self.assertIn('UE5 2 runs',self.cli('check','--preset','gaming'))
        original=self.probe.read_text()
        for old,new in [('620.85.02','625.0'),('mock-uuid','other-uuid'),('GPU0:', 'invalid')]:
            self.probe.write_text(original.replace(old,new))
            self.assertIn('Xonotic only',self.cli('check','--preset','gaming'))
        self.probe.write_text(original)
        self.assertIn('UE5 2 runs',self.cli('check','--preset','gaming'))
        with self.config.open('a') as f: f.write('UE5_RESOLUTION=3440x1440\n')
        self.assertIn('Xonotic only',self.cli('check','--preset','gaming'))

    def test_legacy_and_broken_probe(self):
        self.prepare()
        self.cli('test-ue5')
        self.cache.write_text('{"key":{"boot":"old"}}')
        self.assertIn('Xonotic only',self.cli('check','--preset','gaming'))
        self.probe.write_text('#!/bin/bash\nexit 1\n')
        self.cli('test-ue5',ok=False)
        self.assertFalse(self.cache.exists())
        with self.config.open('a') as f: f.write('GAMING_MODE=xonotic\n')
        self.assertIn('Xonotic only',self.cli('check','--preset','gaming'))

    def test_resume_after_crash(self):
        self.prepare()
        self.cli('test-ue5')
        fail=self.b/'crash'
        fail.touch()
        log=self.cli('all','--preset','gaming',ok=False)
        self.assertTrue(list((self.d/"runs").iterdir()),log)
        run=next((self.d/'runs').iterdir())
        self.assertTrue((run/'perf/perf-gaming.data').exists(),log)
        self.assertFalse((run/'perf/perf-ue5.data').exists())
        self.assertFalse((run/'hC-gaming.afdo').exists())
        self.assertFalse(self.cache.exists())
        fail.unlink()
        self.cli('test-ue5')
        self.cli('resume',run)
        self.assertEqual((self.d/'xonotic.log').read_text().splitlines(),['xonotic'])
        self.assertTrue((run/'hC-gaming.afdo').exists())
        self.assertIn('perf samples: 100;', (run/'analysis/perf-stats-gaming.txt').read_text())
        self.assertIn('game_mix',(run/'report.html').read_text())
        (self.d/'sudo.log').unlink()
        self.cli('resume',run)
        self.assertFalse((self.d/'sudo.log').exists())

    def test_low_fps_auto_and_override(self):
        self.prepare()
        self.launch.write_text(self.launch.read_text().replace('100','12.15').replace(
            'if [[ -f crash', 'echo "$@" >> calls; if [[ -f crash'))
        log=self.cli('test-ue5')
        self.assertIn('Xonotic recommended',log)
        self.assertIn('windowed',log)
        self.assertIn('Xonotic only, 1200s', self.cli('check','--preset','gaming'))
        with self.config.open('a') as f: f.write('GAMING_MODE=mixed\n')
        self.assertIn('UE5 2 runs',self.cli('check','--preset','gaming'))
        self.cli('all','--preset','gaming')
        run=next((self.d/'runs').iterdir())
        self.assertIn('UE5_DISPLAY=windowed',(run/'config.conf').read_text())
        self.assertIn('12.15',(run/'report.html').read_text())
        self.assertEqual((self.b/'calls').read_text().count('-windowed'),3)

    def test_fps_boundaries(self):
        self.prepare()
        self.cli('test-ue5')
        saved=json.loads(self.cache.read_text())
        for fps,notice in [(14.99,'Xonotic recommended'),(15,'Limited frame rate'),
                           (29.99,'Limited frame rate'),(30,'UE5 recommended')]:
            saved['fps']=fps
            self.cache.write_text(json.dumps(saved))
            log=self.cli('check','--preset','gaming')
            self.assertIn(notice,log)
            self.assertEqual('UE5 2 runs' in log,fps>=15)

    def test_display_cache(self):
        self.prepare()
        self.cli('test-ue5')
        k=self.d/'bin/kscreen-doctor'
        k.write_text("""#!/bin/sh
echo '{"outputs":[{"enabled":true,"currentModeId":1,"modes":[{"id":1,"size":{"width":1920,"height":1080}}]}]}'
""")
        k.chmod(0o755)
        with self.config.open('a') as f: f.write('UE5_RESOLUTION=native\n')
        self.assertIn('Display mode changed',self.cli('check','--preset','gaming'))
        self.launch.write_text(self.launch.read_text().replace('if [[ -f crash','[[ "$2" == -fullscreen ]] || exit 1; if [[ -f crash'))
        self.assertIn('fullscreen',self.cli('test-ue5'))
        saved=json.loads(self.cache.read_text())
        del saved['key']['display']
        self.cache.write_text(json.dumps(saved))
        self.assertIn('UE5 2 runs',self.cli('check','--preset','gaming'))

    def test_integrated_warning_before_confirmation(self):
        self.probe.write_text(self.probe.read_text().replace('DISCRETE','INTEGRATED').replace('Test GPU','Intel UHD Graphics 620'))
        result=subprocess.run(['./autofdo.sh','install-ue5'],cwd=self.d,env=self.env,text=True,
                              input='n\n',capture_output=True)
        self.assertIn('Destination already exists',result.stderr)
        self.b.rename(self.d/'other')
        result=subprocess.run(['./autofdo.sh','install-ue5'],cwd=self.d,env=self.env,text=True,
                              input='n\n',capture_output=True)
        self.assertIn('Xonotic recommended',result.stdout)
        self.assertIn('Cancelled',result.stderr)
        self.assertFalse(self.b.exists())
