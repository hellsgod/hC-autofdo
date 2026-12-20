# SPDX-License-Identifier: GPL-3.0-or-later
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
sys.path.insert(0,str(SCRIPTS))
from recording_quality import assess, describe
from html_report import prepare_quality
from compare import context_lines
from multi_compare import context_report


def stats(t, samples=1000000, lost=0, separate=0):
    return (f'perf samples: {samples}; THROTTLE: {t}; UNTHROTTLE: {t}; '
            f'LOST records: {lost}; LOST_SAMPLES records: {separate}')


class QualityTests(unittest.TestCase):
    def test_thresholds(self):
        for count,expected in [(0,'Normal'),(100,'Normal'),(101,'Minor throttling'),
                               (500,'Minor throttling'),(501,'Review suggested'),
                               (1000,'Review suggested'),(1001,'High throttling')]:
            with self.subTest(count=count):
                self.assertEqual(assess(stats(count))['status'],expected)

    def test_floor_and_rounding(self):
        self.assertEqual(assess(stats(19,100))['status'],'Normal')
        self.assertEqual(assess(stats(20,100))['status'],'High throttling')
        self.assertEqual(assess(stats(20,200000))['status'],'Normal')
        self.assertEqual(assess(stats(500001,1000000000))['status'],'Review suggested')
        self.assertEqual(assess(stats(149,2361201))['status'],'Normal')
        self.assertEqual(assess(stats(2217,1074511))['status'],'High throttling')

    def test_loss_priority(self):
        for raw in [stats(0,lost=1),stats(1,separate=1),stats(3000,lost=2),
                    'LOST records: 1',stats(0,0)+'\nx: reported lost samples: 1']:
            self.assertEqual(assess(raw)['status'],'Loss reported')
        for raw in [None,'',stats(20,0),'perf samples: 10; THROTTLE: 0']:
            self.assertEqual(assess(raw)['status'],'Insufficient data')

    def test_reclassify_old_results(self):
        old=stats(4,232016)+'\nTHROTTLE per million samples: 9999\nWARNING: throttling or losses reported; counts do not establish missing-sample fraction.'
        text=describe(old,'schbench')
        self.assertNotIn('WARNING',text)
        self.assertIn('17.24',text)
        self.assertEqual(text,describe(text,'schbench'))
        self.assertNotIn('PERIOD_',describe(stats(1200,20000000),'desktop'))
        self.assertIn('PERIOD_DESKTOP',describe(stats(100,20000),'desktop'))

    def test_comparison_and_html(self):
        c={'recording_quality':{'desktop':stats(25,40000)}}
        for report in [context_lines(c,c,'desktop','desktop',{},{}),
                       context_report([c,c],'desktop',{}, {})]:
            self.assertIn('Review suggested','\n'.join(report))
        prepare_quality({'kind':'run','profiles':{'desktop':{'context':c}}})
        self.assertEqual(c['quality_checks'][0]['status'],'Review suggested')

    def test_perf_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'perf.txt'
            for raw,status in [('TOTAL events: 2010\nSAMPLE events: 2000\nTHROTTLE events: 4\nUNTHROTTLE events: 4','Normal'),
                               ('LOST events: 1','Loss reported'),
                               ('TOTAL events: 300\nSAMPLE events: 200\nbranch stats:\nLOST_SAMPLES events: 1','Loss reported')]:
                path.write_text(raw)
                out=subprocess.check_output([sys.executable,SCRIPTS/'perf-stats.py',path,'branch','desktop'],text=True)
                self.assertIn('Recording quality: '+status,out)
