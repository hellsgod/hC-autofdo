# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only explanations for the interactive frontend."""
import build_history
import platform
import re
import subprocess
from pathlib import Path
from compare import context
from recording_quality import assess, describe, POLICY

CHOICES = {
    'balanced': 'Balanced (recommended)  | Everyday use and multitasking',
    'interactive': 'Interactive             | More weight on desktop applications',
    'gaming': 'Gaming                  | Xonotic, optional UE5 and desktop',
    'development': 'Development             | Compile the kernel and LLVM',
    'development-release': 'Development Release     | Development and Balanced in one run',
}
NAMES = ('kernel','llvm','schbench','desktop','gaming')
RECORD_ORDER = ('schbench','desktop','gaming','kernel','llvm')
LABELS = ('Kernel build','LLVM build','Scheduler exercise','Desktop activity','Gaming (Xonotic)')
ABOUT = """AutoFDO gives the compiler a record of how the kernel handled your workloads. It can use this information when placing code or deciding which functions to inline.

Start with Balanced for everyday use. A workload is an automated activity. A preset selects the activities and how much each contributes to the final profile. Weights describe the mix, not the time spent recording.

Boot a profiling kernel and keep its matching unstripped image. The Build ID identifies that exact build. The debug information connects recorded addresses to source code.

Recording creates a profile for a future build. Your running kernel stays installed. A performance gain is not guaranteed. Compare the kernels on your own tasks after rebuilding."""
BUILD = """Use a final hC-*.afdo file from this run. The individual files under profiles/ are inputs to the merge.

With linux-hC, make the file available to the kernel configurator, enable AutoFDO and select the matching profile for your build. Check the selected filename before building.

With a compatible LLVM kernel build, enable CONFIG_AUTOFDO_CLANG and pass the absolute profile path as CLANG_AUTOFDO_PROFILE to your normal kernel build command. Use matching kernel sources and configuration where possible.

Install the resulting kernel using your usual process and reboot into it. Keep a known working boot entry. This tool does not install kernels or change boot settings."""

def outputs(preset):
    if preset == 'development-release':
        return ['hC-development.afdo','hC-balanced.afdo']
    if preset in ('default','desktop','laptop','dirk'):
        return ['hC.afdo']
    return [f'hC-{preset}.afdo']

def check(base, preset):
    proc = subprocess.run(['./autofdo.sh','_guided_check','--preset',preset],
                          cwd=base, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          stdin=subprocess.DEVNULL, text=True, errors='replace')
    prefix, marker, body = proc.stdout.partition('HC_PLAN\0')
    fields = body.split('\0',19)
    if not marker or len(fields)!=20:
        return None, False, proc.stdout.strip() or 'Check failed before configuration was loaded.'
    keys = ('script','desktop','gaming','args','html','subsystems','second','image')
    plan = dict(zip(keys, fields[:6]+fields[11:13]))
    plan['backend']=next((s.split(': ',1)[1] for s in fields[-1].splitlines()
                          if s.startswith('Desktop backend: ')), 'unknown')
    gaming_line = next((line for line in fields[-1].splitlines() if line.startswith('Gaming plan: ')), '')
    plan['ue5_note']=next((line for line in prefix.splitlines() if line.startswith('UE5 test: ')), '')
    plan['games'] = gaming_line.removeprefix('Gaming plan: ')
    extra = re.search(r'~([0-9]+)s',gaming_line)
    if extra and plan['gaming'].isdigit():
        plan['gaming']=str(int(plan['gaming'])+int(extra[1]))
    plan['disable_poll'] = fields[18]=='true'
    plan['history_root'] = Path(base)/'runs'
    plan['settings'] = dict(zip(('KERNEL_VARIANT','KERNEL_ROOT','BUILD_ROOT','LLVM_DIR','TC_BUILD_DIR'),fields[13:18]))
    plan['weights'] = list(map(int,fields[6:11]))
    return plan, proc.returncode==0, (prefix+fields[-1]).strip()

def advice(log):
    log='\n'.join(line for line in log.splitlines() if not line.startswith('[OK]'))
    for marker, tip in [
        ('KDE Plasma (Wayland) required','Recording blocked. Sign in to Plasma (Wayland) and start hC-AutoFDO from a terminal in that session. Existing runs can still be analysed.'),
        ('Another run','Wait until the current run finishes.'),
        ('Build ID mismatch','Boot the kernel built with this exact image or point VMLINUX to its matching image.'),
        ('Wrong kernel','Check the running kernel and EXPECTED_KERNEL_SUFFIX.'),
        ('No DWARF','Rebuild with debug information and keep the unstripped image.'),
        ('LLVM tools','Set LLVM_DIR to the toolchain folder containing bin/llvm-profgen and bin/llvm-profdata.'),
        ('kernel build requirements','Check makepkg, /usr/bin/time and KERNEL_ROOT/KERNEL_VARIANT/PKGBUILD.'),
        ('tc-build','Point TC_BUILD_DIR to the checkout containing build-llvm.py.'),
        ('Insufficient space','Free space on the indicated filesystem and recheck.'),
        ('python-dbus','Install python-dbus for automatic sleep prevention.'),
        ('Wayland','Open a terminal in a Wayland session. Plasma mode requires KDE Plasma.'),
        ('KWin scripting','Check the Plasma session and qdbus access.'),
        ('Missing xonotic-sdl','Gaming requires the Xonotic SDL client. See the installation options below.'),
        ('Missing schbench','Open Manage dependencies to install schbench or build it locally.'),
        ('prepare-all','Prepare the desktop files below. Existing data may need manual repair.'),
        ('dataset','Check the desktop files. Preparation skips data already present.'),
        ('Missing /','Check the path above. Set VMLINUX to the unstripped image for the running kernel.'),
        ('Missing','Install the missing tool or correct its path. See README requirements.'),
    ]:
        if marker in log:
            return tip
    return 'Review the diagnostic above and the requirements in README.md.'

def clock(seconds):
    m,s=divmod(seconds,60)
    return f'{m} min {s:02d} s' if s else f'{m} min'

def review(preset, plan):
    lines=[CHOICES[preset].split('|')[0].strip(), 'Kernel  '+platform.release()]
    cpu=None
    try:
        cpu=next(x.split(':',1)[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name') and ':' in x)
        lines.append('CPU     '+cpu)
    except (StopIteration,OSError):
        pass
    weights=plan['weights']
    history = build_history.estimates(plan['history_root'],cpu,plan['settings'],
        [k for k,w in zip(NAMES,weights) if w]) if 'history_root' in plan else {}
    total=0
    variable=False
    match=re.search(r'(?:^|\s)-r\s*(\d+)(?:\s|$)',plan['args'])
    durations=[None,None,match[1] if match else None,plan['desktop'],plan['gaming']]
    lines.append('\nRecording order          Target weight     Planned duration')
    if plan.get('games'):
        lines.insert(2,plan['games'])
    activities = dict(zip(NAMES,zip(LABELS,weights,durations)))
    for name in RECORD_ORDER:
        label,w,d = activities[name]
        if name=='gaming' and 'UE5' in plan.get('games',''):
            label='Gaming (Xonotic + UE5)'
        if not w:
            continue
        if name in history:
            seconds,count=history[name]
            total+=seconds
            unit='build' if count==1 else 'builds'
            lines.append(f'{label:24} {100*w/sum(weights):6.1f}%           ~{clock(seconds)} ({count} {unit})')
            continue
        known=d and d.isdecimal() and int(d)>0
        if known:
            total+=int(d)
        else:
            variable=True
        lines.append(f'{label:24} {100*w/sum(weights):6.1f}%           '+(clock(int(d)) if known else 'variable'))
    if plan['second']:
        parts=list(map(int,plan['second'].split()))
        if not parts or not sum(parts):
            raise ValueError('Invalid Balanced weights for the second profile.')
        lines.append('Second profile (Balanced) reuses recordings. Target weights are '+', '.join(f'{label} {100*w/sum(parts):.1f}%' for label,w in zip(LABELS,parts) if w))
    if history:
        lines.append('~ Median of up to five recent matching builds. Actual times may vary.')
    if any(weights[i] and NAMES[i] not in history for i in (0,1)):
        lines.append('No matching history for builds marked variable.')
    estimate=('~' if history else '')+clock(total) if total else 'variable'
    lines += ['', 'Recording estimate  '+estimate+(' plus variable stages' if variable and total else ''),
              'Allow extra time for complete desktop cycles, setup and conversion.',
              'Output  '+', '.join(outputs(preset)), 'HTML report  '+('on' if plan['html']=='true' else 'off'),
              'Subsystem analysis  '+('on' if plan['subsystems']=='true' else 'off'),
              'CPU idle polling  '+('temporarily disable POLL where available' if plan.get('disable_poll') else 'leave unchanged'),
              'Sleep prevention requested at start. Sudo is needed for recording.',
              'Save work and close unrelated apps. Leave the session unlocked and unused.',
              'Desktop automation controls windows and the mouse.']
    if not weights[3]:
        lines.pop()
    elif plan.get('backend')=='portable':
        lines[-1]='Portable opens applications and scrolls internally without pointer control.'
    if weights[3]:
        lines.append('Desktop backend  '+plan.get('backend','unknown'))
    if weights[4]:
        if plan.get('ue5_note'):
            lines.append(plan['ue5_note'])
        lines.append('Games will launch automatically. UE5 time is approximate.' if 'UE5' in plan.get('games','') else 'Xonotic will start automatically.')
    return '\n'.join(lines)

def present(path):
    return path.is_file() and path.stat().st_size>0

def summary(run, preset=None):
    cfg=context(run,'balanced')
    preset=preset or cfg.get('recording_preset')
    expected=outputs(preset) if preset and re.fullmatch('[a-zA-Z0-9_-]+',preset) else []
    files=[f for f in expected if present(run/f)]
    complete=bool(files) and files==expected
    lines=['Profile creation completed' if complete else 'Check output files before using this run',str(run),'']
    for f in expected:
        lines.append(('Ready   ' if f in files else 'Missing ')+f)
    if not expected:
        lines.append('Cannot identify the saved preset. Inspect the run directory.')
    lines.append('\nRecording checks')
    details=[]
    for name,label in zip(NAMES,LABELS):
        path=run/'analysis'/f'perf-stats-{name}.txt'
        configured=(cfg.get('configured_weights') or {}).get(name) or '0'
        if not (present(run/'perf'/f'perf-{name}.data') or present(path) or
                configured.strip('0')):
            continue
        raw=path.read_text(errors='replace') if present(path) else ''
        details.append(label+'\n'+describe(raw,name))
        status=assess(raw)['status']
        lines.append(f'{label}  |  {status}')
    if not details:
        lines.append('No counters available.')
    for f in files:
        label=f[:-5].removeprefix('hC-') if f!='hC.afdo' else 'merged'
        if present(run/'analysis'/f'subsystems-{label}.txt'):
            lines.append('Subsystem breakdown available for '+label)
        else:
            lines.append('No subsystem breakdown for '+label)
    lines.append('HTML report  '+('Available' if present(run/'report.html') else 'Not found (optional)'))
    if complete:
        lines.append('\nUse a final profile in your next kernel build. Your running kernel is unchanged.')
    return '\n'.join(lines), '\n\n'.join(details+[POLICY])
