#!/usr/bin/env python3
"""Host checks for research/compiler-comparison.md. Never run generated x86 code.

Use trusted local checkouts. The script builds Buildchain's host test tools,
imports Core's port helpers and runs the supplied TinyCC cross-compiler.
Co-authored by Mega-DOS contributors and OpenAI Codex. MIT, see LICENSE.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

# These declarations are scaffolding for a SECOND attempt, never the baseline.
# In particular a void pointer does not implement C23 nullptr_t.
INTS = """#pragma once
typedef signed char int8_t;
typedef short int16_t;
typedef int int32_t;
typedef long int64_t;
typedef unsigned char uint8_t;
typedef unsigned short uint16_t;
typedef unsigned int uint32_t;
typedef unsigned long uint64_t;
typedef long intptr_t;
typedef unsigned long uintptr_t;
#define INT32_MAX 2147483647
#define INT32_MIN (-2147483647-1)
#define INT64_MAX 9223372036854775807L
#define UINT64_MAX 18446744073709551615UL
#define UINT64_C(n) n##UL
"""
COMPAT = """#define bool _Bool
#define true 1
#define false 0
#define static_assert _Static_assert
#define nullptr ((void *)0)
"""


# Small, identical inputs for call evidence and integer register exhaustion.
CYCLE = """long down(long n) {
    if (n < 1) { return 0; }
    return 1 + down(n - 1);
}
long program_main(void) { return down(3); }
"""
PAIR = """struct Pair { unsigned long lo, hi; };
unsigned long take(long a, long b, long c, long d, long e, struct Pair p, unsigned long last) {
    return a + b + c + d + e + p.lo + p.hi * 3 + last * 5;
}
"""


def run(command, data=b''):
    p = subprocess.run(command, input=data, capture_output=True, timeout=30)
    if p.returncode < 0:
        raise RuntimeError(f'{command[0]} terminated by signal {-p.returncode}')
    return p


def record(folder, key, command, data=b'', output=None):
    p = run(command, data)
    path = output or (folder / key)
    if output is None and p.stdout:
        path.write_bytes(p.stdout)
    info = dict(command=list(map(str, command)), status=p.returncode,
                diagnostic=p.stderr.decode(errors='replace').strip())
    if path.is_file():
        info.update(size=path.stat().st_size, sha256=sha256(path.read_bytes()).hexdigest())
    if not p.returncode and not info.get('size'):
        raise ValueError(f'No output from {key}')
    return info


def probe(folder, src, tools, tcc, clang, paths, translate):
    folder.mkdir()
    data = src.read_bytes()
    result = dict(source=str(src), bytes=len(data), sha256=sha256(data).hexdigest())

    def stream(key, tool, source):
        item = record(folder, key, [tools / tool, '131072', '512'], source)
        result[key] = item
        if tool == 'as' and item['status']:
            match = re.match(r'line (\d+),', item['diagnostic'])
            if match and 0 < int(match[1]) <= len(source.splitlines()):
                item['line'] = source.splitlines()[int(match[1])-1].decode().strip()
        return not item['status']

    if stream('cc.s', 'cc', data) and stream('cc.obj', 'as', (folder / 'cc.s').read_bytes()):
        stream('cc.exe', 'ld', (folder / 'cc.obj').read_bytes())

    assisted = ['-I', tools, '-include', tools / 'dialect.h']
    attempts = [('tcc.o', []), ('assisted.o', assisted)]
    if folder.name in ('program', 'frame_pool', 'protection'):
        attempts.append(('aligned.o', [*assisted, '-Dalignas=_Alignas']))
    for key, flags in attempts:
        obj = folder / key
        item = record(folder, key, [*tcc, *paths, *flags, '-c', src, '-o', obj], output=obj)
        result[key] = item
        if not item['status']:
            dump = subprocess.check_output(['xcrun', 'llvm-objdump', '-t', obj], text=True)
            item['undefined'] = sorted(line.split()[-1] for line in dump.splitlines() if '*UND*' in line)
            if folder.name in ('pair', 'cycle') and key == 'tcc.o':
                (folder / 'tcc.dis').write_bytes(subprocess.check_output(['xcrun', 'llvm-objdump', '-dr', obj]))
            header = obj.read_bytes()[:20]
            if header[:6] != b'\x7fELF\x02\x01' or header[16:20] != b'\x01\0\x3e\0':
                raise ValueError('Expected an x86-64 ELF control')
    if folder.name == 'cycle':
        # Allow optimization to erase a source call in a separate control.
        result['optimized.s'] = record(folder, 'optimized.s',
                                      [*clang, '-foptimize-sibling-calls', '-S', src, '-o', '-'])
    if folder.name == 'copy':
        asm = folder / 'tcc.s'
        result['tcc.s'] = record(folder, 'tcc.s', [*tcc, '-S', src, '-o', asm], output=asm)
    item = record(folder, 'clang.s', [*clang, *paths, '-S', src, '-o', '-'])
    result['clang.s'] = item
    if not item['status']:
        raw = (folder / 'clang.s').read_bytes()
        stream('clang.obj', 'as', raw)
        # Diagnostic only. Dropping alignment changes the assembly contract.
        # Do not link, execute or count this as an end-to-end success.
        try:
            text = translate(raw.decode())
        except ValueError as exc:
            result['translation_error'] = str(exc)
        else:
            reduced = ''.join(line for line in text.splitlines(True)
                              if not line.strip().startswith(('.file', '.p2align', '.hidden')))
            (folder / 'diagnostic.s').write_text(reduced)
            stream('diagnostic.obj', 'as', reduced.encode())
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('core', 'buildchain', 'tinycc', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    core, build, tcc, out = (p.resolve() for p in (args.core, args.buildchain, args.tinycc, args.output))
    compiler = tcc / 'build-x64/x86_64-tcc'
    tools = out / 'tools'
    out.mkdir()
    tools.mkdir()
    (tools / 'stdint.h').write_text(INTS)
    (tools / 'dialect.h').write_text(COMPAT)
    sys.path.insert(0, str(core))
    from tools.build.headers import access
    from tools.build.ports import CPUS
    from tools.build.x86_native import coff_source

    report = {'inputs': {}, 'cases': {}}
    for repo in (core, build, tcc):
        revision = subprocess.check_output(['git', '-C', repo, 'rev-parse', 'HEAD'], text=True).strip()
        report['inputs'][str(repo)] = dict(revision=revision, tracked_changes=bool(subprocess.check_output(
            ['git', '-C', repo, 'status', '--porcelain', '--untracked-files=no'])))
    cpu = CPUS['x86_64']
    clang = [*cpu.compiler(), *cpu.flags(), '-Os']
    cross = [compiler, '-nostdlib', '-nostdinc', '-I', tcc / 'include', '-std=c23', '-Werror',
             f'-DMD_STACK_BYTES={cpu.stack}']
    for label, command in [('tcc', [compiler, '-v']), ('clang', [clang[0], '--version'])]:
        p = run(command)
        p.check_returncode()
        report[label] = (p.stdout + p.stderr).decode().strip()
    defs = subprocess.check_output([*cross, '-E', '-dM', '-'], input=b'').decode()
    report['tcc_macros'] = [s for s in defs.splitlines() if s.startswith(('#define __STDC_', '#define __LP64__'))]

    base = build / 'experiments'
    streams = core / 'test/guest/x86_64'
    for unit in ('ccstream/cc.c', 'as/as.c', 'ld/ld.c'):
        subprocess.run([clang[0], '-std=c23', '-O2', '-Wall', '-Wextra', '-Werror',
                        '-iquote', streams, base / unit, base / 'as/host_streams.c',
                        '-o', tools / Path(unit).stem], check=True)
    for name, text in [('cycle.c', CYCLE), ('pair.c', PAIR)]:
        (out / name).write_text(text)
        report['cases'][name[:-2]] = probe(out / name[:-2], out / name, tools, cross, clang, [], coff_source)
    for src in [base / 'cc65/linear.c', base / 'ccstream/copy.c', base / 'ccstream/cc.c',
                base / 'as/as.c', base / 'ld/ld.c', core / 'monitor/run/program.c',
                core / 'microkernel/frame_pool.c', core / 'hal/cpu/x86_64/protection.c',
                core / 'test/guest/x86_64/abi/exchange.c']:
        includes, quotes = access(src, 'x86_64', core) if core in src.parents else ([], [streams])
        paths = [arg for path in includes + quotes for arg in ('-I', path)]
        result = probe(out / src.stem, src, tools, cross, clang, paths, coff_source)
        report['cases'][src.stem] = result
    for name, result in report['cases'].items():
        print(name, ' '.join(f'{k}={v["status"]}' for k, v in result.items() if isinstance(v, dict)))
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
