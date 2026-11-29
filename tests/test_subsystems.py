# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from subsystems import resolve, source_path

class Subsystems(unittest.TestCase):
    def test_resolution(self):
        def frame(n,p): return [{'FunctionName':n,'StartFileName':p}]
        syms={'a':{1,2},'b':{3,4},'c':{5,6},'d':{7}}
        records={1:frame('a','/tmp/linux-7.4/mm/a.c'),2:frame('a','mm/b.c'),3:frame('b','mm/a.c'),4:frame('b','fs/a.c'),5:frame('c','mm/a.c'),7:frame('other','mm/a.c')}
        m=resolve(set('abcde'),syms,records)
        self.assertEqual([m[n]['status'] for n in 'abcde'],['same_subsystem','ambiguous','missing_source','missing_source','missing_symbol'])
    def test_paths(self):
        self.assertIsNone(source_path('/home/mm/file.c'))
        self.assertEqual(source_path('/tmp/linux-7.4/drivers/cpuidle/a.c'),'drivers/cpuidle/a.c')
