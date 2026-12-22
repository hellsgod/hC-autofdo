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
        self.env=dict(HC_DESKTOP_BACKEND='plasma',HOME=str(self.d),PATH=os.environ['PATH'],WAYLAND_DISPLAY='wayland-0',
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
        shutil.copy(self.d/'workloads'/'desktop-workload-v1.2.0.sh',run/'desktop-workload.sh')
        (run/'config.conf').write_text('WEIGHT_KERNEL=0\nWEIGHT_LLVM=0\nWEIGHT_DESKTOP=70\nWEIGHT_SCHBENCH=30\n')
        (run/'vmlinux.unstripped').touch()
        for cmd in [('resume',run),('record','desktop',run)]:
            self.assertIn('KDE Plasma (Wayland) required',self.call(*cmd)[1])
        (run/'perf'/'perf-desktop.data').write_text('recorded')
        self.assertEqual(self.call('resume',run)[0],95)
        self.assertEqual(self.call('record','schbench',run)[0],95)

    def test_auto_wayland_and_override(self):
        self.env.pop('HC_DESKTOP_BACKEND')
        for mode,expected in [('GNOME','portable'),('KDE','plasma'),('sway','portable')]:
            self.env['XDG_CURRENT_DESKTOP']=mode
            code,log=self.call('_guided_check')
            self.assertIn('Desktop backend: '+expected,log)
        self.env.update(HC_DESKTOP_BACKEND='portable',XDG_CURRENT_DESKTOP='KDE')
        self.assertIn('Desktop backend: portable',self.call('_guided_check')[1])
        self.env['XDG_SESSION_TYPE']='x11'
        self.assertIn('Portable requires',self.call('all')[1])
        self.env['HC_DESKTOP_BACKEND']='bad'
        self.assertIn('Set DESKTOP_BACKEND',self.call('check')[1])

    def test_portable_resume_survives_setting_change(self):
        run=self.d/'runs'/'portable'
        (run/'perf').mkdir(parents=True)
        shutil.copy(self.d/'workloads'/'portable-desktop.sh',run/'desktop-workload.sh')
        (run/'config.conf').write_text('DESKTOP_BACKEND=portable\n')
        (run/'vmlinux.unstripped').touch()
        self.assertEqual(self.call('resume',run)[0],95)
        self.env.pop('WAYLAND_DISPLAY')
        self.assertIn('Portable requires',self.call('resume',run)[1])
        (run/'perf'/'perf-desktop.data').write_text('complete')
        self.assertEqual(self.call('resume',run)[0],95)

    def test_portable_duration_and_shared_prepare(self):
        self.env.update(HC_DESKTOP_BACKEND='auto', DATASET_SIZE_MB='32')
        with (self.d/'config.conf').open('a') as f:
            f.write('DESKTOP_DURATION=301\n')
        self.assertIn('portable-desktop.sh\x00600\x00',self.call('_guided_check')[1])
        data=self.d/'.local/share/hc-desktop-workload'
        (data/'media').mkdir(parents=True)
        (data/'.hc-workload-owned').touch()
        for resolution in ('1080','2160'):
            (data/'media'/f'{resolution}.mp4').write_bytes(b'mock')
        for _ in range(2):
            rc,log=self.call('prepare-desktop')
            self.assertEqual(rc,0,log)
            self.assertIn('Reusing',log)
        self.assertTrue((data/'data/blob-0000.bin').exists())
        self.assertFalse((data/'heavy').exists())

    def test_record_portable_arguments(self):
        import json
        run=self.d/'run with spaces'
        (run/'portable').mkdir(parents=True)
        (run/'perf').mkdir()
        shutil.copy(self.d/'workloads/portable-desktop.sh',run/'desktop-workload.sh')
        (run/'portable/portable.py').write_text('import json,sys\nprint(json.dumps(sys.argv[1:]))\n')
        root=self.d/'shared files'
        (root/'data').mkdir(parents=True)
        (root/'.hc-workload-owned').touch()
        script = r"""
set -euo pipefail
BASE=$PWD
source defaults.conf
source scripts/workloads.sh
RUN=$1
WORKDIR=$2
DESKTOP_DURATION=1800
PERIOD_DESKTOP=250009
PERF_EVENT=test
PERF_EVENT_OPTION=-e
DESKTOP_BROWSER=chromium
desktop_resolve
DESKTOP_SCRIPT="$RUN/desktop-workload.sh"
if [[ $3 == true ]]; then DESKTOP_IO_DIAGNOSTICS=true; fi
perf() {
    [[ "$*" == *"-c 250009 -o "* ]] || return 1
    while [[ $1 != -o ]]; do shift; done
    local out=$2
    shift 3
    "$@" || return 1
    echo recorded >"$out"
}
record_workload desktop
"""
        for enabled in ('false','true'):
            result=subprocess.run(['bash','-c',script,'bash',run,root,enabled],
                env=dict(self.env,HC_DESKTOP_BACKEND='portable'),cwd=self.d,capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            args=json.loads(result.stdout)
            self.assertEqual(args[0],'run')
            self.assertEqual('--no-io-diagnostics' in args,enabled=='false')
            for k,v in {'--cycles':'6','--output':str(run/'portable-results'),'--scratch':str(root/'portable'),
                        '--browser':'chromium','--media-mode':'hardware','--uno':'required'}.items():
                self.assertEqual(args[args.index(k)+1],v)
            (run/'perf/perf-desktop.data').unlink()
