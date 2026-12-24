/* Optional speed-up for find.py: the same comparisons as Search.clash() and Search.margin(), over all
   pictures. A picture is 128 little-endian 64-bit words holding 2 bits per dot. find.py works without it. */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define W 128
#define BLOCK 256               /* as in find.py */
#define LOW 0x5555555555555555ULL

typedef struct {
    const uint64_t *const *blocks;      /* the pictures, BLOCK in each: see picture(). They are not copied, for they fill most of the memory */
    const uint32_t *from;    /* n + 1: where each picture's times start */
    const uint32_t *ms;
    const uint32_t *late;    /* the part of that time more than a moment after the change of screen, if an earlier screen may still have been up */
    const uint32_t *sort;    /* per picture: which kinds of time it has. There are few different lists of kinds, so they have numbers too */
    const uint32_t *list;    /* nl + 1: where each of these lists starts in `kind` */
    const uint32_t *kind;    /* the kinds of time, in the order of the picture's times */
    const uint8_t *screen;   /* per kind */
    const uint8_t *version;  /* of the game, from 0 */
    const uint64_t *before;  /* 4 per kind: the earlier numbers whose screen may still have been up during that time */
    const uint8_t *drawn;    /* per kind: whether the picture was up under that number for longer than just as the last one before, still standing */
    int64_t n, nv, nl;       /* pictures, versions, lists of kinds */
    const uint64_t *few;     /* some pictures from all over by word: W * SAMPLE */
    const uint64_t *change;  /* 2 per picture: the words in which it differs from the one before */
} table;

#define SAMPLE 256

/* Word a of picture i is picture(t, i)[a * BLOCK]: a block has the first word of all its pictures, then the second, and so on. Looking at one word of
   every picture is much faster that way. */
static inline const uint64_t *picture(const table *t, int64_t i) { return t->blocks[(uint64_t)i / BLOCK] + (uint64_t)i % BLOCK; }

/* Fetches word a of the pictures in the block after that of picture i from memory: the processor does not foresee these steps. */
static inline void ahead(const table *t, int64_t i, int a) {
    if (i + BLOCK < t->n) for (int x = 0; x < BLOCK; x += 8) __builtin_prefetch(t->blocks[(uint64_t)i / BLOCK + 1] + a * BLOCK + x);
}

/* Fills in `few` and `change`. */
void look_over(const table *t, uint64_t *few, uint64_t *change) {
    for (int64_t i = 0; i < t->n; i++) {
        const uint64_t *p = picture(t, i), *q = i ? picture(t, i - 1) : p;
        for (int a = 0; a < W; a++) change[2 * i + a / 64] |= (uint64_t)(!i || p[a * BLOCK] != q[a * BLOCK]) << a % 64;
    }
    for (int x = 0; x < SAMPLE && x < t->n; x++) {
        const uint64_t *p = picture(t, (t->n < SAMPLE ? 1 : t->n / SAMPLE) * x);
        for (int a = 0; a < W; a++) few[a * SAMPLE + x] = p[a * BLOCK];
    }
}

/* Whether a kind of time is on a screen outside the set `own`, which has 4 words for every version: 0 no, 1 yes, but a screen in it may still
   have been up, 2 yes */
static inline int outside(const table *t, uint32_t c, const uint64_t *own) {
    const uint64_t *b = t->before + 4 * (int64_t)c, *o = own + 4 * t->version[c];
    if (o[t->screen[c] >> 6] >> (t->screen[c] & 63) & 1) return 0;
    return (b[0] & o[0]) | (b[1] & o[1]) | (b[2] & o[2]) | (b[3] & o[3]) ? 1 : 2;
}

/* the time picture i was shown under a screen number outside the set `own`, leaving out the time when a screen in it may still have been up;
   also adds it up per version if `by` is given */
static uint64_t foreign(const table *t, int64_t i, const uint64_t *own, uint64_t *by) {
    const uint32_t *c = t->kind + t->list[t->sort[i]];
    uint64_t sum = 0;
    for (uint32_t j = t->from[i]; j < t->from[i + 1]; j++, c++) if (outside(t, *c, own) == 2) {
        sum += t->ms[j];
        if (by) by[t->version[*c]] += t->ms[j];
    }
    return sum;
}

/* `step`: how far apart the words of the picture are */
static inline int equal(const uint64_t *p, int step, const uint64_t *sel, const uint64_t *val, const int *w, int nw) {
    for (int a = 0; a < nw; a++) if ((p[w[a] * step] & sel[w[a]]) != val[w[a]]) return 0;
    return 1;
}

/* whether a whole picture shows `val` in the dots `sel` */
static int alike_in(const uint64_t *p, const uint64_t *sel, const uint64_t *val) {
    for (int a = 0; a < W; a++) if ((p[a * BLOCK] & sel[a]) != val[a]) return 0;
    return 1;
}

static int words(const uint64_t *sel, const uint64_t *val, int *w) {
    int nw = 0, best = 0, bits = -1;
    for (int a = 0; a < W; a++) if (sel[a]) {
        int c = __builtin_popcountll(val[a]);
        if (c > bits) { bits = c; best = nw; }
        w[nw++] = a;
    }
    if (nw) { int x = w[0]; w[0] = w[best]; w[best] = x; }
    return nw;
}

/* how a picture is seen: 0 all four levels, 1 lit or not, 2 its low bit plane, 3 its high one; from 1 on `sel` has the low bit of each dot */
static inline uint64_t seen(uint64_t p, int as) { return as == 1 ? p | p >> 1 : as == 3 ? p >> 1 : p; }

static inline int equal_as(const uint64_t *p, int step, const uint64_t *sel, const uint64_t *val, const int *w, int nw, int as) {
    if (!as) return equal(p, step, sel, val, w, nw);
    for (int a = 0; a < nw; a++) if ((seen(p[w[a] * step], as) & sel[w[a]]) != val[w[a]]) return 0;
    return 1;
}

/* its low bits depend on all of x, also where only dots at the right end of a word are looked at */
static inline uint32_t hash(uint64_t x) { return (uint32_t)(((x ^ x >> 32) * 0x9E3779B97F4A7C15ULL) >> 32); }
static inline uint64_t mix(uint64_t h, uint64_t x) { return (h ^ x) * 0xD6E8FEB86659FD93ULL ^ h >> 29; }

#define FILTERS 16
#define SLOTS 8192

/* A quick test that most pictures fail: up to FILTERS words of the mask, one after the other. For each there is a table of SLOTS bits with
   the hashes of what the layouts show there and in those before. The words are picked by some sample pictures: as few comparisons with a
   layout as possible should be left. */
typedef struct { int n, word[FILTERS]; uint64_t bits[FILTERS][SLOTS / 64]; } sieve;

static inline int pass(const sieve *f, int l, uint64_t x) { uint32_t h = hash(x) & (SLOTS - 1); return f->bits[l][h >> 6] >> (h & 63) & 1; }

/* `some`: the k layouts that do not show the same as another one; `at` gets the hash of what each shows in the words picked. The words that
   were not picked come first in `w` afterwards, and their number is returned. */
static int choose(sieve *f, const table *t, const uint64_t *sel, int *w, int nw, int k, const int *some, const uint64_t *val, int mode, uint64_t *at) {
    uint64_t low[2][SAMPLE] = {{0}};             /* the same for the samples, and in turn 1 for their high bit planes */
    uint16_t many[SLOTS] = {0};
    int m = t->n < SAMPLE ? (int)t->n : SAMPLE, turns = mode == 2 ? 2 : 1;
    int64_t still = INT64_MAX, in = 0;
    memset(at, 0, k * sizeof *at);
    memset(f->bits, 0, sizeof f->bits);
    for (f->n = 0; f->n < FILTERS && f->n < nw && still; f->n++) {
        int64_t best = still;
        int word = -1;
        for (int l = 0; l < nw; l++) {
            const uint64_t *few = t->few + w[l] * SAMPLE;
            int64_t c = 0;
            for (int j = 0; j < k; j++) many[hash(mix(at[j], val[(int64_t)some[j] * W + w[l]])) & (SLOTS - 1)]++;
            for (int turn = 0; turn < turns; turn++) for (int x = 0; x < m; x++)
                if (low[turn][x] != 1) c += many[hash(mix(low[turn][x], seen(few[x], turn ? 3 : mode) & sel[w[l]])) & (SLOTS - 1)];
            for (int j = 0; j < k; j++) many[hash(mix(at[j], val[(int64_t)some[j] * W + w[l]])) & (SLOTS - 1)] = 0;
            if (c < best) { best = c; word = w[l]; }                 /* never one that was picked */
        }
        if (word < 0) for (int l = 0; l < nw && word < 0; l++) {     /* no use, but a mask of few words is then dealt with */
            word = w[l];
            for (int x = 0; x < f->n; x++) if (f->word[x] == word) word = -1;
        }
        if (word < 0 || (nw > FILTERS && best > still - in / 8)) break;      /* not worth it */
        f->word[f->n] = word;
        still = best;
        for (int j = 0; j < k; j++) {
            uint32_t h = hash(at[j] = mix(at[j], val[(int64_t)some[j] * W + word])) & (SLOTS - 1);
            f->bits[f->n][h >> 6] |= 1ULL << (h & 63);
        }
        in = 0;
        for (int turn = 0; turn < turns; turn++) for (int x = 0; x < m; x++) if (low[turn][x] != 1) {
            low[turn][x] = mix(low[turn][x], seen(t->few[word * SAMPLE + x], turn ? 3 : mode) & sel[word]);
            if (pass(f, f->n, low[turn][x])) in++; else low[turn][x] = 1;          /* out */
        }
    }
    int left = 0;
    for (int l = 0; l < nw; l++) {
        int x = 0, word = w[l];
        while (x < f->n && f->word[x] != word) x++;
        if (x == f->n) { w[l] = w[left]; w[left++] = word; }
    }
    return left;
}

#define WHOLE (1ULL << 63)

/* Whether time of the kind at `x` in a list of kinds counts against the `cap` (256 per version) of its number: one outside `own`, as foreign() has
   it. With the bit WHOLE in the cap, time in which a screen in `own` may still have been up counts too, unless the picture was seen on one of
   them when this one could not still be up, and drawn there. */
static int counts(const table *t, uint32_t list, uint32_t x, const uint64_t *own, const uint64_t *cap) {
    int a = outside(t, t->kind[x], own), v = t->version[t->kind[x]], n = t->screen[t->kind[x]];
    if (a != 1 || !(cap[256 * v + n] & WHOLE)) return a == 2;
    for (uint32_t l = t->list[list]; l < t->list[list + 1]; l++) {
        uint32_t c = t->kind[l];
        if (t->drawn[c] && t->version[c] == v && !outside(t, c, own) && !(t->before[4 * (int64_t)c + (n >> 6)] >> (n & 63) & 1)) return 0;
    }
    return 1;
}

/* Adds the time picture i was shown under each number that counts() to `rows` (one for each version, made when first needed, of 256 numbers),
   and notes in `far` the versions in which one of them comes to more than its `cap`. */
static void spread(const table *t, int64_t i, const uint64_t *own, const uint64_t *cap, uint64_t **rows, uint8_t *far) {
    uint32_t x = t->list[t->sort[i]];
    for (uint32_t j = t->from[i]; j < t->from[i + 1]; j++, x++) {
        int v = t->version[t->kind[x]], n = t->screen[t->kind[x]];
        if (far[v] || !counts(t, t->sort[i], x, own, cap)) continue;
        if (!rows[v] && !(rows[v] = calloc(256, sizeof **rows))) continue;
        rows[v][n] += t->ms[j];
        if (rows[v][n] > (cap[256 * v + n] & ~WHOLE)) far[v] = 1;
    }
}

/* For how long some pictures were up under which circumstances: all that clash() works out follows from that. */
typedef struct {
    uint64_t *ms, *late;     /* per kind in each list of kinds */
    uint32_t *pictures;      /* per list of kinds: how many have it */
    uint32_t *lists;         /* the lists that some have */
    int64_t nl;
} times;

static int empty(const table *t, times *sum) {
    sum->ms = calloc(2 * (size_t)t->list[t->nl] + 1, sizeof *sum->ms); sum->late = sum->ms + t->list[t->nl];
    sum->pictures = calloc(2 * t->nl + 1, sizeof *sum->pictures); sum->lists = sum->pictures + t->nl;
    sum->nl = 0;
    return sum->ms && sum->pictures;
}

static void add(const table *t, uint32_t i, times *sum) {
    uint32_t list = t->sort[i], x = t->list[list];
    if (!sum->pictures[list]++) sum->lists[sum->nl++] = list;
    for (uint32_t j = t->from[i]; j < t->from[i + 1]; j++, x++) { sum->ms[x] += t->ms[j]; sum->late[x] += t->late[j]; }
}

/* The same for m pictures as numbers one after the other: how many lists of kinds, and for each its number, how many pictures have it, and
   their time for each kind in it. `out` has room for all lists. Returns how many numbers there are, or -1 without enough memory. */
int64_t shown(const table *t, const uint32_t *ids, int64_t m, uint64_t *out) {
    times sum;
    int64_t c = -1;
    if (empty(t, &sum)) {
        for (int64_t x = 0; x < m; x++) add(t, ids[x], &sum);
        out[0] = sum.nl; c = 1;
        for (int64_t y = 0; y < sum.nl; y++) {
            uint32_t list = sum.lists[y];
            out[c++] = list; out[c++] = sum.pictures[list];
            for (uint32_t x = t->list[list]; x < t->list[list + 1]; x++) out[c++] = sum.ms[x];
        }
    }
    free(sum.ms); free(sum.pictures);
    return c;
}

/* Adds, or with `sign` -1 takes away, the time of pictures with the same list of kinds, per version, and their number: of the kinds that are `bad` */
static void tally(const table *t, uint32_t list, uint64_t pictures, const uint64_t *times, const uint8_t *bad, int sign, uint64_t *ms, uint32_t *count) {
    for (uint32_t x = t->list[list]; x < t->list[list + 1]; x++, times++) if (bad[x]) {
        int v = t->version[t->kind[x]];
        uint32_t y = t->list[list];
        ms[v] += sign * *times;
        while (y < x && !(bad[y] && t->version[t->kind[y]] == v)) y++;
        if (y == x) count[v] += sign * (uint32_t)pictures;          /* once per version */
    }
}

/* One mask, k layouts, and for each every version: foreign time and number of pictures that look the same through the mask only, the time
   of all that look the same on the screens in `home`, on others, and on those outside `own`, whether they make up more than `cap` of one
   other screen, and all their time that counts() for that. `whole`: for each layout what shown() says of the pictures that show all of it. They
   do so through the mask too.
   `mode`: 0 all four levels, 1 lit or not, 2 either bit plane. Returns 0 if there was not enough memory. */
int clash(const table *t, const uint64_t *sel, int k, const uint64_t *val, const uint64_t **whole, const uint64_t *own, const uint64_t *home,
          uint64_t *ms, uint32_t *count, uint64_t *here, uint64_t *away, uint64_t *apart, uint64_t *much, const uint64_t **cap, uint8_t *far, int mode) {
    int w[W], nw = words(sel, val, w), done = 0;
    int64_t nv = t->nv, hits = 0, room = 0;
    memset(ms, 0, k * nv * sizeof *ms); memset(count, 0, k * nv * sizeof *count);
    memset(here, 0, k * nv * sizeof *here); memset(away, 0, k * nv * sizeof *away); memset(apart, 0, k * nv * sizeof *apart);
    memset(much, 0, k * nv * sizeof *much); memset(far, 0, k * nv);
    if (!nw) return 1;
    /* The different things the layouts show through the mask, in chains `next` from the slots of a small hash table; for each of them the
       layouts that show it, in chains `same` */
    uint32_t size = 64;
    while (size < 4 * (uint32_t)k) size *= 2;
    int *slot = malloc((size + 4 * (size_t)k) * sizeof *slot), *next = slot + size, *same = next + k, *last = same + k, *some = last + k, some_k = 0;
    struct { uint32_t i; int d; } *hit = 0;                 /* picture i shows what layout d does */
    int64_t *from = calloc(k + 1, sizeof *from);
    uint32_t *ids = 0;                                      /* the pictures that show the first of them, then the second, and so on */
    uint64_t *rows = calloc(256 * nv, sizeof *rows), *at = malloc((k + 1) * sizeof *at), mine[2] = {0, 0};
    uint8_t *bad = calloc((size_t)t->list[t->nl] + 1, 1);
    times sum;
    if (!empty(t, &sum) || !slot || !from || !rows || !at || !bad) goto end;
    for (uint32_t h = 0; h < size; h++) slot[h] = -1;
    for (int j = 0; j < k; j++) {
        const uint64_t *v = val + (int64_t)j * W;
        uint64_t x = 0;
        for (int l = 0; l < nw; l++) x = mix(x, v[w[l]]);
        uint32_t h = hash(x) & (size - 1);
        int d = slot[h];
        while (d >= 0 && memcmp(val + (int64_t)d * W, v, W * sizeof *v)) d = next[d];
        same[j] = -1; last[j] = j;
        if (d < 0) { next[j] = slot[h]; slot[h] = some[some_k++] = j; }
        else { same[last[d]] = j; last[d] = j; }
    }
    sieve f;
    int others = choose(&f, t, sel, w, nw, some_k, some, val, mode, at);
    for (uint32_t h = 0; h < size; h++) slot[h] = -1;       /* now by what they show in the words of the sieve */
    for (int x = 0; x < some_k; x++) { uint32_t h = hash(at[x]) & (size - 1); next[some[x]] = slot[h]; slot[h] = some[x]; }
    for (int l = 0; l < nw; l++) mine[w[l] / 64] |= 1ULL << w[l] % 64;
    for (int64_t i = 0, before = 0, start = 0; i < t->n; i++, before = start, start = hits) {
        if (room - hits < 2) {
            void *more = realloc(hit, (room = 2 * room + 1024) * sizeof *hit);
            if (!more) goto end;
            hit = more;
        }
        if (i % BLOCK == 0) for (int l = 0; l < f.n && l < 2; l++) ahead(t, i, f.word[l]);
        if (!((t->change[2 * i] & mine[0]) | (t->change[2 * i + 1] & mine[1]))) {        /* it shows what the one before did */
            for (int64_t x = before; x < start; x++) { hit[hits].i = (uint32_t)i; hit[hits].d = hit[x].d; from[hit[hits++].d + 1]++; }
            continue;
        }
        const uint64_t *p = picture(t, i);
        for (int turn = 0, one = -1; turn < (mode == 2 ? 2 : 1); turn++) {
            int as = turn ? 3 : mode, l = 0;
            uint64_t x = 0, q[FILTERS];
            while (l < f.n && pass(&f, l, x = mix(x, q[l] = seen(p[f.word[l] * BLOCK], as) & sel[f.word[l]]))) l++;
            for (int d = l < f.n ? -1 : slot[hash(x) & (size - 1)]; d >= 0; d = next[d]) {
                const uint64_t *v = val + (int64_t)d * W;
                for (l = 0; l < f.n && q[l] == v[f.word[l]]; l++);
                if (l < f.n || (others && !equal_as(p, BLOCK, sel, v, w, others, as))) continue;
                if (d != one) { hit[hits].i = (uint32_t)i; hit[hits].d = d; from[hit[hits++].d + 1]++; }     /* not again if both planes show it */
                one = d;
                break;                                       /* the others show something else */
            }
        }
    }
    if (!(ids = malloc((hits + 1) * sizeof *ids))) goto end;
    for (int j = 0; j < k; j++) from[j + 1] += from[j];
    for (int64_t x = 0; x < hits; x++) ids[from[hit[x].d]++] = hit[x].i;        /* now `from` says where each ends */
    for (int64_t d = 0, x = 0; d < k; d++) if (from[d] > x) {
        for (; x < from[d]; x++) add(t, ids[x], &sum);
        for (int first = (int)d; first >= 0; first = same[first]) if (last[first] >= 0) {
            const uint64_t *o = own + 4 * nv * first, *h = home + 4 * nv * first;
            uint64_t *in = here + nv * first, *out = away + nv * first, *beyond = apart + nv * first, *sums = much + nv * first, all[256] = {0};
            uint32_t pictures[256] = {0};
            uint8_t over[256] = {0};
            for (int64_t y = 0; y < sum.nl; y++) {
                uint32_t list = sum.lists[y];
                for (uint32_t x = t->list[list]; x < t->list[list + 1]; x++) {
                    uint32_t c = t->kind[x];
                    int v = t->version[c], a = outside(t, c, h), b = outside(t, c, o);
                    if (a) out[v] += a == 2 ? sum.ms[x] : sum.late[x]; else in[v] += sum.ms[x];
                    if (b) beyond[v] += b == 2 ? sum.ms[x] : sum.late[x];
                    bad[x] = b == 2;
                    if (counts(t, list, x, o, cap[first])) rows[256 * v + t->screen[c]] += sum.ms[x];
                }
                tally(t, list, sum.pictures[list], sum.ms + t->list[list], bad, 1, all, pictures);
            }
            for (int turn = 0; turn < 2; turn++) for (int64_t y = 0; y < sum.nl; y++)
                for (uint32_t x = t->list[sum.lists[y]]; x < t->list[sum.lists[y] + 1]; x++) {
                    int v = t->version[t->kind[x]], at = 256 * v + t->screen[t->kind[x]];
                    if (turn) { sums[v] += rows[at]; rows[at] = 0; }
                    else if (rows[at] > (cap[first][at] & ~WHOLE)) over[v] = 1;
                }
            for (int j = first; j >= 0; j = same[j]) {           /* this one and all others that belong to the same screens */
                if (last[j] < 0 || memcmp(own + 4 * nv * j, o, 32 * nv) || memcmp(home + 4 * nv * j, h, 32 * nv)) continue;
                last[j] = -1;                                    /* done */
                memcpy(ms + nv * j, all, nv * sizeof *all); memcpy(count + nv * j, pictures, nv * sizeof *pictures);
                memcpy(far + nv * j, over, nv);
                const uint64_t *e = whole[j] + 1;
                for (uint64_t y = 0; y < whole[j][0]; y++) {
                    uint32_t list = (uint32_t)e[0];
                    tally(t, list, e[1], e + 2, bad, -1, ms + nv * j, count + nv * j);
                    e += 2 + t->list[list + 1] - t->list[list];
                }
                if (j > first) {
                    memcpy(here + nv * j, in, nv * sizeof *in); memcpy(away + nv * j, out, nv * sizeof *out); memcpy(apart + nv * j, beyond, nv * sizeof *beyond);
                    memcpy(much + nv * j, sums, nv * sizeof *sums);
                }
            }
        }
        for (int64_t y = 0; y < sum.nl; y++) {
            uint32_t list = sum.lists[y];
            for (uint32_t x = t->list[list]; x < t->list[list + 1]; x++) sum.ms[x] = sum.late[x] = 0;
            sum.pictures[list] = 0;
        }
        sum.nl = 0;
    }
    done = 1;
end:
    free(slot); free(hit); free(from); free(ids); free(rows); free(at); free(bad); free(sum.ms); free(sum.pictures);
    return done;
}

/* What k layouts catch of their screens, as cover() in find.py: the pictures that show val in the dots sel, each its own. `pics` are the pictures
   of all screens' views, those of layout j from range[3 * j] on and before range[3 * j + 1], and `bits` says for each picture which moments it
   stands for: 3 times nb words. `out` gets the first two of these for each layout, and has room for the third. range[3 * j + 2]: the mode. */
void cover(const uint64_t *pics, const uint64_t *bits, int nb, int k, const uint64_t *sels, const uint64_t *vals, const uint32_t *range, uint64_t *out) {
    memset(out, 0, 3 * (size_t)nb * k * sizeof *out);
    for (int j = 0; j < k; j++) {
        const uint64_t *sel = sels + (int64_t)j * W, *v = vals + (int64_t)j * W;
        int w[W], nw = words(sel, v, w), mode = (int)range[3 * j + 2];
        uint64_t *long_ = out + 3 * (int64_t)nb * j, *start = long_ + nb, *brief = start + nb;
        for (uint32_t x = range[3 * j]; x < range[3 * j + 1]; x++) {
            const uint64_t *p = pics + (int64_t)x * W, *b = bits + 3 * (int64_t)nb * x;
            if (!equal_as(p, 1, sel, v, w, nw, mode) && !(mode == 2 && equal_as(p, 1, sel, v, w, nw, 3))) continue;
            for (int a = 0; a < nb; a++) {
                long_[a] |= b[a];
                start[a] |= b[nb + a] | (brief[a] & b[2 * nb + a]);
                brief[a] |= b[2 * nb + a];
            }
        }
    }
}

/* fewest dots, at least one, by which another screen shown for `least` ms differs from the layout through the mask, or `best` if that is less */
int margin(const table *t, const uint64_t *sel, const uint64_t *val, const uint64_t *ssel, const uint64_t *sval, const uint64_t *own, int least, int best) {
    int w[W], nw = words(sel, val, w), first = nw < 4 ? nw : 4, size[W];
    if (!nw) return best;
    /* the words with the most lit dots come first: they soon show that a picture is no nearer than the best so far */
    for (int a = 0; a < nw; a++) {
        int word = w[a], b = a, dots = 4 * __builtin_popcountll((val[word] | val[word] >> 1) & LOW) + __builtin_popcountll(sel[word]);
        for (; b && size[b - 1] < dots; b--) { size[b] = size[b - 1]; w[b] = w[b - 1]; }
        size[b] = dots; w[b] = word;
    }
    for (int64_t at = 0; at < t->n && best > 1; at += BLOCK) {
        uint64_t off[BLOCK] = {0};
        int m = t->n - at < BLOCK ? (int)(t->n - at) : BLOCK;
        for (int a = 0; a < first; a++) {
            const uint64_t *col = picture(t, at) + w[a] * BLOCK, s = sel[w[a]], v = val[w[a]];
            for (int x = 0; x < m; x++) { uint64_t y = (col[x] & s) ^ v; off[x] += __builtin_popcountll((y | y >> 1) & LOW); }
        }
        for (int x = 0; x < m; x++) if (off[x] < (uint64_t)best) {
            const uint64_t *p = picture(t, at + x);
            int d = (int)off[x];
            for (int a = first; a < nw && d < best; a++) {
                uint64_t y = (p[w[a] * BLOCK] & sel[w[a]]) ^ val[w[a]];
                d += __builtin_popcountll((y | y >> 1) & LOW);
            }
            if (d && d < best && foreign(t, at + x, own, 0) >= (uint64_t)least && !alike_in(p, ssel, sval)) best = d;
        }
    }
    return best;
}

/* numbers of the pictures that show `val` through `sel` */
int64_t matches(const table *t, const uint64_t *sel, const uint64_t *val, uint32_t *out) {
    int w[W], nw = words(sel, val, w);
    int64_t c = 0;
    if (!nw) { for (; c < t->n; c++) out[c] = (uint32_t)c; return c; }
    for (int64_t i = 0; i < t->n; i++) {
        if (i % BLOCK == 0) ahead(t, i, w[0]);
        if (equal(picture(t, i), BLOCK, sel, val, w, nw)) out[c++] = (uint32_t)i;
    }
    return c;
}

typedef struct { uint64_t ms; uint32_t i, plane; } rival;

static int longer(const void *a, const void *b) {
    const rival *x = a, *y = b;
    if (x->ms != y->ms) return x->ms < y->ms ? 1 : -1;
    if (x->i != y->i) return x->i < y->i ? -1 : 1;
    return (int)x->plane - (int)y->plane;
}

/* The pictures that show `val` in the dots `sel`, but not `sval` in `ssel`: `left` gets for how long they were up on screens outside `own`, per
   version, `ids` and `ms` the `most` for which that is longest: picture, plane, and the time, which is that of counts() if that is more. Returns
   how many, or -1 without enough memory. `mode`: 0 all four levels, 2 either bit plane, and `ids` says which. */
int64_t rivals(const table *t, const uint64_t *sel, const uint64_t *val, const uint64_t *ssel, const uint64_t *sval, const uint64_t *own, const uint64_t *cap,
               int mode, int64_t most, uint64_t *left, uint32_t *ids, uint64_t *ms) {
    int w[W], nw = words(sel, val, w);
    int64_t found = 0, room = 0;
    rival *some = 0;
    for (int64_t i = 0; i < t->n; i++) {
        const uint64_t *p = picture(t, i);
        uint64_t first = nw ? p[w[0] * BLOCK] : 0;
        if (nw && i % BLOCK == 0) ahead(t, i, w[0]);
        int on[2] = {0, 0};
        for (int turn = 0; turn < (mode ? 2 : 1); turn++) {
            int as = turn ? 3 : mode;
            on[turn] = !nw || ((seen(first, as) & sel[w[0]]) == val[w[0]] && equal_as(p, BLOCK, sel, val, w, nw, as));
        }
        if ((!on[0] && !on[1]) || alike_in(p, ssel, sval)) continue;
        uint64_t much = foreign(t, i, own, left), all = 0;
        for (uint32_t j = t->from[i], x = t->list[t->sort[i]]; j < t->from[i + 1]; j++, x++)
            if ((cap[256 * t->version[t->kind[x]] + t->screen[t->kind[x]]] & ~WHOLE) != ~WHOLE && counts(t, t->sort[i], x, own, cap)) all += t->ms[j];
        if (all > much) much = all;
        for (int turn = 0; turn < 2; turn++) if (on[turn] && much) {
            if (found == room) {
                rival *more = realloc(some, (room = 2 * room + 1024) * sizeof *some);
                if (!more) { free(some); return -1; }
                some = more;
            }
            some[found++] = (rival){much, (uint32_t)i, (uint32_t)turn};
        }
    }
    if (found) qsort(some, found, sizeof *some, longer);
    if (found > most) found = most;
    for (int64_t x = 0; x < found; x++) { ids[2 * x] = some[x].i; ids[2 * x + 1] = some[x].plane; ms[x] = some[x].ms; }
    free(some);
    return found;
}

/* For each of k dot sets the time of all those of m pictures, given as by rivals(), that show something else there than `look`. */
void ruled_out(const table *t, const uint64_t *look, const uint32_t *ids, const uint64_t *ms, int64_t m, int k, const uint64_t *areas, int mode, uint64_t *out) {
    memset(out, 0, (size_t)k * sizeof *out);
    for (int64_t x = 0; x < m; x++) {
        const uint64_t *p = picture(t, ids[2 * x]);
        uint64_t off[W];
        for (int a = 0; a < W; a++) {
            uint64_t d = seen(p[a * BLOCK], mode ? 2 + (int)ids[2 * x + 1] : 0) ^ look[a];
            off[a] = (mode ? d : d | d >> 1) & LOW;
        }
        for (int j = 0; j < k; j++) {
            const uint64_t *area = areas + (int64_t)j * W;
            int a = 0;
            while (a < W && !(off[a] & area[a])) a++;
            if (a < W) out[j] += ms[x];
        }
    }
}

/* Of m pictures, up for ms[x] each, those that look the same through a mask as others with which they come to `least` ms: their places in `ids`,
   one look after the other, by the first picture that has it, and in `size` how many pictures each look has. Returns the number of looks,
   or -1 without enough memory. */
int64_t looks(const table *t, const uint64_t *sel, const uint32_t *ids, const uint64_t *ms, int64_t m, uint64_t least, uint32_t *out, uint32_t *size) {
    int w[W], nw = 0;
    int64_t n = 0, found = 0, room = 16;
    for (int a = 0; a < W; a++) if (sel[a]) w[nw++] = a;
    while (room < 2 * m) room *= 2;
    uint32_t *slot = calloc(room, sizeof *slot), *look = malloc((3 * (size_t)m + 1) * sizeof *look), *first = look + m, *number = first + m;
    uint64_t *sum = calloc(m + 1, sizeof *sum);         /* slot: 1 more than the look; look: per picture; first, number, sum: per look */
    if (slot && look && sum) {
        for (int64_t x = 0; x < m; x++) {
            const uint64_t *p = picture(t, ids[x]);
            uint64_t h = 0;
            for (int a = 0; a < nw; a++) h = mix(h, p[w[a] * BLOCK] & sel[w[a]]);
            int64_t at = hash(h) & (room - 1);
            for (; slot[at]; at = (at + 1) & (room - 1)) {
                const uint64_t *q = picture(t, ids[first[slot[at] - 1]]);
                int a = 0;
                while (a < nw && !((p[w[a] * BLOCK] ^ q[w[a] * BLOCK]) & sel[w[a]])) a++;
                if (a == nw) break;
            }
            if (!slot[at]) { first[n] = (uint32_t)x; slot[at] = (uint32_t)++n; }
            look[x] = slot[at] - 1;
            sum[look[x]] += ms[x];
        }
        for (int64_t y = 0; y < n; y++) if (sum[y] >= least) { number[y] = (uint32_t)found; size[found++] = 0; }
        for (int64_t x = 0; x < m; x++) if (sum[look[x]] >= least) size[number[look[x]]]++;
        for (int64_t y = 0, c = 0; y < n; y++) {        /* from here on `first` says where the next picture of a look goes */
            if (sum[y] >= least) { first[y] = (uint32_t)c; c += size[number[y]]; }
        }
        for (int64_t x = 0; x < m; x++) if (sum[look[x]] >= least) out[first[look[x]]++] = (uint32_t)x;
    } else found = -1;
    free(slot); free(look); free(sum);
    return found;
}

/* How long the k pictures with these numbers were up under each number outside `own`, as spread() counts it: 256 numbers for each version. */
void taken(const table *t, const uint32_t *ids, int64_t k, const uint64_t *own, const uint64_t *cap, uint64_t *out) {
    for (int64_t j = 0; j < k; j++)
        for (uint32_t l = t->from[ids[j]], x = t->list[t->sort[ids[j]]]; l < t->from[ids[j] + 1]; l++, x++)
            if (counts(t, t->sort[ids[j]], x, own, cap)) out[256 * t->version[t->kind[x]] + t->screen[t->kind[x]]] += t->ms[l];
}

/* The dots in which picture q differs from `pic`, with both bits set. As a bit plane (`as` 2 or 3, see seen()) `pic` has the low bit of each dot. */
static inline uint64_t unlike(uint64_t q, uint64_t pic, int as) {
    if (!as) return q ^ pic;
    uint64_t x = (seen(q, as) ^ pic) & LOW;
    return x | x << 1;
}

/* The dots that look as in `pic` in so many of the m pictures `ids`, each of which counts `much`, that it comes to at least least[x]: one dot
   set for each of these k numbers. `mode` as in alike(). The sums are kept as one dot set per binary digit. */
void agreeing(const table *t, const uint64_t *pic, const uint32_t *ids, const uint32_t *much, int m, int k, const uint64_t *least, uint64_t *out, int mode) {
    uint64_t digit[64][W];
    int used = 0;
    for (int i = 0; i < m; i++) {
        const uint64_t *q = picture(t, ids[i]);
        uint64_t on[W], carry[W], any = 1;
        for (int a = 0; a < W; a++) {
            uint64_t x = unlike(q[a * BLOCK], pic[a], mode);
            on[a] = ~(x | x >> 1) & LOW;
            if (mode) on[a] |= ~unlike(q[a * BLOCK], pic[a], 3) & LOW;
        }
        for (int l = 0; much[i] >> l; l++, any = 1) if (much[i] >> l & 1) {
            memcpy(carry, on, sizeof on);
            for (int j = l; any; j++) {
                while (used <= j) memset(digit[used++], 0, sizeof digit[0]);
                any = 0;
                for (int a = 0; a < W; a++) {
                    uint64_t c = digit[j][a] & carry[a];
                    digit[j][a] ^= carry[a];
                    any |= carry[a] = c;
                }
            }
            if (l == 31) break;
        }
    }
    for (int x = 0; x < k; x++) for (int a = 0; a < W; a++) {
        uint64_t above = 0, level = used < 64 && least[x] >> used ? 0 : LOW;
        for (int j = used - 1; j >= 0; j--) {
            if (least[x] >> j & 1) level &= digit[j][a];
            else { above |= level & digit[j][a]; level &= ~digit[j][a]; }
        }
        out[(int64_t)x * W + a] = above | level;
    }
}

/* For k dot sets given as in barred(): for how long the m pictures `ids`, each up for `ms`, look like `pic` in all the other dots.
   `mode`: 0 in all four levels, 2 in either bit plane */
void alike(const table *t, const uint64_t *pic, int k, const uint64_t *diff, const uint32_t *ids, const uint32_t *ms, int m, uint64_t *out, int mode) {
    memset(out, 0, (size_t)k * sizeof *out);
    for (int i = 0; i < m; i++) {
        const uint64_t *q = picture(t, ids[i]);
        uint64_t x[2][W];
        for (int a = 0; a < W; a++) { x[0][a] = unlike(q[a * BLOCK], pic[a], mode); x[1][a] = unlike(q[a * BLOCK], pic[a], 3); }
        for (int j = 0; j < k; j++) {
            const uint64_t *d = diff + (int64_t)j * W;
            for (int turn = 0; turn < (mode ? 2 : 1); turn++) {
                int a = 0;
                while (a < W && !(x[turn][a] & ~d[a])) a++;
                if (a == W) { out[j] += ms[i]; break; }
            }
        }
    }
}

/* Which of k dot sets, given by the dots outside them (`diff`, 2 bits per dot, both set), leave no safe mask for `pic`: if a foreign picture
   agrees with `pic` in all of the set, every mask that lies in it matches that one too. `allow`: per version, the foreign time that is still
   allowed; `cap`: the same for every single number, 256 per version. `mode` as in alike(). Sets bad[j] to 1 where one is exceeded. */
void barred(const table *t, const uint64_t *pic, int k, const uint64_t *diff, const uint64_t *own, const uint64_t *allow, const uint64_t *cap, uint8_t *bad, int mode) {
    int64_t nv = t->nv;
    int left = 0, was = 0, live[4096], first[4096], order[W], turns = mode ? 2 : 1;
    uint64_t part[256], any[W], *sum;
    uint64_t **rows = calloc((size_t)k * nv, sizeof *rows);
    uint8_t far[256];
    if (k > 4096 || !rows || !(sum = calloc((size_t)k * nv, sizeof *sum))) { free(rows); return; }
    for (int j = 0; j < k; j++) if (!bad[j]) {
        int least = 65;
        for (int a = 0; a < W; a++) {
            int c = __builtin_popcountll(diff[(int64_t)j * W + a]) + (pic[a] ? 0 : 32);      /* the words most pictures fail on */
            if (c < least) { least = c; first[j] = a; }
        }
        live[left++] = j;
    }
    for (int64_t i = 0; i < t->n && left; i++) {
        if (left * 2 < was || !was) {         /* dots in which no pair that is left differs: most pictures fail on these at once */
            int count[W];
            memset(any, 0, sizeof any);
            for (int l = 0; l < left; l++) for (int a = 0; a < W; a++) any[a] |= diff[(int64_t)live[l] * W + a];
            for (int a = 0; a < W; a++) count[a] = __builtin_popcountll(any[a]) + (pic[a] ? 0 : 32), order[a] = a;
            for (int a = 1; a < W; a++) for (int c = a; c && count[order[c]] < count[order[c - 1]]; c--) {
                int x = order[c]; order[c] = order[c - 1]; order[c - 1] = x;
            }
            was = left;
        }
        const uint64_t *q = picture(t, i);
        int timed = 0, may[2] = {0, 0};
        for (int turn = 0; turn < turns; turn++) {
            int as = turn ? 3 : mode, b = 0;
            while (b < W && !(unlike(q[order[b] * BLOCK], pic[order[b]], as) & ~any[order[b]])) b++;
            may[turn] = b == W;
        }
        if (!may[0] && !may[1]) continue;
        for (int l = 0; l < left; l++) {
            const uint64_t *d = diff + (int64_t)live[l] * W;
            int hit = 0;
            for (int turn = 0; turn < turns && !hit; turn++) if (may[turn]) {
                int a = first[live[l]], as = turn ? 3 : mode;
                if (unlike(q[a * BLOCK], pic[a], as) & ~d[a]) continue;
                for (a = 0; a < W && !(unlike(q[a * BLOCK], pic[a], as) & ~d[a]); a++);
                hit = a == W;
            }
            if (!hit) continue;
            if (!timed) {
                memset(part, 0, nv * sizeof *part);
                if (!foreign(t, i, own, part)) break;
                timed = 1;
            }
            int over = 0;
            memset(far, 0, nv);
            spread(t, i, own, cap, rows + live[l] * nv, far);
            for (int64_t v = 0; v < nv; v++) {
                if (far[v]) over = 1;
                sum[live[l] * nv + v] += part[v];
                if (sum[live[l] * nv + v] > allow[v]) over = 1;
            }
            if (over) { bad[live[l]] = 1; live[l--] = live[--left]; }
        }
    }
    for (int64_t j = 0; j < k * nv; j++) free(rows[j]);
    free(rows);
    free(sum);
}
