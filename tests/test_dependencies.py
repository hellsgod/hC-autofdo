# SPDX-License-Identifier: GPL-3.0-or-later
"""All package commands run in a private PATH with stand-in executables."""
import json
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

class Setup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=Path(tmp.name)
        for name in ('autofdo.sh','VERSION','defaults.conf'):
            shutil.copy(BASE/name,self.d)
        for name in ('scripts','presets','workloads'):
            shutil.copytree(BASE/name,self.d/name)
        self.bin=self.d/'bin'
        self.bin.mkdir()
        for name in ('bash','dirname','realpath','grep','flock','mkdir','chmod','cat','python3'):
            (self.bin/name).symlink_to(shutil.which(name))
        self.env={'HC_DESKTOP_BACKEND':'plasma','PATH':str(self.bin),'HOME':str(self.d),'XDG_CURRENT_DESKTOP':'GNOME'}
        self.config=self.d/'config.conf'
        self.log=self.d/'privileged'
        self.exe('sudo','echo "$@" >> privileged; exec "$@"')
        self.exe('pacman',"""case "$1" in
-Si) case "$2" in brave-bin|brave-browser|smartgit) exit 1;; *) exit 0;; esac;;
-Q) exit 1;;
-S) [[ "$2" == --needed ]] || exit 42
shift 2
for package; do
 case "$package" in ripgrep) package=rg;; xonotic) package=xonotic-sdl;; esac
 echo '#!/bin/bash' > "bin/$package"; chmod +x "bin/$package"
done;;
*) exit 99;;
esac""")

    def exe(self,name,body):
        f=self.bin/name
        f.write_text('#!/bin/bash\n'+body+'\n')
        f.chmod(0o755)

    def cli(self,*args,answer=''):
        return subprocess.run(['./autofdo.sh',*args],cwd=self.d,env=self.env,
                              input=answer,text=True,capture_output=True,timeout=15)

    def inventory(self,preset='balanced'):
        r=self.cli('_dependencies','--preset',preset)
        self.assertEqual(r.returncode,0,r.stderr)
        return json.loads(r.stdout)

    def test_portable_inventory(self):
        self.env.update(HC_DESKTOP_BACKEND="auto",WAYLAND_DISPLAY="wayland-1",XDG_SESSION_TYPE="wayland")
        r=self.inventory()
        self.assertIn("Desktop backend  portable",r["text"])
        self.assertTrue(r["prepare"].endswith("/portable-desktop.sh"))
        for pkg in ("ydotool","kate","konsole","dolphin","python-gobject","qt6-tools","smartgit"):
            self.assertNotIn(pkg,r["packages"])
        for pkg in ("libreoffice-fresh","chromium","ffmpeg","mpv","vkmark","glmark2"):
            self.assertIn(pkg,r["packages"])

    def test_scope(self):
        self.config.write_text('LLVM_DIR="$HOME/clang24"\n')
        report=self.inventory()
        self.assertIn('KDE Plasma',report['text'])
        self.assertIn('ripgrep',report['packages'])
        self.assertNotIn('xonotic',report['packages'])
        self.assertNotIn('ninja',report['packages'])
        self.assertNotIn('llvm',report['packages'])
        self.assertIn('LLVM_DIR',report['text'])
        self.assertIn('Brave',report['text'])
        self.assertNotIn('brave-bin',report['packages'])
        self.assertIn('xonotic',self.inventory('gaming')['packages'])
        self.assertIn('ninja',self.inventory('development-release')['packages'])
        self.assertFalse(self.log.exists())

    def test_disabled(self):
        self.config.write_text(''.join('DESKTOP_ENABLE_'+k+'=false\n' for k in
           ['VULKAN','OPENGL','MEDIA','BRAVE','NETWORK','WRITER','DRAW']))
        report=self.inventory()
        for name in ('mpv','vkmark','glmark2','curl','libreoffice-fresh'):
            self.assertNotIn(name,report['packages'])
        self.assertNotIn('Brave',report['text'])
        self.assertIn('ffmpeg',report['packages'])  # prepare-all builds the media too

    def test_explicit(self):
        result=self.cli('install-deps','--preset','gaming','ripgrep','xonotic','ripgrep',answer='y\n')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(self.log.read_text(),'pacman -S --needed ripgrep xonotic\n')
        self.assertIn('After installation',result.stdout)
        packages=self.inventory('gaming')['packages']
        self.assertNotIn('ripgrep',packages)
        self.assertNotIn('xonotic',packages)

    def test_reject(self):
        for args,answer in [(('install-deps',),'n\n'),(('install-deps',),''),
                            (('install-deps','xonotic'),'y\n'),(('install-deps','--noconfirm'),'y\n')]:
            self.assertNotEqual(self.cli(*args,answer=answer).returncode,0)
        self.assertFalse(self.log.exists())

    def test_no_package_manager(self):
        (self.bin/'pacman').unlink()
        report=self.inventory()
        self.assertEqual(report['packages'],{})
        self.assertFalse(report['can_install'])
        self.assertIn('pacman unavailable',report['text'])

    def test_failure(self):
        self.exe('sudo','exit 1')
        r=self.cli('install-deps','ripgrep',answer='y\n')
        self.assertNotEqual(r.returncode,0)
        self.assertIn('cancelled or failed',r.stderr)

    def test_tui(self):
        ui=Mock()
        ui.menu.side_effect=['select',['ripgrep'],'back']
        with patch.object(tui,'BASE',self.d),patch.dict(os.environ,self.env,clear=True):
            tui.UI.dependencies(ui,'balanced')
        ui.execute.assert_called_once_with(['install-deps','--preset','balanced','ripgrep'],approved=True)
        self.assertEqual(ui.message.call_count,2)
        self.assertFalse(self.log.exists())

    def test_install_all_single_transaction(self):
        self.exe('pacman',"""case "$1" in
-Si) [[ "$2" == ripgrep || "$2" == xonotic ]];;
-Q) exit 1;;
-S) for cmd in xonotic-sdl rg; do echo '#!/bin/bash' > "bin/$cmd"; chmod +x "bin/$cmd"; done;;
*) exit 99;;
esac""")
        r=self.cli('install-deps','--preset','gaming',answer='yes\n')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(self.log.read_text(),'pacman -S --needed ripgrep xonotic\n')

    def test_manual_tools_and_stale_selection(self):
        self.exe('rg','exit 0')
        self.exe('brave-browser','exit 0')
        report=self.inventory()
        self.assertNotIn('ripgrep',report['packages'])
        self.assertNotIn('install Brave manually',report['text'])
        self.assertNotEqual(self.cli('install-deps','ripgrep',answer='y\n').returncode,0)
        self.assertFalse(self.log.exists())

    def test_installed_but_broken(self):
        self.exe('pacman','exit 0')
        report=self.inventory()
        self.assertFalse(report['packages'])
        self.assertIn('despite installed ripgrep',report['text'])
        self.assertFalse(self.log.exists())

    def test_repo_first(self):
        report=self.inventory()
        self.assertIn('schbench',report['packages'])
        self.assertFalse(report['local_build'])
        tool=Path('/usr/bin/llvm-profgen')
        if tool.is_file() and os.access(tool,os.X_OK):
            self.assertIn(['Toolchain','llvm-profgen','ready'],report['rows'])
        else:
            self.assertIn('llvm-profgen',report['packages']['llvm'])

    def test_build_tui(self):
        self.exe('pacman','exit 1')
        report=self.inventory()
        self.assertTrue(report['local_build'])
        ui=Mock()
        ui.menu.side_effect=['schbench','back']
        with patch.object(tui,'BASE',self.d),patch.dict(os.environ,self.env,clear=True):
            tui.UI.dependencies(ui,'balanced')
        ui.execute.assert_called_once_with(['build-schbench'],approved=True)
        self.assertEqual(ui.message.call_count,2)

    def test_local_cancel_and_bad_download(self):
        self.exe('curl',f'echo YQ== >source.b64; echo fetched >> "{self.d}/log"')
        self.exe('gcc',f'echo compiled >> "{self.d}/log"')
        r=self.cli('build-schbench',answer='n\n')
        self.assertIn('Cancelled',r.stderr)
        self.assertFalse((self.d/'log').exists())
        r=self.cli('build-schbench',answer='y\n')
        self.assertIn('checksum mismatch',r.stderr)
        self.assertEqual((self.d/'log').read_text(),'fetched\n')
        self.assertFalse((self.d/'.local/bin/schbench').exists())
        self.assertFalse(self.log.exists())

    def test_scheduler_resolution(self):
        local=self.d/'.local/bin/schbench'
        local.parent.mkdir(parents=True)
        local.write_text('#!/bin/bash\nexit 0\n')
        local.chmod(0o755)
        for binary in [local,self.bin/'schbench']:
            if binary!=local:
                self.exe('schbench','exit 0')
            report=self.inventory()
            self.assertFalse(report['local_build'])
            self.assertEqual(report['scheduler'],str(binary))
            self.assertNotIn('schbench',report['packages'])
            r=subprocess.run(['bash','-c','BASE=$PWD; source scripts/workloads.sh; schbench_path'],
                             cwd=self.d,env=self.env,text=True,capture_output=True)
            self.assertEqual(r.stdout.strip(),str(local) if binary==local else 'schbench')
            self.assertEqual(self.cli('build-schbench').returncode,0)

    def test_browser_install(self):
        self.assertIn('chromium',self.inventory()['packages'])
        r=self.cli('install-deps','chromium',answer='y\n')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn(['Desktop','Browser (Chromium)','ready'],self.inventory()['rows'])
        self.assertEqual(self.log.read_text(),'pacman -S --needed chromium\n')
        self.exe('brave-browser','exit 0')
        self.assertIn(['Desktop','Browser (Brave)','ready'],self.inventory()['rows'])
        self.config.write_text('DESKTOP_BROWSER=chromium\n')
        self.assertIn(['Desktop','Browser (Chromium)','ready'],self.inventory()['rows'])

    def test_browser_fixed_and_disabled(self):
        self.config.write_text('DESKTOP_BROWSER=brave\n')
        self.assertNotIn('chromium',self.inventory()['packages'])
        self.config.write_text('DESKTOP_ENABLE_BRAVE=false\n')
        self.assertNotIn('chromium',self.inventory()['packages'])
        self.config.write_text('DESKTOP_BROWSER=bad\n')
        self.assertNotEqual(self.cli('dependencies').returncode,0)

    def test_browser_launcher(self):
        source=(self.d/'workloads/desktop-workload-v1.2.0.sh').read_text()
        code=source.split('case ${1:-} in\n    prepare-all)')[0]+'''
launch_brave() { printf '%s\\n' "$@"; }
WORKDIR='/tmp/test data'
SCRATCH=/tmp
TOKEN=hc-test
HTTP_URL=http://localhost
select_browser
heavy_launch brave
'''
        self.exe('chromium','exit 0')
        def launch(mode):
            return subprocess.run(['bash','-c',code],env=dict(self.env,DESKTOP_BROWSER=mode),
                                  capture_output=True,text=True)
        self.assertNotEqual(launch('brave').returncode,0)
        chromium=launch('auto')
        self.assertEqual(chromium.returncode,0,chromium.stderr)
        self.exe('brave','exit 0')
        brave=launch('auto')
        self.assertEqual(brave.returncode,0,brave.stderr)
        a,b=brave.stdout.splitlines(),chromium.stdout.splitlines()
        self.assertEqual(a[1:3],['brave','--user-data-dir=/tmp/test data/heavy/brave-profile'])
        self.assertEqual(b[1:3],['chromium','--user-data-dir=/tmp/test data/heavy/chromium-profile'])
        self.assertEqual(a[3:],b[3:])
        self.assertIn('--password-store=basic',b)
        self.assertEqual(len([arg for arg in b if arg.endswith('.html')]),3)
