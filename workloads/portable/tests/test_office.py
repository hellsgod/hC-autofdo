# SPDX-License-Identifier: GPL-3.0-or-later
import asyncio
from collections import Counter
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import portable as p
import office


class Schedule(unittest.TestCase):
    def test_full(self):
        args = SimpleNamespace(quick=False,no_media=False,no_gpu=False,office='both')
        steps = p.plan(args)
        self.assertEqual(sum(t for _,t in steps),300)
        self.assertEqual(Counter(n for n,t in steps),
                         Counter(browser=9,writer=2,draw=2,vulkan=1,opengl=1,**{'1080':1,'2160':1}))
        self.assertTrue(all(n=='browser' for n,t in steps[::2]))
        self.assertEqual(sum(t for n,t in steps if n=='browser'),132)
        for app in office.DOCS:
            args.office=app
            self.assertEqual(sum(n==app for n,t in p.plan(args)),4)

    def test_office_only(self):
        for quick,expected in [(True,34),(False,36)]:
            args=SimpleNamespace(quick=quick,no_media=True,no_gpu=True,office='both')
            steps=p.plan(args)
            self.assertEqual([n for n,t in steps],['browser','writer','browser','draw','browser'])
            self.assertEqual(sum(t for n,t in steps),expected)

    def test_office_missing(self):
        with patch('shutil.which',return_value=None):
            self.assertIsNone(office.preflight('off'))
            with self.assertRaisesRegex(RuntimeError,'LibreOffice'):
                office.preflight('both')


class Launch(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.row={}
        self.commands=[]
        self.ready=asyncio.Event()

    async def launch(self,argv,log):
        self.commands.append(argv)
        doc=Path(argv[-1])
        self.assertEqual(doc.read_bytes(),(office.ROOT/office.DOCS[argv[-2][2:]]).read_bytes())
        self.assertEqual(argv[1],'-env:UserInstallation='+(doc.parent/'profile').as_uri())
        if self.lock:
            (doc.parent/('.~lock.'+doc.name+'#')).write_text('locked')
        proc=await p.launch(self.cmd,log)
        self.proc=proc
        self.ready.set()
        return proc

    def run_app(self,app='writer',lock=True,cmd=('sleep','30'),seconds=.08):
        self.lock,self.cmd=lock,cmd
        return office.run('private-office',app,seconds,self.row,self.folder/'app.log',self.launch,p.stop)

    async def test_isolation_and_cleanup(self):
        for app in ('writer','draw'):
            await self.run_app(app)
            self.assertTrue(self.row['lock_confirmed'])
            self.assertFalse(Path(self.commands[-1][-1]).parent.exists())
            self.assertIsNotNone(self.proc.returncode)
        self.assertNotEqual(self.commands[0][1],self.commands[1][1])

    async def test_missing_lock(self):
        with self.assertRaisesRegex(RuntimeError,'lock unconfirmed'):
            await self.run_app(lock=False)
        self.assertIsNotNone(self.proc.returncode)

    async def test_early_exit(self):
        with self.assertRaisesRegex(RuntimeError,'exited early'):
            await self.run_app(cmd=('true',),seconds=3)

    async def test_interrupt(self):
        job=asyncio.create_task(self.run_app(seconds=20))
        await asyncio.wait_for(self.ready.wait(),3)
        job.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await job
        self.assertIsNotNone(self.proc.returncode)
        self.assertFalse(Path(self.commands[-1][-1]).parent.exists())
