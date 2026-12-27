/* Host experiment for MD-Design #21. Co-authored by Mega-DOS contributors
 * and OpenAI Codex. MIT, see LICENSE. Run probe-graph.py for the linked case.
 * Only the proof workspace is capped. No production object format is implied.
 */
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { CAP = 16 * 1024 * 1024, BUFFER = 128 * 1024, FIXED = 2 * BUFFER };
enum { FRESH, ACTIVE, DONE };
enum { ALLOCATES = 1, BLOCKS = 2 };
#define UNKNOWN (UINT64_C(1) << 63)

typedef struct {
    uint64_t frame, bound, local, effects;
    uint32_t first, count, state, deepest, object, symbol;
} Routine;
typedef struct { uint32_t target, site, object, origin; } Edge;
typedef struct { uint32_t id, next; } Visit;
_Static_assert(sizeof(Routine) == 56 && sizeof(Edge) == 16 && sizeof(Visit) == 8,
               "Recalculate graph budget for this ABI");

typedef struct {
    Routine *routine;
    Visit *path;
    Edge *edge;
    uint32_t n, e;
} Graph;

static size_t cost(uint32_t n, uint32_t e) {
    return FIXED + (uint64_t)n * (sizeof(Routine) + sizeof(Visit)) + (uint64_t)e * sizeof(Edge);
}

static Graph layout(void *arena, uint32_t n, uint32_t e) {
    if (!n || cost(n, e) > CAP) return (Graph){0};
    Routine *r = (void *)((char *)arena + FIXED);
    Visit *v = (void *)(r + n);
    Edge *a = (void *)(v + n);
    return (Graph){r, v, a, n, e};
}

enum Result { OK, CYCLE, GAP, OVERFLOW, EXCESS, FORBIDDEN };

/* A restricted acyclic, synchronous graph. Visit every selected routine,
 * including disconnected ones. Each call consumes an AMD64 return slot.
 * The active path doubles as the diagnostic path for cycles and gaps.
 */
static enum Result check(Graph g, uint64_t limit, uint64_t forbid, int explain) {
    for (uint32_t i = 0; i < g.n; i++) {
        Routine *r = &g.routine[i];
        r->state = FRESH;
        r->bound = r->frame;
        r->effects = r->local;
        r->deepest = UINT32_MAX;
    }
    for (uint32_t root = 0; root < g.n; root++) {
        if (g.routine[root].state == DONE) continue;
        uint32_t depth = 1;
        g.path[0] = (Visit){root, 0};
        while (depth) {
            Visit *v = &g.path[depth - 1];
            Routine *r = &g.routine[v->id];
            r->state = ACTIVE;
            if (r->frame == UINT64_MAX || (r->local & UNKNOWN)) return GAP;
            if (v->next == r->count) {
                r->state = DONE;
                depth--;
                continue;
            }
            uint32_t index = r->first + v->next;
            Edge a = g.edge[index];
            if (a.target >= g.n) return GAP;
            Routine *t = &g.routine[a.target];
            if (t->state == ACTIVE) return CYCLE;
            if (t->state == FRESH) {
                g.path[depth++] = (Visit){a.target, 0};
                continue;
            }
            if (r->frame > UINT64_MAX - 8 || t->bound > UINT64_MAX - 8 - r->frame)
                return OVERFLOW;
            uint64_t total = r->frame + 8 + t->bound;
            if (total > r->bound) {
                r->bound = total;
                r->deepest = index;
            }
            r->effects |= t->effects;
            v->next++;
        }
    }
    Routine *entry = g.routine;
    uint64_t denied = entry->effects & forbid;
    if (explain) {
        // Rebuild a witness by scanning the children for the selected bit.
        // No extra path array per effect or unbounded diagnostic string.
        uint64_t bit = denied & (0 - denied);
        for (Routine *r = entry; ; ) {
            printf(" f%u", r->symbol);
            if (bit && (r->local & bit)) break;
            uint32_t i = r->deepest;
            if (bit) {
                i = r->first;
                while (i < r->first + r->count && !(g.routine[g.edge[i].target].effects & bit))
                    i++;
                if (i == r->first + r->count) abort();
            }
            if (i == UINT32_MAX) break;
            Edge a = g.edge[i];
            printf(" [%u:%u] ->", a.object, a.site);
            r = &g.routine[a.target];
        }
        puts("");
    }
    if (!limit || entry->bound > limit) return EXCESS;
    return denied ? FORBIDDEN : OK;
}

/* For the linked fixture, consume actual instructions from PE .text.
 * First half: push rax, 16 direct calls, pop rax, ret. Second half: ret.
 * All targets must be aligned to the start of the intended routine.
 * A synthetic ALLOCATES annotation on the last leaf exercises propagation.
 */
static uint32_t address(uint32_t i, uint32_t n) {
    return i < n/2 ? 83*i : 83*(n/2) + i - n/2;
}

static int linked(Graph g) {
    uint32_t cursor = 0;
    for (uint32_t i = 0; i < g.n; i++) {
        uint32_t calls = i < g.n/2 ? 16 : 0;
        g.routine[i] = (Routine){.frame=calls ? 8 : 0, .first=cursor, .count=calls,
            .object=i/2048, .symbol=i, .local=i == g.n-1 ? ALLOCATES : 0};
        if (calls && getchar() != 0x50) return 0;
        for (uint32_t j = 0; j < calls; j++) {
            uint32_t first = 2*i+1 < g.n-16 ? 2*i+1 : g.n-16;
            uint32_t target = first+j, site = address(i, g.n) + 1 + 5*j;
            unsigned char bytes[4];
            if (getchar() != 0xe8 || fread(bytes, 1, 4, stdin) != 4) return 0;
            uint32_t rel = bytes[0] | (uint32_t)bytes[1]<<8 | (uint32_t)bytes[2]<<16
                         | (uint32_t)bytes[3]<<24;
            if ((int64_t)site + 5 + (int32_t)rel != address(target, g.n)) return 0;
            g.edge[cursor++] = (Edge){target, site, i/2048, j};
        }
        if ((calls && getchar() != 0x58) || getchar() != 0xc3) return 0;
    }
    return cursor == g.e && getchar() == EOF && !ferror(stdin);
}

static void require(int result) {
    if (!result) { fputs("graph experiment failed\n", stderr); exit(1); }
}

/* Keep eight sites per routine on average. Each caller has fourteen
 * direct sites and two dispatches, each with a distinct target set.
 * Only the fourth target of the second dispatch can reach the last leaf.
 */
static void dispatch(void *arena) {
    const uint32_t n = 65536;
    Graph g = layout(arena,n,11*n);
    require(g.n && !layout(arena,n,12*n).n);
    uint32_t cursor = 0;
    for (uint32_t i = 0; i < n; i++) {
        uint32_t count = i < n/2 ? 22 : 0;
        g.routine[i] = (Routine){.frame=8, .first=cursor, .count=count,
            .symbol=i, .local=i==n-1 ? ALLOCATES : 0};
        for (uint32_t j = 0; j < count; j++) {
            uint32_t first = 2*i+1 < n-count ? 2*i+1 : n-count;
            uint32_t site = j < 14 ? j : 14 + (j-14)/4;
            g.edge[cursor++] = (Edge){first+j, site, i/2048, i};
        }
    }
    require(cursor == g.e && check(g,16384,0,0)==OK);
    require(check(g,16384,ALLOCATES,0)==FORBIDDEN);
    printf("65536 routines, 7 direct + 1 dispatch on average: 4 targets %zu bytes,"
           " 5 targets refused at %zu bytes\n", cost(n,g.e),cost(n,12*n));
}

static void sweep(void *arena) {
    // For even n, half the routines have 2*d distinct targets and half are leaves.
    // For odd n, give one additional caller d targets. Count exactly n*d edges.
    for (uint32_t d = 1; d <= 64; d *= 2) {
        uint32_t n = (CAP - FIXED) / (64 + 16*d);
        Graph g = layout(arena, n, n*d);
        require(g.n && !layout(arena, n+1, (n+1)*d).n);
        uint32_t cursor = 0;
        for (uint32_t i = 0; i < n; i++) {
            uint32_t count = i < n/2 ? 2*d : (i == n/2 && n%2 ? d : 0);
            g.routine[i] = (Routine){.frame=8, .first=cursor, .count=count,
                .symbol=i, .local=i==n-1 ? BLOCKS : 0};
            for (uint32_t j = 0; j < count; j++) {
                uint32_t first = 2*i+1 < n-count ? 2*i+1 : n-count;
                g.edge[cursor++] = (Edge){first+j, j, i/2048, i};
            }
        }
        require(cursor == g.e && check(g, UINT64_MAX, 0, 0)==OK);
        require(check(g, g.routine[0].bound, BLOCKS, 0)==FORBIDDEN);
        printf("targets/routine %2u   routines %6u   edges %7u   bytes %zu   spare %zu\n",
               d, n, g.e, cost(n,g.e), CAP-cost(n,g.e));
    }

    dispatch(arena);
    // Deep chain fits even if every visit is live at the same time.
    uint32_t n = (CAP-FIXED)/80;
    Graph g = layout(arena, n, n-1);
    for (uint32_t i = 0; i < n; i++) {
        g.routine[i] = (Routine){.frame=8, .first=i, .count=i+1<n, .symbol=i};
        if (i+1<n) g.edge[i] = (Edge){.target=i+1};
    }
    require(check(g, 16*n-8, 0, 0)==OK && g.routine[0].bound==16*n-8);
    require(check(g, 16384, 0, 0)==EXCESS);
    g.edge[n-2].target=0;
    require(check(g, UINT64_MAX, 0, 0)==CYCLE);
    g.edge[n-2].target=n;
    require(check(g, UINT64_MAX, 0, 0)==GAP);
    g.edge[n-2].target=n-1;
    g.routine[n-1].local=UNKNOWN;
    require(check(g, UINT64_MAX, 0, 0)==GAP);
    g.routine[n-1].local=0;
    g.routine[n-1].frame=UINT64_MAX-1;
    require(check(g, UINT64_MAX, 0, 0)==OVERFLOW);
    printf("chain %u   bytes of guest stack %u   cycle/gap/overflow/limit rejected\n",n,16*n-8);
}

int main(int argc, char **argv) {
    // One allocation. I/O buffers are included. Host code and the fixed C
    // call stack belong to the separate tool allowance in the workstation model.
    void *arena = malloc(CAP);
    require(arena != NULL);
    require(setvbuf(stdin, arena, _IOFBF, BUFFER)==0);
    require(setvbuf(stdout, (char *)arena + BUFFER, _IOFBF, BUFFER)==0);
    if (argc==1) sweep(arena);
    else {
        require(argc==2 && strcmp(argv[1], "--linked")==0);
        Graph g = layout(arena, 86016, 688128);
        require(g.n && cost(g.n,g.e)==CAP && !layout(arena,g.n,g.e+1).n);
        require(linked(g));
        require(check(g, UINT64_MAX, 0, 0)==OK);
        uint64_t bound=g.routine[0].bound;
        printf("linked %u routines %u edges, entry bound %" PRIu64 " bytes, stack path:",g.n,g.e,bound);
        require(check(g,bound,0,1)==OK);
        require(check(g,bound-1,0,0)==EXCESS);
        printf("disallowed allocation witness:");
        require(check(g,bound,ALLOCATES,1)==FORBIDDEN);
    }
    require(fclose(stdin)==0 && fclose(stdout)==0);
    free(arena);
}
