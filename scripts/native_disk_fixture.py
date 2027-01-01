"""Independent encoder for the 08 D16 byte examples. No reader dependency.

Co-authored by Mega-DOS contributors and OpenAI Codex. MIT, see LICENSE.
"""
from hashlib import sha256
from pathlib import Path
from runpy import run_path
from struct import pack, pack_into
from uuid import UUID
from zlib import crc32


def le(*words):
    return pack("<%dQ" % len(words), *words)


def crc(data):
    # Bit-at-a-time oracle, independent of the reader's table.
    value = 0xffffffff
    for octet in data:
        value ^= octet
        for _ in range(8):
            value = (value >> 1) ^ ((value & 1) * 0x82f63b78)
    return value ^ 0xffffffff


def seal(data, length=4096):
    assert len(data) <= length - 4
    body = data.ljust(length - 4, b"\0")
    return body + pack("<I", crc(body + bytes(4)))


def command():
    # Keep the #23 instruction stream. Grow .rdata so COPY spans three
    # complete file blocks and the second extent is observably different.
    pe = bytearray(run_path(str(Path(__file__).with_name("probe-binary-profile.py")))["image"]())
    for index, size in ((224, 10752), (272, 20480), (504, 10752), (512, 10752)):
        pack_into("<I", pe, index, size)
    pe.extend(bytes(range(256)) * 24)
    pe.extend(b"THIRD-BLOCK\n".ljust(4096, b"!"))
    return bytes(pe)


def gpt(file):
    # 146 MiB. All synthetic GUIDs are test identities only.
    file.truncate(299008 * 512)
    entries = bytearray(16384)
    esp = UUID("c12a7328-f81f-11d2-ba4b-00a0c93ec93b").bytes_le
    for i, name in enumerate(("ESP", "SYSTEM", "CONFIG", "USER", "RESCUE1", "RESCUE2")):
        start = 2048 if not i else 133120 + 32768 * (i-1)
        end = start + (32768 if i else 131072) - 1
        pack_into("<16s16sQQQ72s", entries, i*128, le(0x123, 99) if i else esp,
                  le(i+1, 88), start, end, 0, name.encode("utf-16le"))
    mbr = bytearray(512)
    pack_into("<B3sB3sII", mbr, 446, 0, b"\0\2\0", 0xee, b"\xff"*3, 1, 299007)
    mbr[510:] = b"\x55\xaa"
    file.write(mbr)
    for current, alternate, table in ((1, 299007, 2), (299007, 1, 298975)):
        header = bytearray(pack("<8sIIIIQQQQ16sQIII", b"EFI PART", 65536, 92, 0, 0,
                                current, alternate, 34, 298974, le(77, 88),
                                table, 128, 128, crc32(entries)))
        pack_into("<I", header, 16, crc32(header))
        file.seek(current*512)
        file.write(header)
        file.seek(table*512)
        file.write(entries)


def esp_menu(file):
    # A FAT32 ESP with a real boot configuration file. No firmware or runnable loader.
    def put(sector, data):
        file.seek((2048 + sector)*512)
        file.write(data)

    bpb = bytearray(512)
    pack_into("<3s8sHBHBHHBHHHIIIHHIHH", bpb, 0, b"\xeb\x58\x90", b"MEGADOS ",
              512, 1, 32, 2, 0, 0, 248, 0, 63, 255, 2048, 131072, 1024, 0, 0, 2, 1, 6)
    pack_into("<BBBI11s8s", bpb, 64, 128, 0, 41, 12, b"NO NAME    ", b"FAT32   ")
    bpb[510:] = b"\x55\xaa"
    info = bytearray(512)
    info[:4] = b"RRaA"
    pack_into("<4sII", info, 484, b"rrAa", 0xffffffff, 0xffffffff)
    info[510:] = b"\x55\xaa"
    for sector in (0, 6):
        put(sector, bpb)
        put(sector+1, info)
    for sector in (32, 1056):
        put(sector, pack("<6I", 0x0ffffff8, *([0x0fffffff]*5)))

    def entry(name, cluster, size=0):
        return pack("<11sB14xHI", name.ljust(11), 32 if size else 16, cluster, size)

    # Full identities, including distinct GPT identities for identical rescue images.
    menu = seal(b"MDMENU01" + le(17, 77, 88) +
                b"".join(le(i, 88) for i in (2, 3, 5, 6)) + b"CURRENT\0", 128)
    put(2080, entry(b"EFI", 3))
    put(2081, entry(b".", 3) + entry(b"..", 0) + entry(b"MEGADOS", 4))
    put(2082, entry(b".", 4) + entry(b"..", 3) + entry(b"BOOT    CFG", 5, len(menu)))
    put(2083, menu)


def volume(identity, pe, successor=False, *, stress=False):
    """Produce the chosen pages by construction. Never derive an expectation by reading them."""
    slots = list(range(64, 4096, 128))
    positions = [i for i in range(1, 4095) if i not in slots]
    counts = [0]*4096
    pages = {}
    generation = 2 if successor else 1
    header = pack("<HHIIIQQQ", 1, 512, 0, 512, 4096, 4096, identity, 1)
    vpb = seal(b"MDVOL001" + header + le(*slots), 512)
    pages[0] = pages[4095] = vpb + bytes(3584)

    def node(role, address, records, *, level=0, version=1, number=None, raw=False):
        if raw:
            payload, count = records, len(records)//4
        else:
            payload = b"".join(pack("<HH", len(k), len(v)) + k + v for k, v in records)
            count = len(records)
        number = number or address
        block = seal(pack("<8sQQQHHIII", b"MDNODE01", identity, number, version,
                          role, level, count, 0, len(payload)) + payload)
        copies = 3 if role in (1, 6) else 2
        if role in (6, 7):
            ordinal = 4*(number-1) + version-1
            addresses = [positions[1354*i + ordinal] for i in range(copies)]
        else:
            addresses = [address + i*1360 for i in range(copies)]
        for target in addresses:
            assert target not in pages
            pages[target] = block
            if role not in (6, 7):
                counts[target] += 1
        return (le(number, version) + block[-4:] + pack("<HH", role, copies) +
                le(*addresses).ljust(24, b"\0"))

    def record(size, kind=1, form=0, checks=0, first=0, blocks=0, rev=1):
        return pack("<QQIIQIIQQQ", rev, size, kind, 0, 1, form, checks, first, blocks, 0)

    def inline(data):
        return record(len(data)) + data

    trees = []
    def tree(history, rev, base, files, immutable=False, old_names=None, version=1):
        directory = 900 + history
        objects = [(le(key), obj) for key, name, obj in files]
        objects.append((le(directory), record(0, kind=2)))
        names = sorted((le(directory)+name, le(key)) for key, name, obj in files)
        objref = node(2, base, objects, version=version)
        if old_names:
            nameref = old_names
            counts[102] += 1
            counts[1462] += 1
        else:
            nameref = node(3, base+1, names)
        trees.append((le(history), le(rev) + pack("<IIQ", 0, immutable, directory) +
                      objref + nameref))
        return nameref

    bootstrap = bytes(128)
    receipt = bytes(64)
    tracking = bytes(48)
    if identity == 100:
        # The release identity doesn't depend on where COPY landed.
        checks = []
        locations = list(range(901, 388, -2)) if stress else [700, 701, 930]
        for i, physical in enumerate(locations):
            chunk = pe[4096*i:4096*(i+1)]
            assert len(chunk) == 4096
            pages[physical] = chunk
            counts[physical] = 1
            checks.append((le(i), pack("<I", crc(chunk))))
        if stress:
            # Independent, maximally scattered stream. Both traversals stay
            # live at the eight-level limit while their leaf pages change.
            def deep(role, base, values):
                children = []
                for i in range(3):
                    start = 128*i
                    child = node(role, base+i, values[start:start+128])
                    children.append((le(start), child))
                for level in range(1, 8):
                    result = node(role, base+2+level, children, level=level)
                    children = [(le(0), result)]
                return result
            runs = deep(4, 120, [(le(i), le(1, b)) for i, b in enumerate(locations)])
            sums = deep(5, 130, checks)
        else:
            left = node(4, 106, [(le(0), le(2, 700))])
            right = node(4, 107, [(le(2), le(1, 930))])
            runs = node(4, 105, [(le(0), left), (le(2), right)], level=1)
            sums = node(5, 108, checks)
        executable = record(len(pe), form=2, checks=2) + runs + sums
        manifest = b"MDMANI01" + le(1, 0x8664, len(pe)) + sha256(pe).digest()
        binding = b"MDBIND01" + le(17, 100, 1, 21, 1, 11, 1)
        policy = b"MDINST01" + le(17, 1, 3, 55, 100, 200, 11, 1, 2, 1, 21, 1, 10, 1)
        tree(11, 1, 101, [(1, b"POLICY", inline(policy)), (2, b"BINDINGS", inline(binding))])
        tree(21, 1, 103, [(10, b"MANIFEST", inline(manifest)),
                          (11, b"COPY.EXE", executable)], True)
        bootstrap = le(11, 1, 1, 1) + bytes(96)
    elif identity == 200:
        boot = b"MDBOOT01" + le(17, 39, 1, 21, 7, 0, 0, 0, 40)
        tree(7, 101, 101, [(1, b"SETTINGS", inline(b"PRINTER=LOCAL"))])
        tree(12, 1, 103, [(2, b"BOOT", inline(boot))])
        bootstrap = le(12, 1, 2, 1) + bytes(96)
    elif identity == 300:
        def user(revision, block, data):
            pages[block] = data.ljust(4096, b"\0")
            counts[block] = 1
            return (42, b"HELLO.C", record(len(data), form=1, checks=1, first=block,
                                           blocks=1, rev=revision) +
                    pack("<I", crc(pages[block])))

        names = tree(31, 7, 101, [user(7, 701, b"int x = 7;\n")])
        tracking = le(41, 31, 42, 7, 2, 1)
        if successor:
            # Earlier catalog and its outgoing references remain held by generation 1.
            node(1, 100, trees)
            trees.clear()
            tree(31, 8, 116, [user(8, 930, b"int x = 8;\n")], old_names=names, version=2)
            receipt = le(41, 300, 31, 42, 7, 8, 2, 1)
    else:
        assert identity == 400
        tree(41, 1, 101, [(1, b"RECOVERY", inline(b"MDRESC01" + le(55, 31)))], True)
        bootstrap = le(41, 1, 1, 1) + bytes(96)
    catalog = node(1, 115 if successor else 100, trees, version=generation)
    leaves = []
    for i in range(5):
        start = 1008*i
        rows = counts[start:start+1008]
        dirty = successor and i in (0, 1, 2)
        child = node(7, None, pack("<%dI" % len(rows), *rows), raw=True,
                     number=i+2, version=2 if dirty else 1)
        leaves.append((le(start), child))
    allocation = node(6, None, leaves, number=1, version=generation)
    prefix = b"MDROOT01" + pack("<HH", 1, 4096) + header[4:]
    root = seal(prefix + le(generation, 2048, 64) + catalog + allocation +
                bootstrap + receipt + tracking)
    for index in range(generation, 32, 8):
        assert slots[index] not in pages
        pages[slots[index]] = root
    assert all(len(p) == 4096 for p in pages.values())
    return pages


def disk(path, pe):
    with path.open("xb") as file:
        gpt(file)
        esp_menu(file)
        for j, volume_id in enumerate((100, 200, 300, 400, 400)):
            for i, data in volume(volume_id, pe).items():
                file.seek((133120 + 32768*j)*512 + i*4096)
                file.write(data)
