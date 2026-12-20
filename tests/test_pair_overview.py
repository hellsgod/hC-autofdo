# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from compare import compare
from html_report import generate
from pair_overview import overview, changes


class PairOverviewTests(unittest.TestCase):
    def setUp(self):
        metrics, rows, filtered = compare({'foo': 4,'bar': 3}, {'bar': 1})
        self.d = dict(schema_version=1, metrics=metrics, functions=rows, filtered=filtered,
                      profile_a=dict(label='desktop',run='secret-run',context=dict(cpu='privateCPU')),
                      profile_b=dict(label='balanced',run='other',context={}))
        self.a = self.d['profile_a']['context']
        self.b = self.d['profile_b']['context']

    def states(self):
        return {r['title']:r['state'] for r in overview(self.d)['rows']}

    def test_missing(self):
        self.assertEqual(self.states()['Processor model'],'Unknown')
        self.assertEqual(self.states()['Workload selection'],'Unknown')
        self.assertEqual(overview(self.d)['ratings'],[None,None])

    def test_selected_merge(self):
        self.b.update(merge_weights={'desktop':dict(target_pct=70),'schbench':dict(target_pct=30)},
                      configured_weights={'desktop':100}, PERIOD_DESKTOP='50009')
        self.a.update(PERIOD_DESKTOP='50009')
        self.assertEqual(self.states()['Target weights'],'Different')
        self.assertEqual(self.states()['Sampling period · desktop'],'Same')
        self.assertNotIn('Sampling period · schbench',self.states())
        self.b['merge_weights']={'desktop':dict(target_pct=100)}
        self.assertEqual(self.states()['Target weights'],'Same')

    def test_disjoint(self):
        self.d['profile_b']['label']='gaming-workload'
        self.assertEqual(self.states()['Sampling periods'],'No shared workload')

    def test_partial_quality(self):
        self.b['merge_weights']={'desktop':{},'schbench':{}}
        self.b['quality_checks']=[dict(key='desktop',rank=0,status='Normal',tone='')]
        self.assertIsNone(overview(self.d)['ratings'][1])
        self.b['quality_checks'][0].update(rank=5,status='Loss reported',tone='critical')
        self.assertEqual(overview(self.d)['ratings'][1]['tone'],'critical')

    def test_directions(self):
        o=overview(self.d)
        self.assertEqual(o['functions']['lower'][0]['function'],'foo')
        self.assertEqual(o['functions']['higher'][0]['function'],'bar')
        self.assertIsNone(o['areas'])
        rows=[dict(subsystem=k,delta_pp=i) for i,k in enumerate(['zero','a','b','c','d','Ambiguous','Unclassified'])]
        self.assertEqual([r['subsystem'] for r in changes(rows,'subsystem')['higher']],['d','c','b'])

    def test_filtered_redaction(self):
        self.d.update(functions=[],filter='^nothing')
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'comparison.json'
            f.write_text(json.dumps(self.d))
            html=generate(f,private=True).read_text()
            self.assertNotIn('privateCPU',html)
            self.assertNotIn('secret-run',html)
            data=json.JSONDecoder().raw_decode(html.split('const D=',1)[1])[0]
            self.assertEqual(data['overview']['functions'],dict(higher=[],lower=[]))
            self.assertEqual(data['comparison']['metrics']['common'],1)
