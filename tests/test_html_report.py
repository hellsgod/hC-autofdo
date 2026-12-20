# SPDX-License-Identifier: GPL-3.0-or-later
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE/'scripts'))
from html_report import generate


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.run = Path(tmp.name)/'private-run-name'
        a = self.run/'analysis'
        a.mkdir(parents=True)
        (self.run/'metadata.txt').write_text('Model name: secret processor\n')
        (a/'profile-stats-balanced.tsv').write_text(
            'rank\tfunction\tsamples\tshare_pct\n1\t</script>\t9007199254740993\t100\n')

    def test_legacy_and_escaping(self):
        html = generate(self.run).read_text()
        self.assertIn('v'+(BASE/'VERSION').read_text().strip(),html)
        self.assertIn('9007199254740993',html)
        self.assertIn('\\u003c/script\\u003e',html)
        self.assertEqual(html.count('</script>'),1)
        self.assertIn('secret processor',html)
        self.assertIn("connect-src 'none'",html)
        self.assertNotIn('innerHTML',html)

    def test_redacted(self):
        html = generate(self.run,private=True).read_text()
        self.assertNotIn('secret processor',html)
        self.assertNotIn('private-run-name',html)
        self.assertIn('Redacted run',html)

    @unittest.skipUnless(shutil.which('node'),'requires Node for JS checks')
    def test_javascript_syntax(self):
        script = generate(self.run).read_text().split('<script>')[1].split('</script>')[0]
        subprocess.run(['node','--check'],input=script,text=True,check=True)

    def test_comparison_language(self):
        html = generate(self.run).read_text()
        for name in ('Shared kernel functions (%)','Shared function count','Profile weight overlap (%)'):
            self.assertIn(name,html)
        self.assertEqual(html.count('Jaccard similarity'),1)
        self.assertIn('Shared kernel functions (Jaccard similarity)',html)
        self.assertIn('80 of 200',html)
