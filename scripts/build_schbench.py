# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a pinned copy of upstream schbench without system installation."""
import base64
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

REV = '6300b8f3a8922c61ea6bb2cdfa1901a42c0cc6fc'
URL = f'https://kernel.googlesource.com/pub/scm/linux/kernel/git/mason/schbench/+/{REV}/schbench.c?format=TEXT'
SHA256 = '36edab0e9b8eea4c2dc8473a24fddda2efdf3e6b8db41805a3fc06479fa5e31f'
DEST = Path(__file__).resolve().parents[1] / '.local/bin/schbench'


def build(dest):
    if shutil.which('schbench'):
        print('Using schbench from PATH. No build needed.')
        return
    if dest.exists() or dest.is_symlink():
        if dest.is_file() and os.access(dest, os.X_OK):
            print(f'Already installed at {dest}')
            return
        sys.exit(f'Check the existing path {dest}. Nothing overwritten.')
    compiler = shutil.which('gcc') or shutil.which('clang')
    if not compiler or not shutil.which('curl'):
        sys.exit('Install curl and a C compiler (gcc or clang) via Manage dependencies first.')
    print(f'Download schbench.c (GPLv2) from {URL}\nVerify SHA-256 {SHA256}\nBuild with {compiler} and install at {dest} without sudo.')
    if input('Build schbench locally? [y/N] ').strip().lower() not in ('y','yes'):
        sys.exit('Cancelled before download.')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        root = Path(tmp)
        subprocess.run(['curl','-q','-fsSL','--proto','=https','--max-time','90',
                        '--max-filesize','262144','-o','source.b64',URL], cwd=root, check=True)
        data = base64.b64decode(b''.join((root/'source.b64').read_bytes().split()), validate=True)
        if hashlib.sha256(data).hexdigest() != SHA256:
            sys.exit('schbench source checksum mismatch. Build stopped.')
        (root/'schbench.c').write_bytes(data)
        subprocess.run([compiler,'-O2','-g','-D_LARGEFILE_SOURCE','-D_FILE_OFFSET_BITS=64',
                        'schbench.c','-o','schbench','-lpthread','-lm'],cwd=root,check=True)
        binary = root/'schbench'
        if not binary.stat().st_size or not os.access(binary,os.X_OK):
            sys.exit('Compiler did not produce an executable.')
        os.link(binary, dest)
    print(f'Installed {dest}. Run System readiness before recording.')


if __name__ == '__main__':
    try:
        build(DEST)
    except (EOFError, KeyboardInterrupt, OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f'Local schbench build stopped: {exc}')
