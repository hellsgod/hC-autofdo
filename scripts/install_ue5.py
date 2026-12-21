# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional, interactive installation of the pinned upstream Linux benchmark."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import http.client
import urllib.request
import zipfile

URL='https://musicgen.net/start/UE5Benchmark-Linux.zip'
# Local release pin of the official download, not a publisher signature.
SHA256='e9edf46b0aeb3118364125c0ee74c4bcffc6221f720ae2148acf2709416a8360'
SIZE=1280936702
UNPACKED=1431508645
RESERVE=128*1024**2
ROOT='UE5Benchmark-Linux'
ENGINE='Benchmark/Binaries/Linux/Benchmark-Linux-Shipping'
HELPER=Path(__file__).resolve().parents[1]/'workloads/ue5.py'

def require(ok,message):
    if not ok:
        raise ValueError(message)

def gib(size):
    return f'{size/1024**3:.2f} GiB'

def preview(target):
    return '\n'.join([
        'Optional UE5 Benchmark by Morgan Robertson',
        URL, 'Download  '+gib(SIZE), 'Installed  '+gib(UNPACKED),
        'Free space required  '+gib(SIZE+UNPACKED+RESERVE)+' (including temporary files)',
        'Destination  '+str(target), 'hC-AutoFDO SHA256  '+SHA256,
        'Run install-ue5 again to resume an interrupted download. No sudo required.',
        'Existing directories are preserved. The benchmark will not start automatically.',
        'Vulkan hardware check requires vulkaninfo (vulkan-tools).'])

class DirectOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError('Upstream link changed. Check for an hC-AutoFDO update.')

def partial(target):
    return target.parent/('.hc-ue5-'+SHA256[:16]+'.zip.partial')

def stored(path):
    if not os.path.lexists(path):
        return 0
    info=path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_uid==os.getuid(),
            'Unsafe partial download. Check '+str(path))
    require(info.st_size<=SIZE,'Unexpected partial size. Check '+str(path))
    return info.st_size

def progress(count,received,seconds):
    speed=received/max(seconds,0.001)
    remaining=int((SIZE-count)/speed) if speed else 0
    return (f'Downloading  {100*count/SIZE:5.1f}%  {gib(count)} / {gib(SIZE)}  '
            f'{speed/1024**2:.2f} MiB/s  ETA {remaining//60:02d}:{remaining%60:02d}')

def fetch(archive):
    offset=stored(archive)
    headers={'User-Agent':'hC-autofdo/2.2.3 (user-requested UE5 install)'}
    if offset:
        headers['Range']=f'bytes={offset}-'
    if offset<SIZE:
        request=urllib.request.Request(URL,headers=headers)
        opener=urllib.request.build_opener(DirectOnly)
        with opener.open(request,timeout=60) as response:
            if offset and response.status==206:
                require(response.headers.get('Content-Range')==f'bytes {offset}-{SIZE-1}/{SIZE}',
                        'Unexpected server range. Existing partial download preserved.')
                print('Resuming at '+gib(offset))
            else:
                require(response.status==200,'Unexpected download response')
                if offset:
                    print('Server ignored the resume request. Restarting the download.')
                offset=0
            length=response.headers.get('Content-Length')
            require(length is None or int(length)==SIZE-offset,
                    'Upstream download size changed. Check for an update.')
            def open_partial(name,flags):
                return os.open(name,flags|os.O_NOFOLLOW,0o600)
            with open(archive,'ab',opener=open_partial) as out:
                if not offset:
                    out.truncate(0)
                count=offset
                start=last=time.monotonic()
                while chunk:=response.read(128*1024):
                    count+=len(chunk)
                    require(count<=SIZE,'Archive larger than expected')
                    out.write(chunk)
                    now=time.monotonic()
                    if now-last>=0.5 or count==SIZE:
                        print('\r'+progress(count,count-offset,now-start).ljust(86),end='',flush=True)
                        last=now
        print()
    require(stored(archive)==SIZE,'Download incomplete. Run install-ue5 again to resume.')
    digest=hashlib.sha256()
    with archive.open('rb') as source:
        while chunk:=source.read(1024**2):
            digest.update(chunk)
    if digest.hexdigest()!=SHA256:
        archive.unlink()
        raise ValueError('SHA256 mismatch. Corrupt download discarded. Check for an update.')
    print('SHA256 verified. Extracting...',flush=True)

def extract(archive,stage):
    with zipfile.ZipFile(archive) as z:
        require(sum(i.file_size for i in z.infolist())==UNPACKED,'Unexpected extracted size')
        for item in z.infolist():
            parts=item.filename.removesuffix('/').split('/')
            require(parts[0]==ROOT and not {'','.','..'}.intersection(parts) and
                    '\\' not in item.filename,'Unexpected archive path')
            mode=item.external_attr>>16
            require(stat.S_IFMT(mode) in (0,stat.S_IFREG,stat.S_IFDIR),'Unexpected link or special file')
            dest=stage.joinpath(*parts)
            if item.is_dir():
                dest.mkdir(exist_ok=True,parents=True)
                continue
            dest.parent.mkdir(exist_ok=True,parents=True)
            with z.open(item) as src, dest.open('xb') as out:
                shutil.copyfileobj(src,out,1024**2)
            if mode & 0o111:
                dest.chmod(0o755)
    root=stage/ROOT
    for rel in ('Benchmark.sh',ENGINE):
        path=root/rel
        require(path.is_file() and path.stat().st_size>0,'Missing benchmark file '+rel)
        path.chmod(0o755)
    return root

def preflight(target):
    require(target.is_absolute(),'Set UE5_DIR to an absolute directory')
    require(not os.path.lexists(target),'Destination already exists. Check UE5_DIR or run test-ue5.')
    subprocess.run([sys.executable,'-I',str(HELPER),'probe'],check=True)
    saved=stored(partial(target))
    if saved:
        print('Already downloaded: '+gib(saved)+' | Remaining: '+gib(SIZE-saved))

def install(target,checked=False):
    if not checked:
        preflight(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    archive=partial(target)
    require(shutil.disk_usage(target.parent).free>=SIZE-stored(archive)+UNPACKED+RESERVE,'Insufficient free space')
    with tempfile.TemporaryDirectory(prefix='.hc-install-',dir=target.parent) as tmp:
        stage=Path(tmp)
        fetch(archive)
        root=extract(archive,stage)
        # Linux renameat2(RENAME_NOREPLACE) prevents overwriting a concurrent installation.
        rename=ctypes.CDLL(None,use_errno=True).renameat2
        if rename(-100,os.fsencode(root),-100,os.fsencode(target),1):
            code=ctypes.get_errno()
            raise OSError(code,os.strerror(code),str(target))
    archive.unlink()
    print('Installed at',target)
    print('Next step: ./autofdo.sh test-ue5')

def interrupt(*args):
    raise KeyboardInterrupt

def main():
    parser=argparse.ArgumentParser(prog='./autofdo.sh install-ue5')
    parser.add_argument('target',type=Path,help=argparse.SUPPRESS)
    parser.add_argument('--plan',action='store_true',help='show details without downloading')
    args=parser.parse_args()
    print(preview(args.target),flush=True)
    if args.plan:
        return
    preflight(args.target)
    if input('Download and install? [y/N] ').strip().lower() not in ('y','yes'):
        sys.exit('Cancelled.')
    install(args.target,checked=True)

if __name__=='__main__':
    for sig in (signal.SIGTERM,signal.SIGHUP):
        signal.signal(sig,interrupt)
    try:
        main()
    except (KeyboardInterrupt,EOFError):
        print('\nCancelled. Run install-ue5 again to reuse downloaded data.')
        sys.exit(130)
    except (http.client.HTTPException,ValueError,OSError,subprocess.SubprocessError,zipfile.BadZipFile,AttributeError) as error:
        if isinstance(error,(OSError,http.client.HTTPException)):
            print('If interrupted, run install-ue5 again to resume.',file=sys.stderr)
        sys.exit('UE5 installation stopped: '+str(error))
