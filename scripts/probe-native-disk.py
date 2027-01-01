"""08 D16 conformance walk. Run python3 -B scripts/probe-native-disk.py.

Read-only byte consumer, independent of the disk builder. The test harness
supplies firmware observations, failure injection and a simulated write queue.
This does not run firmware, drivers or guest code.

Co-authored by Mega-DOS contributors and OpenAI Codex. MIT, see LICENSE.
"""
from argparse import ArgumentParser
from hashlib import file_digest, sha256
from itertools import combinations
from pathlib import Path
from struct import pack_into, unpack_from
from tempfile import TemporaryDirectory
from zlib import crc32


class Refusal(Exception):
    pass


def require(condition, why):
    if not condition:
        raise Refusal(why)


def number(data, pos, width=8):
    require(0 <= pos <= len(data)-width, "short field")
    return int.from_bytes(data[pos:pos+width], "little")


def words(data, start, count):
    return tuple(number(data, start+i*8) for i in range(count))


def crc_entry(n):
    for _ in range(8):
        n = (0x82f63b78 if n & 1 else 0) ^ (n >> 1)
    return n


TABLE = tuple(map(crc_entry, range(256)))


def digest(data):
    n = 0xffffffff
    for value in data:
        n = TABLE[(value ^ n) & 255] ^ (n >> 8)
    return n ^ 0xffffffff


def checked(data):
    return len(data) >= 4 and number(data, len(data)-4, 4) == digest(data[:-4]+bytes(4))


def slots(count):
    return tuple((2*i+1)*count//64 for i in range(32))


def sectors(file, lba, n=1):
    file.seek(lba*512)
    data = file.read(n*512)
    require(len(data) == 512*n, "short disk")
    return data


def platform(file):
    """Independently inspect the fixed GPT and UEFI short-name fixture."""
    require(file.seek(0, 2) == 299008*512, "disk length")
    require(sectors(file, 0)[510:] == b"\x55\xaa", "MBR")
    partitions = []
    for here, other, array in ((1, 299007, 2), (299007, 1, 298975)):
        h = sectors(file, here)
        require(h[:8] == b"EFI PART" and number(h, 12, 4) == 92 and
                crc32(h[:16]+bytes(4)+h[20:92]) == number(h, 16, 4), "GPT checksum")
        require(words(h, 24, 7) == (here, other, 34, 298974, 77, 88, array) and
                number(h, 80) == 128 + (128 << 32), "GPT geometry")
        # Stream the table, even though the fixture only has six used entries.
        crc, entries = 0, []
        for i in range(32):
            piece = sectors(file, array+i)
            crc = crc32(piece, crc)
            for j in range(0, 512, 128):
                e = piece[j:j+128]
                if any(e):
                    entries.append(e)
                    require(len(entries) <= 6, "unexpected partition")
        require(crc == number(h, 88, 4), "GPT array")
        if partitions:
            require(partitions == entries, "GPT disagreement")
        partitions = entries
    require(len(partitions) == 6, "partitions")
    for i, e in enumerate(partitions):
        first = 133120 + (i-1)*32768 if i else 2048
        last = first + (32767 if i else 131071)
        require(words(e, 16, 4) == (i+1, 88, first, last), "partition identity")
        if i:
            require(words(e, 0, 2) == (0x123, 99), "native fixture type")
        else:
            require(e[:16].hex() == "28732ac11ff8d211ba4b00a0c93ec93b", "ESP type")
    return {i+1: number(e, 32) for i, e in enumerate(partitions)}


def menu(file, esp):
    b = sectors(file, esp)
    require(unpack_from("<HBHB", b, 11) == (512, 1, 32, 2) and
            words(b, 32, 1) == (131072+(1024 << 32),), "FAT geometry")
    f = sectors(file, esp+32)
    require(f == sectors(file, esp+1056), "FAT agreement")
    cluster = number(b, 44, 4)
    for item in (b"EFI        ", b"MEGADOS    ", b"BOOT    CFG"):
        require(2 <= cluster <= 4 and number(f, 4*cluster, 4) >= 0xffffff8, "ESP chain")
        directory = sectors(file, esp+2078+cluster)
        hits = [i for i in range(0, 512, 32) if directory[i:i+11] == item]
        require(len(hits) == 1, "menu path")
        cluster = number(directory, hits[0]+26, 2)
    require(cluster == 5 and number(directory, hits[0]+28, 4) == 128 and
            number(f, 20, 4) >= 0xffffff8, "menu size")
    data = sectors(file, esp+2078+cluster)[:128]
    require(checked(data) and data[:8] == b"MDMENU01" and
            words(data, 8, 11) == (17, 77, 88, 2, 88, 3, 88, 5, 88, 6, 88)
            and data[96:104] == b"CURRENT\0", "menu binding")


class Medium:
    """The block provider. Faults and observations are outside reader workspace."""
    def __init__(self, path, changes=None):
        self.path, self.changes = path, changes or {}
        self.reads = []
        with path.open("rb") as file:
            self.base = platform(file)

    def read(self, part, index):
        require(part in range(2, 7) and 0 <= index < 4096, "partition bounds")
        self.reads.append((part, index))
        if (part, index) in self.changes:
            return self.changes[part, index]
        if (part, None) in self.changes:
            return None
        with self.path.open("rb") as file:
            return sectors(file, self.base[part]+index*8, 8)


class Arena:
    """Model the native buffers in 4 KiB units. No claim about Python heap use."""
    def __init__(self, capacity=65536):
        # Three discovery pages, two metadata replicas, data, three saved
        # records, two path stacks, three pages of scalars/CRC/transfer.
        self.peak = (3 + 2 + 1 + 3 + 2 + 3)*4096
        require(self.peak <= min(capacity, 65536), "workspace")
        self.depth = self.live = self.most = 0
        self.stacks = {role: bytearray(4096) for role in (4, 5)}

    def push(self, role, depth, edge, lo, hi):
        require(1 <= depth <= 8 and len(edge) == 48, "path limit")
        offset = 512*(depth-1)
        pack_into("<48sQQ", self.stacks[role], offset, edge, lo, hi)
        self.live += 1
        self.most = max(self.most, self.live)
        require(self.live <= 16, "combined path limit")
        return offset

    def pop(self):
        self.live -= 1


class Volume:
    def __init__(self, dev, part, incarnation, arena):
        self.dev, self.part, self.incarnation, self.arena = dev, part, incarnation, arena
        self.degraded = False
        self.read = lambda i: self.dev.read(self.part, i)
        self.locations = slots(4096)
        self.discover()
        self.allocator = set()
        # Independently calculate the addresses skipping all ring and VPB reservations.
        for r in range(3):
            for j in range(24 if r < 2 else 4):
                self.allocator.add(self.fixed(r, j))

    def fixed(self, replica, j):
        index = 1 + replica*((4096-34)//3) + j
        for reserved in self.locations:
            if reserved <= index:
                index += 1
        return index

    def allowed(self, index):
        return (0 < index < 4095 and index not in self.allocator
                and index not in self.locations)

    def header(self, data, vpb):
        require(data[:8] == (b"MDVOL001" if vpb else b"MDROOT01")
                and number(data, 8, 2) == 1 and number(data, 40) == 1,
                "unsupported layout")
        require(number(data, 12, 4) == 0, "volume feature")
        require(number(data, 10, 2) == (512 if vpb else 4096)
                and number(data, 16, 4) == 512 and number(data, 20, 4) == 4096
                and words(data, 24, 2) == (4096, self.incarnation), "volume binding")

    def discover(self):
        for index in (0, 4095):
            data = self.read(index)
            if data is None or not checked(data[:512]):
                self.degraded = True
                continue
            self.header(data, True)
            require(words(data, 48, 32) == self.locations, "VPB placement")
        self.root = None
        self.generation = 0
        for i, location in enumerate(self.locations):
            data = self.read(location)
            if data is None or not checked(data):
                continue
            self.header(data, False)
            g = number(data, 48)
            require(g > 0 and g % 8 == i % 8, "checkpoint placement")
            if g > self.generation:
                self.generation, self.root = g, data
        require(self.root is not None, "no checkpoint")
        # Revisit only the selected, predecessor and successor positions. An
        # invalid newer write can hide a successor even with four good old copies.
        for generation in (self.generation, self.generation-1, self.generation+1):
            if generation == 0:
                continue
            previous = None
            for ring in range(4):
                p = self.read(self.locations[8*ring + generation%8])
                if generation > self.generation:
                    expected = generation-8
                    if expected <= 0:
                        require(p == bytes(4096), "uncertain successor")
                    else:
                        require(p is not None and checked(p) and number(p, 48) == expected,
                                "uncertain successor")
                elif p is None or not checked(p) or number(p, 48) != generation:
                    self.degraded = True
                else:
                    require(previous is None or p == previous, "checkpoint conflict")
                    previous = p
            if generation < self.generation:
                require(previous is not None, "lost predecessor")
            if generation == self.generation:
                require(previous == self.root, "unstable checkpoint")
        self.stamp = (self.part, self.incarnation, self.generation, number(self.root, 4092, 4))

    def node(self, ref, role, expected_level=None):
        require(len(ref) == 48 and number(ref, 20, 2) == role, "reference role")
        copies = 3 if role in (1, 6) else 2
        indexes = words(ref, 24, 3)
        require(number(ref, 22, 2) == copies and (copies == 3 or indexes[2] == 0)
                and len(set(indexes[:copies])) == copies, "replicas")
        which, version = words(ref, 0, 2)
        require(which and 0 < version <= self.generation, "version")
        if role in (6, 7):
            require((which == 1 if role == 6 else 2 <= which <= 6), "allocator id")
            require(len({(b-self.fixed(r, (which-1)*4)) for r, b in
                         enumerate(indexes[:copies])}) == 1, "bank disagreement")
        found = None
        for replica, index in enumerate(indexes[:copies]):
            if role in (6, 7):
                require(index in [self.fixed(replica, (which-1)*4+b) for b in range(4)],
                        "bank")
            else:
                require(self.allowed(index), "metadata address")
            p = self.read(index)
            if (p is None or not checked(p) or p[:8] != b"MDNODE01"
                    or words(p, 8, 3) != (self.incarnation, which, version)
                    or number(p, 32, 2) != role):
                self.degraded = True
                continue
            require(p[-4:] == ref[16:20] and (found is None or found == p),
                    "metadata conflict")
            found = p
        require(found is not None, "lost metadata")
        level, count, flags, used = unpack_from("<HIII", found, 34)
        require(not flags, "node feature")
        require(level < 8 and (expected_level is None or expected_level == level)
                and count and used <= 4044 and not any(found[48+used:-4]), "node bounds")
        return found, level, count, used

    def rows(self, p, role, count, used):
        at, last = 48, None
        for _ in range(count):
            require(at+4 <= 48+used, "record header")
            kn, vn = unpack_from("<HH", p, at)
            at += 4
            require(at+kn+vn <= 48+used and (kn > 8 if role == 3 else kn == 8),
                    "record bounds")
            key = (number(p, at), p[at+8:at+kn]) if role == 3 else number(p, at)
            require(last is None or last < key, "unordered keys")
            last = key
            at += kn
            yield key, p[at:at+vn]
            at += vn
        require(at == 48+used, "record end")

    def lookup(self, ref, role, key):
        # Retain only a child reference and key interval across each descent.
        low = high = expected = None
        for depth in range(1, 9):
            self.arena.depth = max(depth, self.arena.depth)
            page, level, count, used = self.node(ref, role, expected)
            chosen, successor = None, high
            for i, (k, v) in enumerate(self.rows(page, role, count, used)):
                require((low is None or k >= low) and (high is None or k < high)
                        and (i or low is None or k == low), "key interval")
                if k <= key:
                    chosen = k, v
                elif successor is None or k < successor:
                    successor = k
            require(chosen is not None, "absent key")
            low, ref = chosen
            high = successor
            if not level:
                require(low == key, "absent key")
                return ref
            expected = level-1
        raise Refusal("depth")

    def sequence(self, ref, role, blocks):
        # Keep one reference and ordinal per level. Reread a parent on return.
        # Limit both separator keys and progress by logical length.
        def walk(edge, begin, end, expected, depth):
            require(depth <= 8 and begin < end, "descent")
            self.arena.depth = max(depth, self.arena.depth)
            offset = self.arena.push(role, depth, edge, begin, end)
            try:
                yield from descend(offset, expected, depth)
            finally:
                self.arena.pop()

        def descend(offset, expected, depth):
            ordinal = 0
            while True:
                edge, begin, end = unpack_from("<48sQQ", self.arena.stacks[role], offset)
                pg, level, count, used = self.node(edge, role, expected)
                require(count <= end-begin, "progress")
                if not level:
                    for j, (key, value) in enumerate(self.rows(pg, role, count, used)):
                        require(begin <= key < end and (j or key == begin), "leaf fence")
                        yield key, value
                    return
                child = None
                upper = end
                for j, (key, value) in enumerate(self.rows(pg, role, count, used)):
                    require(begin <= key < end and (j or key == begin), "child fence")
                    if j == ordinal:
                        child, lower = value, key
                    if j == ordinal+1:
                        upper = key
                del pg
                yield from walk(child, lower, upper, level-1, depth+1)
                ordinal += 1
                if ordinal == count:
                    return
        return walk(ref, 0, blocks, None, 1)

    def tree(self, history, revision=None):
        record = self.lookup(self.root[72:120], 1, history)
        require(len(record) == 120 and (revision is None or number(record, 0) == revision),
                "tree identity")
        require(not number(record, 8, 4) and number(record, 12, 4) <= 1, "tree feature")
        return record

    def path(self, history, name):
        t = self.tree(history)
        identity = self.lookup(t[72:], 3, (number(t, 16), name))
        require(len(identity) == 8, "directory value")
        return history, number(t, 0), number(identity, 0)

    def file_record(self, history, revision, obj, version, *, immutable=False):
        t = self.tree(history, revision)
        require(not immutable or number(t, 12, 4) == 1, "mutable history")
        record = self.lookup(t[24:72], 2, obj)
        require(len(record) >= 64 and number(record, 0) == version
                and number(record, 16, 4) == 1 and number(record, 24) == 1, "object binding")
        require(not number(record, 20, 4), "object feature")
        return record

    @staticmethod
    def inline(record):
        require(not any(record[32:64]) and len(record)-64 == number(record, 8), "inline length")
        return record[64:]

    def control(self, *ident, immutable=False):
        # Only the replicated object leaf protects these bytes in the initial subset.
        record = self.file_record(*ident, immutable=immutable)
        require(number(record, 32, 4) == 0, "external control record")
        return self.inline(record)

    def stream(self, history, revision, obj, version):
        record = self.file_record(history, revision, obj, version)
        size = number(record, 8)
        form, checks, start, count, reserved = unpack_from("<IIQQQ", record, 32)
        require(not reserved, "reserved")
        if form == 0:
            yield self.inline(record)
            return
        body = record[64:]
        blocks = (size+4095)//4096
        require(0 < blocks <= 4096 and form in (1, 2) and checks in (1, 2),
                "stream limits")
        if form == 1:
            runs = [(0, count.to_bytes(8, "little")+start.to_bytes(8, "little"))]
        else:
            require(not (count or start), "mixed runs")
            runs = self.sequence(body[:48], 4, blocks)
            body = body[48:]
        require(len(body) == (4*blocks if checks == 1 else 48), "checksum length")
        sums = (self.sequence(body, 5, blocks) if checks == 2 else
                ((i, body[4*i:4*i+4]) for i in range(blocks)))
        position = 0
        for key, val in runs:
            require(key == position and len(val) == 16, "extent coverage")
            length, physical = words(val, 0, 2)
            require(0 < length <= blocks-position and physical + length <= 4096, "extent range")
            for addr in range(physical, physical+length):
                require(self.allowed(addr), "data address")
                item, crc = next(sums, (None, None))
                require(item == position and len(crc) == 4, "checksum index")
                data = self.read(addr)
                require(data is not None and digest(data) == number(crc, 0, 4), "data integrity")
                valid = min(size-position*4096, 4096)
                require(not any(data[valid:]), "tail")
                position += 1
                yield data[:valid]
        require(position == blocks and next(sums, None) is None, "extent end")

    def small(self, *ident):
        pieces = self.stream(*ident)
        result = next(pieces)
        require(next(pieces, None) is None, "record limit")
        return result

    def bootstrap(self, *, immutable=False):
        return self.control(*words(self.root, 168, 4), immutable=immutable)


def acceptance(device, arena, role, expected, require_trial=False):
    with device.path.open("rb") as f:
        menu(f, device.base[1])
    system = Volume(device, 2, 100, arena)
    policy = system.bootstrap()
    require(len(policy) == 120 and policy[:8] == b"MDINST01"
            and words(policy, 8, 6) == (17, 1, 3, 55, 100, 200), "installation")
    config = Volume(device, 3, 200, arena)
    boot = config.bootstrap()
    require(len(boot) == 80 and boot[:8] == b"MDBOOT01"
            and words(boot, 8, 9) == (17, 39, 1, 21, 7, 0, 0, 0, 40), "acceptance")
    config.tree(7)  # Existence and branch identity. No settings database read.
    require(number(system.tree(21, 1), 12, 4) == 1, "mutable system")
    binding = system.control(*words(policy, 56, 4))
    manifest = system.control(*words(policy, 88, 4), immutable=True)
    require(len(binding) == len(manifest) == 64 and binding[:8] == b"MDBIND01"
            and words(binding, 8, 3) == (17, 100, 1)
            and words(binding, 32, 2) == (21, 1), "table")
    require(manifest[:8] == b"MDMANI01" and words(manifest, 8, 3) == (1, 0x8664, 12288)
            and manifest[32:] == expected, "authorized manifest")
    ref = words(binding, 32, 4)
    # COPY is the command reader probe. The ordinary boot walk stops before it.
    if role != "boot":
        if role != "loader":
            require(system.path(21, b"COPY.EXE") == ref[:3], "namespace")
        h = sha256()
        length = 0
        for part in system.stream(*ref):
            length += len(part)
            h.update(part)
        require(length == 12288 and h.digest() == expected, "command bytes")
    degraded = system.degraded or config.degraded
    require(not (require_trial and degraded), "trial redundancy")
    return (system.stamp, config.stamp), degraded


def match(first, second):
    require(first[0] == second[0], "handoff mismatch")


def recover(device, arena):
    for part in (5, 6):
        try:
            recovery = Volume(device, part, 400, arena)
            # Expected bytes supplied by the harness as independent trust input.
            record = recovery.bootstrap(immutable=True)
            if record == b"MDRESC01"+bytes([55])+bytes(7)+bytes([31])+bytes(7):
                return part
        except Refusal:
            pass
    raise Refusal("no independent recovery")


def user(device, rescue=None):
    """Fresh native inspection, including an independent direct-edge count."""
    v = Volume(device, 4, 300, Arena())
    g = v.generation
    require(g in (1, 2) and words(v.root, 56, 2) == (2048, 64), "counters")
    require(words(v.root, 360, 6) == (41, 31, 42, 7, 2, 1), "attempt")
    if rescue is not None:
        # In the separate rescue case, current permission and an independently
        # verified ownership claim arrive from outside the damaged allocator.
        require(rescue == (v.part, v.incarnation, 31, 7, 42, 7, 701) and g == 1,
                "recovery authority")
        record = v.lookup(v.tree(31, 7)[24:72], 2, 42)
        require(len(record) == 68 and words(record, 40, 2) == (701, 1)
                and number(record, 32, 4) == 1, "recovery extent")
    require(v.path(31, b"HELLO.C") == (31, 6+g, 42), "name binding")
    payload = v.small(31, 6+g, 42, 6+g)
    if rescue is not None:
        return v.stamp, payload
    require(words(v.root, 296, 8) == ((0,)*8 if g == 1 else (41, 300, 31, 42, 7, 8, 2, 1)),
            "receipt")
    expected = {b: 1 for b in (100, 1460, 2820, 101, 1461, 701)}
    expected[102] = expected[1462] = g  # Shared names. Only one edge per logical parent.
    if g == 2:
        expected.update({b: 1 for b in (115, 1475, 2835, 116, 1476, 930)})
    for start in range(0, 4096, 1008):
        edge = v.lookup(v.root[120:168], 6, start)
        page, level, size, used = v.node(edge, 7)
        require(number(edge, 0) == 2+start//1008 and not level and
                size == min(4096-start, 1008) and used == size*4, "allocator range")
        for j in range(size):
            require(number(page, 48+j*4, 4) == expected.get(start+j, 0), "direct count")
    return g, payload, v.degraded


def refuse(why, function, *args):
    try:
        function(*args)
    except Refusal as error:
        if str(error) != why:
            raise
        return
    raise AssertionError("unexpected success: "+why)


def edit(data, offset, value, width=8):
    out = bytearray(data)
    out[offset:offset+width] = value.to_bytes(width, "little")
    out[-4:] = bytes(4)
    out[-4:] = digest(out).to_bytes(4, "little")
    return bytes(out)


def change_chain(base, chain, offset, value, width=8, *, part=2):
    """Propagate every affected CRC to all parents and replicas on the test path."""
    result = {}
    for indexes, parent_offset in chain:
        page = edit(base.read(part, indexes[0]), offset, value, width)
        result.update({(part, i): page for i in indexes})
        offset, value, width = parent_offset, number(page, 4092, 4), 4
    return result


def check_boot(path, command_hash):
    arena = Arena()
    dev = Medium(path)
    def walk(faults, role="loader", trial=False):
        return acceptance(Medium(path, faults), arena, role, command_hash, trial)

    normal = acceptance(dev, arena, "boot", command_hash)
    assert not any(part == 4 or (part == 2 and block in (104, 1464, 700, 701, 930))
                   or (part == 3 and block in (101, 1461)) for part, block in dev.reads)
    assert not normal[1]
    for role in ("builder", "loader", "native"):
        target = Medium(path)
        assert acceptance(target, arena, role, command_hash) == normal
        assert [b for p, b in target.reads if p == 2 and b in (700, 701, 930)] == [700, 701, 930]
        assert ((2, 104) in target.reads) == (role != "loader")
        print(role, normal[0], "COPY.EXE 12288 bytes", command_hash.hex())
    assert arena.depth == 2
    refuse("workspace", Arena, arena.peak-1)
    print("modeled filesystem work", arena.peak, "/ 65536 bytes, actual path depth", arena.depth)

    bad = {(2, 106): None}
    degraded = walk(bad)
    assert degraded == (normal[0], True)
    for end in ("builder", "native"):
        assert walk(bad, end) == degraded
        refuse("no checkpoint", walk, {(3, None): None}, end)
    match(degraded, walk({(2, 1466): None}, "native"))
    refuse("trial redundancy", walk, bad, "loader", True)
    refuse("lost metadata", walk, {**bad, (2, 1466): None})
    assert walk({(3, 101): None, (3, 1461): None}) == normal
    unavailable = {(3, None): None}
    refuse("no checkpoint", walk, unavailable)
    assert recover(Medium(path, unavailable), arena) == 5
    assert recover(Medium(path, {**unavailable, (5, None): None}), arena) == 6
    refuse("no independent recovery", recover,
           Medium(path, {**unavailable, (5, 101): None, (5, 1461): None,
                         (6, 100): None, (6, 1460): None, (6, 2820): None}), arena)
    assert walk({(4, None): None}) == normal
    refuse("no independent recovery", recover,
           Medium(path, {(5, None): None, (6, None): None}), arena)
    print("PASS one damaged leaf, degraded trial refusal, separate CONFIG failures, independent recovery")

    targets = (192, 1216, 2240, 3264)
    empty = {(2, 0): None, (2, 4095): None}
    for survivor in targets:
        lost = {**empty, **{(2, i): None for i in targets if i != survivor}}
        assert walk(lost) == (normal[0], True)
    cp = dev.read(2, 192)
    refuse("no checkpoint", walk, {(2, i): None for i in targets})
    refuse("uncertain successor", walk, {(2, 320): None})
    refuse("checkpoint conflict", walk, {(2, 192): edit(cp, 56, 2049)})
    refuse("volume feature", walk, {(2, 192): edit(cp, 12, 2, 4)})
    refuse("unsupported layout", walk, {(2, 192): edit(cp, 8, 2, 2)})
    refuse("volume binding", walk, {(2, 192): edit(cp, 32, 101)})
    refuse("checkpoint placement", walk, {(2, 192): edit(cp, 48, 2)})
    refuse("data integrity", walk, {(2, 930): dev.read(2, 701)})
    refuse("metadata conflict", walk, {(2, 106): edit(dev.read(2, 106), 68, 701)})
    newer = walk({(2, i): edit(cp, 48, 2) for i in (320, 1344, 2368, 3392)}, "native")
    refuse("handoff mismatch", match, normal, newer)
    policy_cases(normal[0], newer[0])
    print("PASS all four sole survivors without VPBs, ambiguity, features, stale and competing roots")

    # Independent offsets in this disk, including malicious but checksum-valid substitutions.
    # A catalog record is 132 bytes. COPY follows the 64-byte manifest.
    root = [((100, 1460, 2820), 88), (targets, None)]
    objects = [((103, 1463), 232)] + root
    first = [((101, 1461), 100)] + root
    # Reject both external forms at the tag, before interpreting any stream fields.
    for form in (1, 2):
        for part, chain, tag in ((2, first, 92), (2, first, 288), (2, objects, 92),
                                 (3, objects, 92)):
            fault = change_chain(dev, chain, tag, form, 4, part=part)
            refuse("external control record", walk, fault, "boot", True)
        fault = change_chain(dev, first, 92, form, 4, part=5)
        assert recover(Medium(path, fault), arena) == 6
        fault.update(change_chain(dev, first, 92, form, 4, part=6))
        refuse("no independent recovery", recover, Medium(path, fault), arena)
    mutable = change_chain(dev, root, 72, 0, 4, part=5)
    fallback = Medium(path, mutable)
    assert recover(fallback, arena) == 6
    assert (6, 101) in fallback.reads and not {(5, 101), (5, 1461)}.intersection(fallback.reads)
    mutable.update(change_chain(dev, root, 72, 0, 4, part=6))
    refuse("no independent recovery", recover, Medium(path, mutable), arena)
    print("PASS inline-only controls, mutable recovery skipped, neither eligible refused")
    # COPY at 188, key 192, value 200, extent reference 264, checksums 312.
    runs = [((105, 1465), 280)] + objects
    last = [((107, 1467), 136)] + runs
    changes = [
        ("installation", first, 140, 0, 8),
        ("tree feature", root, 200, 1, 4),
        ("object feature", objects, 220, 1, 4),
        ("object binding", objects, 200, 2, 8),
        ("node feature", runs, 40, 1, 4),
        ("replicas", runs, 92, 106, 8),
        ("metadata address", runs, 84, 192, 8),
        ("leaf fence", last, 52, 1, 8),
        ("extent range", last, 60, 2, 8),
        ("extent range", last, 68, 4096, 8),
        ("data address", last, 68, 0, 8),
        ("node bounds", last, 34, 1, 2),
        ("data integrity", last, 68, 700, 8),
    ]
    for why, chain, offset, value, width in changes:
        refuse(why, walk, change_chain(dev, chain, offset, value, width))
    unrelated = change_chain(dev, [((104, 1464), 280)] + root, 40, 1, 4)
    off_path = walk(unrelated)
    assert off_path[0][0][:3] == normal[0][0][:3] and not off_path[1]
    # The resealed parent chain changes the checkpoint fingerprint.
    refuse("handoff mismatch", match, normal, off_path)
    refuse("node feature", walk, unrelated, "native")
    print("PASS", len(changes), "resealed negative paths and scope of unsupported directory feature")


def save(path, fixture):
    provider = Medium(path)
    old = (1, b"int x = 7;\n", False)
    new = (2, b"int x = 8;\n", False)
    assert user(provider) == old
    before = fixture.volume(300, None)
    after = fixture.volume(300, None, True)
    changes = {b: data for b, data in after.items() if data != before.get(b)}
    locations = [320, 1344, 2368, 3392]
    checkpoints = [(b, changes.pop(b)) for b in locations]
    data = [(930, changes.pop(930)), *sorted(changes.items())]
    assert len(data) == 15
    # A new transaction may only use unclaimed space. Existing proof of ID 41
    # and the old committed data must survive every pre-publication error.
    def reserve(space, counters):
        require(len(set(b for b, _ in data+checkpoints)) == 19 and space >= 19, "space")
        require(all(counters.get(b, 0) == 0 for b, _ in data+checkpoints), "owned")
        require(all(0 < counters.get(b, 0) < 0xffffffff for b in (102, 1462)),
                "reference overflow")
    claims = {b: 1 for b in before}
    refuse("space", reserve, 18, claims)
    refuse("owned", reserve, 19, {**claims, 930: 1})
    for b in (102, 1462):
        refuse("reference overflow", reserve, 19, {**claims, b: 0xffffffff})
    reserve(19, {**claims, 102: 0xfffffffe, 1462: 0xfffffffe})
    reserve(19, claims)
    for b, p in data+checkpoints:
        assert b not in before and provider.read(4, b) == bytes(4096)
    staged = {}
    for b, p in data:
        # A tear before the prerequisite flush cannot affect the old generation.
        assert user(Medium(path, {**staged, (4, b): p[:512]+bytes(3584)})) == old
        staged[4, b] = p
        assert user(Medium(path, staged)) == old
    refuse("data integrity", user, Medium(path, {(4, 701): None}))
    # An incorrect protected ID must not produce a commit.
    bad_attempt = {(4, b): edit(provider.read(4, b), 360, 42)
                   for b in (192, 1216, 2240, 3264)}
    refuse("attempt", user, Medium(path, bad_attempt))
    # Two invalid allocator leaf copies forbid publication, but the file's
    # own authority and data can still be checked for read-only extraction.
    unavailable = {(4, 5): None, (4, 1370): None}
    refuse("lost metadata", user, Medium(path, unavailable))
    rescue = (4, 300, 31, 7, 42, 7, 701)
    refuse("recovery authority", user, Medium(path, unavailable), ())
    refuse("recovery authority", user, Medium(path, unavailable), rescue[:-1]+(930,))
    refuse("data integrity", user, Medium(path, {**unavailable, (4, 701): None}), rescue)
    source, extracted = user(Medium(path, unavailable), rescue)
    assert source[:3] == (4, 300, 1) and extracted == old[1]
    # Faults at each checkpoint after the first flush, including lost reply.
    for i, (b, page) in enumerate(checkpoints):
        tear = {**staged, (4, b): page[:512]+bytes(3584)}
        if i == 0:
            refuse("uncertain successor", user, Medium(path, tear))
        else:
            assert user(Medium(path, tear)) == (2, new[1], True)
        staged[4, b] = page
        assert user(Medium(path, staged)) == (2, new[1], i != 3)
    # Independent enumeration of every subset reaching the medium in flush 2.
    for k in range(5):
        for survived in combinations(locations, k):
            mask = {**staged, **{(4, b): bytes(4096) for b in locations if b not in survived}}
            assert user(Medium(path, mask)) == (old if not k else (2, new[1], k != 4))
    print("PASS all 15 preparation cuts, four tears, 16 checkpoint subsets, read-only extraction")

    import os
    with path.open("r+b") as f:
        for writes in (data, checkpoints):
            for block, raw in writes:
                f.seek(provider.base[4]*512+4096*block)
                assert f.write(raw) == 4096
            f.flush()
            os.fsync(f.fileno())
    assert user(Medium(path)) == new
    refuse("receipt", user, Medium(path, {(4, b): edit(page, 296, 40)
                                         for b, page in checkpoints}))
    # Read every block of USER after reopening. All unplanned bytes are unchanged.
    for b in range(4096):
        assert provider.read(4, b) == staged.get((4, b), before.get(b, bytes(4096)))
    print("PASS cold reopen USER revision 8 receipt 41. 15 + 4 pages, 2 flushes, lost reply")


class Trial:
    """Policy model, separate from the byte example. A call to start is a new boot."""
    def __init__(self, installed):
        self.current = (1, 7) if installed else None
        self.settings = {7: 100} if installed else {}
        self.authorized = self.running = self.confirmed = self.prepared = None
        self.next_id = 41
        self.esp = b"CURRENT"
        self.pending_issue = None

    def prepare(self, candidate, stamps):
        require(self.authorized is None and self.running is None, "live trial")
        attempt = self.next_id
        require(attempt is not None and 0 < attempt < 1 << 64, "attempt exhausted")
        a, branch = candidate
        require(branch not in self.settings and a > 0, "private branch")
        self.settings[branch] = self.settings[self.current[1]] if self.current else 1
        self.prepared = (17, 3, attempt, candidate, stamps)
        self.next_id = None if attempt == (1 << 64)-1 else attempt+1
        self.pending_issue = self.prepared

    def arm(self, record, target):
        require(target and record == self.prepared and self.authorized is None
                and record is not None and self.pending_issue == record, "fresh target activation")
        # In this model a new prepare/arm operation is the sole issuer.
        self.authorized = self.pending_issue
        self.pending_issue = None

    def start(self, stamps, complete=True, removal="success", menu_available=True):
        # Reset ends the live grant. Durable confirmation alone cannot start or accept B.
        self.running = None
        if (not menu_available or self.authorized is None or self.authorized == self.confirmed or
                self.authorized != self.prepared or self.authorized[-1] != stamps or not complete):
            return self.current
        request = self.authorized
        if removal != "failed":
            self.authorized = None
        if removal != "success":
            return self.current
        self.running = request
        return request[3]

    def health(self, record, accept=False):
        require(record and record == self.running == self.prepared, "running instance")
        if not accept:
            require(self.confirmed != record, "duplicate confirmation")
            self.confirmed = record
        else:
            require(self.confirmed == record, "unconfirmed")
            self.current = record[3]
            self.prepared = self.running = self.confirmed = None

    def migrate(self, record):
        require(record and record == self.running == self.prepared == self.confirmed, "unconfirmed")
        self.settings[record[3][1]] += 1


def policy_cases(stamps, changed):
    a, b = (1, 7), (2, 8)
    first = Trial(False)
    first.prepare(a, stamps)
    ticket = first.prepared
    refuse("fresh target activation", first.arm, ticket, False)
    assert first.start(stamps) is None
    first.arm(ticket, True)
    assert first.start(stamps) == a
    assert first.start(stamps) is None
    refuse("fresh target activation", first.arm, ticket, True)
    first.prepare((1, 9), stamps)
    first.arm(first.prepared, True)
    assert first.start(stamps) == (1, 9)
    first.health(first.running)
    first.health(first.running, True)
    assert first.start(stamps) == (1, 9)

    for point in ("staged", "prepared", "failed", "uncertain", "before jump",
                  "confirmed", "migrated", "accepted"):
        t = Trial(True)
        menu_before = t.esp
        t.settings[7] += 1
        if point != "staged":
            t.prepare(b, stamps)
            assert t.settings[8] == 101
        if point not in ("staged", "prepared"):
            proof = t.prepared
            t.arm(proof, True)
            assert t.start(changed) == t.start(stamps, False) == a
            if point in ("failed", "uncertain"):
                assert t.start(stamps, removal=point) == a and t.running is None
                refuse("running instance", t.health, proof)
                # A failed removal can leave a live variable. Resolve it before more work.
                assert (t.authorized is not None) == (point == "failed")
                continue
            assert t.start(stamps) == b and t.current == a
            refuse("unconfirmed", t.health, proof, True)
            refuse("unconfirmed", t.migrate, proof)
            if point != "before jump":
                assert t.settings[8] == 101
                t.health(proof)
                if point != "confirmed":
                    t.migrate(proof)
                if point == "accepted":
                    t.health(proof, True)
        expected = b if point == "accepted" else a
        assert t.start(stamps) == expected and t.esp == menu_before and t.settings[7] == 101
        assert t.start(stamps, menu_available=False) == expected
        if point in ("confirmed", "migrated"):
            assert t.current == a and t.confirmed == proof
            assert t.settings[8] == (101 if point == "confirmed" else 102)
            assert t.running is t.authorized is None
            refuse("unconfirmed", t.migrate, proof)
        if point in ("before jump", "confirmed", "migrated", "accepted"):
            refuse("running instance", t.health, proof, True)
            refuse("fresh target activation", t.arm, proof, True)

    last = Trial(True)
    last.next_id = (1 << 64)-1
    last.prepare(b, stamps)
    assert last.prepared[2] == (1 << 64)-1 and last.next_id is None
    last.arm(last.prepared, True)
    assert last.start(stamps) == b and last.start(stamps) == a
    for exhausted in (None, 1 << 64):
        last.next_id = exhausted
        before = {**vars(last), "settings": last.settings.copy()}
        refuse("attempt exhausted", last.prepare, (3, 9), stamps)
        assert vars(last) == before
    print("PASS target activation, single use, u64 exhaustion, durable confirmation and eight trial cuts")


def exercise(out):
    import native_disk_fixture as fixture
    assert digest(b"123456789") == fixture.crc(b"123456789") == 0xe3069283
    for n in (4096, (1 << 23)-1, 1 << 23, (1 << 23)+1, 1 << 32):
        points = slots(n)
        assert len(set(points)) == 32 and min(points) > 0 and max(points) < n-1
        # Include the gap crossing the partition boundary. Rounding can
        # put the only short gap there when N is one below a multiple of 32.
        gaps = [b-a for a, b in zip(points, points[1:]+(n+points[0],))]
        assert min(gaps) == n//32 and max(gaps) == (n+31)//32 and sum(gaps) == n
    path = out/"developer.img"
    pe = fixture.command()
    assert sha256(pe).hexdigest() == "b5799fd4f0281441d1ee696987f50c0d9ac886d7d0aacf857a079e1b97200f40"
    assert len(pe) == 12288 and pe[192:196] == b"PE\0\0" and number(pe, 216, 2) == 0x20b
    (out/"COPY.EXE").write_bytes(pe)
    fixture.disk(path, pe)
    with path.open("rb") as disk:
        before = file_digest(disk, "sha256").digest()
    check_boot(path, sha256(pe).digest())
    # The independent encoder can also supply a 257-block reader stress case.
    oracle = b"".join(i.to_bytes(4, "little")*1024 for i in range(257))
    pages = fixture.volume(100, oracle, stress=True)
    changes = {(2, b): data for b, data in pages.items()}
    work = Arena(57344)
    scattered = Volume(Medium(path, changes), 2, 100, work)
    total = 0
    for i, data in enumerate(scattered.stream(21, 1, 11, 1)):
        assert data == oracle[i*4096:(i+1)*4096]
        total += len(data)
    assert total == len(oracle) and work.live == 0 and work.most == 16 and work.depth == 8
    print("PASS", total, "bytes in 257 separate extents, two simultaneous 8-level walks")
    with path.open("rb") as disk:
        assert file_digest(disk, "sha256").digest() == before
    save(path, fixture)
    with path.open("rb") as disk:
        print("disk SHA-256 before", before.hex(), "after", file_digest(disk, "sha256").hexdigest())


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions required")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path, help="new directory for post-save image")
    arg = parser.parse_args()
    if arg.output:
        arg.output.mkdir()
        exercise(arg.output)
    else:
        with TemporaryDirectory() as directory:
            exercise(Path(directory))
