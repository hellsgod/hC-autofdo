import pathlib, shutil, subprocess, unittest

BASE = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = (BASE/'workloads/desktop-workload-v0.9.sh').read_text()

class DesktopInputTests(unittest.TestCase):
    def test_embedded_python(self):
        source = SCRIPT.split("<<'PYTHON'\n",1)[1].split('\nPYTHON\n',1)[0]
        compile(source, 'pointer-helper', 'exec')

    @unittest.skipUnless(shutil.which('node'), 'node required for mock KWin JS test')
    def test_kwin_target(self):
        js = SCRIPT.split('script = r"""',1)[1].split('""".replace',1)[0]
        js = js.replace('TOKEN','"hc-test-kate"').replace('ACTIVATE','true').replace('SERVICE','"mock"').replace('TARGET_X','0.65').replace('TARGET_Y','0.60')
        setup = '''var w={caption:'hc-test-kate',normalWindow:true,frameGeometry:{x:100,y:50,width:800,height:600}};
const video={caption:'mpv',normalWindow:true,frameGeometry:{x:0,y:0,width:1000,height:800}};
const workspace={windowList:()=>[w,video],activeWindow:video,cursorPos:{x:620,y:410},stackingOrder:[video,w]};
let result; function callDBus(a,b,c,d,payload){result=JSON.parse(payload);}
'''
        for change, expected in [('', 'true'), ('workspace.stackingOrder=[w,video];','false'), ('workspace.cursorPos={x:0,y:0};','false'), ('workspace.windowList=()=>[video];','null'), ('workspace.stackingOrder=undefined;','null')]:
            with self.subTest(change=change):
                output=subprocess.check_output(['node','-e',setup+change+'\n'+js+'\nconsole.log(result===null?null:result.safe);'],text=True)
                self.assertEqual(output.strip(),expected)

    def test_explicit_targets(self):
        self.assertNotRegex(SCRIPT,r'\binput_activity(?:;|\n)')
        self.assertIn('input_activity "${heavy:-kate}"',SCRIPT)
        self.assertIn('if ! position_pointer "$kind";',SCRIPT)

    def test_movement_restored(self):
        for movement in ("dx=24; dy=12", "dx=-12; dy=18", "dx=-24; dy=-12", "dx=12; dy=-18"):
            self.assertIn(movement, SCRIPT)
