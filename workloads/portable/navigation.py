# SPDX-License-Identifier: GPL-3.0-or-later
"""Browse only the private trees produced by one successful file job."""
import json
import os
from pathlib import Path
import stat
import sys
import time

DEFAULT_PASSES = 5
FIELDS = ('directories', 'metadata', 'links', 'previews', 'bytes_read')
DOCUMENTS = {f'file-{i:02d}.txt' for i in range(64)}


def browse(work, cycle, slot, quick, index=0):
    stats = dict.fromkeys(FIELDS, 0)
    bookmarks = work / ('bookmarks' if not index else f'bookmarks-{index}')
    bookmarks.mkdir()
    offset = ((cycle - 1) * 5 + slot - 1 + index * 7) % 64
    folders = [work / 'extract' / f'dir-{(offset+i)%64:02d}'
               for i in range(4 if quick else 64)]
    if index % 2:
        folders.reverse()
    folders.insert(1, work / 'copy' / 'renamed')
    folders.insert(len(folders)//2, work / 'copy' / 'dir-01')
    for i, folder in enumerate(folders):
        for path in (folder.parent, folder):
            if not stat.S_ISDIR(path.lstat().st_mode):
                raise RuntimeError(f'Unexpected directory type: {path}')
        # Only follow shortcuts created in this fresh job, never input links.
        if folder.parent.name == 'copy' or i % 8 == 0:
            bookmark = bookmarks / f'folder-{i}'
            bookmark.symlink_to(folder)
            if bookmark.resolve(strict=True) != folder:
                raise RuntimeError('Invalid bookmark destination')
            folder = bookmark
            stats['links'] += 1
        names = set(os.listdir(folder))
        if names != DOCUMENTS:
            raise RuntimeError(f'Unexpected document list in {folder}')
        stats['directories'] += 1
        entries = []
        for name in sorted(names):
            path = folder / name
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or not info.st_size:
                raise RuntimeError(f'Invalid document: {path}')
            entries.append((info.st_size, info.st_mtime_ns, name))
        stats['metadata'] += len(entries)
        # Vary detail-view sorting, breaking ties by name.
        key = (i + offset) % 3
        entries.sort(key=lambda e: (e[key], e[2]))
        if index:
            # Filter the listing by the last digit, then preview four matches.
            suffix = f'{(offset + i) % 10}.txt'
            selected = [entry for entry in entries if entry[2].endswith(suffix)][:4]
        else:
            selected = [entries[(pos + offset + i) % 64] for pos in range(0, 64, 16)]
        for _, _, name in selected:
            path = folder / name
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                chunk = os.read(fd, 4096)
                if not chunk:
                    raise RuntimeError(f'Empty preview: {path}')
                stats['bytes_read'] += len(chunk)
                stats['previews'] += 1
            finally:
                os.close(fd)
    return stats


def run_passes(work, cycle, slot, quick, passes, delay=None):
    if delay is None:
        delay = 0.2 if quick else 2
    if not 0 <= delay <= 5:
        raise ValueError('Expected a navigation delay between 0 and 5 seconds')
    if not 1 <= passes <= 10:
        raise ValueError('Expected 1 to 10 navigation passes')
    totals = dict.fromkeys(FIELDS, 0)
    for index in range(passes):
        if index and delay:
            time.sleep(delay)
        stats = browse(work, cycle, slot, quick, index)
        for key in FIELDS:
            totals[key] += stats[key]
    return dict(passes=passes, **totals)


if __name__ == '__main__':
    result = run_passes(Path(sys.argv[1]).resolve(strict=True), int(sys.argv[2]),
                        int(sys.argv[3]), bool(int(sys.argv[4])), int(sys.argv[5]),
                        float(sys.argv[6]) if len(sys.argv)>6 else None)
    print(json.dumps(result))
    print(f'worker_cpu={time.process_time():.6f} 0')
