# SPDX-License-Identifier: GPL-3.0-or-later
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'scripts'))
import guided
import tui


class GuideTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)
        for name in ('autofdo.sh','VERSION','defaults.conf'):
            shutil.copy(BASE/name,self.base)
        for name in ('presets','scripts'):
            shutil.copytree(BASE/name,self.base/name)
        self.bin=self.base/'bin'
        self.bin.mkdir()
        for key,value in [('PATH',str(self.bin)+':'+os.environ['PATH'])]:
            patch.dict(os.environ,{key:value}).start()
        patch.object(tui,'BASE',self.base).start()
        self.addCleanup(patch.stopall)
        (self.base/'config.conf').write_text('PERF_EVENT=test\nPERF_EVENT_OPTION=-e\n')
        self.ui=tui.UI.__new__(tui.UI)
        self.ui.message=Mock(return_value=True)
        self.ui.execute=Mock()

    def ready(self):
        for name in ('perf','sudo','sysctl','llvm-profgen','llvm-profdata','schbench','python3','readelf'):
            f=self.bin/name
            body={'readelf':'echo "Build ID: abc .debug_info "', 'python3':'echo abc'}.get(name,'exit 95')
            f.write_text('#!/bin/sh\n'+body+'\n')
            f.chmod(0o755)
        (self.base/'vmlinux.unstripped').write_text('mock')
        (self.base/'desktop.sh').write_text('exit 95')
        (self.base/'config.conf').write_text('PERF_EVENT=test\nPERF_EVENT_OPTION=-e\nLLVM_DIR="$BASE"\nDESKTOP_SCRIPT="$BASE/desktop.sh"\n')
        with (self.base/'presets/balanced.conf').open('a') as f: f.write('\nMIN_FREE_GIB=0\n')

    def test_preflight_and_no_auto_start(self):
        self.ready()
        plan,ok,log=guided.check(self.base,'balanced')
        self.assertTrue(ok,log)
        self.assertIn('[OK]',log)
        self.assertIn('34 min 30 s',guided.review('balanced',plan))
        self.assertIn('temporarily disable POLL',guided.review('balanced',plan))
        self.ui.menu=Mock(side_effect=['balanced','review',False])
        self.ui.guided_run()
        self.ui.execute.assert_not_called()

    def test_blocked_and_recheck(self):
        self.ready()
        (self.base/'vmlinux.unstripped').unlink()
        self.ui.menu=Mock(side_effect=['balanced','repeat','back'])
        self.ui.guided_run()
        self.assertEqual(self.ui.message.call_count,2)
        self.assertIn('VMLINUX', self.ui.message.call_args.args[1])
        self.assertNotIn('review',[value for _,value in self.ui.menu.call_args.args[1]])
        self.ui.execute.assert_not_called()

    def test_config_and_second_profile(self):
        self.enterContext(patch.dict(os.environ,WAYLAND_DISPLAY="wayland-0",XDG_SESSION_TYPE="wayland"))
        with (self.base/'config.conf').open('a') as f:
            f.write('DESKTOP_DURATION=600\nSCHBENCH_ARGS="-m 2 -r 60"\nGENERATE_HTML_REPORT=false\n')
        plan,_,_=guided.check(self.base,'development-release')
        review=guided.review('development-release',plan)
        for word in ('11 min plus variable','HTML report  off','hC-balanced.afdo','hC-development.afdo','30.0%'):
            self.assertIn(word,review)

    def test_explicit_start_uses_exact_run(self):
        self.ready()
        old=self.base/'runs'/'other_20990101-000000'
        old.mkdir(parents=True)
        new=old.parent/'actual'
        new.mkdir()
        def execute(args,approved,env):
            self.assertEqual(args,['all','--preset','balanced'])
            self.assertTrue(approved)
            Path(env['HC_TUI_RESULT']).write_text(str(new))
            return True
        self.ui.execute.side_effect=execute
        self.ui.finished=Mock()
        self.ui.menu=Mock(side_effect=['balanced','review',True])
        self.ui.guided_run()
        self.ui.finished.assert_called_once_with(new,'balanced')

    def test_result_quality_and_files(self):
        run=self.base
        (run/'analysis').mkdir()
        (run/'config.conf').write_text('PRESET=development-release\nWEIGHT_DESKTOP=15\n')
        (run/'hC-balanced.afdo').write_bytes(b'a')
        (run/'hC-development.afdo').touch()
        self.assertIn('Missing hC-development.afdo',guided.summary(run)[0])
        (run/'hC-development.afdo').write_bytes(b'b')
        for raw,expected in [('unknown','Insufficient data'),('perf samples: 20; THROTTLE: 1; UNTHROTTLE: 1; LOST records: 0; LOST_SAMPLES records: 0','Normal')]:
            (run/'analysis/perf-stats-desktop.txt').write_text(raw)
            summary,details=guided.summary(run)
            self.assertIn('Profile creation completed',summary)
            self.assertIn(expected,summary)
            self.assertIn(raw,details)
            self.assertIn('Not found (optional)',summary)

    def test_diagnostic_ignores_completed_checks(self):
        log="[OK] Scheduler workload (schbench)\nERROR: Desktop dataset missing: run prepare-all"
        self.assertIn("Prepare the desktop",guided.advice(log))

    def test_check_only(self):
        self.ready()
        self.ui.menu=Mock(side_effect=['balanced','back'])
        self.ui.guided_run(True)
        self.assertNotIn('review',[value for _,value in self.ui.menu.call_args.args[1]])
        self.ui.execute.assert_not_called()
