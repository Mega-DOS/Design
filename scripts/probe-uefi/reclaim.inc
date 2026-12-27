// scripts/probe-uefi/reclaim.inc | Temporary instrumentation for MD-Core d3f615d.
// QEMU Q35 only. See research/uefi-reclamation.md. No allocator changes.
// Co-authored by Mega-DOS contributors and OpenAI Codex.

// One CPU, no PCIDs, global translations disabled. Borrow the address
// reserved for the first user program before it exists. Only change its
// supervisor mapping and restore it before any process can be started.
extern uint8_t user_code[PAGE];

static void probe_boot_pages(const struct handoff *boot, const struct machine *state) {
    if (!state->dma.root || !state->dma.answer || (state->pci_after & BUS_MASTER)
        || state->dma.revoked.address != state->dma.answer) stop("probe before DMA test");
    uintptr_t address = (uintptr_t)user_code;
    uint64_t *table = tables[0];
    for (int shift = 39; shift >= 21; shift -= 9)
        table = (uint64_t *)(table[(address >> shift) & 511] & ~(uint64_t)(PAGE - 1));
    uint64_t *slot = table + ((address >> 12) & 511);
    uint64_t saved = *slot;
    if ((saved & ~0x60ULL) != (address | PRESENT | WRITE | NX)) stop("probe window");
    volatile uint64_t *window = (volatile uint64_t *)address;

    // Write every candidate before checking any. A second pass through
    // the window must still see the unique pattern for each physical word.
    // account_board already validated the descriptor version, stride, extent
    // and coverage. Read the retained prefix from the private handoff copy.
    if (boot->stride < sizeof(struct region) || boot->map_bytes > sizeof boot->map
        || boot->map_bytes % boot->stride) stop("probe map");
    for (unsigned pass = 0; pass < 2; ++pass) {
        for (size_t i = 0; i < boot->map_bytes; i += boot->stride) {
            struct region r;
            __builtin_memcpy_inline(&r, boot->map + i, sizeof r);
            if ((r.type != 3 && r.type != 4) || r.attributes != 0xf) continue;
            if (r.base >= RAM_BYTES || r.pages > (RAM_BYTES - r.base) / PAGE
                || (r.base & (PAGE - 1))) stop("probe range");
            for (uint64_t n = 0; n < r.pages; ++n) {
                uint64_t base = r.base + n * PAGE;
                if (base < 0x100000) continue;
                if (base >= boot->image && base - boot->image < boot->image_bytes)
                    stop("probe image overlap");
                *slot = base | PRESENT | WRITE | NX;
                __asm__ volatile("invlpg (%0)" :: "r"(address) : "memory");
                for (unsigned j = 0; j < PAGE / 8; ++j) {
                    uint64_t word = 0xa5c37e4b00000000ULL | (base + 8 * j);
                    if (!pass) window[j] = word;
                    else if (window[j] != word) stop("probe mismatch");
                }
            }
        }
    }
    *slot = saved;
    __asm__ volatile("invlpg (%0)" :: "r"(address) : "memory");
}
