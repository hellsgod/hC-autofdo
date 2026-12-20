# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from html_report import generate


class MultiHtmlTests(unittest.TestCase):
    def test_refresh_and_redaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            inputs=[]
            for i in range(3):
                run=root/f'private-run-{i}'
                inputs.append(run)
                a=run/'analysis'
                a.mkdir(parents=True)
                (run/'metadata.txt').write_text('Model name: private-processor\n')
                (a/'profile-stats-balanced.tsv').write_text(
                    f'rank\tfunction\tsamples\tshare_pct\n1\tfoo\t{10+i}\t100\n')
            out=root/'comparison'
            subprocess.run([sys.executable,ROOT/'scripts/multi_compare.py',*inputs,
                            '--output',out],check=True,stdout=subprocess.DEVNULL)
            saved=(out/'multi-comparison.json').read_bytes()
            for private in [False, True]:
                html=generate(out,private=private).read_text()
                self.assertEqual('private-processor' in html,not private)
                self.assertEqual('private-run-' in html,not private)
                data=json.JSONDecoder().raw_decode(html.split('const D=',1)[1])[0]
                self.assertEqual(len(data['comparison']['pairs']),3)
                self.assertIn('Run similarity',html)
            self.assertEqual(saved,(out/'multi-comparison.json').read_bytes())

    @unittest.skipUnless(shutil.which('node'),'requires Node')
    def test_highlights(self):
        s=(ROOT/'scripts/report_template.html').read_text()
        code=s[s.index('function highlights('):s.index('function multiControl(')]
        subprocess.run(['node'],input=code+"""
const assert=require('assert');
const rows=[['tiny',0.01,100,0.01,3],['large',10,12,1.2,3],
            ['steady',1,0,0,3],['missing',2,75,1.5,2],['Ambiguous',20,0,0,3]]
  .map(([subsystem,mean_pct,cv_pct,stddev_pp,runs_present])=>({subsystem,mean_pct,cv_pct,stddev_pp,runs_present}));
const h=highlights(rows,'subsystem',0.1,3);
assert.equal(h.count,3);
assert.deepEqual(h.steady.map(r=>r.subsystem),['steady','large']);
assert.deepEqual(h.changing.map(r=>r.subsystem),['missing','large']);
assert.equal(highlights(rows,'subsystem',0,3).count,4);
assert.equal(highlights(rows,'subsystem',50,3).count,0);
""",text=True,check=True)
