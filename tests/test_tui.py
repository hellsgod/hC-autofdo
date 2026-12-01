# SPDX-License-Identifier: GPL-3.0-or-later
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import tui

class TUITests(unittest.TestCase):
    def test_profiles_and_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); a=root/'run_20261128-120000'; b=root/'run_20261130-120000'
            for p in (a,b): (p/'analysis').mkdir(parents=True)
            (a/'analysis/profile-stats-balanced.tsv').write_text('test')
            (a/'analysis/profile-stats-empty.tsv').touch()
            (a/'analysis/profile-stats-invalid!.tsv').write_text('test')
            self.assertEqual(tui.profiles(a),['balanced'])
            self.assertEqual(tui.directories(root),[b,a])
    def test_output_safety(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(tui,'BASE',Path(tmp)):
            p=tui.output_path('example','balanced','multi'); p.mkdir(parents=True)
            for name in ('example','../escape','/tmp/escape'):
                with self.assertRaises(ValueError): tui.output_path(name,'balanced','multi')
            self.assertNotEqual(tui.output_path('','balanced','multi'),p)
    def test_noninteractive(self):
        with patch.object(tui.sys.stdin,'isatty',return_value=False):
            self.assertEqual(tui.main(),1)
