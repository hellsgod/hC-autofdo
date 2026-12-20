# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import build_history as h
import guided


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cfg={k:k.lower() for keys in h.SETTINGS.values() for k in keys}

    def run_dir(self,i=1):
        d=self.root/str(i)
        for folder in ('logs','analysis','profiles'):
            (d/folder).mkdir(parents=True)
        (d/'metadata.txt').write_text('Modellname:    Test CPU\n')
        (d/'config.conf').write_text(''.join(f'{k}={v}\n' for k,v in self.cfg.items()))
        return d

    def estimate(self):
        return h.estimates(self.root,'Test CPU',self.cfg,['kernel','llvm'])

    def test_newest_five_and_resume(self):
        for i,v in enumerate([1,5000,30,40,50,60]):
            d=self.run_dir(i)
            with patch.object(h.time,'time',return_value=1000+i):
                h.save(d,'kernel',v)
        h.save(d,'llvm',85.5)
        self.assertEqual(self.estimate(),dict(kernel=(50,5),llvm=(86,1)))
        self.cfg['KERNEL_VARIANT']='different'
        self.assertEqual(self.estimate(),dict(llvm=(86,1)))
        self.cfg['TC_BUILD_DIR']='other'
        self.assertEqual(self.estimate(),{})

    def test_missing_and_corrupt(self):
        self.assertEqual(self.estimate(),{})
        d=self.run_dir()
        h.save(d,'kernel',234)
        self.assertEqual(h.estimates(self.root,'Other',self.cfg,['kernel']),{})
        (d/'analysis'/h.FILE).write_text('bad json')
        self.assertEqual(self.estimate(),{})
        with self.assertRaises(ValueError):
            h.save(d,'llvm',15)
        self.assertEqual((d/'analysis'/h.FILE).read_text(),'bad json')

    def test_legacy(self):
        d=self.run_dir()
        footer='[ perf record: Captured and wrote 10 MB ]\n'
        k=d/'logs/record-kernel.log'
        k.write_text('1user 2system 1:02:03.55elapsed 10%CPU\n'+footer)
        self.assertEqual(self.estimate(),{})
        (d/'profiles/kernel.afdo').write_text('ok')
        (d/'profiles/llvm.afdo').write_text('ok')
        (d/'logs/record-llvm.log').write_text('Script duration: 21m 25s\n'+footer)
        self.assertEqual(self.estimate(),dict(kernel=(3724,1),llvm=(1285,1)))
        k.write_text('Command exited with non-zero status 2\n1user 2system 1:22.0elapsed\n'+footer)
        self.assertEqual(self.estimate(),dict(llvm=(1285,1)))

    def test_partial_and_complete_review(self):
        plan=dict(weights=[46,29,10,15,0],desktop='3600',gaming='1800',args='-t 8 -r 600',
                  second='0 0 30 70 0',html='true',subsystems='true',
                  history_root=self.root,settings=self.cfg)
        with patch.object(h,'estimates',return_value={'kernel':(675,1)}) as mock:
            self.assertIn('~81 min 15 s plus variable stages',guided.review('development',plan))
            mock.return_value['llvm']=(1285,2)
            text=guided.review('development-release',plan)
            self.assertIn('~102 min 40 s',text)
            self.assertIn('~21 min 25 s (2 builds)',text)
            self.assertIn('~11 min 15 s (1 build)',text)
