# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import portable
import recording as r


class Recording(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='hc test ')
        self.addCleanup(tmp.cleanup)
        self.h=Path(tmp.name)
        (self.h/'presets').mkdir()
        (self.h/'VERSION').write_text('2.3.2')
        (self.h/'autofdo.sh').touch()
        self.a=self.h/'runs/previous'
        self.stats(self.a)
        (self.a/'metadata.txt').write_text('Modellname: CPU\n'+'a'*40+'\nCPUIDLE_POLL_desktop=Disabled\n')
        (self.a/'config.conf').write_text('PRESET=development-release\nPERIOD_DESKTOP=250009\n'
            'PERF_EVENT=RETIRED_TAKEN_BRANCH_INSTRUCTIONS:k\nPERF_EVENT_OPTION=--pfm-events\n'
            'DESKTOP_DURATION=1800\nDESKTOP_BROWSER=brave\n')
        self.calls=[]

    def stats(self,run):
        (run/'analysis').mkdir(parents=True)
        (run/r.STATS).write_text('rank\tfunction\tsamples\tshare_pct\n1\tfoo\t100\t100\n')

    def cli(self,action,*opts):
        with patch.object(sys,'argv',['portable.py',action,'--perf','--hc-dir',str(self.h),*opts]), \
             patch.object(portable,'check',return_value='/usr/bin/brave'):
            return portable.main()

    def fake(self,h,cmd,**env):
        self.calls.append(cmd)
        if cmd[0]=='compare':
            return
        cfg=(h/'presets'/(cmd[2]+'.conf')).read_text()
        self.assertIn('WEIGHT_DESKTOP=100\n',cfg)
        self.assertIn('DESKTOP_KWIN_MODE=disabled',cfg)
        if cmd[0]=='check':
            self.assertIn('DESKTOP_DURATION=60\n',cfg)
            self.assertIn('DISABLE_IDLE_POLLING=false',cfg)
            return
        self.assertIn('PERIOD_DESKTOP=250009',cfg)
        self.assertIn('DESKTOP_DURATION=1800',cfg)
        self.assertIn('DISABLE_IDLE_POLLING=true',cfg)
        import shlex
        wrapper=Path(shlex.split(next(l for l in cfg.splitlines() if l.startswith('DESKTOP_SCRIPT=')))[0].split('=',1)[1])
        subprocess.run(['bash','-n',wrapper],check=True)
        self.assertIn('--cycles 6',wrapper.read_text())
        self.assertNotIn('--perf',wrapper.read_text())
        b=h/'runs/portable'
        self.stats(b)
        (b/'portable/test').mkdir(parents=True)
        (b/'portable/test/summary.json').write_text(json.dumps(dict(status='complete',cycles=self.completed)))
        Path(env['HC_TUI_RESULT']).write_text(str(b))

    def tearDown(self):
        self.assertFalse(list((self.h/'presets').iterdir()))

    def test_check(self):
        with patch.object(r,'invoke',self.fake):
            self.assertEqual(self.cli('check','--quick','--poll','keep'),0)
        self.assertEqual(len(self.calls),1)

    def test_compare(self):
        self.completed=6
        with patch.object(r,'invoke',self.fake):
            self.assertEqual(self.cli('run','--reference',str(self.a)),0)
        self.assertEqual(self.calls[1][:7],['compare',str(self.a),str(self.h/'runs/portable'),
                                           '--profile-a','desktop','--profile-b','desktop'])

    def test_partial(self):
        self.completed=5
        with patch.object(r,'invoke',self.fake),self.assertRaisesRegex(RuntimeError,'Incomplete'):
            self.cli('run','--reference',str(self.a))
        self.assertEqual(len(self.calls),1)

    def test_failure(self):
        with patch.object(r,'invoke',side_effect=RuntimeError('interrupted')),self.assertRaises(RuntimeError):
            self.cli('run')

    def test_latest(self):
        original=Path.read_text
        with patch.object(r.subprocess,'check_output',return_value='a'*40), \
             patch.object(Path,'read_text',lambda p:'model name: CPU' if str(p)=='/proc/cpuinfo' else original(p)):
            self.assertEqual(r.reference(self.h,'latest')[0],self.a)
            (self.a/'metadata.txt').write_text('Model name: CPU\n'+'b'*40+'\n')
            with self.assertRaisesRegex(RuntimeError,'No development-release'):
                r.reference(self.h,'latest')

    def test_invalid(self):
        with patch.object(r,'invoke') as call:
            with self.assertRaises(ValueError):
                self.cli('run','--period','0')
            with (self.a/'config.conf').open('a') as f:
                f.write('PERF_EVENT=$(false)\n')
            with self.assertRaises(ValueError):
                self.cli('run','--reference',str(self.a))
            call.assert_not_called()

    def test_office_snapshot(self):
        (self.h/'VERSION').write_text('2.4.0')
        def inspect(h,cmd,**env):
            cfg=(h/'presets'/(cmd[2]+'.conf')).read_text()
            self.assertIn('DESKTOP_ENABLE_WRITER=true',cfg)
            self.assertIn('DESKTOP_ENABLE_DRAW=true',cfg)
            self.assertIn('DESKTOP_DURATION=1800',cfg)
            import shlex
            wrapper=Path(shlex.split(next(l for l in cfg.splitlines() if l.startswith('DESKTOP_SCRIPT=')))[0].split('=',1)[1])
            self.assertIn('--office both',wrapper.read_text())
            self.assertIn('documents/document.odg',wrapper.read_text())
        with patch.object(r,'invoke',inspect):
            self.assertEqual(self.cli('check','--office','both'),0)

    def test_balanced(self):
        original=Path.read_text
        with patch.object(r.subprocess,'check_output',return_value='a'*40), \
             patch.object(Path,'read_text',lambda p:'model name: CPU' if str(p)=='/proc/cpuinfo' else original(p)):
            with self.assertRaisesRegex(RuntimeError,'No balanced'):
                r.reference(self.h,'latest-balanced')
            (self.a/'config.conf').write_text('PRESET=balanced\n')
            self.assertEqual(r.reference(self.h,'latest-balanced')[0],self.a)

    def test_scratch_selection_and_wrapper(self):
        import shlex
        base=self.h/'hc-desktop-workload'
        marker=base/'.hc-workload-owned'
        with patch.object(portable.background,'LEGACY',base/'data'), patch.object(r,'profile') as profile:
            base.mkdir()
            marker.touch()
            self.cli('check','--apps','both','--office','both','--uno','required')
            args=profile.call_args.args[0]
            self.assertEqual(args.scratch,base/'portable')
            self.assertEqual(args.planned,1800)
            cmd=shlex.split(r.workload(args).splitlines()[-1])
            self.assertEqual(cmd[cmd.index('--scratch')+1],str(args.scratch))
            self.assertEqual(cmd[cmd.index('--navigation-passes')+1],'5')
            self.assertEqual(cmd[cmd.index('--cycles')+1],'6')
            self.assertNotIn('--navigation-delay',cmd)

    def test_unmarked_scratch(self):
        base=self.h/'hc-desktop-workload'
        with patch.object(portable.background,'LEGACY',base/'data'):
            self.assertEqual(portable.background.select_scratch(None),self.h/'hc-portable-desktop/portable')
            self.assertFalse(base.exists())
            base.mkdir()
            (base/'.hc-workload-owned').symlink_to(self.h/'VERSION')
            self.assertFalse(portable.background.select_scratch(None).is_relative_to(base))

    def test_custom_scratch(self):
        with patch('os.environ',dict(HOME=str(self.h))), patch.object(r,'profile') as profile:
            self.cli('check','--scratch','~/private path')
            self.assertEqual(profile.call_args.args[0].scratch,self.h/'private path')

    def test_output_independent(self):
        with patch.object(portable.background,'LEGACY',self.h/'plasma/data'), patch.object(
                sys,'argv',['portable.py','check','--output',str(self.h/'logs')]), patch.object(portable,'check') as check:
            self.assertEqual(portable.main(),0)
            args=check.call_args.args[0]
            self.assertEqual(args.output,self.h/'logs')
            self.assertEqual(args.scratch,self.h/'hc-portable-desktop/portable')
