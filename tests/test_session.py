# SPDX-License-Identifier: GPL-3.0-or-later
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

BASE=Path(__file__).resolve().parents[1]

class DesktopSession(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        for f in ('defaults.conf','autofdo.sh','VERSION'):
            shutil.copy(BASE/f,self.d)
        for f in ('scripts','workloads','presets'):
            shutil.copytree(BASE/f,self.d/f)
        (self.d/'scripts/inhibit.py').write_text('print("inhibitor reached"); raise SystemExit(95)')
        (self.d/'config.conf').write_text('PERF_EVENT=test\nPERF_EVENT_OPTION=-e\n')
        self.env=dict(HOME=str(self.d),PATH=os.environ['PATH'],WAYLAND_DISPLAY='wayland-0',
                      XDG_CURRENT_DESKTOP='GNOME',XDG_SESSION_TYPE='wayland')

    def call(self,*args):
        r=subprocess.run(['./autofdo.sh',*args],cwd=self.d,env=self.env,text=True,capture_output=True,timeout=5)
        return r.returncode,r.stdout+r.stderr

    def test_every_preset(self):
        for preset in ('balanced','interactive','development','development-release','gaming'):
            for cmd in ('check','_guided_check','all'):
                with self.subTest(cmd=cmd,preset=preset):
                    rc,log=self.call(cmd,'--preset',preset)
                    self.assertNotEqual(rc,0)
                    self.assertIn('Desktop detected: GNOME',log)
                    self.assertIn('KDE Plasma (Wayland) required',log)
                    self.assertNotIn('inhibitor reached',log)
        self.assertFalse(list((self.d/'runs').iterdir()))

    def test_x11_unknown_and_missing_display(self):
        for desktop,session,display in [('KDE','x11','wayland-0'),('KDE','wayland',''),('','wayland','')]:
            self.env.update(XDG_CURRENT_DESKTOP=desktop,XDG_SESSION_TYPE=session,WAYLAND_DISPLAY=display)
            self.assertIn('KDE Plasma (Wayland) required',self.call('all')[1])

    def test_plasma_and_fallback(self):
        for desktop in ('KDE','KDE:Plasma','custom:KDE',''):
            self.env.update(XDG_CURRENT_DESKTOP=desktop,KDE_FULL_SESSION='true')
            self.assertEqual(self.call('all')[0],95)
        self.env.update(XDG_CURRENT_DESKTOP='GNOME')
        self.assertIn('KDE Plasma (Wayland) required',self.call('record','desktop')[1])

    def test_resume(self):
        run=self.d/'runs'/'session'
        (run/'perf').mkdir(parents=True)
        shutil.copy(self.d/'workloads'/'desktop-workload-v1.1.1.sh',run/'desktop-workload.sh')
        (run/'config.conf').write_text('WEIGHT_KERNEL=0\nWEIGHT_LLVM=0\nWEIGHT_DESKTOP=70\nWEIGHT_SCHBENCH=30\n')
        (run/'vmlinux.unstripped').touch()
        for cmd in [('resume',run),('record','desktop',run)]:
            self.assertIn('KDE Plasma (Wayland) required',self.call(*cmd)[1])
        (run/'perf'/'perf-desktop.data').write_text('recorded')
        self.assertEqual(self.call('resume',run)[0],95)
        self.assertEqual(self.call('record','schbench',run)[0],95)
