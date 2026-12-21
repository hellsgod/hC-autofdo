# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
import zipfile
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'scripts'))
import install_ue5 as setup
import tui

class Installer(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.target=Path(folder.name)/'My Benchmark'
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:
            for name in ('Benchmark.sh',setup.ENGINE):
                z.writestr(setup.ROOT+'/'+name,b'123')
        data=buf.getvalue()
        response=io.BytesIO(data)
        response.headers={}
        response.status=200
        self.opener=Mock(open=Mock(return_value=response))
        for m in (patch.object(setup.urllib.request,'build_opener',return_value=self.opener),
                  patch.multiple(setup,SIZE=len(data),SHA256=hashlib.sha256(data).hexdigest(),UNPACKED=6,RESERVE=0),
                  patch.object(subprocess,'run')):
            m.start()
            self.addCleanup(m.stop)

    def test_install(self):
        setup.install(self.target)
        self.assertTrue(os.access(self.target/'Benchmark.sh',os.X_OK))
        self.assertTrue(os.access(self.target/setup.ENGINE,os.X_OK))
        with self.assertRaises(ValueError):
            setup.install(self.target)
        self.opener.open.assert_called_once()
        self.assertEqual(self.opener.open.call_args.args[0].full_url,setup.URL)

    def test_bad_digest(self):
        with patch.object(setup,'SHA256','wrong'),self.assertRaisesRegex(ValueError,'SHA256'):
            setup.install(self.target)
        self.assertFalse(list(self.target.parent.iterdir()))

    def test_unsafe_member(self):
        archive=self.target.parent/'test.zip'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr(setup.ROOT+'/../escape',b'123456')
        with self.assertRaisesRegex(ValueError,'path'):
            setup.extract(archive,self.target.parent)
        self.assertFalse((self.target.parent/'escape').exists())

    def test_decline_and_plan(self):
        with patch.object(sys,'argv',['install',str(self.target),'--plan']):
            setup.main()
        with patch.object(sys,'argv',['install',str(self.target)]),patch('builtins.input',return_value=''),self.assertRaises(SystemExit):
            setup.main()
        self.opener.open.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_no_space(self):
        with patch.object(setup.shutil,'disk_usage',return_value=Mock(free=0)),self.assertRaisesRegex(ValueError,'space'):
            setup.install(self.target)
        self.opener.open.assert_not_called()

    def test_no_vulkan(self):
        subprocess.run.side_effect=subprocess.CalledProcessError(1,'probe')
        with self.assertRaises(subprocess.CalledProcessError):
            setup.install(self.target)
        self.opener.open.assert_not_called()

    def test_tui(self):
        ui=Mock()
        ui.menu.side_effect=['gaming','install-ue5','back']
        ui.confirm.return_value=False
        subprocess.run.return_value=subprocess.CompletedProcess([],0,stdout=str(self.target))
        with patch.object(tui.guided,'check',return_value=(None,True,'ready')):
            tui.UI.guided_run(ui)
        ui.execute.assert_called_once_with(['install-ue5'],approved=True)
        ui.confirm.assert_called_once()

    def test_resume(self):
        path=setup.partial(self.target)
        response=self.opener.open.return_value
        path.write_bytes(response.read(7))
        response.status=206
        response.headers={'Content-Range':f'bytes 7-{setup.SIZE-1}/{setup.SIZE}'}
        setup.install(self.target)
        self.assertEqual(self.opener.open.call_args.args[0].get_header('Range'),'bytes=7-')
        self.assertFalse(path.exists())
        self.assertTrue(self.target.is_dir())

    def test_ignore_range(self):
        path=setup.partial(self.target)
        path.write_bytes(b'wrong start')
        setup.install(self.target)
        self.assertTrue(self.target.is_dir())

    def test_mismatched_range(self):
        path=setup.partial(self.target)
        path.write_bytes(b'123')
        response=self.opener.open.return_value
        response.status=206
        response.headers={'Content-Range':'bytes 1-2/3'}
        with self.assertRaisesRegex(ValueError,'range'):
            setup.install(self.target)
        self.assertEqual(path.read_bytes(),b'123')

    def test_interrupt_and_resume(self):
        path=setup.partial(self.target)
        response=self.opener.open.return_value
        prefix=response.read(6)
        tail=response.read()
        with patch.object(response,'read',side_effect=[prefix,KeyboardInterrupt()]):
            with self.assertRaises(KeyboardInterrupt):
                setup.install(self.target)
        self.assertEqual(path.read_bytes(),prefix)
        response=io.BytesIO(tail)
        self.opener.open.return_value=response
        response.status=206
        response.headers={'Content-Range':f'bytes 6-{setup.SIZE-1}/{setup.SIZE}'}
        setup.install(self.target)
        self.assertTrue(self.target.is_dir())

    def test_progress(self):
        with patch.object(setup,'SIZE',4*1024**2):
            self.assertIn('1.00 MiB/s  ETA 00:02',setup.progress(2*1024**2,1024**2,1))
