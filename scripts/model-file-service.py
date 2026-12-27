#!/usr/bin/env python3
"""Measure allocator leaf residency in the existing 1 GiB pin fixture.

Co-authored by Mega-DOS contributors and OpenAI Codex. See scripts/LICENSE.
Count logical leaf frames, excluding the host image, selectors and writer.
Run python3 -B scripts/model-file-service.py from the repository root.
"""
from copy import deepcopy
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

spec = spec_from_file_location('pins', Path(__file__).with_name('model-pins.py'))
pins = module_from_spec(spec)
spec.loader.exec_module(pins)
d = pins.d
LIMIT = 64  # 256 KiB at one frame per allocator leaf, including deferred work.


class Reader(pins.SmallReaders):
    """Retain dirty leaves until commit. Discard oldest clean leaves first."""
    limit = None
    peak = 0

    def page(self, index):
        if index not in self.cache:
            if len(self.cache) == self.limit:
                victim = next((i for i in self.cache if i not in self.dirty), None)
                if victim is None:
                    raise MemoryError('All allocator leaves are dirty')
                del self.cache[victim]
        page = super().page(index)
        self.peak = max(self.peak, len(self.cache))
        return page


def park():
    d.m.BLOCKS = d.GIB // d.m.PAGE
    image = Reader(d.MemoryImage())
    image.format_walk(False)  # The host builds the input outside the trial.
    image.limit, image.peak = LIMIT, 0
    image.start()
    start = image.size // 2
    for i in range(d.PINS):
        assert image.acquire(start + i * (image.size - start - 1) // d.PINS)
    image.stack, image.tail = [(0, 0)], image.size
    image.commit()
    for count in d.trace(image.size):
        for _ in image.advance(count):
            pass
        image.audit(16)
        image.commit()
    image.commit()
    assert len(image.parked) == d.PINS
    assert image.size == 255741 and image.peak == 20
    print('Nodes', image.size, 'peak allocator leaves during reclamation', image.peak)
    return image


def drain(image, group, stride, limit):
    # Restart on a private copy of the same disk. All in-memory pins are gone.
    cold = Reader(deepcopy(image.file), existing=True)
    cold.limit = limit
    cold.load_checkpoint(*cold.select())
    assert not cold.successor_damage(cold.gen)
    cold.start()
    assert cold.credit == image.credit and not cold.free
    discovery = cold.peak
    cold.read_only, cold.size = False, cold.tail
    order = sorted(cold.parked, key=cold.credit.get)
    todo = [order[(i * stride) % d.PINS] for i in range(d.PINS)]
    assert set(todo) == cold.parked
    cold.cache.clear()  # Start the release with no clean leaves cached.
    cold.peak = 0
    for i in range(0, len(todo), group):
        batch = todo[i:i+group]
        # One count and one deferred record per drop in this fixture.
        leaves = {node // d.m.SLOTS for node in batch}
        leaves.update(cold.record_location(cold.credit[node])[0] for node in batch)
        if limit is not None and len(leaves) > limit:
            assert not i and not cold.host_writes and not cold.dirty
            assert cold.credit == image.credit
            return (discovery, None, 0), None
        cold.release(batch)
    cold.commit()  # Rotate the final predecessor before checking reuse.
    check = cold.reopen()
    check.limit = LIMIT
    check.start()
    assert not check.credit and len(check.free) == d.PINS
    assert check.free_count() == cold.size - 1
    leaf, slot = divmod(image.shared, d.m.SLOTS)
    assert check.page(leaf)[slot] == 1
    check.audit(len(d.ACTIVE))
    return (discovery, cold.peak, cold.host_writes), check.file.pages


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Enable assertions')
    parked = park()
    print('Group  Stride  Limit  Reopen  Drain  Page writes')
    for group, stride, peak, writes in ((1024, 1, 138, 291), (64, 1, 11, 486),
                                        (64, 9, 71, 2410), (32, 9, 36, 2587)):
        baseline, expected = drain(parked, group, stride, None)
        bounded, pages = drain(parked, group, stride, LIMIT)
        print(group, stride, 'open', *baseline, sep='\t')
        print(group, stride, LIMIT, *bounded, sep='\t')
        assert baseline == (138, peak, writes)
        if peak <= LIMIT:
            assert bounded == (LIMIT, peak, writes) and pages == expected
        else:
            assert bounded == (LIMIT, None, 0) and pages is None
