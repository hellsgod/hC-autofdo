# SPDX-License-Identifier: GPL-3.0-or-later
import asyncio
from itertools import product
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

import applications as apps
import portable
import recording


class Schedule(unittest.TestCase):
    def test_matrix(self):
        for quick, gpu, video, office, mode in product(
                (True,False),(True,False),(True,False),
                ('off','writer','draw','both'),('off','editor','terminal','both')):
            a = SimpleNamespace(quick=quick,no_gpu=not gpu,no_media=not video,
                                office=office,apps='off')
            baseline = portable.plan(a)
            a.apps = mode
            steps = portable.plan(a)
            self.assertEqual(steps[0][0], 'browser')
            self.assertTrue(all(t>0 for _,t in steps))
            groups = 1 if quick else 1+2*gpu+2*video
            for name in apps.ACTIVITIES:
                active = apps.enabled(mode,'terminal' if name=='terminal' else 'editor')
                self.assertEqual(sum(n==name for n,_ in steps),groups*active)
            self.assertEqual([(n,t) for n,t in baseline if n!='browser'],
                             [(n,t) for n,t in steps if n!='browser' and n not in apps.ACTIVITIES])
            extra = sum(t for n,t in steps if n in apps.ACTIVITIES) if quick else 0
            self.assertEqual(sum(t for n,t in steps),sum(t for n,t in baseline)+extra)

    def test_preflight(self):
        self.assertEqual(apps.preflight('off',None),{})
        self.assertEqual(apps.preflight('terminal',None),{'terminal':'python-pty'})
        self.assertEqual(apps.preflight('both','soffice')['editor'],'soffice')

    def test_text_pages(self):
        for app in apps.EDITORS:
            self.assertEqual(apps.office.targets(app),(2,1))

    def test_wrapper(self):
        args=SimpleNamespace(office='both',uno='required',apps='both',cycles=6,
                browser='brave',media='m',data='d',scratch='s',no_media=False,
                media_mode='hardware',quick=False,no_background=False,no_gpu=False)
        wrapper=recording.workload(args)
        self.assertIn('--apps both',wrapper)
        self.assertIn('applications.py',wrapper)


class Lifecycle(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix='hc apps test ')
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        (self.root/'document.txt').write_text('original')
        (self.root/'index.txt').write_text('index')
        (self.root/'dir-00').mkdir()

    async def run_app(self, name, launch=portable.launch, seconds=.1):
        args=SimpleNamespace(office_exe='soffice',uno_python=None,data=self.root)
        row={}
        await apps.run(args,self.root/'index.txt',name,seconds,row,self.root/'test.log',
                       launch,portable.stop)
        return row

    async def test_copy(self):
        async def fake(cmd, log):
            self.assertIn('--infilter=Text (encoded):UTF8,LF,,',cmd)
            doc=Path(cmd[-1])
            self.assertEqual(doc.read_bytes(),(self.root/doc.name).read_bytes())
            doc.write_text('changed')
            (doc.parent/('.~lock.'+doc.name+'#')).write_text('locked')
            return await portable.launch(['sleep','10'],log)
        for name in apps.EDITORS:
            row=await self.run_app(name,fake)
            self.assertTrue(row['lock_confirmed'])
        self.assertEqual((self.root/'document.txt').read_text(),'original')
        self.assertEqual((self.root/'index.txt').read_text(),'index')

    async def test_missing_marker(self):
        with patch.object(apps,'TERMINAL','exit 0'),self.assertRaisesRegex(RuntimeError,'commands failed'):
            await self.run_app('terminal')

    async def test_real_commands(self):
        row=await self.run_app('terminal')
        self.assertTrue(row['commands_confirmed'])
        self.assertIn('original',(self.root/'test.log').read_text())
        self.assertGreater(row['output_bytes'],0)

    async def test_early_exit(self):
        async def fake(cmd,log):
            return await portable.launch(['true'],log)
        with self.assertRaisesRegex(RuntimeError,'early'):
            await self.run_app('editor-document',fake)

    async def test_cancel(self):
        with patch.object(apps,'TERMINAL','exec sleep 20'):
            task=asyncio.create_task(self.run_app('terminal'))
            await asyncio.sleep(.1)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
