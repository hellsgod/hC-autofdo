# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import merge
import tui


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_verified_old_cache(self):
        a=self.root/'analysis'
        a.mkdir()
        p=self.root/'profiles/desktop.afdo'
        p.parent.mkdir()
        p.write_bytes(b'example')
        (a/'desktop.txt').write_bytes(b'dump')
        t=a/'profile-stats-desktop.txt'
        v=t.with_suffix('.tsv')
        t.write_text('1 records, 1 unique positive names, 37 total LLVM sample weight\nRank\tFunction\tSamples\tShare (%)\n1\texample\t37\t100\n')
        v.write_text('rank\tfunction\tsamples\tshare_pct\n1\texample\t37\t100\n')
        t.with_suffix('.state.json').write_text(json.dumps(dict(schema=1,records=1,
            positive=1,total=37,profile=merge.digest(p),raw_size=4,
            txt=merge.digest(t),tsv=merge.digest(v))))
        original=t.read_bytes()
        _,text,*counts=merge.analyze(self.root,'missing-tool','desktop')
        self.assertEqual(counts,[1,1,37])
        self.assertIn('total profile weight',text)
        self.assertEqual(t.read_bytes(),original)
        t.write_text('changed')
        with self.assertRaises(FileNotFoundError):
            merge.analyze(self.root,'missing-tool','desktop')

    def test_saved_comparisons(self):
        ui=object.__new__(tui.UI)
        ui.report=Mock()
        ui.message=Mock()
        ui.menu=Mock()
        with patch.object(tui,'BASE',self.root):
            ui.saved_comparisons()
            ui.message.assert_called_once()
            for name in ['pair','multi','incomplete']:
                d=self.root/'comparisons'/name
                d.mkdir(parents=True)
                if name!='incomplete':
                    (d/('multi-comparison.json' if name=='multi' else 'comparison.json')).write_text('{}')
            selected=self.root/'comparisons'/'multi'
            (selected/'report.html').write_text('available')
            ui.menu.return_value=selected
            ui.saved_comparisons()
            ui.report.assert_called_once_with(selected)
            items=ui.menu.call_args.args[1]
            self.assertEqual(len(items),2)
            self.assertTrue(any('HTML ready' in name for name,_ in items))
            self.assertTrue(ui.menu.call_args.kwargs['search'])

    def test_help_before_setup(self):
        for f in ['VERSION','autofdo.sh']:
            shutil.copy2(ROOT/f,self.root)
        (self.root/'config.conf').write_text('exit 99\n')
        for flag in ('help','--help','-h'):
            text=subprocess.check_output([self.root/'autofdo.sh',flag],text=True)
            for command in ('multi-compare','--profile-a','--profile-b','--redact','resume'):
                self.assertIn(command,text)
        self.assertFalse((self.root/'.lock').exists())
        self.assertFalse((self.root/'runs').exists())
