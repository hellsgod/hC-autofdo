# SPDX-License-Identifier: GPL-3.0-or-later
"""Short Writer sessions and a private Linux pseudoterminal."""
import asyncio
import errno
import os
import pty
import time

import office

EDITORS = ('editor-document', 'editor-index')
ACTIVITIES = (*EDITORS, 'terminal')
DURATION = 3


def enabled(mode, app):
    return mode == 'both' or mode == app


def preflight(mode, exe):
    tools = {}
    if enabled(mode, 'editor'):
        tools['editor'] = exe
    if enabled(mode, 'terminal'):
        master, slave = pty.openpty()
        os.close(master)
        os.close(slave)
        tools['terminal'] = 'python-pty'
    return tools


def schedule(steps, mode, quick):
    if mode == 'off':
        return steps
    actions = [a for a in ('editor-document', 'terminal', 'editor-index')
               if enabled(mode, 'editor' if a in EDITORS else a)]
    if quick:
        return steps[:1] + [(a, DURATION) for a in actions] + steps[1:]
    # Group browser and Office phases between media/GPU boundaries.
    # Keep every browser acknowledgement and every Office duration.
    result = []
    block = []
    for name, seconds in [*steps, (None, 0)]:
        if name in ('browser', 'writer', 'draw'):
            block.append((name, seconds))
            continue
        remaining = list(actions)
        for idx, (activity, length) in enumerate(block):
            if activity != 'browser':
                result.append((activity, length))
                continue
            capacity = (length - 1) // DURATION
            take = min(capacity, len(remaining), 3 if idx == len(block)-1 else 2)
            result.append(('browser', length - take * DURATION))
            result.extend((action, DURATION) for action in remaining[:take])
            del remaining[:take]
        if remaining:
            raise ValueError('Insufficient browser time for application starts')
        block.clear()
        if name:
            result.append((name, seconds))
    return result


# Fixed commands, no interactive shell initialization or terminal window.
TERMINAL = """set -eu
test -t 0 && test -t 1 && test -t 2 || exit 1
ls -1 dir-00
wc -l document.txt
head -n 8 document.txt
printf '\nHC_PTY_DONE\n'
"""


async def terminal(data, seconds, row, log, stop):
    start = time.monotonic()
    loop = asyncio.get_running_loop()
    master, slave = pty.openpty()
    proc = None
    finished = loop.create_future()
    output = bytearray()

    def drain():
        try:
            chunk = os.read(master, 65536)
        except BlockingIOError:
            return
        except OSError as exc:
            if exc.errno != errno.EIO:  # Linux reports EIO when the slave closes.
                loop.remove_reader(master)
                finished.set_exception(exc)
                return
            chunk = b''
        if chunk:
            output.extend(chunk)
        else:
            loop.remove_reader(master)
            finished.set_result(None)

    row.update(executable='/bin/sh', backend='python-pty', log=log.name,
               commands_confirmed=False)
    try:
        os.set_blocking(master, False)
        loop.add_reader(master, drain)
        task = asyncio.create_task(asyncio.create_subprocess_exec(
            '/bin/sh','-c',TERMINAL, cwd=data, stdin=slave, stdout=slave,
            stderr=slave, start_new_session=True, env={'PATH':os.defpath, 'LC_ALL':'C'}))
        try:
            proc = await asyncio.shield(task)
        except asyncio.CancelledError:
            proc = await task
            raise
        finally:
            os.close(slave)
            slave = -1
        try:
            async with asyncio.timeout(seconds + 5):
                row['exit_code'] = await proc.wait()
                await asyncio.shield(finished)
        except TimeoutError:
            raise RuntimeError(f'PTY timeout. See {log.name}')
        if proc.returncode or output.splitlines()[-1:] != [b'HC_PTY_DONE']:
            raise RuntimeError(f'PTY commands failed (exit {proc.returncode}). See {log.name}')
        row.update(commands_confirmed=True,stop='natural',output_bytes=len(output))
        await asyncio.sleep(max(0, seconds - (time.monotonic()-start)))
    finally:
        loop.remove_reader(master)
        os.close(master)
        if slave >= 0:
            os.close(slave)
        if proc and proc.returncode is None:
            await stop(proc)
        log.write_bytes(output)


async def run(args, index_file, name, seconds, row, log, launch, stop):
    if name == 'terminal':
        await terminal(args.data, seconds, row, log, stop)
        return
    source = args.data/'document.txt' if name == 'editor-document' else index_file
    row.update(executable=args.office_exe,backend='writer-text')
    if args.uno_python:
        await office.interactive(args.office_exe,args.uno_python,name,seconds,row,
                                 log,launch,stop,source=source)
    else:
        row['uno'] = False
        await office.run(args.office_exe,name,seconds,row,log,launch,stop,source=source)
