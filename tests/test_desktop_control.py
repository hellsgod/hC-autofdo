# SPDX-License-Identifier: GPL-3.0-or-later
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import desktop_context
import compare
SCRIPT = (ROOT/'workloads/desktop-workload-v1.2.0.sh').read_text()


class ControlTests(unittest.TestCase):
    def test_v140_workload(self):
        # Deliberate workload changes require a review of these baseline hashes.
        def digest(start, end):
            body = SCRIPT[SCRIPT.index(start):SCRIPT.index(end, SCRIPT.index(start))]
            return hashlib.sha256(body.encode()).hexdigest()
        self.assertEqual(digest('    local start=$SECONDS cycle=0','    helper_stop\n'), '464480b00dda1f7387e7830158c6665e7dd9f3a31c6bb04a7e771eef74a2d0f8')
        self.assertEqual(digest('    def move(self,','    def stats(self'), 'ade1727a0ef3551ffb5b33cf868a6b73ea72c3dc1ea407c0e98dae5b3d3c5530')
        self.assertEqual(digest('gpu_phase() {','    # Keep '), '75a70bf6a4008bb8d4089ffbdc5c0ded882f25c9af84a93d358f167e10897e17')
        self.assertEqual(digest('prepare_media() {','gpu_phase() {'), '2a8ecf585d8ee425f3405bc2766951984fe735b7a87f7f8615b2c536ee55fa56')

    def test_desktop_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'analysis').mkdir()
            (root/'uptime').write_text('104.52 425.91')
            (root/'meminfo').write_text('MemAvailable: 1000 kB\nSwapFree: 120 kB\nSwapTotal: 200 kB\n')
            (root/'zram0').mkdir()
            (root/'zram0/mm_stat').write_text('4096 100 128 0')
            before = desktop_context.snapshot(root,root,root)
            self.assertEqual(before['uptime_s'],104)
            self.assertEqual(before['SwapUsed_KiB'],80)
            self.assertEqual(before['zram0_memory_bytes'],128)
            desktop_context.save(root,'before',before)
            log = root/'log'
            log.write_text('[10:10:01] Desktop browser: chromium\n[10:15:01] Desktop input: backend=socket moves=40 scrolls=20 corrections=1 skips=0 kwin=persistent loads=1 requests=9 helper_cpu_s=0.162000\n[10:15:01] Finished after 310 seconds (5 cycles).\n')
            desktop_context.save(root,'after',desktop_context.completed(log))
            ctx = compare.context(root,'desktop')
            self.assertEqual(ctx['DESKTOP_BROWSER'],'chromium')
            self.assertNotIn('DESKTOP_BROWSER',compare.context(root,'schbench'))
            self.assertEqual(ctx['DESKTOP_AFTER_loads'],1)
            self.assertEqual(ctx['DESKTOP_AFTER_cycles'],5)
            self.assertEqual(ctx['DESKTOP_AFTER_helper_cpu_s'],.162)
            self.assertNotIn('DESKTOP_BEFORE_mount_options',ctx)
            self.assertNotIn('DESKTOP_BEFORE_uptime_s',compare.context(root,'schbench'))

    @unittest.skipUnless(shutil.which('stdbuf'),'requires stdbuf')
    def test_gpu_control(self):
        body = SCRIPT.split('\ncase ${1:-} in')[0]
        with tempfile.TemporaryDirectory() as tmp:
            for kind, binary, identity in [('vulkan','vkmark','Device Name: llvmpipe'),
                                           ('opengl','glmark2-wayland','GL_RENDERER: testGPU')]:
                with self.subTest(kind=kind):
                    stub = Path(tmp)/binary
                    stub.write_text('#!/bin/sh\necho "'+identity+'"\necho "$@"\nexec sleep 30\n')
                    stub.chmod(0o755)
                    env = dict(os.environ,PATH=tmp+':'+os.environ['PATH'],ENABLE_OPENGL='true',
                               ENABLE_VULKAN='true',GPU_RESOLUTION='1280x720',
                               VULKAN_SECONDS='20',OPENGL_SECONDS='1')
                    run = subprocess.run(['bash','-c',body+'''
SCRATCH=$1
cycle=1
gpu_phase "$2"
wait "${PIDS[0]}"
''','bash',tmp,kind],env=env,text=True,capture_output=True,timeout=6)
                    self.assertEqual(run.returncode,0,run.stderr)
                    self.assertIn(identity,run.stdout)
                    self.assertEqual('software renderer detected' in run.stdout,kind=='vulkan')
                    self.assertIn('1280x720',(Path(tmp)/(kind+'-1.log')).read_text())
