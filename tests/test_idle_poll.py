# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise real shell cleanup against a disposable sysfs tree, without sudo."""
from pathlib import Path
import sys
import tempfile
import subprocess
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE/'scripts'))
from compare import context
from pair_overview import overview


class PollTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/'logs').mkdir()
        self.first = self.state(0, 2, 'POLL', 0)
        self.second = self.state(1, 0, 'POLL', 0)
        self.off = self.state(2, 0, 'POLL', 1)
        self.c1 = self.state(0, 0, 'C1', 0)

    def state(self, cpu, index, name, flag):
        d = self.root/f'cpu{cpu}/cpuidle/state{index}'
        d.mkdir(parents=True)
        (d/'name').write_text(name+'\n')
        (d/'disable').write_text(str(flag)+'\n')
        return d/'disable'

    def exercise(self, action='poll_restore', mode='true', failure='', code=0):
        src = (BASE/'scripts/idle_poll.sh').read_text()
        src = src.replace('/sys/devices/system/cpu/', './')
        self.assertNotIn('/sys/', src)
        main = (BASE/'autofdo.sh').read_text()
        traps = main[main.index('restore(){'):main.index('permissions(){')]
        program = '''set -Eeuo pipefail
RUN=$PWD
die(){ echo "$*" >&2; exit 1; }
sudo(){
 [[ $1 == -n && $2 == tee && $3 == -- ]] || exit 98
 shift 3
 read -r value
 echo "$value $*" >> writes
 for file; do
  if [[ $value == 1 && $file == ./cpu1/* ]]; then
   case $failure in
    partial) return 1;;
    silent) continue;;
   esac
  fi
  printf '%s\\n' "$value" > "$file"
 done
}
''' + src + traps + '''
DISABLE_IDLE_POLLING=$1
failure=$2
poll_prepare desktop
cat cpu*/cpuidle/state*/disable > during
''' + action
        result = subprocess.run(['bash','-c',program,'test',mode,failure],
                                cwd=self.root,capture_output=True,text=True,timeout=5)
        self.assertEqual(result.returncode,code,result.stdout+result.stderr)
        self.assertEqual([p.read_text().strip() for p in
                          (self.first,self.second,self.off,self.c1)],['0','0','1','0'])

    def test_selective_restore(self):
        self.exercise()
        self.assertEqual((self.root/'during').read_text().split(),['0','1','1','1'])
        self.assertEqual(context(self.root,'desktop')['idle_polling'],'Disabled')
        writes = (self.root/'writes').read_text()
        self.assertNotIn('cpu2',writes)
        self.assertNotIn('cpu0/cpuidle/state0',writes)
        self.assertEqual(len(writes.splitlines()),2)

    def test_no_poll(self):
        for path in (self.first,self.second,self.off):
            path.with_name('name').write_text('C2\n')
        self.exercise()
        self.assertFalse((self.root/'writes').exists())
        self.assertEqual(context(self.root,'desktop')['idle_polling'],'No POLL state')

    def test_opt_out(self):
        self.exercise(mode='false')
        self.assertFalse((self.root/'writes').exists())
        self.assertEqual(context(self.root,'desktop')['idle_polling'],'Mixed (2 of 3 enabled)')

    def test_failed_writes(self):
        for failure in ('partial','silent'):
            with self.subTest(failure=failure):
                self.exercise(failure=failure,code=1)
                self.assertFalse((self.root/'during').exists())

    def test_cleanup(self):
        for action, code in [('false',1),('kill -INT $$',130),('kill -TERM $$',143),('kill -HUP $$',129)]:
            with self.subTest(action=action):
                self.exercise(action,code=code)

    def test_saved_context(self):
        old = context(self.root,'desktop')
        self.assertNotIn('idle_polling',old)
        (self.root/'metadata.txt').write_text(
            'CPUIDLE_POLL_desktop=Enabled\nCPUIDLE_POLL_desktop=Disabled\nCPUIDLE_POLL_schbench=Enabled\n')
        (self.root/'summary-balanced.txt').write_text(
            'schbench: x1, 30% (target 30%)\ndesktop: x1, 70% (target 70%)\n')
        self.assertEqual(context(self.root,'balanced')['idle_polling'],'schbench: Enabled, desktop: Disabled')
        d = dict(functions=[],profile_a=dict(label='desktop',context=context(self.root,'desktop')),
                 profile_b=dict(label='schbench',context=context(self.root,'schbench')))
        self.assertIn('Different',[r['state'] for r in overview(d)['rows'] if 'polling' in r['title']])
