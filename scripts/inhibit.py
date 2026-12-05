#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Hold run-scoped logind and desktop inhibitors without polling."""
import os
import signal
import subprocess
import sys

APP = 'hC-AutoFDO'
REASON = 'Kernel workload profiling and conversion'


def main(argv):
    try:
        import dbus
    except ImportError:
        print('ERROR: Install python-dbus for run inhibition.', file=sys.stderr)
        return 1
    fd = None
    cookies = []
    child = None
    pending = []

    def forward(sig, _frame):
        if child is None:
            pending.append(sig)
        elif child.returncode is None:
            try:
                child.send_signal(sig)
            except ProcessLookupError:
                pass

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, forward)
    try:
        try:
            system = dbus.SystemBus()
            manager = dbus.Interface(system.get_object('org.freedesktop.login1', '/org/freedesktop/login1'), 'org.freedesktop.login1.Manager')
            fd = manager.Inhibit('sleep:idle', APP, REASON, 'block', timeout=10).take()
            os.set_inheritable(fd, False)
        except Exception as exc:
            print(f'ERROR: Cannot acquire sleep/idle inhibitor: {exc}', file=sys.stderr)
            return 1
        print('Inhibition: sleep/idle acquired.', flush=True)
        try:
            session = dbus.SessionBus()
            for label, service, path, interface in (
                ('screen lock', 'org.freedesktop.ScreenSaver', '/ScreenSaver', 'org.freedesktop.ScreenSaver'),
                ('display/power management', 'org.freedesktop.PowerManagement', '/org/freedesktop/PowerManagement/Inhibit', 'org.freedesktop.PowerManagement.Inhibit'),
            ):
                try:
                    proxy = dbus.Interface(session.get_object(service, path), interface)
                    cookie = proxy.Inhibit(APP, REASON, timeout=10)
                    cookies.append((proxy, cookie))
                    print(f'Inhibition: {label} acquired.', flush=True)
                except Exception as exc:
                    print(f'WARNING: {label} inhibition unavailable: {exc}', file=sys.stderr)
        except Exception as exc:
            print(f'WARNING: Desktop inhibition unavailable: {exc}', file=sys.stderr)
        if pending:
            return 128 + pending[0]
        env = dict(os.environ, HC_AUTOFDO_INHIBITED='1')
        child = subprocess.Popen(argv, env=env)
        for sig in pending:
            forward(sig, None)
        rc = child.wait()
        return rc if rc >= 0 else 128 - rc
    finally:
        for proxy, cookie in reversed(cookies):
            try:
                proxy.UnInhibit(cookie, timeout=5)
            except Exception:
                try:
                    proxy.Uninhibit(cookie, timeout=5)
                except Exception:
                    pass  # Closing the session connection releases owner-bound cookies.
        if fd is not None:
            os.close(fd)
        print('Inhibition: released.', flush=True)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
