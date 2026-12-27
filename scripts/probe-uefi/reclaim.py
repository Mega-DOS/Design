#!/usr/bin/env python3
"""scripts/probe-uefi/reclaim.py | Overwrite former boot services pages on Q35.

Build only in a temporary directory. Use the in-tree headless QEMU fixture
with private flash and disk copies. See research/uefi-reclamation.md.
Co-authored by Mega-DOS contributors and OpenAI Codex. See scripts/LICENSE.
"""
import argparse
from array import array
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path
import subprocess
import sys
from tempfile import TemporaryDirectory

REV = 'd3f615db45204d9ce532de24ea6b294a55e331d7'


def prepare(root, core):
    # Compile a disposable copy from a known commit. The normal monitor
    # and its firmware templates never receive the instrumented image.
    tree = subprocess.check_output(['git', '-C', core, 'archive', REV])
    subprocess.run(['tar', '-xf', '-'], cwd=root, input=tree, check=True)
    (root / '.build').mkdir()
    zig = core / '.build/tools/ziglang/zig'
    if zig.is_file():
        (root / '.build/tools/ziglang').mkdir(parents=True)
        (root / '.build/tools/ziglang/zig').symlink_to(zig)
    source = root / 'hal/cpu/x86_64/protection.c'
    c = source.read_text()
    start = 'void protect_image('
    point = 'if (!cpu_root_active(state->cr3)) stop("kernel translation");'
    assert c.count(start) == c.count(point) == 1
    probe = Path(__file__).with_name('reclaim.inc').read_text()
    c = c.replace(start, probe + '\n\n' + start)
    source.write_text(c.replace(point, point + '\n    probe_boot_pages(boot, state);'))
    subprocess.run(['make', 'build'], check=True, cwd=root)


def verify_pages(port, memory_map, scratch):
    # QMP reads physical addresses, independently of the kernel page tables.
    # Restrict even a faulty guest's requests to the disposable guest's RAM.
    totals = {3: 0, 4: 0}
    skipped = 0
    descriptors = memory_map[:-3].split('\r\n')[4:]
    for row in descriptors:
        kind, base, pages, attr = (int(w, 16) for w in row.split())
        if kind not in totals or attr != 15:
            continue
        end = base + pages * 4096
        assert 0 <= base < end <= 128 << 20 and not (base % 4096)
        low = min(end, max(base, 1 << 20))
        skipped += (low - base) // 4096
        if low == end:
            continue
        port.execute('pmemsave', val=low, size=end-low, filename=str(scratch))
        pattern = 0xa5c37e4b00000000
        expected = array('Q', range(pattern+low, pattern+end, 8))
        if sys.byteorder != 'little':
            expected.byteswap()
        assert scratch.read_bytes() == expected.tobytes(), hex(low)
        totals[kind] += (end - low) // 4096
    assert min(totals.values()) > 0
    return totals[3], totals[4], skipped


def exercise(root, core, alternate):
    sys.path.insert(0, str(root))
    from tools.qemu import q35
    from test.q35.monitor.check_screen import video_bytes
    from test.q35.startup.check_guest import banner, check_status
    from test.q35.storage.check_storage import check_read
    out = root / '.build/x86_64-q35'
    efi = (out / 'monitor.efi').read_bytes()
    disk = q35.disk_image(efi)
    print('Instrumented image', sha256(efi).hexdigest())
    recount = run_path(str(Path(__file__).resolve().parents[1] / 'model-workstation.py'))['recount']
    manifest = json.loads((root / 'tools/qemu/ovmf.json').read_text())
    for name, firmware in [('q35', core / '.build/firmware'), ('q35-utm', alternate)]:
        engine = q35.resolve('x86_64', out, code=firmware / 'edk2-x86_64-code.fd',
                             variables=firmware / 'edk2-i386-vars.fd')
        for key, path in [('code', engine.code), ('vars', engine.variables)]:
            assert sha256(path.read_bytes()).hexdigest() == manifest[name][key + '_sha256']
        print(subprocess.check_output([engine.qemu, '--version'], text=True).splitlines()[0])
        for display, extra in [('serial', ()), ('VGA', q35.STANDARD_VGA)]:
            with q35.guest(*engine, disk, extra=extra) as port:
                ready = banner(port)
                status = port.line(b'status').decode()
                check_status(port, ready, status, video_bytes(port) if extra else None)
                memory_map = port.line(b'map').decode()
                header = status.splitlines()[0].split()
                pages = dict(zip(('conventional', 'image', 'retained'), map(int, header[5::2])))
                free, size, retained, candidates, _ = recount({'pages': pages, 'map': memory_map})
                check_read(port, disk)
                assert port.line(b'map').decode() == memory_map
                code, data, low = verify_pages(port, memory_map, root / 'extent.bin')
                assert code + data + low == candidates
                print(name, display, 'free before', free, 'image', size, 'retained', retained,
                      'code', code, 'data', data, 'low skipped', low, 'verified', code + data,
                      'still retained', retained - code - data, flush=True)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O to enable checks')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core', type=Path, default=Path('../MD-Core'))
    parser.add_argument('--alternate', type=Path,
                        default=Path('/Applications/UTM.app/Contents/Resources/qemu'))
    args = parser.parse_args()
    with TemporaryDirectory(prefix='md-reclaim-') as tmp:
        prepare(Path(tmp), args.core.resolve())
        exercise(Path(tmp), args.core.resolve(), args.alternate.resolve())
