# SPDX-License-Identifier: GPL-3.0-or-later
"""No host package tools are reachable in the installer tests."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'scripts'))
import tui

class XonoticSetup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.bin=self.root/'bin'
        self.bin.mkdir()
        for name in ('bash','cat','mkdir','dirname','flock','chmod','env'):
            (self.bin/name).symlink_to(shutil.which(name))
        for name in ('autofdo.sh','VERSION'):
            shutil.copy(BASE/name,self.root)
        shutil.copytree(BASE/'scripts',self.root/'scripts')
        self.env={'HOME':str(self.root),'PATH':str(self.bin),'LC_ALL':'C'}
        self.tool('sudo','echo "$@" > invocation; exec "$@"')
        self.tool('pacman','echo "#!/bin/bash" > bin/xonotic-sdl; chmod +x bin/xonotic-sdl')
        self.log=self.root/'invocation'

    def tool(self,name,body):
        path=self.bin/name
        path.write_text('#!/bin/bash\n'+body+'\n')
        path.chmod(0o755)

    def cli(self,answer='y\n',*args):
        return subprocess.run(['./autofdo.sh','install-xonotic',*args],cwd=self.root,
                              env=self.env,input=answer,text=True,capture_output=True,timeout=4)

    def test_install(self):
        result=self.cli()
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.log.read_text().strip(),'pacman -S --needed xonotic')
        self.assertIn('SDL ready',result.stdout)
        self.assertFalse(list((self.root/'runs').iterdir()))

    def test_decline_or_eof(self):
        for answer in ('','\n','n\n','maybe\n'):
            self.assertNotEqual(self.cli(answer).returncode,0)
        self.assertNotEqual(self.cli('y\n','--noconfirm').returncode,0)
        self.assertFalse(self.log.exists())

    def test_existing_manual(self):
        self.tool('xonotic-sdl','exit 99')
        (self.bin/'pacman').unlink()
        self.assertEqual(self.cli('').returncode,0)
        self.assertFalse(self.log.exists())

    def test_missing_tools(self):
        (self.bin/'sudo').unlink()
        self.assertIn('sudo unavailable',self.cli().stderr)
        (self.bin/'pacman').unlink()
        self.assertIn('Install Xonotic manually',self.cli().stderr)
        self.assertFalse(self.log.exists())

    def test_package_failure_and_missing_executable(self):
        self.tool('pacman','exit 1')
        self.assertIn('cancelled or failed',self.cli().stderr)
        self.tool('pacman','exit 0')
        self.assertIn('still missing',self.cli().stderr)

    def test_preflight_only(self):
        result=subprocess.run(['bash',BASE/'workloads/gaming-workload-v0.2.sh','check'],
                              cwd=self.root,env=dict(self.env,HC_GAMING_INTEGRATED='1',GAMING_CONFIG='/dev/null'),
                              text=True,capture_output=True)
        self.assertIn('install-xonotic',result.stderr)
        self.assertFalse(self.log.exists())

    def test_guided_rechecks(self):
        ui=Mock()
        ui.menu.side_effect=['gaming','install-xonotic','back']
        ui.execute.side_effect=lambda *a,**kw: self.tool('xonotic-sdl','exit 0')
        with patch.dict(os.environ,self.env),patch.object(tui.guided,'check',side_effect=[
                (None,False,'Wrong kernel'),(None,True,'ready')]) as check,patch.object(
                tui.subprocess,'run',return_value=subprocess.CompletedProcess([],0,stdout=str(self.root/'ue5'))):
            tui.UI.guided_run(ui)
        self.assertEqual(check.call_count,2)
        ui.execute.assert_called_once_with(['install-xonotic'],approved=True)
        before,after=[dict(c.args[1]).values() for c in ui.menu.call_args_list[1:]]
        self.assertIn('install-xonotic',before)
        self.assertNotIn('install-xonotic',after)
        self.assertIn('review',after)
        ui.record_session.assert_not_called()
