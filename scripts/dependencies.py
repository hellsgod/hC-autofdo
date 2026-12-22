# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only inventory and explicit, allowlisted Arch package installation."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from functools import lru_cache


def succeeds(*args):
    try:
        return subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, timeout=8).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def browser_choice(env):
    mode = env.get('DESKTOP_BROWSER','auto')
    custom = env.get('BRAVE_BIN') or 'brave'
    if mode not in ('auto','brave','chromium'):
        raise ValueError('Set DESKTOP_BROWSER to auto, brave or chromium.')
    if Path(custom).name == 'chromium' and mode != 'brave':
        return 'chromium',custom,'chromium' if custom=='chromium' else ''
    if mode != 'chromium':
        if custom != 'brave' and Path(custom).name != 'chromium':
            return 'brave',custom,''
        for name in ('brave','brave-browser'):
            if shutil.which(name):
                return 'brave',name,''
        if mode == 'brave':
            return 'brave','brave','brave-bin brave-browser'
    return 'chromium','chromium','chromium'


def inventory(env):
    rows, manual, packages = [], [], {}
    pacman = bool(shutil.which('pacman'))
    sudo = bool(shutil.which('sudo'))
    active = env['HC_WORKLOADS'].split()

    @lru_cache(None)
    def available(package):
        return pacman and succeeds('pacman', '-Si', package)

    def check(group, label, found, choices='', hint=''):
        if found:
            rows.append((group, label, 'ready'))
            return
        for package in choices.split():
            if available(package):
                if succeeds('pacman', '-Q', package):
                    manual.append(f'{label} missing despite installed {package}. Check PATH or repair the installation.')
                    break
                packages.setdefault(package, []).append(('Optional UE5: ' if group=='Optional UE5' else '')+label)
                rows.append((group, label, package))
                return
        else:
            manual.append(f'{label} missing. '+(hint or 'Install manually'+(' ('+choices+').' if choices else '.')))
        rows.append((group, label, 'see manual checks'))

    def program(group, cmd, packages=None, hint=''):
        check(group, cmd, shutil.which(cmd), cmd if packages is None else packages, hint)

    def flag(k):
        return env.get(k,'true') == 'true'

    def executable(path):
        return path.is_file() and os.access(path,os.X_OK)

    for cmd,pkg in [('perf','perf'),('readelf','binutils'),('sysctl','procps-ng'),
                    ('flock','util-linux'),('sudo','sudo')]:
        program('Recording',cmd,pkg)
    check('Recording','Python D-Bus',succeeds(sys.executable,'-c','import dbus'),'python-dbus')
    if not Path(env['VMLINUX']).is_file():
        manual.append('Set VMLINUX to the matching unstripped kernel image before recording.')
    llvm = Path(env['LLVM_DIR'])/'bin'
    tools = ['llvm-profgen','llvm-profdata']
    if flag('GENERATE_SUBSYSTEM_STATS'):
        tools.extend(['llvm-nm','llvm-symbolizer'])
    for tool in tools:
        check('Toolchain',tool,executable(llvm/tool),'llvm' if llvm == Path('/usr/bin') else '',
              f'Check LLVM_DIR ({llvm.parent}) or configure a compatible toolchain.')
    local_build = False
    scheduler = None
    if 'schbench' in active:
        local = Path(__file__).resolve().parents[1]/'.local/bin/schbench'
        scheduler = shutil.which('schbench') or (str(local) if executable(local) else None)
        if scheduler or available('schbench'):
            check('Scheduler','schbench',scheduler,'schbench')
        else:
            local_build = True
            rows.append(('Scheduler','schbench','local build available'))
            program('Local build','curl')
            check('Local build','gcc or clang',shutil.which('gcc') or shutil.which('clang'),'gcc')
    if 'kernel' in active:
        program('Kernel build','makepkg','pacman')
        program('Kernel build','/usr/bin/time','time')
        if not (Path(env['KERNEL_ROOT'])/env['KERNEL_VARIANT']/'PKGBUILD').is_file():
            manual.append('Check KERNEL_ROOT and KERNEL_VARIANT for your PKGBUILD.')
        for tool in ('bc','bison','flex','cpio','pahole'):
            program('Kernel build',tool)
    if 'llvm' in active:
        if not executable(Path(env['TC_BUILD_DIR'])/'build-llvm.py'):
            manual.append('Set TC_BUILD_DIR to your tc-build checkout with executable build-llvm.py.')
        for tool in ('cmake','ninja'):
            program('LLVM build',tool)
    if 'kernel' in active or 'llvm' in active:
        for tool,pkg in [('make','make'),('git','git'),('clang','clang'),('ld.lld','lld')]:
            if not executable(llvm/tool):
                program('Build tools',tool,pkg)

    prepare = None
    if 'desktop' in active:
        script = Path(env['DESKTOP_SCRIPT'])
        if env.get('DESKTOP_BACKEND')=='portable':
            if env.get('HC_SESSION_ERROR'):
                manual.append('Portable requires a Wayland session for recording.')
            if sys.version_info < (3,11):
                manual.append('Portable requires Python 3.11 or newer.')
            for cmd,pkg in [('tar','tar'),('zstd','zstd'),('rg','ripgrep'),('curl','curl'),
                            ('find','findutils'),('cmp','diffutils'),('mpv','mpv'),
                            ('vkmark','vkmark'),('glmark2-wayland','glmark2'),
                            ('stdbuf','coreutils'),('sort','coreutils'),('cp','coreutils'),
                            ('mv','coreutils'),('mkdir','coreutils'),('head','coreutils'),('wc','coreutils')]:
                program('Portable',cmd,pkg)
            kind,cmd,options=browser_choice(dict(env,BRAVE_BIN=''))
            check('Portable','Browser ('+kind.capitalize()+')',shutil.which(cmd),options)
            if not flag('DESKTOP_ENABLE_BRAVE'):
                manual.append('Portable needs DESKTOP_ENABLE_BRAVE=true for Brave or Chromium.')
            lo=shutil.which('libreoffice') or shutil.which('soffice')
            check('Portable','LibreOffice',lo,'libreoffice-fresh libreoffice-still')
            folder=script.parent/'portable'
            if not all((folder/name).is_file() for name in ('portable.py','office_uno.py','browser.js','documents/document.odt','documents/document.odg')):
                manual.append('Restore the bundled Portable workload files.')
            if lo:
                check('Portable','Python UNO',any(succeeds(py,'-I',str(folder/'office_uno.py'),'--check')
                      for py in dict.fromkeys(('/usr/bin/python3',sys.executable))),'',
                      'Check LibreOffice and its matching system Python UNO bindings.')
            data=Path(env['DESKTOP_PORTABLE_ROOT'])
            files=['data/document.txt','data/blob-0000.bin','data/dir-63/file-63.txt','media/1080.mp4','media/2160.mp4']
            if not (data/'.hc-workload-owned').is_file() or not all((data/f).is_file() and (data/f).stat().st_size for f in files):
                manual.append('Prepare desktop dataset for Portable in '+str(data))
                prepare=str(script)
                if not all((data/f).is_file() for f in files[-2:]):
                    program('Prepare dataset','ffmpeg')
        elif not script.is_file():
            manual.append('Check DESKTOP_SCRIPT. The configured script is missing.')
        elif 'ENABLE_VULKAN' not in script.read_text(errors='replace'):
            manual.append('Custom desktop script. Check its dependencies manually.')
        else:
            if env.get('HC_SESSION_ERROR'):
                manual.append('KDE Plasma (Wayland) is required for recording. '+env['HC_SESSION_ERROR'].splitlines()[0])
            for cmd,pkg in [('tar','tar'),('zstd','zstd'),('rg','ripgrep'),('setsid','util-linux'),
                            ('dbus-run-session','dbus'),('pgrep','procps-ng')]:
                program('Desktop',cmd,pkg)
            if flag('ENABLE_APPLICATIONS'):
                for cmd in ('dolphin','kate','konsole'):
                    program('Plasma',cmd)
                if flag('ENABLE_KWIN'):
                    check('Plasma','qdbus6 or qdbus',shutil.which('qdbus6') or shutil.which('qdbus'),'qt6-tools')
                    check('Plasma','Python Gio / GLib',succeeds(sys.executable,'-c','from gi.repository import Gio, GLib'),'python-gobject')
            if flag('ENABLE_INPUT'):
                program('Input','ydotool')
                if shutil.which('ydotool') and not succeeds('pgrep','-u',str(os.getuid()),'-x','ydotoold'):
                    manual.append('ydotoold not detected for this user. Check its service and socket access.')
            data=Path(env.get('WORKDIR') or Path.home()/'.local/share/hc-desktop-workload')
            files=['data/document.txt','data/blob-0000.bin','data/dir-63/file-63.txt']
            def populated(name):
                path=data/name
                return path.is_file() and path.stat().st_size>0
            if flag('ENABLE_HEAVY_APPLICATIONS'):
                if flag('DESKTOP_ENABLE_BRAVE') and flag('ENABLE_APPLICATIONS'):
                    kind,cmd,options=browser_choice(env)
                    label = 'Browser ('+kind.capitalize()+')'
                    check('Desktop',label,shutil.which(cmd),options,
                          f'Check {cmd} and DESKTOP_BROWSER or set DESKTOP_ENABLE_BRAVE=false.')
                    files.extend(f'heavy/web/page{i}.html' for i in range(3))
                if flag('DESKTOP_ENABLE_WRITER') or flag('DESKTOP_ENABLE_DRAW'):
                    cmd=env.get('LIBREOFFICE_BIN','libreoffice')
                    program('Desktop',cmd,'libreoffice-fresh libreoffice-still' if cmd=='libreoffice' else '')
                    if flag('DESKTOP_ENABLE_WRITER'): files.append('heavy/document.odt')
                    if flag('DESKTOP_ENABLE_DRAW'): files.append('heavy/document.odg')
                if flag('DESKTOP_ENABLE_SMARTGIT'):
                    cmd=env.get('SMARTGIT_BIN','smartgit')
                    program('Desktop',cmd,'smartgit' if cmd=='smartgit' else '',
                            'Install SmartGit manually or set DESKTOP_ENABLE_SMARTGIT=false.')
                    files.append('heavy/hc-workload-smartgit/.git/HEAD')
            for toggle,cmd,pkg in [('NETWORK','curl','curl'),('VULKAN','vkmark','vkmark'),
                                   ('OPENGL','glmark2-wayland','glmark2')]:
                if flag('DESKTOP_ENABLE_'+toggle):
                    program('Desktop',cmd,pkg)
            if flag('DESKTOP_ENABLE_MEDIA'):
                cmd=env.get('MPV_BIN','mpv')
                program('Desktop',cmd,'mpv' if cmd=='mpv' else '')
                files.extend(['media/1080.mp4','media/2160.mp4'])
            if not all(populated(f) for f in files) or not (data/'.hc-workload-owned').is_file() or (
                    flag('ENABLE_HEAVY_APPLICATIONS') and not (data/'heavy').is_dir()):
                manual.append(f'Desktop data missing or incomplete in {data}. Check the folder before using Prepare desktop dataset.')
                prepare=str(script)
                program('Prepare dataset','git')
                if not all(populated('media/'+f) for f in ('1080.mp4','2160.mp4')):
                    program('Prepare dataset','ffmpeg')
    if 'gaming' in active:
        program('Gaming','xonotic-sdl','xonotic')
        if env['GAMING_MODE']!='xonotic':
            group='UE5' if env['GAMING_MODE']=='mixed' else 'Optional UE5'
            if env['GAMING_MODE']=='mixed' or (Path(env['UE5_DIR'])/'Benchmark.sh').is_file():
                program(group,'vulkaninfo','vulkan-tools')
                if env['UE5_RESOLUTION']=='native':
                    program(group,'kscreen-doctor','libkscreen')
            if env['GAMING_MODE']=='mixed' and not (Path(env['UE5_DIR'])/'Benchmark.sh').is_file():
                manual.append('Mixed mode needs the UE5 benchmark. Use Gaming setup and run test-ue5.')
    if not pacman:
        manual.append('pacman unavailable. Use your distribution package manager.')
    elif not sudo:
        manual.append('sudo unavailable. Ask an administrator to install missing packages.')
    return dict(local_build=local_build,scheduler=scheduler,rows=rows,manual=manual,packages=packages,can_install=pacman and sudo,prepare=prepare)


def render(report):
    lines=['Package and setup check  |  '+os.environ.get('PRESET',''),
           'Run System readiness before profiling. This list does not test the kernel or hardware.']
    if 'desktop' in os.environ.get('HC_WORKLOADS','').split():
        lines.append('Desktop backend  '+os.environ.get('DESKTOP_BACKEND','unknown'))
    ready=sum(r[2]=='ready' for r in report['rows'])
    lines.append(f"{ready}/{len(report['rows'])} tools found  |  {len(report['packages'])} package suggestions  |  {len(report['manual'])} manual checks")
    if report['packages']:
        lines.append('\nAvailable from configured repositories')
        lines.extend('  '+p+'  —  '+', '.join(names) for p,names in report['packages'].items())
    else:
        lines.append('\nNo additional repository packages identified.')
    if 'chromium' in report['packages'] and os.environ.get('DESKTOP_BROWSER')=='auto':
        lines.append('  Brave was not found. Chromium can run the same browser activity.')
    if report['local_build']:
        lines.extend(['\nScheduler  /  No schbench package found in the local repository databases.',
                      '  Install curl and gcc or clang first. Choose Build schbench locally',
                      '  or run ./autofdo.sh build-schbench (separate download, no sudo).'])
    elif report['scheduler']:
        lines.append('Scheduler executable  /  '+report['scheduler'])
    if report['manual']:
        lines.append('\nManual checks')
        lines.extend('  • '+x for x in report['manual'])
    lines.append('\nDetails by workload')
    lines.extend(f'  {group}  /  {name}  →  {state}' for group,name,state in report['rows'])
    return '\n'.join(lines)


def main():
    mode,*selected=sys.argv[1:]
    if mode=='_browser':
        kind,cmd,_=browser_choice(os.environ)
        if not shutil.which(cmd):
            sys.exit(f'Missing browser {cmd}. Open Manage dependencies or check DESKTOP_BROWSER.')
        print(kind)
        return 0
    report=inventory(os.environ)
    if mode=='_dependencies':
        print(json.dumps(dict(report,text=render(report))))
        return 0
    print(render(report),flush=True)
    if mode=='dependencies':
        return 0
    choices=report['packages']
    selected=list(dict.fromkeys(selected or choices))
    if not set(selected).issubset(choices):
        sys.exit('Selection no longer matches the list of missing packages. Recheck dependencies.')
    if not selected:
        print('Nothing to install.')
        return 0
    if not report['can_install']:
        sys.exit('Installation requires pacman and sudo.')
    command=['sudo','pacman','-S','--needed',*selected]
    print('\nSystem-wide installation including dependencies. Review the transaction in pacman.')
    print(shlex.join(command),flush=True)
    if input('Continue to pacman? [y/N] ').strip().lower() not in ('y','yes'):
        sys.exit('Cancelled. No package command was run.')
    result=subprocess.run(command)
    if result.returncode:
        sys.exit('Installation cancelled or failed. Check the pacman output and recheck dependencies.')
    print('\nAfter installation')
    updated=inventory(os.environ)
    print(render(updated))
    required={name for _,name,state in report['rows'] if state in selected}
    unresolved=sorted(name for _,name,state in updated['rows'] if name in required and state!='ready')
    if unresolved:
        sys.exit('Still unavailable after installation: '+', '.join(unresolved)+'. Check PATH and your Python environment.')
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except (KeyboardInterrupt,EOFError):
        sys.exit('Cancelled.')
    except (OSError,ValueError) as exc:
        sys.exit('Dependency check failed: '+str(exc))
