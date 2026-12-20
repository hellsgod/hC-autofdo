# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
import importlib.util
import pathlib
import re
import unittest
import sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
spec=importlib.util.spec_from_file_location('compare',pathlib.Path(__file__).resolve().parents[1]/'scripts/compare.py')
c=importlib.util.module_from_spec(spec); spec.loader.exec_module(c)
class CompareTests(unittest.TestCase):
    def test_scaled(self):
        m,rows,_=c.compare({'a':2,'b':1},{'a':20,'b':10})
        self.assertAlmostEqual(m['weighted_overlap_pct'],100)
        self.assertEqual(m['jaccard_pct'],100)
        self.assertTrue(all(r['delta_pp']==0 for r in rows))
    def test_disjoint(self):
        m,rows,_=c.compare({'a':1},{'b':1})
        self.assertEqual(m['weighted_overlap_pct'],0)
        self.assertEqual(m['jaccard_pct'],0)
        self.assertEqual({r['status'] for r in rows},{'new','missing'})
    def test_filter(self):
        a,b={'a':3,'b':1},{'a':1,'b':3}
        m,rows,f=c.compare(a,b,re.compile('^a$'))
        self.assertEqual(m['weighted_overlap_pct'],50)
        self.assertEqual(rows[0]['delta_pp'],-50)
        self.assertEqual(f['share_a_pct'],75)
        self.assertEqual(rows[0]['rank_change'],-1)
    def test_context_applicability(self):
        ctx={'merge_weights': {'desktop': {}}, 'PERIOD_DESKTOP': '100009'}
        self.assertEqual(c.context_status(ctx,'balanced','PERIOD_KERNEL'),'not_applicable')
        self.assertEqual(c.context_status(ctx,'balanced','PERIOD_DESKTOP'),'known')
        self.assertEqual(c.context_status({},'merged','PERIOD_KERNEL'),'unknown')
        self.assertEqual(c.context_status({},'desktop','merge_weights'),'not_applicable')
        self.assertEqual(c.context_status({'recording_quality': {'desktop': None}},'desktop','recording_quality'),'unknown')
if __name__=='__main__': unittest.main()

class DesktopContextTests(unittest.TestCase):
    def test_saved_and_actual_backend(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p = pathlib.Path(tmp)
            (p/'logs').mkdir()
            (p/'config.conf').write_text('DESKTOP_SCRIPT=/a/desktop-workload-v0.9.sh\n')
            self.assertEqual(c.context(p,'desktop')['DESKTOP_WORKLOAD_VERSION'],'0.9')
            (p/'config.conf').write_text('DESKTOP_INPUT_BACKEND=auto\n')
            (p/'desktop-workload.sh').write_text('VERSION=1.0\n')
            (p/'logs/record-desktop.log').write_text('[09:15:00] Desktop input backend: socket\n')
            result=c.context(p,'desktop')
            self.assertEqual(result['DESKTOP_WORKLOAD_VERSION'],'1.0')
            self.assertEqual(result['DESKTOP_INPUT_BACKEND'],'auto')
            self.assertEqual(result['DESKTOP_INPUT_ACTUAL'],'socket')
            self.assertNotIn('DESKTOP_INPUT_ACTUAL',c.context(p,'schbench'))
