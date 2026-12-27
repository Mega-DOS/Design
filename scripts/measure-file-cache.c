// scripts/measure-file-cache.c | Size the file service side of a clean read cache.
// Co-authored by Mega-DOS contributors and OpenAI Codex. See scripts/LICENSE.
// One serialized request at a time. See research/workstation-memory.md.
// A trusted caller has already checked access and pinned an immutable stream
// revision. Its nonzero view number is never reused in this service instance.
#include <stdint.h>

enum { bytes = 4096, slots = 256 };
typedef struct { uint64_t view, block; } Tag;
typedef struct { uint64_t word[bytes / 8]; } Page;
static Tag tags[slots];
static_assert(sizeof tags == bytes && sizeof(Page) == bytes);

// Hypothetical J7 interface. Try once without waiting. A null pointer
// means unavailable. A returned page remains protected until release.
// A lost page must never be read until completely refilled.
extern Page *protect_slot(unsigned index, bool fill, bool *survived);
extern void release_slot(unsigned index);

static unsigned slot(Tag key) {
    return (key.view ^ key.block) % slots;
}

bool cached_read(Tag key, Page *destination) {
    unsigned i = slot(key);
    if (!key.view || tags[i].view != key.view || tags[i].block != key.block)
        return false;
    bool survived;
    Page *source = protect_slot(i, false, &survived);
    if (!source) return false;
    if (survived) {
        for (unsigned n = 0; n < bytes / 8; ++n) destination->word[n] = source->word[n];
    } else {
        tags[i].view = 0;
    }
    release_slot(i);
    return survived;
}

// Offer only a complete, verified disk block after the normal read succeeds.
void offer_clean(Tag key, const Page *source) {
    if (!key.view) return;
    unsigned i = slot(key);
    bool survived;
    Page *destination = protect_slot(i, true, &survived);
    if (!destination) return;
    for (unsigned n = 0; n < bytes / 8; ++n) destination->word[n] = source->word[n];
    tags[i] = key;
    release_slot(i);
}

#if __STDC_HOSTED__
#include <assert.h>
#ifdef NDEBUG
#error Enable assertions
#endif
// Stand-in for the kernel. The native object used for sizing excludes it.
static bool present[slots], busy[slots], full;
static Page pool[slots];

Page *protect_slot(unsigned i, bool fill, bool *survived) {
    if (full || busy[i]) return nullptr;
    busy[i] = true;
    *survived = present[i];
    present[i] = fill || *survived;
    return &pool[i];
}

void release_slot(unsigned i) {
    assert(busy[i]);
    busy[i] = false;
}

static bool purge(unsigned i) {
    if (busy[i]) return false;
    present[i] = false;
    return true;
}

int main(void) {
    Tag old = {1, 7}, newer = {2, 7}, collision = {1, 7 + slots};
    unsigned i = slot(old);
    Page data, result = {};
    for (unsigned n = 0; n < bytes / 8; ++n) data.word[n] = n + 1;
    assert(!cached_read(old, &result));
    offer_clean(old, &data);
    assert(cached_read(old, &result));
    for (unsigned n = 0; n < bytes / 8; ++n) assert(result.word[n] == n + 1);
    assert(!cached_read(newer, &result));
    full = true;
    assert(!cached_read(old, &result));
    offer_clean(collision, &data);
    full = false;
    bool survived;
    assert(protect_slot(i, false, &survived) && survived && !purge(i));
    release_slot(i);
    assert(purge(i));
    result.word[0] = 0;
    assert(!cached_read(old, &result) && result.word[0] == 0);
    offer_clean(old, &data);
    offer_clean(collision, &data);
    assert(!cached_read(old, &result) && cached_read(collision, &result));
    for (unsigned n = 0; n < slots; ++n) offer_clean((Tag){1, n}, &data);
    for (unsigned n = 0; n < slots; ++n) assert(present[n] && purge(n));
    for (unsigned n = 0; n < slots; ++n) assert(!cached_read((Tag){1, n}, &result));
}
#endif
