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

from multi_compare import context_report, matrix_rows, ranked, weight_arg
from argparse import ArgumentTypeError

class ReportTests(unittest.TestCase):
    def test_matrix(self):
        pairs=[dict(run_a=1,run_b=2,jaccard_pct=42)]
        self.assertEqual(matrix_rows(pairs,2,'jaccard_pct'),[['Run 1','100.000000','42.000000'],['Run 2','42.000000','100.000000']])
    def test_ranking_threshold(self):
        rows=[dict(function='a',mean_pct=.01,cv_pct=100),dict(function='b',mean_pct=.1,cv_pct=20)]
        self.assertEqual(ranked(rows,'function','cv_pct',20,.1),rows[1:])
        for v in ('nan','inf','-1','101'):
            with self.assertRaises(ArgumentTypeError): weight_arg(v)
    def test_context(self):
        c=dict(recording_preset='development-release',configured_weights={'kernel':'46'},merge_weights={'desktop':dict(factor=2,actual_pct=100,target_pct=100)},recording_quality={'desktop':'perf samples: 10; THROTTLE: 0\nWARNING: test\nConsider increasing PERIOD_DESKTOP'})
        report='\n'.join(context_report([c,{}],'balanced',{},{}))
        for v in ('development-release','not analyzed profile weights','2 / 100.000 / 100.000','Not applicable','Unknown','WARNING: test','Consider increasing PERIOD_DESKTOP'):
            self.assertIn(v,report)

class PairMetricsTests(unittest.TestCase):
    def test_exact_equivalence(self):
        from compare import MetricProfile, pair_metrics, compare
        import random
        rng = random.Random(42)
        for size in (1, 19, 20, 21, 120):
            a,b = [{str(n):rng.randrange(1,5) for n in rng.sample(range(160),size)} for _ in range(2)]
            metrics = pair_metrics(MetricProfile(a),MetricProfile(b))
            self.assertEqual(metrics,compare(a,b)[0])
            top = lambda p: set(sorted(p,key=lambda n:(-p[n],n))[:20])
            self.assertEqual(metrics['top20_overlap'],len(top(a)&top(b)))
            self.assertEqual(metrics['weighted_overlap_pct'],100*sum(
                min(a.get(n,0)/sum(a.values()),b.get(n,0)/sum(b.values()))
                for n in sorted(a.keys() | b.keys())))
