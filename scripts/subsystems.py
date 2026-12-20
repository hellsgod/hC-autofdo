# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 hellsgod
"""Conservative source-tree attribution of top-level LLVM profile weights."""
import argparse
import csv
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from compare import load, context

SCHEMA = 2
ROOTS = {'arch', 'block', 'certs', 'crypto', 'drivers', 'fs', 'include', 'init', 'io_uring', 'ipc', 'kernel', 'lib', 'mm', 'net', 'rust', 'security', 'sound', 'virt'}
PREFIXES = {'kernel/sched': 'Scheduler', 'kernel/locking': 'Locking', 'drivers/cpuidle': 'CPU Idle', 'drivers/cpufreq': 'CPU Frequency', 'drivers/gpu': 'Graphics', 'fs/btrfs': 'Btrfs', 'fs/ext4': 'Ext4', 'mm': 'Memory Management', 'fs': 'Filesystems / VFS', 'net': 'Networking', 'block': 'Block I/O', 'arch/x86': 'x86 Architecture'}

PREFIXES.update({
    'kernel/time': 'Timekeeping / Timers', 'kernel/entry': 'System Call Entry',
    'kernel/cgroup': 'Control Groups', 'kernel/rcu': 'RCU',
    'kernel/events': 'Performance Events', 'kernel/futex': 'Futex', 'kernel/bpf': 'BPF',
    'lib/zstd': 'Compression', 'lib/lz4': 'Compression', 'lib/lzo': 'Compression',
    'lib/zlib_deflate': 'Compression', 'lib/zlib_inflate': 'Compression',
    'lib/crypto': 'Cryptography',
})
FILES = {**{f'lib/{n}.c': 'Data Structures' for n in ('maple_tree','xarray','rbtree','radix-tree','list_sort','hashtable')},
         **{f'lib/{n}.c': 'Bit Operations' for n in ('find_bit','bitmap','bitrev','hweight')},
         **{f'lib/{n}.c': 'String Operations' for n in ('string','string_helpers','strnlen_user','strncpy_from_user')}}
ROOT_LABELS = dict(zip(('arch','certs','crypto','drivers','include','init','io_uring','ipc','kernel','lib','rust','security','sound','virt'),
    ('Architecture / Other','Certificates','Cryptography','Drivers / Other','Kernel Headers','Initialization','io_uring','Interprocess Communication','Kernel Core / Other','Kernel Library / Other','Rust','Security','Sound','Virtualization')))

def aligned(headers, rows):
    rows = [tuple(map(str,r)) for r in rows]
    widths = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i,h in enumerate(headers)]
    return '\n'.join('  '.join(v.ljust(widths[i]) if i==0 else v.rjust(widths[i]) for i,v in enumerate(r)).rstrip() for r in [headers]+rows)+'\n'

def source_path(path):
    parts = Path(path).parts
    # Prefer the kernel source directory, not arbitrary matching parent names.
    for i in range(len(parts)-1, -1, -1):
        if re.fullmatch(r'linux-[0-9][^/]*', parts[i]) and i+1 < len(parts) and parts[i+1] in ROOTS:
            return '/'.join(parts[i+1:])
    if parts and parts[0] in ROOTS and '..' not in parts:
        return '/'.join(parts)
    return None

def classify(path):
    if path in FILES: return FILES[path]
    for prefix, label in sorted(PREFIXES.items(), key=lambda x: -len(x[0])):
        if path.startswith(prefix + '/'):
            return label
    return ROOT_LABELS.get(path.split('/')[0], path.split('/')[0])

def symbols(lines, names):
    result = defaultdict(set)
    for line in lines:
        fields = line.split()
        if len(fields) == 3 and fields[1] in ('t', 'T') and fields[2] in names:
            result[fields[2]].add(int(fields[0], 16))
    return result

def resolve(names, syms, records):
    result = {}
    for name in sorted(names):
        addresses = sorted(syms.get(name, ()))
        paths = set(); missing = False
        for addr in addresses:
            frames = records.get(addr, [])
            if len(frames) != 1 or frames[0].get('FunctionName') != name:
                missing = True; continue
            frame = frames[0]
            path = source_path(frame.get('StartFileName') or frame.get('FileName') or '')
            if path: paths.add(path)
            else: missing = True
        groups = {classify(p) for p in paths}
        if not addresses: status, group = 'missing_symbol', 'Unclassified'
        elif len(groups) > 1: status, group = 'ambiguous', 'Ambiguous'
        elif missing or not groups: status, group = 'missing_source', 'Unclassified'
        else: status, group = ('unique' if len(addresses)==1 else 'same_subsystem'), next(iter(groups))
        result[name] = dict(status=status, subsystem=group, paths=sorted(paths), addresses=[hex(a) for a in addresses])
    return result

def atomic(path, text):
    tmp = path.with_name(path.name + '.partial')
    tmp.write_text(text); tmp.replace(path)

def mapping(run, llvm, names, bid):
    cache = run/'analysis'/'subsystem-map.json'
    version = subprocess.check_output([str(llvm/'llvm-symbolizer'), '--version'], text=True)
    key = dict(schema=SCHEMA, build_id=bid, symbolizer=version)
    old = {}
    if cache.exists():
        try:
            data = json.loads(cache.read_text())
            if all(data.get(k)==v for k,v in key.items()): old = data['functions']
        except (ValueError, KeyError, TypeError): pass
    needed = names - old.keys()
    print(f"Subsystem mapping: {len(names)-len(needed)} cached, {len(needed)} to resolve")
    if needed:
        binary = str(run/'vmlinux.unstripped')
        with subprocess.Popen([str(llvm/'llvm-nm'), '--defined-only', binary], stdout=subprocess.PIPE, text=True) as proc:
            syms = symbols(proc.stdout, needed)
            if proc.wait(): raise ValueError('llvm-nm failed')
        addresses = sorted(set().union(*syms.values())) if syms else []
        records = {}
        if addresses:
            output = subprocess.check_output([str(llvm/'llvm-symbolizer'), '--obj='+binary, '--no-inlines', '--no-demangle', '--output-style=JSON'], input=''.join(f'{a:#x}\n' for a in addresses), text=True)
            for line in output.splitlines():
                obj = json.loads(line); addr = int(obj['Address'],16)
                if addr in records: raise ValueError('Duplicate symbolizer address')
                records[addr] = obj['Symbol']
            if set(records) != set(addresses): raise ValueError('Incomplete symbolizer output')
        old.update(resolve(needed, syms, records))
        atomic(cache, json.dumps(dict(key, functions=old), indent=2)+'\n')
    return old

def report(run, label, counts, mapped, bid):
    groups = defaultdict(lambda: [0,0]); statuses = defaultdict(lambda: [0,0]); total = sum(counts.values())
    for name, weight in counts.items():
        entry = mapped[name]
        for bucket, key in ((groups,entry['subsystem']), (statuses,entry['status'])):
            bucket[key][0]+=1; bucket[key][1]+=weight
    rows = [dict(subsystem=k, functions=n, samples=w, share_pct=100*w/total) for k,(n,w) in sorted(groups.items(), key=lambda x:(-x[1][1],x[0]))]
    covered = sum(statuses[k][1] for k in ('unique','same_subsystem'))
    prefix = run/'analysis'/f'subsystems-{label}'
    header = 'Subsystem\tFunctions\tSamples\tShare (%)\n'
    table = ''.join(f"{r['subsystem']}\t{r['functions']}\t{r['samples']}\t{r['share_pct']:.6f}\n" for r in rows)
    atomic(prefix.with_suffix('.tsv'),header+table)
    atomic(prefix.with_suffix('.txt'),f'Profile: {label}\nBuild ID: {bid}\nShares describe relative profile weights. They do not measure CPU time.\nWeighted coverage: {100*covered/total:.6f}%\n'+aligned(('Subsystem','Functions','Profile weight','Share (%)'), [(r['subsystem'],r['functions'],r['samples'],f"{r['share_pct']:.6f}") for r in rows])+'\n'+aligned(('Status','Functions','Profile weight'), [(k,n,w) for k,(n,w) in sorted(statuses.items())]))
    atomic(prefix.with_suffix('.json'),json.dumps(dict(schema=SCHEMA,build_id=bid,profile=label,total_weight=total,coverage_pct=100*covered/total,subsystems=rows,statuses=dict(statuses),functions={n:dict(mapped[n],samples=w) for n,w in counts.items()}),indent=2)+'\n')
    print(f'Subsystems {label}: {100*covered/total:.6f}% weighted coverage')

def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('run',type=Path); parser.add_argument('--llvm-dir',type=Path,required=True); args=parser.parse_args()
    run=args.run.resolve(); labels=[p.stem.removeprefix('profile-stats-') for p in sorted((run/'analysis').glob('profile-stats-*.tsv'))]
    if not labels: raise ValueError('No profile statistics; run profile-stats first')
    profiles={label:load(run,label) for label in labels}
    bid=context(run,labels[0])['build_id']
    notes=subprocess.check_output(['readelf','-n',str(run/'vmlinux.unstripped')],text=True)
    ids=re.findall(r'Build ID: ([0-9a-fA-F]+)',notes)
    if not bid or ids != [bid]: raise ValueError('Missing or mismatching run Build ID')
    mapped=mapping(run,args.llvm_dir/'bin',set().union(*(p.keys() for p in profiles.values())),bid)
    for label,counts in profiles.items(): report(run,label,counts,mapped,bid)

if __name__=='__main__':
    try: main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(f'Subsystem analysis: {exc}')
