# SPDX-License-Identifier: GPL-3.0-or-later
import asyncio
import json
import os
from pathlib import Path
import shutil
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch
from argparse import Namespace
HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import portable as p


class Workflow(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.args=Namespace(browser='auto',no_background=True,media_mode='auto',output=self.root,media=self.root,no_gpu=False,
                            no_media=False,cycles=1,quick=False,exe=str(self.root/'chromium'))
        self.bin('chromium',f'exec node "{HERE}/browser.cjs" "$@"')
        self.bin('mpv',f'exec "{sys.executable}" "{HERE}/fake_mpv.py" "$@"')
        for cmd in ['vkmark','glmark2-wayland']:
            self.bin(cmd,'exec sleep 60')
        env=patch.dict(os.environ,PATH=str(self.root)+':'+os.environ['PATH'])
        env.start()
        self.addCleanup(env.stop)

    def bin(self,name,body):
        path=self.root/name
        path.write_text('#!/bin/sh\n'+body+'\n')
        path.chmod(0o755)

    def test_times(self):
        self.assertEqual(sum(t for _,t in p.plan(self.args)),300)
        self.args.quick=True
        self.assertEqual(sum(t for _,t in p.plan(self.args)),60)
        self.args.no_gpu=True
        self.assertEqual(sum(t for _,t in p.plan(self.args)),28)

    def test_reuse(self):
        for res in ['1080','2160']:
            (self.root/(res+'.mp4')).write_text('present')
        with patch('subprocess.run') as proc:
            p.prepare(self.root)
            proc.assert_not_called()

    def simulate(self,steps):
        run=p.Run(self.args)
        with patch.object(p,'plan',return_value=steps):
            code=asyncio.run(run.run())
        return code,json.loads((run.folder/'summary.json').read_text())

    @unittest.skipUnless(shutil.which('node'),'Node 18+ needed for DOM model')
    def test_sequence(self):
        code,s=self.simulate([(name,.18) for name,_ in p.plan(self.args)])
        self.assertEqual(code,0,s)
        self.assertEqual(s['status'],'complete')
        self.assertEqual([row['page'] for row in s['phases'] if 'page' in row],[0,1,2,0,1])
        self.assertGreater(s['scroll_px'],0)

    @unittest.skipUnless(shutil.which('node'),'Node 18+ needed for DOM model')
    def test_early_exit(self):
        self.bin('mpv','exit 1')
        code,s=self.simulate([('1080',5)])
        self.assertEqual(code,1)
        self.assertEqual(s['status'],'failed')

    @unittest.skipUnless(shutil.which('node'),'Node 18+ needed for DOM model')
    def test_cancel(self):
        self.bin('mpv','kill -TERM "$PPID"; exec sleep 90')
        code,s=self.simulate([('2160',5)])
        self.assertEqual(code,130)
        self.assertEqual(s['status'],'interrupted')

    def test_browser_lost(self):
        self.bin('chromium','exit 3')
        code,s=self.simulate([('browser',1)])
        self.assertEqual(code,1)
        self.assertIn('disconnected',s['error'])

    def video(self,mode,backends):
        self.args.media_mode=mode
        self.row={'_start':p.time.monotonic()}
        with patch.dict(os.environ,TEST_DECODERS=backends):
            asyncio.run(p.play_video(self.args,'1080',.1,self.row,self.root/'video.log'))

    def test_software(self):
        self.video('software','no')
        self.assertEqual(self.row['video_output'],'wlshm')
        self.assertEqual(self.row['decoding'],'software')
        self.assertFalse(self.row['hwdec_confirmed'])

    def test_hardware(self):
        self.assertIn('--hwdec-software-fallback=no',p.media_args('hardware'))
        self.video('hardware','vaapi')
        self.assertEqual(self.row['hwdec_current'],'vaapi')
        self.assertTrue(self.row['hwdec_confirmed'])

    def test_strict(self):
        for history in ('','no','nvdec,no'):
            with self.subTest(history=history),self.assertRaisesRegex(RuntimeError,'Hardware decoding'):
                self.video('hardware',history)

    def test_auto_mixed(self):
        self.video('auto','nvdec,no')
        self.assertEqual(self.row['decoding'],'mixed')
        self.assertFalse(self.row['hwdec_confirmed'])

    def test_unknown(self):
        self.video('auto','')
        self.assertEqual(self.row['decoding'],'unknown')

    @unittest.skipUnless(shutil.which('node'),'Node 18+ needed for DOM model')
    def test_vm(self):
        self.args.media_mode='software'
        self.args.no_gpu=True
        code,s=self.simulate([(name,.18) for name,_ in p.plan(self.args)])
        self.assertEqual(code,0,s)
        self.assertEqual(s['status'],'complete')
        self.assertEqual(s['warnings'],[])
        self.assertEqual([r['decoding'] for r in s['phases'] if 'decoding' in r],['software']*2)

    @unittest.skipUnless(shutil.which('node'),'Node 18+ needed for DOM model')
    def test_auto_review(self):
        with patch.dict(os.environ,TEST_DECODERS='no'):
            code,s=self.simulate([('2160',.2)])
        self.assertEqual(code,0)
        self.assertEqual(s['status'],'review')

@unittest.skipUnless(shutil.which('node') and all(map(shutil.which,p.background.TOOLS)),
                     'Node and file/loopback tools required')
class BackgroundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory(prefix='portable data ')
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=Path(cls.tmp.name)
        cls.data=cls.root/'data'
        p.background.generate(cls.data,True)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        exe=root/'chromium'
        exe.write_text(f'#!/bin/sh\nexec node "{HERE}/browser.cjs" "$@"\n')
        exe.chmod(0o755)
        self.args=Namespace(media_mode='disabled',exe=str(exe),quick=True,cycles=1,
                            output=root,data=self.data,no_background=False,scratch=root/'scratch',
                            no_media=True,no_gpu=True)
        p.background.check(self.args)

    def test_no_io(self):
        self.args.no_io_diagnostics=True
        run=p.Run(self.args)
        self.assertEqual(asyncio.run(run.run()),0)
        self.assertNotIn("io_diagnostics",run.summary)
        self.assertEqual(run.summary["navigation_stats"]["metadata"],1920)
        log=next(run.folder.glob("bg-*-files.log"))
        self.assertNotIn("hc_io",log.read_text())

    def test_real_background(self):
        import hashlib
        def digest():
            return hashlib.sha256((self.data/'blob-0000.bin').read_bytes()).digest()
        old=digest()
        run=p.Run(self.args)
        code=asyncio.run(run.run())
        self.assertEqual(code,0,run.summary)
        self.assertEqual(run.summary['background_counts'],dict(files=1,mmap=1,loopback=1,navigation=1))
        nav = run.summary['navigation_stats']
        self.assertEqual((nav['directories'],nav['metadata'],nav['previews'],nav['links']), (30,1920,120,15))
        self.assertEqual(nav["passes"],5)
        io=run.summary["io_diagnostics"]
        self.assertIn("end",io)
        self.assertEqual(io["scratch"]["path"],str(self.args.scratch.resolve()))
        self.assertEqual(run.summary["navigation_delay_s"],0.2)
        self.assertEqual([r["phase"] for r in io["rounds"][0]["phases"]],
                         ["setup","copy","search_index","compress","extract","verify","navigation","cleanup"])
        self.assertGreater(nav['worker_cpu_s'],0)
        self.assertEqual(old,digest())
        self.assertFalse(list(self.args.scratch.iterdir()))
        self.assertGreater(run.summary['scroll_px'],0)
        self.assertTrue(all(r['started_s'] < run.summary['phases'][0]['elapsed_s']+0.5
                            for r in run.summary['background'] if r['activity']!='navigation'))

    def test_baseline(self):
        self.args.no_navigation = True
        run = p.Run(self.args)
        self.assertEqual(asyncio.run(run.run()), 0)
        self.assertFalse(run.summary["navigation_enabled"])
        self.assertEqual(run.summary["background_counts"], dict(files=1,mmap=1,loopback=1))

    def test_command_failure(self):
        exe=self.args.output/'rg'
        exe.write_text('#!/bin/sh\nexit 42\n')
        exe.chmod(0o755)
        run=p.Run(self.args)
        with patch.dict(os.environ,PATH=str(self.args.output)+':'+os.environ['PATH']):
            self.assertEqual(asyncio.run(run.run()),1)
        self.assertIn('files failed',run.summary['error'])
        self.assertFalse(list(self.args.scratch.iterdir()))

    def test_no_symlinks(self):
        extra=self.data/'dir-00/extra'
        extra.symlink_to('/etc')
        try:
            with self.assertRaises(RuntimeError):
                p.background.check(self.args)
        finally:
            extra.unlink()

    def test_interrupt_cleanup(self):
        async def cancel():
            run=p.Run(self.args)
            async def send():
                await asyncio.sleep(.85)
                os.kill(os.getpid(),signal.SIGINT)
            event=asyncio.create_task(send())
            result=await run.run()
            await event
            return result
        self.assertEqual(asyncio.run(cancel()),130)
        self.assertFalse(list(self.args.scratch.iterdir()))

    def test_standard_schedule(self):
        self.args.quick=False
        self.args.no_gpu=False
        self.args.no_media=False
        self.args.cycles=2
        run=p.Run(self.args)
        run.browser.connected.set()
        calls=[]
        async def slot(cycle,number,delay):
            calls.append((cycle,number,delay))
        async def send(page):
            return dict(frames=10,pixels=20,hidden=0)
        async def dummy(*args):
            pass
        run.bg=Namespace(slot=slot)
        run.browser.send=send
        run.child=dummy
        with patch.object(asyncio,'sleep',dummy):
            asyncio.run(run.sequence())
        self.assertEqual(calls,[(cycle,n,5 if n==1 else 2) for cycle in (1,2) for n in range(1,6)])
        self.assertEqual(run.summary['cycles'],2)

    def test_office_background_schedule(self):
        self.args.office='both'
        self.test_standard_schedule()
