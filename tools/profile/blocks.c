// Preloaded into a program, this notes which functions asked malloc for each large block. Whenever 1 MB more is in use than ever
// before, it replaces the report in $BLOCKS_OUT, so what stays there is the state near the peak. blocks.py builds it, runs it and
// reads the report: "resident BYTES", "small BYTES", "map NAME BYTES", and "block BYTES RESIDENT CALLER..." for every large block.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <execinfo.h>
#include <link.h>
#include <malloc.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <unistd.h>

enum { LARGE = 65536, DEPTH = 24, SLOTS = 1 << 16, STEP = 1000000 };
enum { EMPTY = 0, DELETED = 1 };

static void *(*real_malloc)(size_t), *(*real_calloc)(size_t, size_t), *(*real_realloc)(void *, size_t), *(*real_aligned)(size_t, size_t);
static void (*real_free)(void *);
static int (*real_posix)(void **, size_t, size_t);
// What dlsym asks for before the real functions are known.
static _Alignas(16) char early[65536];
static size_t early_used;

static _Atomic long live, small, noted;
static _Atomic uintptr_t slots[SLOTS];
static size_t sizes[SLOTS];
static void *stacks[SLOTS][DEPTH];
static uintptr_t base;
static _Thread_local int inside;  // backtrace and the report allocate too
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;

static int find_base(struct dl_phdr_info *info, size_t size, void *data) { base = info->dlpi_addr; return 1; }

__attribute__((constructor)) static void start(void) {
    real_calloc = dlsym(RTLD_NEXT, "calloc");
    real_realloc = dlsym(RTLD_NEXT, "realloc");
    real_free = dlsym(RTLD_NEXT, "free");
    real_aligned = dlsym(RTLD_NEXT, "aligned_alloc");
    real_posix = dlsym(RTLD_NEXT, "posix_memalign");
    dl_iterate_phdr(find_base, 0);
    real_malloc = dlsym(RTLD_NEXT, "malloc");
}

static size_t slot_of(uintptr_t p) { return (p >> 4) * 11400714819323198485ull >> 48; }

static void remember(uintptr_t p, size_t size) {
    for (size_t i = slot_of(p);; i = (i + 1) % SLOTS) {
        uintptr_t empty = EMPTY, deleted = DELETED;
        if (!atomic_compare_exchange_strong(&slots[i], &empty, p) && !atomic_compare_exchange_strong(&slots[i], &deleted, p)) continue;
        sizes[i] = size;
        int n = 0;
        if (!inside) { inside = 1; n = backtrace(stacks[i], DEPTH); inside = 0; }
        if (n < DEPTH) stacks[i][n] = 0;
        return;
    }
}

static void forget(uintptr_t p) {
    for (size_t i = slot_of(p), n = 0; n < SLOTS; i = (i + 1) % SLOTS, n++) {
        uintptr_t it = p;
        if (atomic_compare_exchange_strong(&slots[i], &it, DELETED) || it == EMPTY) return;
    }
}

static size_t resident(uintptr_t p, size_t size) {
    static unsigned char pages[1 << 17];
    uintptr_t from = p & ~4095ul, to = (p + size) & ~4095ul;
    size_t n = (to - from) >> 12, there = 0;
    if (n > sizeof pages || mincore((void *)from, to - from, pages)) return size;
    for (size_t i = 0; i < n; i++) there += pages[i] & 1;
    return there << 12;
}

static void report(void) {
    const char *path = getenv("BLOCKS_OUT");
    FILE *out = path ? fopen(path, "w") : 0, *maps = out ? fopen("/proc/self/smaps", "r") : 0;
    if (!maps) return;
    struct rusage usage;
    getrusage(RUSAGE_SELF, &usage);
    fprintf(out, "resident %ld\nsmall %ld\n", usage.ru_maxrss * 1024, small);
    char line[4096], name[1024] = "";
    while (fgets(line, sizeof line, maps)) {
        unsigned long from, to;
        long kb;
        if (sscanf(line, "%lx-%lx %*s %*s %*s %*s %1023[^\n]", &from, &to, name) == 2) strcpy(name, "anonymous");
        else if (sscanf(line, "Rss: %ld", &kb) == 1 && kb) fprintf(out, "map %s %ld\n", name, kb * 1024);
    }
    fclose(maps);
    for (size_t i = 0; i < SLOTS; i++) {
        uintptr_t p = slots[i];
        if (p <= DELETED) continue;
        fprintf(out, "block %zu %zu", sizes[i], resident(p, sizes[i]));
        for (int k = 0; k < DEPTH && stacks[i][k]; k++) fprintf(out, " %lx", (uintptr_t)stacks[i][k] - base);
        fputc('\n', out);
    }
    fclose(out);
}

static void *added(void *p) {
    if (!p) return p;
    long size = malloc_usable_size(p), now = atomic_fetch_add(&live, size) + size;
    if (size >= LARGE) remember((uintptr_t)p, size); else atomic_fetch_add(&small, size);
    if (now >= noted + STEP && !inside && !pthread_mutex_trylock(&lock)) {
        inside = 1;
        noted = now;
        report();
        inside = 0;
        pthread_mutex_unlock(&lock);
    }
    return p;
}

static void removed(void *p) {
    long size = malloc_usable_size(p);
    atomic_fetch_sub(&live, size);
    if (size >= LARGE) forget((uintptr_t)p); else atomic_fetch_sub(&small, size);
}

static int is_early(void *p) { return (char *)p >= early && (char *)p < early + sizeof early; }
static void *take_early(size_t n) {
    void *p = early + early_used;
    early_used += (n + 15) & ~15ul;
    if (early_used > sizeof early) abort();
    return p;
}

void *malloc(size_t n) { return real_malloc ? added(real_malloc(n)) : take_early(n); }
void *calloc(size_t n, size_t size) { return real_malloc ? added(real_calloc(n, size)) : take_early(n * size); }
void *aligned_alloc(size_t align, size_t n) { return real_malloc ? added(real_aligned(align, n)) : take_early(n); }
void *memalign(size_t align, size_t n) { return aligned_alloc(align, n); }
int posix_memalign(void **out, size_t align, size_t n) {
    int failed = real_posix(out, align, n);
    if (!failed) added(*out);
    return failed;
}
void free(void *p) {
    if (!p || is_early(p)) return;
    removed(p);
    real_free(p);
}
void *realloc(void *p, size_t n) {
    if (p && is_early(p)) {
        void *q = malloc(n);
        return memcpy(q, p, n < (size_t)(early + sizeof early - (char *)p) ? n : (size_t)(early + sizeof early - (char *)p));
    }
    if (!real_malloc) return take_early(n);
    if (p) removed(p);
    return added(real_realloc(p, n));
}
