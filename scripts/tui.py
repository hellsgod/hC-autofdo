#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Optional keyboard-driven frontend; commands remain in autofdo.sh."""
import curses
import os
import re
import shlex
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

    def message(self,title,text):
        self.s.erase(); self.line(0,title,curses.A_BOLD)
        import textwrap
        h,w=self.s.getmaxyx()
        lines=[part for line in str(text).splitlines() for part in (textwrap.wrap(line,max(1,w-3)) or [''])]
        offset=0
        while True:
            self.s.erase(); self.line(0,title,curses.A_BOLD)
            for y,line in enumerate(lines[offset:offset+max(1,h-4)],2): self.line(y,line)
            self.line(h-2,'Up/Down: scroll | Enter/Esc: back'); self.s.refresh(); k=self.s.getch()
            if k==curses.KEY_DOWN: offset=min(max(0,len(lines)-max(1,h-4)),offset+1)
            elif k==curses.KEY_UP: offset=max(0,offset-1)
            elif k in (10,13,27,ord('q')): return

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
        self.message(title,detail)
        return self.menu('Proceed?', [('Cancel',False),('Yes, execute',True)]) is True

    def execute(self,args, external=False):
        cmd=[str(x) for x in args] if external else ['./autofdo.sh',*[str(x) for x in args]]
        warning = '\n\nExisting derived files may be replaced by this command.' if not external and args[0] in ('merge','convert','analyze','profile-stats','subsystems','report','resume') else ''
        if not self.confirm('Command preview',shlex.join(cmd)+warning): return False
        curses.def_prog_mode(); curses.endwin()
        rc=1
        try:
            print('\n$ '+shlex.join(cmd),flush=True)
            try: rc=subprocess.call(cmd,cwd=BASE)
            except KeyboardInterrupt: rc=130
            except OSError as e: print(e)
            print(f'\nExit status: {rc}')
            try: input('Press Enter to return to hC-AutoFDO...')
            except (EOFError,KeyboardInterrupt): pass
        finally:
            curses.reset_prog_mode(); self.s.refresh()
        return rc==0

    def choose_run(self, candidates=None, multi=False):
        return self.menu('Select runs' if multi else 'Select run',[(run_label(p),p) for p in (directories(BASE/'runs') if candidates is None else candidates)],multi,True)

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

    def choose_profile(self, runs):
        labels=sorted(set().union(*(set(profiles(p)) for p in runs)))
        return self.menu('Select profile',[(p,p) for p in labels])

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
        runs=directories(BASE/'runs'); label=self.choose_profile(runs)
        if label is None: return
        a=self.choose_run([p for p in runs if label in profiles(p)],multi=multi)
        if a is None: return
        if multi:
            if len(a)<2: self.message('Multi-run analysis','Select at least two distinct runs.'); return
            args=['multi-compare',*a,'--preset',label]
            minimum=self.prompt('Minimum mean weight (%) for TXT CV ranking','0.1')
            if minimum is None: return
            args+=['--min-weight',minimum]
        else:
            other=self.choose_profile(runs)
            if other is None: return
            b=self.choose_run([p for p in runs if other in profiles(p)])
            if b is None: return
            args=['compare',a,b,'--profile-a',label,'--profile-b',other]
            pattern=self.prompt('Optional function regex filter (empty = all)')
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
            elif a=='merge':
                preset=self.preset(True)
                if preset: self.execute(['merge',p,'--preset',preset])
            elif a=='record':
                n=self.menu('Workload',[(n,n) for n in WORKLOADS])
                if n: self.execute(['record',n,p])
            else: self.execute([a,p])

    def main(self):
        while True:
            a=self.menu('Main menu',[(x,x) for x in ('Start new run','Resume run','Manage runs','Merge profiles','Compare profiles','Multi-run analysis','HTML reports','Configuration','System check','Record single workload','Exit')])
            if a in (None,'Exit'): return
            try:
                if a in ('Start new run','System check','Record single workload'):
                    p=self.preset()
                    if p:
                        if a=='Record single workload':
                            n=self.menu('Workload',[(n,n) for n,w in zip(WORKLOADS,preset_weights(p)) if int(w)])
                            if n: self.execute(['record',n,'--preset',p])
                        else: self.execute(['all' if a=='Start new run' else 'check','--preset',p])
                elif a in ('Resume run','Manage runs','Merge profiles'):
                    p=self.choose_run()
                    if p:
                        if a=='Manage runs': self.manage(p)
                        elif a=='Resume run': self.execute(['resume',p])
                        else:
                            preset=self.preset(True)
                            if preset: self.execute(['merge',p,'--preset',preset])
                elif a in ('Compare profiles','Multi-run analysis'): self.compare(a=='Multi-run analysis')
                elif a=='HTML reports':
                    kind=self.menu('Report source',[('Runs','runs'),('Comparisons','comparisons')])
                    if kind:
                        p=self.choose_run() if kind=='runs' else self.menu('Comparisons',[(p.name,p) for p in directories(BASE/'comparisons') if (p/'comparison.json').is_file() or (p/'multi-comparison.json').is_file()],search=True)
                        if p: self.report(p)
                elif a=='Configuration':
                    p=BASE/'config.conf'; choice=self.menu('Configuration',[('View defaults','defaults'),('View local configuration','view'),('Edit local configuration','edit')])
                    if choice=='defaults': self.message('Defaults',(BASE/'defaults.conf').read_text())
                    elif choice=='view': self.message('Local configuration',p.read_text() if p.exists() else 'No local configuration')
                    elif choice=='edit':
                        if not p.exists():
                            if not self.confirm('Create config.conf','Copy config.conf.example to config.conf?'): continue
                            with p.open('x') as f: f.write((BASE/'config.conf.example').read_text())
                        editor=shlex.split(os.environ.get('VISUAL') or os.environ.get('EDITOR') or 'nano')
                        self.execute([*editor,p],external=True)
            except (OSError,ValueError) as e: self.message('Error',str(e))


def main():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print('TUI requires an interactive terminal. Use autofdo.sh --help.',file=sys.stderr); return 1
    try: curses.wrapper(lambda s:UI(s).main())
    except KeyboardInterrupt: return 130
    except curses.error as e: print(f'Terminal unavailable: {e}',file=sys.stderr); return 1
    return 0

if __name__=='__main__': sys.exit(main())
