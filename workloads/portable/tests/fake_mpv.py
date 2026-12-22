# SPDX-License-Identifier: GPL-3.0-or-later
"""Only used by unit tests. Emulate the subset of JSON IPC used for mpv."""
import json
import os
import socket
import sys
import time

args = sys.argv[1:]
fd = int(next(a.split('://')[1] for a in args if a.startswith('--input-ipc-client=')))
software = '--hwdec=no' in args
if software:
    assert '--vo=wlshm' in args and '--profile=sw-fast' in args
    assert '--hwdec=auto-safe' not in args
else:
    assert '--hwdec=auto-safe' in args and '--vo=wlshm' not in args
with socket.socket(fileno=fd) as channel:
    stream = channel.makefile('rb')
    for i, prop in enumerate(('hwdec-current','current-vo'),1):
        command = json.loads(stream.readline())
        assert command['command'] == ['observe_property',i,prop]
        channel.sendall(b'{"error":"success"}\n')
    def send(prop, value):
        event = {'event':'property-change','name':prop,'data':value}
        channel.sendall((json.dumps(event)+'\n').encode())
    send('hwdec-current',None)
    send('current-vo','wlshm' if software else 'gpu-next')
    for backend in os.getenv('TEST_DECODERS','no' if software else 'vaapi').split(','):
        if backend:
            send('hwdec-current',backend)
    time.sleep(.1)
