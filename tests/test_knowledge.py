# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the distinction between explanatory text and per-build evidence."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import html_report
import knowledge
import subsystems


class GuideTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run=Path(tmp.name)
        self.analysis=self.run/'analysis'
        self.analysis.mkdir()
        self.bid='a'*40
        (self.run/'metadata.txt').write_text(self.bid+'\n')
        (self.analysis/'profile-stats-balanced.tsv').write_text(
            'rank\tfunction\tsamples\tshare_pct\n1\tupdate_load_avg\t80\t80\n2\tprivate_symbol\t20\t20\n')
        self.info=dict(schema=2,profile='balanced',build_id=self.bid,functions={
            'update_load_avg':dict(samples=80,subsystem='Scheduler',status='unique',
                paths=['kernel/sched/example_file.c'],addresses=['0xFADEDED']),
            'private_symbol':dict(samples=20,subsystem='Ambiguous',status='ambiguous',
                paths=['mm/no.c','fs/no.c'])})

    def data(self):
        (self.analysis/'subsystems-balanced.json').write_text(json.dumps(self.info))
        return html_report.run_data(self.run)['profiles']['balanced']

    def test_all_named_areas(self):
        expected=set(subsystems.PREFIXES.values())|set(subsystems.FILES.values())|set(subsystems.ROOT_LABELS.values())|{'Unclassified','Ambiguous'}
        self.assertEqual(expected,set(knowledge.AREAS))
        self.assertEqual(len(knowledge.FUNCTIONS),116)
        for entry in knowledge.FUNCTIONS.values():
            self.assertTrue(all(entry))

    def test_measured_only(self):
        data=self.data()
        a,b=data['functions']
        self.assertEqual(a['sources'],['kernel/sched/example_file.c'])
        self.assertNotIn('addresses',a)
        self.assertEqual(b['sources'],[])
        self.assertEqual(data['subsystems']['coverage_a_pct'],80)
        self.assertEqual([a['share_pct'],b['share_pct']],[80,20])

    def test_stale(self):
        for key,value in [('schema',1),('profile','other'),('build_id','b'*40)]:
            old=self.info[key]
            self.info[key]=value
            self.assertNotIn('subsystem',self.data()['functions'][0])
            self.info[key]=old
        self.info['functions']['private_symbol']['samples']=21
        self.assertNotIn('sources',self.data()['functions'][0])

    def test_paths(self):
        paths=['mm/memory.c','mm/../test','/home/name/kernel/foo.c','fs/file.c','etc/file','fs/<img>']
        self.assertEqual(html_report.safe_paths(dict(paths=paths,status='same_subsystem')),['fs/file.c','mm/memory.c'])
        self.assertEqual(html_report.safe_paths(dict(paths=paths,status='missing_source')),[])

    def test_redaction(self):
        self.data()
        html=html_report.generate(self.run,private=True).read_text()
        for word in ['example_file.c','0xFADEDED',self.bid,'"sources":']:
            self.assertNotIn(word,html)
        self.assertIn('private_symbol',html)
        self.assertIn('Scheduler',html)

    def test_explanation_coverage(self):
        huge = 2**60 + 1
        rows = [dict(function='teo_select',samples=str(huge))]
        rows.extend(dict(function='teo_select.'+str(i),samples='10') for i in range(19))
        rows.append(dict(function='lru_cast_enter',samples='3'))
        result = html_report.explanation_coverage(rows)
        self.assertEqual(result, dict(weight=str(huge+3),count=2,top=1,
                                     share_pct=100*(huge+3)/(huge+193)))
        self.assertIsNone(html_report.explanation_coverage([])['share_pct'])
        self.assertEqual(html_report.explanation_coverage(rows[1:4])['share_pct'],0)

    def test_guide_without_mapping(self):
        for private in (False,True):
            html=html_report.generate(self.run,private=private).read_text()
            data=json.JSONDecoder().raw_decode(html.split('const D=',1)[1])[0]
            p=data['profiles']['balanced']
            self.assertNotEqual(p['subsystems']['status'],'available')
            self.assertEqual(p['explanations'],dict(weight='80',count=1,top=1,share_pct=80))
            self.assertEqual(data['guide']['symbols']['lru_cast_walk_pmd'][2],'LRU_CAST project')

    def test_project_references(self):
        self.assertEqual(set(knowledge.PROJECTS),{'NAP project','BORE project','LRU_CAST project'})
        for name in knowledge.LEGACY:
            self.assertEqual(knowledge.FUNCTIONS[name][2],'NAP project')
        for name in ('nap_avx512_plan','nap_switch','nap_migrate','nap_waking'):
            self.assertNotIn(name,knowledge.LEGACY)
            self.assertEqual(knowledge.FUNCTIONS[name][2],'NAP project')
        self.assertEqual(knowledge.FUNCTIONS['update_curr_bore'][2],'BORE project')
        self.assertEqual(knowledge.FUNCTIONS['reweight_task_fair'][2],'kernel/sched/fair.c')

    def test_weight_labels(self):
        html=html_report.generate(self.run).read_text()
        self.assertIn('Total profile weight',html)
        self.assertIn('of this profile’s total weight is covered by function explanations.',html)
        self.assertIn('LLVM build workload',html)
        self.assertNotRegex(html,r'LLVM (sample )?weight')
