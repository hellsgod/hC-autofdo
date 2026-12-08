import os, sys, tempfile, unittest, subprocess
from pathlib import Path
BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'scripts'))
from compare import context, applicable
class GamingTests(unittest.TestCase):
    def test_presets(self):
        for name, expected in [('balanced','0 0 30 70 0'),('development','46 29 10 15 0'),('interactive','0 0 20 80 0'),('development-release','46 29 10 15 0'),('gaming','0 0 15 25 60')]:
            result=subprocess.check_output(['bash','-c','BASE=$1; source "$BASE/defaults.conf"; source "$BASE/presets/$2.conf"; echo "$WEIGHT_KERNEL $WEIGHT_LLVM $WEIGHT_SCHBENCH $WEIGHT_DESKTOP $WEIGHT_GAMING"','bash',str(BASE),name],text=True)
            self.assertEqual(result.strip(),expected)
    def test_desktop_duration_presets(self):
        for name in ('balanced','development','interactive','development-release','gaming'):
            for default, override, expected in [('1800','','1800'),('3600','','3600'),('3600','DESKTOP_DURATION=5400','5400')]:
                with self.subTest(preset=name, default=default, override=override):
                    with tempfile.TemporaryDirectory() as d:
                        p=Path(d)
                        (p/'defaults.conf').write_text((BASE/'defaults.conf').read_text().replace('DESKTOP_DURATION=1800','DESKTOP_DURATION='+default))
                        (p/'config.conf').write_text(override+'\n')
                        (p/'presets').symlink_to(BASE/'presets',target_is_directory=True)
                        result=subprocess.check_output(['bash','-c','BASE=$1; source "$BASE/defaults.conf"; source "$BASE/config.conf"; source "$BASE/presets/$2.conf"; echo "$DESKTOP_DURATION"','bash',d,name],text=True)
                        self.assertEqual(result.strip(),expected)
    def test_context(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'config.conf').write_text('WEIGHT_GAMING=60\nPERIOD_GAMING=100009\nXONOTIC_FPS=165\nGAMING_DURATION=1800\n'); (p/'summary-gaming.txt').write_text('gaming: x2, 60.000% (target 60.000%)\n')
            c=context(p,'gaming'); self.assertEqual(c['XONOTIC_FPS'],'165'); self.assertFalse(applicable(c,'desktop','XONOTIC_FPS')); self.assertEqual(c['merge_weights']['gaming']['actual_pct'],60); self.assertIsNone(context(p,'gaming-workload')['merge_weights'])
            # The merged preset shares its name with the workload: resolve explicitly below.
    def test_workload_mock(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); exe=p/'xonotic-sdl'; exe.write_text('#!/bin/sh\nsleep 20\n'); exe.chmod(0o755)
            env=dict(os.environ,PATH=d+':'+os.environ['PATH'],WAYLAND_DISPLAY='mock',XDG_RUNTIME_DIR=d,HC_GAMING_INTEGRATED='1',DURATION='1',XONOTIC_LOG_DIR=d,TMPDIR=d)
            subprocess.run(['bash',str(BASE/'workloads/gaming-workload-v0.2.sh'),'run'],env=env,check=True,stdout=subprocess.DEVNULL,timeout=15)
            self.assertFalse(list(p.glob('hc-xonotic.*')))
