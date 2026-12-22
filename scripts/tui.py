#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Optional keyboard-driven frontend; commands remain in autofdo.sh."""
import curses
import json
import tempfile
import guided
import os
import re
import shlex
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from compare import context

BASE = Path(__file__).resolve().parent.parent
VERSION = (BASE / 'VERSION').read_text().strip()
PRESETS = ('balanced', 'development', 'interactive', 'gaming', 'development-release')
WORKLOADS = ('kernel', 'llvm', 'schbench', 'desktop', 'gaming')


def preset_weights(preset):
    result = subprocess.run(['./autofdo.sh', '_preset_weights', preset], cwd=BASE,
                            text=True, capture_output=True, stdin=subprocess.DEVNULL)
    fields = result.stdout.split()
    if result.returncode or len(fields) != 6 or fields[0] != preset or not all(
            v.isdecimal() for v in fields[1:]):
        raise ValueError(f'Invalid preset: {preset}')
    return fields[1:]


def profiles(run):
    return sorted(p.stem.removeprefix('profile-stats-') for p in (run/'analysis').glob('profile-stats-*.tsv')
                  if p.is_file() and p.stat().st_size and re.fullmatch(r'profile-stats-[A-Za-z0-9_-]+', p.stem))


def directories(root):
    return sorted((p for p in root.iterdir() if p.is_dir() and not p.is_symlink()), key=lambda p: (timestamp(p), p.name), reverse=True) if root.is_dir() else []


def timestamp(p):
    m = re.search(r'\d{8}-\d{6}', p.name)
    return m.group() if m else datetime.fromtimestamp(p.stat().st_mtime).strftime('%Y%m%d-%H%M%S')


def run_label(run):
    try:
        c = context(run, 'balanced')
        return ' | '.join([run.name, c.get('cpu') or 'Unknown CPU', c.get('recording_preset') or 'Unknown preset', ', '.join(profiles(run)) or 'No statistics'])
    except (OSError, ValueError):
        return run.name


def output_path(name, label, mode):
    root = BASE/'comparisons'
    if name:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name):
            raise ValueError('Use a single name containing letters, numbers, dots, underscores or hyphens.')
        p = root/name
        if p.exists() or p.is_symlink():
            raise ValueError('Output already exists.')
        return p
    stem = f'{mode}-{label}-{datetime.now():%Y%m%d-%H%M%S}'
    p = root/stem
    i = 1
    while p.exists() or p.is_symlink():
        p = root/f'{stem}-{i}'; i += 1
    return p


class UI:
    def __init__(self, screen):
        self.s = screen
        try: curses.curs_set(0)
        except curses.error: pass
        self.s.keypad(True)

    def line(self, y, text, attr=0):
        h,w = self.s.getmaxyx()
        if 0 <= y < h-1 and w > 2:
            # Avoid control characters in imported metadata.
            text = ''.join(c if c.isprintable() else ' ' for c in str(text))
            try: self.s.addnstr(y, 1, text, w-2, attr)
            except curses.error: pass

    def menu(self, title, items, multi=False, search=False):
        if not items:
            self.message(title, 'No available entries.'); return None
        pos=0; query=''; selected=set(); offset=0
        while True:
            visible=[i for i,(label,_) in enumerate(items) if query.casefold() in label.casefold()]
            pos=max(0,min(pos,len(visible)-1))
            h,w=self.s.getmaxyx(); count=max(1,h-7)
            offset=max(0,min(offset,pos)); offset=max(offset,pos-count+1)
            self.s.erase(); self.line(0,f'hC-AutoFDO v{VERSION}',curses.A_BOLD); self.line(2,title,curses.A_BOLD)
            self.line(3, f'Filter: {query} | Selected: {len(selected)}' if multi else f'Filter: {query}' if search else '')
            for y,i in enumerate(visible[offset:offset+count],4):
                prefix=('[x] ' if i in selected else '[ ] ') if multi else ''
                self.line(y,prefix+items[i][0],curses.A_REVERSE if i==visible[pos] else 0)
            self.line(h-3,'Up/Down: navigate | Enter: confirm | Esc/q: back'+(' | Space: mark' if multi else ''))
            self.line(h-2,('/: search | ' if search else '')+f'{len(visible)}/{len(items)} entries')
            self.s.refresh(); k=self.s.getch()
            if k in (27,ord('q')): return None
            if k==curses.KEY_UP: pos-=1
            elif k==curses.KEY_DOWN: pos+=1
            elif k==curses.KEY_PPAGE: pos-=count
            elif k==curses.KEY_NPAGE: pos+=count
            elif k==ord('/') and search:
                new=self.prompt('Filter (empty clears)',query)
                if new is not None: query=new; pos=offset=0
            elif k==32 and multi and visible:
                i=visible[pos]; selected.symmetric_difference_update({i})
            elif k in (10,13,curses.KEY_ENTER):
                if multi:
                    if selected: return [items[i][1] for i in sorted(selected)]
                elif visible: return items[visible[pos]][1]

    def message(self,title,text,forward=False):
        self.s.erase(); self.line(0,title,curses.A_BOLD)
        import textwrap
        offset=0
        while True:
            h,w=self.s.getmaxyx()
            lines=[part for line in str(text).splitlines() for part in (textwrap.wrap(line,max(1,w-3),replace_whitespace=False) or [''])]
            end=max(0,len(lines)-max(1,h-4))
            offset=min(offset,end)
            page=f'  [{offset+1}-{min(len(lines),offset+max(1,h-4))}/{len(lines)}]' if end else ''
            self.s.erase(); self.line(0,title+page,curses.A_BOLD)
            for y,line in enumerate(lines[offset:offset+max(1,h-4)],2): self.line(y,line)
            self.line(h-2,'Up/Down: scroll | Enter: continue | Esc/q: back' if forward else 'Up/Down: scroll | Enter/Esc: back'); self.s.refresh(); k=self.s.getch()
            if k==curses.KEY_DOWN: offset=min(max(0,len(lines)-max(1,h-4)),offset+1)
            elif k==curses.KEY_UP: offset=max(0,offset-1)
            elif k==curses.KEY_NPAGE: offset=min(end,offset+max(1,h-4))
            elif k==curses.KEY_PPAGE: offset=max(0,offset-max(1,h-4))
            elif k in (10,13,curses.KEY_ENTER): return True
            elif k in (27,ord('q')): return False

    def prompt(self,title,default=''):
        value=default
        while True:
            self.s.erase(); self.line(1,title,curses.A_BOLD); self.line(3,value[-max(1,self.s.getmaxyx()[1]-3):]); self.line(5,'Enter: accept | Esc: cancel | Ctrl-U: clear'); self.s.refresh()
            k=self.s.get_wch()
            if k in ('\n','\r',curses.KEY_ENTER): return value
            if k=='\x1b': return None
            if k=='\x15': value=''
            elif k in ('\b','\x7f',curses.KEY_BACKSPACE): value=value[:-1]
            elif isinstance(k,str) and k.isprintable(): value+=k

    def confirm(self,title,detail):
        if not self.message(title,detail,True): return False
        return self.menu('Proceed?', [('Cancel',False),('Yes, execute',True)]) is True

    def execute(self,args, external=False, *, approved=False, env=None):
        cmd=[str(x) for x in args] if external else ['./autofdo.sh',*[str(x) for x in args]]
        warning = '\n\nExisting derived files may be replaced by this command.' if not external and args[0] in ('merge','convert','analyze','profile-stats','subsystems','report','resume') else ''
        if not approved and not self.confirm('Command preview',shlex.join(cmd)+warning): return False
        curses.def_prog_mode(); curses.endwin()
        rc=1
        try:
            print('\n$ '+shlex.join(cmd),flush=True)
            try: rc=subprocess.call(cmd,cwd=BASE,env=env)
            except KeyboardInterrupt: rc=130
            except OSError as e: print(e)
            print(f'\nExit status: {rc}')
            try: input('Press Enter to return to hC-AutoFDO...')
            except (EOFError,KeyboardInterrupt): pass
        finally:
            curses.reset_prog_mode(); self.s.refresh()
        return rc==0

    def choose_run(self, candidates=None, multi=False, title=None):
        return self.menu(title or ('Select runs' if multi else 'Select run'),[(run_label(p),p) for p in (directories(BASE/'runs') if candidates is None else candidates)],multi,True)

    def preset(self, merge=False):
        presets = [p for p in PRESETS if (BASE / 'presets' / f'{p}.conf').is_file()]
        if merge:
            presets = [p for p in presets if p != 'development-release']
        options = []
        for preset in presets:
            try:
                values = preset_weights(preset)
            except ValueError:
                options.append((preset + ' | invalid configuration', None))
                continue
            detail = ' / '.join(values)
            if preset == 'development-release':
                detail += ' (two profiles)'
            options.append((f'{preset} | {detail}', preset))
        return self.menu('Preset (kernel / LLVM / schbench / desktop / gaming)', options)

    def choose_profile(self, runs, title='Select profile'):
        labels=sorted(set().union(*(set(profiles(p)) for p in runs)))
        if not labels:
            self.message(title, 'No profile statistics found. Select My profiles → Manage run → profile-stats for a completed run, or use Guided profiling to create one.')
            return None
        return self.menu(title,[(p,p) for p in labels])

    def saved_comparisons(self):
        items=[]
        for path in directories(BASE/'comparisons'):
            if (path/'multi-comparison.json').is_file():
                kind='Multi-run'
            elif (path/'comparison.json').is_file():
                kind='Two profiles'
            else:
                continue
            status='HTML ready' if guided.present(path/'report.html') else 'Generate HTML'
            items.append((f'{kind} | {status} | {path.name}',path))
        if not items:
            self.message('Saved comparisons','No comparisons found in comparisons/. Choose Two profiles or Multi-run analysis to create one.')
            return
        selected=self.menu('Saved comparisons',items,search=True)
        if selected: self.report(selected)

    def report(self,p):
        while True:
            action=self.menu(p.name,[('Generate / refresh HTML','generate'),('Generate redacted HTML','redact'),('Open HTML report','open'),('Open redacted HTML report','open-redacted')])
            if action is None: return
            if action in ('generate','redact'): self.execute(['report',p]+(['--redact'] if action=='redact' else []))
            else: self.open_report(p,action=='open-redacted')

    def open_report(self,p,redacted=False):
        f=p/('report-redacted.html' if redacted else 'report.html')
        if not f.is_file():
            self.message('HTML report','Report not found. Generate it first.'); return
        self.execute(['xdg-open',f],external=True)

    def compare(self,multi=False):
        runs=directories(BASE/'runs')
        label=self.choose_profile(runs,'Common profile for all runs' if multi else 'Profile A · starting point')
        if label is None: return
        candidates=[p for p in runs if label in profiles(p)]
        if multi and len(candidates)<2:
            self.message('Multi-run analysis',f'Only one run contains {label}. Choose a profile present in at least two runs.')
            return
        a=self.choose_run(candidates,multi=multi,title=f'{label} · mark at least two runs with Space' if multi else f'Run A · {label}')
        if a is None: return
        if multi:
            if len(a)<2: self.message('Multi-run analysis','Select at least two distinct runs.'); return
            args=['multi-compare',*a,'--preset',label]
            minimum=self.prompt('Minimum mean share (%) for text CV ranking only','0.1')
            if minimum is None: return
            args+=['--min-weight',minimum]
        else:
            other=self.choose_profile(runs,'Profile B · changes are B minus A')
            if other is None: return
            b=self.choose_run([p for p in runs if other in profiles(p)],title=f'Run B · {other}')
            if b is None: return
            args=['compare',a,b,'--profile-a',label,'--profile-b',other]
            pattern=self.prompt('Function filter (regex, leave empty for all functions)')
            if pattern is None: return
            if pattern: args+=['--filter',pattern]
        name=self.prompt('Comparison name (empty = automatic)')
        if name is None: return
        out=output_path(name,label,'multi' if multi else 'pair')
        if self.execute(args+['--output',out]):
            if self.menu('Comparison completed',[('Return to menu',False),('Open HTML report',True)]):
                if not (out/'report.html').is_file(): self.execute(['report',out])
                if (out/'report.html').is_file(): self.open_report(out)

    def manage(self,p):
        while True:
            a=self.menu(p.name,[(x,x) for x in ('Details','resume','record','convert','analyze','profile-stats','subsystems','merge','HTML reports')])
            if a is None: return
            if a=='Details':
                meta=p/'metadata.txt'; self.message('Run details',run_label(p)+'\n\n'+(meta.read_text(errors='replace') if meta.is_file() else 'No metadata'))
            elif a=='HTML reports': self.report(p)
            elif a=='resume': self.resume(p)
            elif a=='merge':
                preset=self.preset(True)
                if preset: self.execute(['merge',p,'--preset',preset])
            elif a=='record':
                n=self.menu('Workload',[(n,n) for n in WORKLOADS])
                if n: self.execute(['record',n,p])
            else: self.execute([a,p])

    def configure(self):
        p=BASE/'config.conf'
        choice=self.menu('Configuration',[('Edit local configuration','edit'),('View local configuration','view'),('View defaults','defaults')])
        if choice=='defaults': self.message('Defaults',(BASE/'defaults.conf').read_text())
        elif choice=='view': self.message('Local configuration',p.read_text() if p.exists() else 'No local configuration')
        elif choice=='edit':
            if not p.exists():
                if not self.confirm('Create config.conf','Copy config.conf.example to config.conf?'): return
                with p.open('x') as f: f.write((BASE/'config.conf.example').read_text())
            editor=shlex.split(os.environ.get('VISUAL') or os.environ.get('EDITOR') or 'nano')
            self.execute([*editor,p],external=True)

    def desktop_backend(self):
        mode=self.menu('Desktop backend for new runs in this TUI session',[
            ('Use config.conf (default auto)','config'),
            ('Auto  |  Plasma on KDE, Portable on other Wayland desktops','auto'),
            ('Plasma  |  KDE Wayland, KWin and pointer control','plasma'),
            ('Portable  |  Wayland, internal scrolling and Office UNO','portable')])
        if mode=='config':
            os.environ.pop('HC_DESKTOP_BACKEND',None)
        elif mode:
            os.environ['HC_DESKTOP_BACKEND']=mode

    def dependencies(self, preset=None):
        if preset is None:
            preset=self.menu('Dependencies – select a preset',[(v,k) for k,v in guided.CHOICES.items()])
        if not preset:
            return
        title='Dependencies  |  '+preset
        while True:
            result=subprocess.run(['./autofdo.sh','_dependencies','--preset',preset],
                                  cwd=BASE,capture_output=True,text=True,stdin=subprocess.DEVNULL)
            if result.returncode:
                self.message(title,result.stderr or result.stdout or 'Dependency check failed.')
                return
            try:
                report=json.loads(result.stdout)
            except ValueError:
                self.message(title,'Cannot read dependency list. Check config.conf for extra output.')
                return
            if not self.message(title,report['text'],True):
                return
            packages=report['packages']
            actions=[]
            if packages and report['can_install']:
                actions.extend([(f'Review and install all missing packages ({len(packages)})','all'),
                                ('Select packages to install','select')])
            if report.get('local_build'):
                actions.append(('Build schbench locally (no sudo)','schbench'))
            if report['prepare']:
                actions.append(('Prepare desktop dataset','prepare'))
            actions.extend([('Open configuration','config'),('Check again','repeat'),('Back','back')])
            choice=self.menu(title,actions)
            if choice in (None,'back'):
                return
            if choice in ('all','select'):
                names=list(packages)
                if choice=='select':
                    names=self.menu('Select packages  |  Space to mark, Enter to review',
                                    [(k+'  –  '+', '.join(v),k) for k,v in packages.items()],multi=True)
                if names:
                    # The CLI revalidates the exact selection and asks before sudo.
                    self.execute(['install-deps','--preset',preset,*names],approved=True)
            elif choice=='schbench':
                self.execute(['build-schbench'],approved=True)
            elif choice=='prepare':
                self.execute(['prepare-desktop','--preset',preset])
            elif choice=='config':
                self.configure()

    def guided_run(self, check_only=False):
        title='System readiness' if check_only else '1 / 3   How do you use your computer?'
        preset=self.menu(title,[(v,k) for k,v in guided.CHOICES.items()])
        if not preset: return
        while True:
            plan,ok,log=guided.check(BASE,preset)
            title=('System readiness' if check_only else '2 / 3   System readiness')+'  |  '+preset
            info=('Preflight passed. Hardware sampling is tested at recording start.' if ok else
                  'Check stopped. Later requirements are unverified.\n'+guided.advice(log))
            if plan and plan['weights'][3]: info+='\nDesktop backend  '+plan.get('backend','unknown')
            if plan: info+='\nKernel image  '+plan['image']
            info+='\nCommand  ./autofdo.sh check --preset '+preset
            ue5_dir=None
            offer_xonotic=False
            if preset=='gaming':
                xonotic=shutil.which('xonotic-sdl')
                if xonotic:
                    info+='\nXonotic  Ready (required)  '+xonotic
                else:
                    info+='\nXonotic  Missing (required for both gaming modes)'
                    if not shutil.which('pacman'):
                        info+='\npacman unavailable. Install Xonotic manually and add xonotic-sdl to PATH.'
                    elif not shutil.which('sudo'):
                        info+='\nsudo unavailable. Ask an administrator to install Xonotic.'
                    else:
                        offer_xonotic=True
                        info+='\nSelect Install Xonotic on the next screen to review the pacman command.'
                result=subprocess.run(['./autofdo.sh','_ue5_dir'],cwd=BASE,capture_output=True,text=True)
                if result.returncode==0 and result.stdout:
                    ue5_dir=Path(result.stdout)
                    if not (ue5_dir/'Benchmark.sh').is_file():
                        info+='\nUE5  Not installed (optional)  '+str(ue5_dir)
                        if ue5_dir.exists():
                            info+='\nDestination exists. Check UE5_DIR in Open configuration.'
                    else:
                        info+='\nUE5  Installed  '+str(ue5_dir)
                        assessment=next((x for x in log.splitlines() if x.startswith('UE5 test: ')),None)
                        if assessment:
                            info+='\n'+assessment
                        elif 'No successful UE5 test' in log:
                            info+='\nOptional compatibility test pending.'
                        elif 'Repeat test-ue5' in log or 'Display mode changed' in log:
                            info+='\nRepeat the UE5 test for the new setup.'
            if not self.message(title,info+'\n\n'+log,True): return
            actions=[]
            if ok and not check_only: actions.append(('Review and start profiling','review'))
            actions.append(('Choose desktop backend','backend'))
            actions.append(('Manage dependencies','deps'))
            if offer_xonotic:
                actions.append(('Install Xonotic (required, via pacman)','install-xonotic'))
            if ue5_dir is not None:
                if (ue5_dir/'Benchmark.sh').is_file():
                    actions.append(('Test UE5 compatibility (one real run, no perf)','ue5'))
                elif not os.path.lexists(ue5_dir):
                    actions.append(('Download and install UE5 Benchmark (optional)','install-ue5'))
            if not ok and plan and plan['weights'][3] and Path(plan['script']).is_file():
                actions.append(('Prepare desktop dataset','prepare'))
            actions.extend([('Open configuration','config'),('Run system check again','repeat'),('Back','back')])
            if check_only and ok: actions.insert(0,('Done','back'))
            choice=self.menu(title,actions)
            if choice in (None,'back'): return
            if choice=='backend':
                self.desktop_backend()
                continue
            if choice=='deps':
                self.dependencies(preset)
                continue
            if choice=='install-xonotic':
                # Both entry points show the same consent prompt before sudo.
                self.execute(['install-xonotic'],approved=True)
                continue
            if choice=='install-ue5':
                # The installer shows the source, sizes and destination and asks before fetching.
                if not self.execute(['install-ue5'],approved=True):
                    continue
                choice='ue5'
            if choice=='ue5':
                if self.confirm('Test UE5 compatibility','One Vulkan run (about 2 minutes). Native uses fullscreen, a fixed resolution opens a window. Slow hardware may appear frozen. No perf or sudo. Requires vulkaninfo. The test replaces the previous result. Auto uses Xonotic alone if the test fails or averages below 15 FPS.'):
                    self.execute(['test-ue5'],approved=True)
            elif choice=='prepare':
                self.execute(['prepare-desktop','--preset',preset])
            elif choice=='config': self.configure()
            elif choice=='review':
                args=['all','--preset',preset]
                preview=guided.review(preset,plan)+'\n\n'+shlex.join(['./autofdo.sh',*args])
                if not self.message('3 / 3   Review your session',preview,True): return
                start=self.menu('Ready to record?',[('Cancel',False),('Start profiling',True)])
                if start: self.record_session(preset,approved=True)
                return

    def record_session(self,preset,approved=False):
        # Resolve only the directory created by this invocation, even with older runs present.
        with tempfile.TemporaryDirectory() as tmp:
            marker=Path(tmp)/'run'
            ok=self.execute(['all','--preset',preset],approved=approved,
                            env=dict(os.environ,HC_TUI_RESULT=str(marker)))
            if not marker.is_file():
                if ok: self.message('Run completed','Use My profiles to find the output directory.')
                return
            run=Path(marker.read_text()).resolve()
            if run.parent!=(BASE/'runs').resolve() or not run.is_dir():
                raise ValueError('Could not identify the new run directory.')
        if ok: self.finished(run,preset)
        else: self.message('Profiling stopped',f'Check the terminal output and logs in {run}. Use Resume profiling when ready.')

    def resume(self,p):
        if self.execute(['resume',p]): self.finished(p)

    def finished(self,p,preset=None):
        while True:
            summary,details=guided.summary(p,preset)
            if not self.message('Profiling results',summary,True): return
            html=guided.present(p/'report.html')
            choice=self.menu('Next steps',[
                ('Open HTML report' if html else 'Generate HTML report (optional)','html'),
                ('Open profile directory','folder'),('How to build with this profile','build'),
                ('Recording details','details'),('Return to menu','back')])
            if choice in (None,'back'): return
            if choice=='html':
                if html: self.open_report(p)
                else: self.execute(['report',p])
            elif choice=='folder': self.execute(['xdg-open',p],external=True)
            elif choice=='build': self.message('Using your profile',guided.BUILD)
            elif choice=='details': self.message('Recording details',details)

    def advanced(self):
        choice=self.menu('Advanced profiling',[(x,x) for x in (
            'Start new run','Record single workload','Merge profiles','Manage runs','HTML reports','System check')])
        if choice in ('Start new run','Record single workload','System check'):
            preset=self.preset()
            if not preset: return
            if choice=='Start new run': self.record_session(preset)
            elif choice=='System check': self.execute(['check','--preset',preset])
            else:
                name=self.menu('Workload',[(n,n) for n,w in zip(WORKLOADS,preset_weights(preset)) if int(w)])
                if name: self.execute(['record',name,'--preset',preset])
        elif choice=='Merge profiles':
            p=self.choose_run()
            if p:
                preset=self.preset(True)
                if preset: self.execute(['merge',p,'--preset',preset])
        elif choice=='Manage runs':
            p=self.choose_run()
            if p: self.manage(p)
        elif choice=='HTML reports':
            kind=self.menu('Report source',[('Runs','runs'),('Comparisons','comparisons')])
            if kind=='comparisons': self.saved_comparisons()
            elif kind=='runs':
                p=self.choose_run()
                if p: self.report(p)

    def main(self):
        entries=[('Guided profiling  |  Start here','guided'),('Advanced profiling','advanced'),
                 ('Resume profiling','resume'),('My profiles','profiles'),('Compare profiles','compare'),
                 ('System readiness','check'),('Manage dependencies','deps'),('Configuration','config'),('About AutoFDO','about'),('Exit','exit')]
        while True:
            mode=os.environ.get('HC_DESKTOP_BACKEND','config')
            options=entries[:1]+[('Desktop backend  |  '+mode,'backend')]+entries[1:]
            a=self.menu('Main menu',options)
            if a in (None,'exit'): return
            try:
                if a=='backend': self.desktop_backend()
                elif a in ('guided','check'): self.guided_run(a=='check')
                elif a=='advanced': self.advanced()
                elif a=='deps': self.dependencies()
                elif a in ('resume','profiles'):
                    p=self.choose_run()
                    if p and a=='resume': self.resume(p)
                    elif p:
                        action=self.menu(p.name,[('View or generate HTML reports','report'),('Open profile directory','folder'),('Kernel build instructions','build'),('Manage run','manage')])
                        if action=='report': self.report(p)
                        elif action=='folder': self.execute(['xdg-open',p],external=True)
                        elif action=='build': self.message('Using your profile',guided.BUILD)
                        elif action=='manage': self.manage(p)
                elif a=='compare':
                    multi=self.menu('Compare profiles',[('Two profiles',False),('Multi-run analysis',True),('Saved comparisons','saved')])
                    if multi=='saved': self.saved_comparisons()
                    elif multi is not None: self.compare(multi)
                elif a=='config': self.configure()
                elif a=='about': self.message('About AutoFDO',guided.ABOUT)
            except (OSError,ValueError) as e: self.message('Error',str(e))


def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print('TUI requires an interactive terminal. Use autofdo.sh --help.',file=sys.stderr); return 1
    try: curses.wrapper(lambda s:UI(s).main())
    except KeyboardInterrupt: return 130
    except curses.error as e: print(f'Terminal unavailable: {e}',file=sys.stderr); return 1
    return 0

if __name__=='__main__': sys.exit(main())
