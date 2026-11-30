import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from multi_compare import stability

class StabilityTests(unittest.TestCase):
    def test_scale_invariance(self):
        rows=stability([{'a':1,'b':3},{'a':100,'b':300}],'function')
        self.assertEqual(rows[0]['mean_pct'],75)
        self.assertEqual(rows[0]['stddev_pp'],0)
    def test_absence_and_sample_sd(self):
        rows=stability([{'a':1},{'b':1}],'function')
        self.assertEqual(rows[0]['presence_pct'],50)
        self.assertEqual(rows[0]['mean_pct'],50)
        self.assertAlmostEqual(rows[0]['stddev_pp'],70.71067811865)
        self.assertEqual(rows[0]['shares_pct'],[100,0])
    def test_three_runs(self):
        rows=stability([{'a':1},{'a':1,'b':1},{'b':1}],'function')
        self.assertEqual(sum(r['mean_pct'] for r in rows),100)
        self.assertEqual(rows[0]['stddev_pp'],50)
