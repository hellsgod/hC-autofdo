import pathlib, shutil, subprocess, unittest

BASE = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = (BASE/'workloads/desktop-workload-v1.1.1.sh').read_text()

class DesktopInputTests(unittest.TestCase):
    def test_embedded_python(self):
        source = SCRIPT.split("<<'PYTHON'\n",1)[1].split('\nPYTHON\n',1)[0]
        compile(source, 'pointer-helper', 'exec')

    @unittest.skipUnless(shutil.which('node'), 'node required for mock KWin JS test')
    def test_kwin_target(self):
        js = helper['HANDLERS'] + """
const result = handle({token:'hc-test-kate',op:'position',activate:true,x:0.65,y:0.60});
"""
        setup = '''var w={caption:'hc-test-kate',normalWindow:true,frameGeometry:{x:100,y:50,width:800,height:600}};
const video={caption:'mpv',normalWindow:true,frameGeometry:{x:0,y:0,width:1000,height:800}};
const workspace={windowList:()=>[w,video],activeWindow:video,cursorPos:{x:620,y:410},stackingOrder:[video,w]};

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
        self.loaded = False
        self.requests = self.loads = 0
        self.mode = 'legacy'
        self.request = lambda kind, op, **k: True if op == 'ready' else {'safe':True}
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
                        str(BASE/'workloads/desktop-workload-v1.1.1.sh')],check=True,timeout=25)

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
            worker=Desktop(tmp,'hc-workload-123','off','legacy')
            self.assertEqual(worker.query('brave',55,60,True),{'safe':False})
            self.assertEqual(bus.call_sync.call_args.args[3],'unloadScript')

    def test_persistent_protocol(self):
        from json import loads, dumps
        try:
            from gi.repository import Gio, GLib
        except ImportError:
            self.skipTest('Requires python-gobject')
        bus = Mock()
        bus.get_unique_name.return_value = ':1.22'
        received = []
        def deliver(seq,state):
            invocation = Mock()
            def respond(value):
                message = value.unpack()[0]
                if not message:
                    return
                q = loads(message)
                received.append(q)
                deliver(q['seq'], None if q['op']=='position' else True if q['op']=='ready' else 'done')
            invocation.return_value.side_effect = respond
            GLib.idle_add(bus.register_object.call_args.args[2],bus,':1.15','/Pointer',
                          'org.hc.Workload.Pointer','Next',GLib.Variant('(s)',(dumps([seq,state]),)),invocation)
        def call(dest,path,interface,method,params,*args):
            if method == 'GetNameOwner':
                return GLib.Variant('(s)',(':1.15',))
            if method == 'loadScript':
                return GLib.Variant('(i)',(42,))
            if method == 'run':
                deliver(worker.sequence,'ready')
            return GLib.Variant('()',())
        bus.call_sync.side_effect = call
        with tempfile.TemporaryDirectory() as tmp, patch.object(Gio,'bus_get_sync',return_value=bus):
            worker = Desktop(tmp,'hc-workload-123','off','persistent')
            worker.start()
            with patch.dict(os.environ, ENABLE_PERSISTENT='true'):
                worker.action('maximize','brave')
            self.assertIsNone(worker.query('smartgit',50,30,True))
            self.assertEqual(worker.loads,1)
            self.assertEqual(received[2]['token'],'hc-workload-smartgit')
            self.assertEqual(received[2]['y'],0.3)
            worker.since -= 21
            worker.action('restore','brave')
            worker.unload()
            self.assertEqual((worker.loads,worker.requests),(2,4))
            self.assertEqual([q['op'] for q in received],['ready','maximize','position','restore'])
            self.assertEqual(sum(c.args[3]=='unloadScript' for c in bus.call_sync.call_args_list),2)

    @unittest.skipUnless(shutil.which('node'),'requires node')
    def test_channel(self):
        js = helper['HANDLERS']+helper['CHANNEL'].replace('INITIAL','1').replace('SERVICE','"mock"')
        setup = """
const calls=[], w={caption:'hc-workload-smartgit',normalWindow:true,
frameGeometry:{x:0,y:0,width:800,height:600},setMaximize(a,b){calls.push([a,b])}};
const workspace={windowList:()=>[w],activeWindow:w,cursorPos:{x:400,y:180},stackingOrder:[w]};
function callDBus(s,p,i,m,data,callback){
 let [seq,result]=JSON.parse(data);
 calls.push(result);
 let op=['','maximize','position','restore'][seq];
 if(op) callback(JSON.stringify({op,token:w.caption,seq:seq+1,x:.5,y:.3,activate:true}));
 else callback('');
}
"""
        import json
        calls=json.loads(subprocess.check_output(['node','-e',setup+js+'\nconsole.log(JSON.stringify(calls))']))
        self.assertEqual(calls,['ready',[True,True],'done',{'safe':True,'dx':0,'dy':0},[False,False],'done'])

    @unittest.skipUnless(shutil.which('node'), 'requires node')
    def test_brave_window_readiness(self):
        js = helper['HANDLERS'] + """
const w={caption:'hc-test-brave - Brave',normalWindow:true,frameGeometry:{width:900,height:700}};
const workspace={windowList:()=>[w]};
function check(){return handle({token:'hc-test-brave',op:'ready'})}
console.log(check());
for(const [key,value] of Object.entries({caption:'Brave',minimized:true,hidden:true,
    deleted:true,normalWindow:false,frameGeometry:{width:1,height:1}})){
    const prev=w[key];w[key]=value;console.log(check());w[key]=prev;
}
if(workspace.activeWindow)throw Error('Readiness changed focus');
"""
        self.assertEqual(subprocess.check_output(['node','-e',js],text=True).split(),
                         ['true']+['false']*6)

    @patch.dict(os.environ, ENABLE_PERSISTENT='true')
    def test_brave_first_action_only(self):
        for mode in ('persistent','legacy'):
            for delay in (0, 3):
                self.d.mode=mode
                self.d.requests=0
                ops=[]
                def request(kind,op):
                    self.d.requests+=1
                    ops.append(op)
                    return len(ops)>delay if op=='ready' else 'done'
                self.d.request=request
                self.sleep.reset_mock()
                for _ in range(2):
                    self.d.action('maximize','brave')
                self.assertEqual(ops,['ready']*(delay+1)+['maximize']*2)
                self.assertEqual(sum(c.args==(0.1,) for c in self.sleep.call_args_list),delay)

    def test_brave_timeout(self):
        now=[0.]
        self.sleep.side_effect=lambda t: now.__setitem__(0,now[0]+t)
        self.d.request=Mock(return_value=False)
        with patch('time.monotonic',side_effect=lambda:now[0]), patch('sys.stderr') as err:
            self.d.wait_for_brave()
        self.assertAlmostEqual(now[0],3)
        self.assertEqual(self.d.request.call_count,30)
        self.assertTrue(err.write.called)

    @patch.dict(os.environ, ENABLE_PERSISTENT='false')
    def test_brave_rotating(self):
        self.d.mode='persistent'
        self.d.requests=0
        self.d.request=Mock(return_value='done')
        self.d.action('maximize','brave')
        self.d.request.assert_called_once_with('brave','maximize')
