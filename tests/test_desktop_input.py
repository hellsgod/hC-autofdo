import pathlib, shutil, subprocess, unittest

BASE = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = (BASE/'workloads/desktop-workload-v1.0.sh').read_text()

class DesktopInputTests(unittest.TestCase):
    def test_embedded_python(self):
        source = SCRIPT.split("<<'PYTHON'\n",1)[1].split('\nPYTHON\n',1)[0]
        compile(source, 'pointer-helper', 'exec')

    @unittest.skipUnless(shutil.which('node'), 'node required for mock KWin JS test')
    def test_kwin_target(self):
        js = SCRIPT.rsplit('script = r"""',1)[1].split('""".replace',1)[0]
        js = js.replace('SEQUENCE','1').replace('TOKEN','"hc-test-kate"').replace('ACTIVATE','true').replace('SERVICE','"mock"').replace('TARGET_X','0.65').replace('TARGET_Y','0.60')
        setup = '''var w={caption:'hc-test-kate',normalWindow:true,frameGeometry:{x:100,y:50,width:800,height:600}};
const video={caption:'mpv',normalWindow:true,frameGeometry:{x:0,y:0,width:1000,height:800}};
const workspace={windowList:()=>[w,video],activeWindow:video,cursorPos:{x:620,y:410},stackingOrder:[video,w]};
let result; function callDBus(a,b,c,d,payload){result=JSON.parse(payload)[1];}
'''
        for change, expected in [('', 'true'), ('workspace.stackingOrder=[w,video];','false'), ('workspace.cursorPos={x:0,y:0};','false'), ('workspace.windowList=()=>[video];','null'), ('workspace.stackingOrder=undefined;','null')]:
            with self.subTest(change=change):
                output=subprocess.check_output(['node','-e',setup+change+'\n'+js+'\nconsole.log(result===null?null:result.safe);'],text=True)
                self.assertEqual(output.strip(),expected)

    def test_explicit_targets(self):
        self.assertNotRegex(SCRIPT,r'\binput_activity(?:;|\n)')
        self.assertIn('input_activity "${heavy:-kate}"',SCRIPT)
        self.assertIn('if not self.position(kind, target):', SCRIPT)

import os, sys, tempfile
from unittest.mock import Mock, patch

SOURCE = SCRIPT.split("<<'PYTHON'\n",1)[1].split('\nPYTHON\n',1)[0]
helper = {'__name__':'desktop_test'}
exec(compile(SOURCE,'desktop-helper','exec'),helper)
Desktop = helper['Desktop']


class HelperTests(unittest.TestCase):
    def setUp(self):
        self.d = Desktop.__new__(Desktop)
        self.d.moves = self.d.scrolls = self.d.corrections = self.d.skips = 0
        self.d.query = Mock(return_value={'safe':True})
        self.d.client = Mock()
        self.sleep = patch('time.sleep').start()
        self.addCleanup(patch.stopall)

    def test_full_socket_interaction(self):
        with patch('subprocess.run') as run:
            self.d.interact('smartgit','50:30',True)
            run.assert_not_called()
        self.assertEqual(self.d.query.call_count,2)
        self.assertEqual(self.d.client.send.call_count,180)
        events = [helper['EVENT'].unpack(c.args[0])[2:] for c in self.d.client.send.call_args_list]
        expected = []
        for x,y in [(24,12),(-12,18),(-24,-12),(12,-18)]:
            expected += [(2,0,x),(2,1,y),(0,0,0)]*10
        self.assertEqual(events,expected+[(2,6,0),(2,8,-1),(0,0,0)]*20)
        self.assertEqual([c.args[0] for c in self.sleep.call_args_list],[.08]*40+[.1]*20)

    def test_obscured_after_movement(self):
        self.d.query.side_effect = [{'safe':True}, None]
        self.assertIn('Scroll skipped',self.d.interact('kate','60:55',True))
        self.assertEqual(self.d.client.send.call_count,120)
        self.assertEqual(self.d.skips,1)

    def test_correction_limit(self):
        self.d.query.return_value = dict(safe=False,dx=2000,dy=-2000)
        self.assertIn('skipped',self.d.interact('brave','55:60',True))
        self.assertEqual((self.d.corrections,self.d.moves,self.d.scrolls),(8,0,0))

    def test_cli_no_scroll(self):
        self.d.client = None
        with patch('subprocess.run') as run:
            self.d.interact('dolphin','65:60',False)
            self.assertEqual(run.call_count,40)
            self.assertEqual(run.call_args_list[0].args[0],['ydotool','mousemove','-x','24','-y','12'])
        self.assertEqual(self.d.query.call_count,1)

    def test_protocol_selection(self):
        with patch('socket.socket') as socket, patch.dict(helper,cli_move=Mock()):
            probe = socket.return_value.__enter__.return_value
            probe.recv.side_effect = [bytes(24),bytes(24)]
            self.assertIsNone(helper['connect_input']('auto'))
            with self.assertRaises(ValueError):
                helper['connect_input']('socket')
            probe.recv.side_effect = [p for w in (False,True) for p in helper['packets'](0,0,w)]
            self.assertIs(helper['connect_input']('auto'),socket.return_value)
            socket.return_value.connect.assert_called_once()

    def test_link_names(self):
        code = SCRIPT.split("<<'LINKS'\n")[1].split('\nLINKS')[0]
        with tempfile.TemporaryDirectory() as folder:
            base = pathlib.Path(folder)
            dest = base/'dolphin'
            dest.mkdir()
            for i in range(64):
                sub = base/f'dir-{i:02d}'
                sub.mkdir()
                for j in range(64):
                    (sub/f'file-{j:02d}.txt').touch()
            subprocess.run([sys.executable,'-c',code,folder,dest],check=True)
            self.assertEqual(len(list(dest.iterdir())),4096)
            for src in base.glob('dir-*/*'):
                self.assertEqual(os.readlink(dest/(src.parent.name+'-'+src.name)),str(src))

    def test_coproc(self):
        body = SCRIPT.split('\ncase ${1:-} in')[0]
        init = SOURCE.index('        from gi.repository')
        end = SOURCE.index('    def call(',init)
        stub = SOURCE[:init]+'''        self.name = name
        self.sequence, self.service = 0, ":1.22"
        self.client = None
        self.backend = 'cli'
        self.moves = self.scrolls = self.corrections = self.skips = 0
        self.run_script = lambda *a, **k: {'safe':True}
        self.move = lambda *a: None
        time.sleep = lambda x: None

'''+SOURCE[end:]
        with tempfile.TemporaryDirectory() as tmp:
            cmd = body.replace(SOURCE, stub)+'''
SCRATCH=$1
ENABLE_APPLICATIONS=true ENABLE_KWIN=true ENABLE_INPUT=true ENABLE_SCROLL=true
helper_start
kwin_action maximize brave
input_activity smartgit
input_activity kate
helper_stop
'''
            result = subprocess.run(['bash','-c',cmd,'bash',tmp],text=True,capture_output=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn('moves=80 scrolls=40',result.stdout)

    def test_bus_and_socket(self):
        import socket
        if not shutil.which('dbus-run-session'):
            self.skipTest('dbus-run-session unavailable')
        try:
            with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM): pass
        except OSError as exc:
            self.skipTest(str(exc))
        if subprocess.call([sys.executable,'-c','from gi.repository import Gio,GLib'],stderr=subprocess.DEVNULL):
            self.skipTest('python-gobject unavailable')
        subprocess.run(['dbus-run-session','--',sys.executable,str(BASE/'tests/mock_desktop_bus.py'),
                        str(BASE/'workloads/desktop-workload-v1.0.sh')],check=True,timeout=25)

    def test_glib_callbacks(self):
        try:
            from gi.repository import Gio, GLib
        except ImportError:
            self.skipTest('Requires python-gobject')
        bus = Mock()
        bus.get_unique_name.return_value = ':1.22'
        def call(dest,path,interface,method,params,*args):
            if method == 'GetNameOwner':
                return GLib.Variant('(s)',(':1.15',))
            if method == 'loadScript':
                return GLib.Variant('(i)',(42,))
            if method == 'run':
                # A reply to a previous query and a reply from another client
                # must never authorize scrolling.
                for sender,seq in [(':1.15',0),(':1.16',1),(':1.15',1)]:
                    payload = '[%d,{"safe":%s}]' % (seq,'false' if (sender,seq)==(':1.15',1) else 'true')
                    GLib.idle_add(bus.register_object.call_args.args[2],bus,sender,'/Pointer',
                                  'org.hc.Workload.Pointer','Result',GLib.Variant('(s)',(payload,)),Mock())
            return GLib.Variant('()',())
        bus.call_sync.side_effect = call
        with tempfile.TemporaryDirectory() as tmp, patch.object(Gio,'bus_get_sync',return_value=bus):
            worker=Desktop(tmp,'hc-workload-123','off')
            self.assertEqual(worker.query('brave',55,60,True),{'safe':False})
            self.assertEqual(bus.call_sync.call_args.args[3],'unloadScript')
