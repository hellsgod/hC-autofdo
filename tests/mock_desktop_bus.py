# SPDX-License-Identifier: GPL-3.0-or-later
"""Run inside dbus-run-session with a fake compositor and input daemon."""
from gi.repository import Gio, GLib
import os
from pathlib import Path
import re
import socket
import struct
import subprocess
import sys
import tempfile

bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
loop = GLib.MainLoop()
xml = """<node>
<interface name="org.kde.kwin.Scripting">
<method name="loadScript"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="i" direction="out"/></method>
<method name="unloadScript"><arg type="s" direction="in"/><arg type="b" direction="out"/></method>
</interface>
<interface name="org.kde.kwin.Script"><method name="run"/></interface></node>"""
state = []
calls = []


def handle(conn, sender, path, interface, method, params, invocation):
    calls.append((method,sender))
    if method == 'loadScript':
        state.append(Path(params.unpack()[0]).read_text())
        invocation.return_value(GLib.Variant('(i)', (2,)))
    elif method == 'unloadScript':
        state.clear()
        invocation.return_value(GLib.Variant('(b)', (True,)))
    else:
        invocation.return_value(None)
        match = re.search(r'JSON.stringify\(\[(\d+),r\]',state[0])
        if match:
            seq = match[1]
            payload = '['+seq+',{"safe":true,"dx":0,"dy":0}]'
            bus.call(sender,'/Pointer','org.hc.Workload.Pointer','Result',
                     GLib.Variant('(s)',(payload,)),None,0,2000,None,None)


info = Gio.DBusNodeInfo.new_for_xml(xml)
for obj, iface in zip(['/Scripting','/Scripting/Script2'],info.interfaces):
    bus.register_object(obj,iface,handle,None,None)
result = bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus',
                       'org.freedesktop.DBus','RequestName',
                       GLib.Variant('(su)',('org.kde.KWin',4)),None,0,2000,None)
assert result.unpack()[0] == 1
events = []


def receive(fd, condition):
    events.append(struct.unpack('@llHHi', sock.recv(128))[2:])
    return True


with tempfile.TemporaryDirectory(dir='/tmp') as tmp, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
    sock.bind(tmp+'/daemon')
    GLib.io_add_watch(sock.fileno(),GLib.PRIORITY_DEFAULT,GLib.IO_IN,receive)
    fake = Path(tmp)/'ydotool'
    fake.write_text('''#!/usr/bin/env python3
import socket, struct, os, sys
s=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
s.connect(os.environ['YDOTOOL_SOCKET'])
assert os.environ["YDOTOOL_SOCKET"].endswith("/probe")
for code in ([6,8] if "--wheel" in sys.argv else [0,1]):
    s.send(struct.pack("@llHHi",0,0,2,code,0))
s.send(bytes(24))
''')
    fake.chmod(0o755)
    script = Path(sys.argv[1]).read_text().split('\ncase ${1:-} in')[0]
    script += """
SCRATCH=$1
helper_start
kwin_action maximize dolphin
input_activity smartgit
helper_stop
"""
    env = dict(os.environ, PATH=tmp+':'+str(Path(sys.executable).parent)+':'+os.environ['PATH'],
               YDOTOOL_SOCKET=tmp+'/daemon',DESKTOP_INPUT_BACKEND='socket',
               ENABLE_APPLICATIONS='true',ENABLE_INPUT='true',ENABLE_SCROLL='true',ENABLE_KWIN='true')
    child = subprocess.Popen(['bash','-c',script,'bash',tmp],env=env)
    def done(pid,status):
        child.returncode = os.waitstatus_to_exitcode(status)
        loop.quit()
    GLib.child_watch_add(GLib.PRIORITY_DEFAULT,child.pid,done)
    GLib.timeout_add_seconds(15,lambda: child.kill())
    loop.run()
    assert child.returncode == 0, child.returncode
    assert len(set(sender for _,sender in calls)) == 1
    assert [method for method,_ in calls] == ['loadScript','run','unloadScript']*3
    assert len(events) == 180, len(events)
    assert events[:3] == [(2,0,24),(2,1,12),(0,0,0)]
    assert events[-3:] == [(2,6,0),(2,8,-1),(0,0,0)]
