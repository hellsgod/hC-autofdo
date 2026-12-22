# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the real CLI scheduling and resume paths without perf or sudo."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import guided


class RecordingOrder(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for item in ('scripts','presets'):
            shutil.copytree(ROOT/item, self.base/item)
        for item in ('autofdo.sh','VERSION','defaults.conf'):
            shutil.copy(ROOT/item, self.base)
        self.run = self.base/'runs/example'
        (self.run/'perf').mkdir(parents=True)
        (self.run/'logs').mkdir()
        (self.run/'vmlinux.unstripped').touch()
        (self.base/'config.conf').write_text('PERF_EVENT=test\nPERF_EVENT_OPTION=-e\nGAMING_MODE=xonotic\n')
        (self.base/'presets/full.conf').write_text('source "$BASE/presets/development.conf"\nWEIGHT_GAMING=1\n')
        script = self.base/'autofdo.sh'
        src = script.read_text()
        start = src.index('new_run(){')
        end = src.index('load_run(){',start)
        src = src[:start]+'new_run(){ RUN="$BASE/runs/example"; }\n'+src[end:]
        # Trace calls from the production recording loop. Stop before conversion.
        start = src.index(' permissions\n',src.index('if (( ${#pending[@]} )); then'))
        end = src.index(' for n in "${pending[@]}"; do record_one',start)
        src = src[:start].replace(' check "$RUN/vmlinux.unstripped"\n','\n') + '''
 record_one(){ echo "TRACE $1"; }
''' + src[end:src.index(' kill "$keeper"',end)]+'fi\nexit 0\n'
        script.write_text(src)

    def order(self,*cmd):
        out = subprocess.check_output(['./autofdo.sh',*cmd],cwd=self.base,text=True,
            env=dict(os.environ,HC_AUTOFDO_INHIBITED='1',XDG_SESSION_TYPE='wayland',WAYLAND_DISPLAY='wayland-0'),timeout=10)
        return [line.split()[1] for line in out.splitlines() if line.startswith('TRACE ')]

    def test_presets(self):
        for preset,extra in [('balanced',[]),('interactive',[]),('gaming',['gaming']),
                             ('development',['kernel','llvm']),('development-release',['kernel','llvm']),
                             ('full',['gaming','kernel','llvm'])]:
            with self.subTest(preset=preset):
                self.assertEqual(self.order('all','--preset',preset),['schbench','desktop']+extra)

    def test_resume_and_explicit_record(self):
        shutil.copy(self.base/'presets/development.conf',self.run/'config.conf')
        (self.run/'perf/perf-kernel.data').write_bytes(b'done')
        self.assertEqual(self.order('resume',self.run),['schbench','desktop','llvm'])
        (self.run/'perf/perf-desktop.data').write_bytes(b'done')
        self.assertEqual(self.order('resume',self.run),['schbench','llvm'])
        self.assertEqual(self.order('record','llvm',self.run),['llvm'])

    def test_preview_preserves_weights(self):
        plan=dict(weights=[46,29,10,15,0],args='-r 270',desktop='1800',gaming='600',
                  html='true',subsystems='true',second='0 0 30 70 0')
        preview=guided.review('development-release',plan)
        rows=[' '.join(line.split()) for line in preview.splitlines() if '%' in line]
        self.assertEqual(rows[:4],['Scheduler exercise 10.0% 4 min 30 s','Desktop activity 15.0% 30 min',
                                  'Kernel build 46.0% variable','LLVM build 29.0% variable'])
        self.assertIn('Scheduler exercise 30.0%, Desktop activity 70.0%',rows[4])
