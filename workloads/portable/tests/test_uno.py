# SPDX-License-Identifier: GPL-3.0-or-later
import asyncio
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import office
import office_uno
import portable as p
import recording


class Navigation(unittest.TestCase):
    def test_views(self):
        with patch.object(office_uno.time,'sleep'),patch.object(office_uno,'emit') as emit:
            for app in ('writer','draw'):
                emit.reset_mock()
                doc=Mock()
                view=doc.getCurrentController()
                view.getViewCursor().getPage.side_effect=[2,3,4,3,2,1]
                doc.getDrawPages().getByIndex.side_effect=lambda i:i
                view.getCurrentPage.side_effect=[1,2,3,2,1,0]
                office_uno.navigate(doc,app,0)
                self.assertEqual([c.kwargs['page'] for c in emit.call_args_list if c.args==('confirmed',)],
                                 [2,3,4,3,2,1])

    def test_unconfirmed(self):
        doc=Mock()
        doc.getCurrentController().getViewCursor().getPage.return_value=1
        with patch.object(office_uno.time,'sleep'),self.assertRaisesRegex(RuntimeError,'did not confirm'):
            office_uno.navigate(doc,'writer',0)

    def test_detection(self):
        with patch.object(office.subprocess,'run',side_effect=FileNotFoundError) as probe:
            self.assertIsNone(office.detect('off','auto'))
            self.assertIsNone(office.detect('both','off'))
            probe.assert_not_called()
            self.assertIsNone(office.detect('both','auto'))
            with self.assertRaisesRegex(RuntimeError,'unavailable'):
                office.detect('both','required')
        with patch.object(office.subprocess,'run',return_value=subprocess.CompletedProcess([],0,'uno.py')):
            self.assertEqual(office.detect('both','auto'),'/usr/bin/python3')

    def test_recording(self):
        args=SimpleNamespace(office='both',uno='auto',uno_python='/usr/bin/python3',
                cycles=6,browser='brave',media='m',data='d',scratch='s',no_media=False,
                media_mode='hardware',quick=False,no_background=False,no_gpu=False)
        script=recording.workload(args)
        self.assertIn('--uno required',script)
        self.assertIn('office_uno.py',script)
        self.assertIn('navigation.py',script)
        self.assertIn("--navigation-passes 5",script)
        args.navigation_delay=0.0
        self.assertIn("--navigation-delay 0.0", recording.workload(args))
        self.assertIn("io_stats.py",script)
        args.navigation_passes=1
        self.assertIn("--navigation-passes 1", recording.workload(args))
        self.assertNotIn('--no-navigation',script)
        args.no_navigation=True
        self.assertIn('--no-navigation',recording.workload(args))
        self.assertEqual(sum(n in office.DOCS for n,t in p.plan(args))*6*6,144)


class Monitor(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        self.row={}
        self.procs=[]
        self.ready=asyncio.Event()

    async def launch(self,argv,log):
        if not self.procs:
            self.assertTrue(any(x.startswith('--accept=pipe,name=hc') for x in argv))
            cmd=['sleep','30']
        else:
            self.path=Path(argv[4])
            self.assertTrue(self.path.exists())
            cmd=[sys.executable,'-c',self.code]
        proc=await p.launch(cmd,log)
        self.procs.append(proc)
        if len(self.procs)==2:
            self.ready.set()
        return proc

    async def invoke(self,code,seconds=1):
        self.code=code
        await office.interactive('office','python','draw',seconds,self.row,
                                 self.folder/'test.log',self.launch,p.stop)

    def check_cleanup(self):
        self.assertFalse(self.path.exists())
        self.assertTrue(all(proc.returncode is not None for proc in self.procs))

    async def test_success(self):
        await self.invoke("""import json
for n in [2,3,4,3,2,1]:
    for event in ['attempt','confirmed']:
        print('HCUNO '+json.dumps(dict(event=event,page=n)))
print('HCUNO '+json.dumps(dict(event='closed',cpu_s=.04)))""")
        self.assertEqual(self.row['uno_cpu_s'],.04)
        self.assertEqual(self.row['uno_failed'],0)
        self.assertTrue(self.row['uno_closed'])
        self.check_cleanup()

    async def test_bad_page(self):
        with self.assertRaisesRegex(RuntimeError,'UNO failed'):
            await self.invoke("""print('HCUNO {"event":"attempt","page":2}')""")
        self.assertEqual(self.row['uno_failed'],1)
        self.assertEqual(self.row['uno_unattempted'],5)
        self.check_cleanup()

    async def test_timeout(self):
        with self.assertRaisesRegex(RuntimeError,'timed out'):
            await self.invoke('import time; time.sleep(30)',-4.7)
        self.assertTrue(self.row['uno_timeout'])
        self.check_cleanup()

    async def test_cancel(self):
        job=asyncio.create_task(self.invoke('import time; time.sleep(30)'))
        await asyncio.wait_for(self.ready.wait(),3)
        job.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await job
        self.check_cleanup()
