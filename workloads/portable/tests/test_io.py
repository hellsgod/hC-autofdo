# SPDX-License-Identifier: GPL-3.0-or-later
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import io_stats
import navigation

class Snapshots(unittest.TestCase):
    def test_stat(self):
        with tempfile.TemporaryDirectory() as tmp:
            stat=Path(tmp)/'stat'
            def snap(n):
                stat.write_text(f'1 2 3 4 5 6 {n} 8 9 10 11')
                return io_stats.sample('test',stat)
            a,b=snap(1024),snap(3072)
            self.assertEqual(io_stats.difference(a,b),1048576)
            self.assertIsNone(io_stats.difference(b,a))
            self.assertIsNone(io_stats.difference(a,snap('invalid')))
            self.assertIsNone(io_stats.difference(a,io_stats.sample('missing','')))
    def test_zero_delay(self):
        with patch.object(navigation.time,'sleep') as wait, patch.object(
                navigation,'browse',return_value=dict.fromkeys(navigation.FIELDS,1)) as browse:
            totals=navigation.run_passes(None,1,1,False,5,0)
            wait.assert_not_called()
            self.assertEqual(browse.call_count,5)
            self.assertEqual(totals['metadata'],5)
    def test_bad_delay(self):
        for d in (-1,5.1,float('nan'),float('inf')):
            with self.assertRaises(ValueError):
                navigation.run_passes(None,1,1,False,5,d)
    def test_thresholds(self):
        with patch.object(io_stats,'read',return_value='nr_dirty_threshold 12\nnr_dirty_background_threshold 6\n'),patch.object(io_stats.os,'sysconf',return_value=4096):
            self.assertEqual(io_stats.thresholds()['nr_dirty_threshold'],49152)
