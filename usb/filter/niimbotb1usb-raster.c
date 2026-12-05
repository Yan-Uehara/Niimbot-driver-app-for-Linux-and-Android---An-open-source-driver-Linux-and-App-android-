/*
 * NIIMBOT B1 CUPS raster -> binary PBM P4 filter, USB driver copy (1.0.0).
 *
 * Usage (CUPS filter convention): niimbotb1usb-raster job user title copies options [file]
 * Reads CUPS raster from the file in argv[6], or from stdin, and writes one
 * 384-dot-wide PBM P4 page per raster page to stdout.
 *
 * - Supports chunked 1-bit K/W/SW, 8-bit K/W/SW, 24-bit RGB/sRGB/AdobeRGB and
 *   32-bit CMYK.
 * - Never stretches: a page rendered at any resolution other than 203 x 203 dpi
 *   is resampled to 203 x 203 dpi (reductions keep thin lines), so it prints at
 *   its true physical size with its aspect ratio kept, in both directions.
 * - Physical orientation: the B1 paper is at most 50 mm wide (48 mm printable)
 *   and the label length runs along the paper. A page wider than the paper
 *   whose other side fits across it (e.g. a custom size entered as 80 x 48 mm)
 *   is a label lying on its side: it is turned 90 degrees (counter-clockwise,
 *   like *LandscapeOrientation: Plus90) instead of cut.
 * - Width: narrower pages are centred; a page up to 50 mm wide loses its side
 *   margins only when they are blank; anything else wider than the head is
 *   reduced uniformly to the 384 dots (proportions kept, nothing cut) with a
 *   warning.
 * Copies are not generated here: CUPS makes them (cupsManualCopies True).
 */
#include <cups/raster.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>

#define HEAD_DOTS 384u
#define HEAD_BYTES (HEAD_DOTS / 8u)
#define PAPER_DOTS 402u   /* 50 mm (400 dots) + rounding: the widest B1 paper */
#define B1_DPI 203u
#define MAX_ROWS 65535u

typedef struct {
    unsigned w, h;
    size_t stride;
    unsigned char *bits;   /* 1 = black, most significant bit first */
} bitmap_t;

static int bm_alloc(bitmap_t *b, unsigned w, unsigned h) {
    b->w = w;
    b->h = h;
    b->stride = (w + 7) / 8;
    b->bits = calloc(b->stride ? b->stride : 1, h ? h : 1);
    return b->bits != NULL;
}
static void bm_free(bitmap_t *b) {
    free(b->bits);
    b->bits = NULL;
}
static int bm_get(const bitmap_t *b, unsigned x, unsigned y) {
    return (b->bits[(size_t)y * b->stride + x / 8] >> (7 - (x & 7))) & 1;
}
static void bm_set(bitmap_t *b, unsigned x, unsigned y) {
    b->bits[(size_t)y * b->stride + x / 8] |= (unsigned char)(0x80 >> (x & 7));
}

/* Luminance colour spaces: 0 = black, max = white. */
static int is_lum(cups_cspace_t cs) {
    return cs == CUPS_CSPACE_W || cs == CUPS_CSPACE_SW;
}
/* Ink colour space: 0 = no ink (white), max = black. */
static int is_ink(cups_cspace_t cs) {
    return cs == CUPS_CSPACE_K;
}
static int is_rgb(cups_cspace_t cs) {
    return cs == CUPS_CSPACE_RGB || cs == CUPS_CSPACE_SRGB ||
           cs == CUPS_CSPACE_ADOBERGB;
}
static int is_cmyk(cups_cspace_t cs) {
    return cs == CUPS_CSPACE_CMYK;
}

/* Dots at 203 dpi for `n` dots at `res` dpi (rounded, at least 1). */
static unsigned at_b1_dpi(unsigned n, unsigned res) {
    if (!res || res == B1_DPI) return n;
    unsigned long long v = ((unsigned long long)n * B1_DPI + res / 2) / res;
    return v ? (unsigned)v : 1u;
}

/* Is pixel x of a raster line black? */
static int pixel_black(const unsigned char *line, unsigned x, int one_bit, int eight_bit,
                       cups_cspace_t cs) {
    if (one_bit) {
        /* Most-significant pixel first. K: 1 = black; W/SW: 1 = white. */
        int bit = (line[x / 8] >> (7 - (x & 7))) & 1;
        return is_ink(cs) ? bit : !bit;
    }
    if (eight_bit)
        return is_ink(cs) ? line[x] >= 128 : line[x] < 128;
    if (is_rgb(cs)) {
        const unsigned char *p = line + x * 3;
        int lum = (299 * p[0] + 587 * p[1] + 114 * p[2]) / 1000;
        return lum < 128;
    }
    const unsigned char *p = line + x * 4;
    int c = p[0], m = p[1], yy = p[2], k = p[3];
    int r = 255 - (c + k > 255 ? 255 : c + k);
    int g = 255 - (m + k > 255 ? 255 : m + k);
    int b = 255 - (yy + k > 255 ? 255 : yy + k);
    int lum = (299 * r + 587 * g + 114 * b) / 1000;
    return lum < 128;
}

/* Source range [a0, a1) covered by output dot j of n (source length len).
 * Enlarging: nearest dot (centre sampling). Reducing: every source dot it
 * covers, so thin lines and text strokes are never lost (OR pooling). */
static void span(unsigned j, unsigned n, unsigned len, unsigned *a0, unsigned *a1) {
    if (n < len) {
        *a0 = (unsigned)((unsigned long long)j * len / n);
        *a1 = (unsigned)((unsigned long long)(j + 1) * len / n);
        if (*a1 <= *a0) *a1 = *a0 + 1;
    } else {
        *a0 = (unsigned)(((2ull * j + 1) * len) / (2ull * n));
        *a1 = *a0 + 1;
    }
    if (*a0 >= len) *a0 = len - 1;
    if (*a1 > len) *a1 = len;
}

/* Resize `src` to nw x nh. */
static int resample(const bitmap_t *src, unsigned nw, unsigned nh, bitmap_t *dst) {
    if (!bm_alloc(dst, nw, nh)) return 0;
    for (unsigned j = 0; j < nh; j++) {
        unsigned y0, y1;
        span(j, nh, src->h, &y0, &y1);
        for (unsigned i = 0; i < nw; i++) {
            unsigned x0, x1;
            span(i, nw, src->w, &x0, &x1);
            int black = 0;
            for (unsigned sy = y0; sy < y1 && !black; sy++)
                for (unsigned sx = x0; sx < x1; sx++)
                    if (bm_get(src, sx, sy)) { black = 1; break; }
            if (black) bm_set(dst, i, j);
        }
    }
    return 1;
}

/* Turn 90 degrees counter-clockwise: the right edge becomes the top. */
static int rotate_ccw(const bitmap_t *src, bitmap_t *dst) {
    if (!bm_alloc(dst, src->h, src->w)) return 0;
    for (unsigned y = 0; y < src->h; y++)
        for (unsigned x = 0; x < src->w; x++)
            if (bm_get(src, x, y)) bm_set(dst, y, src->w - 1 - x);
    return 1;
}

/* Any ink in columns [x0, x1)? */
static int has_ink_cols(const bitmap_t *b, unsigned x0, unsigned x1) {
    for (unsigned y = 0; y < b->h; y++)
        for (unsigned x = x0; x < x1; x++)
            if (bm_get(b, x, y)) return 1;
    return 0;
}

static void replace(bitmap_t *b, bitmap_t *n) {
    bm_free(b);
    *b = *n;
}

int main(int argc, char **argv) {
    if (argc < 6 || argc > 7) {
        fprintf(stderr, "Usage: %s job-id user title copies options [file]\n", argv[0]);
        return 1;
    }
    int fd = 0;
    if (argc == 7) {
        fd = open(argv[6], O_RDONLY);
        if (fd < 0) {
            perror("ERROR: unable to open print file");
            return 1;
        }
    }

    cups_raster_t *ras = cupsRasterOpen(fd, CUPS_RASTER_READ);
    if (!ras) {
        fprintf(stderr, "ERROR: cannot open CUPS raster input\n");
        if (fd) close(fd);
        return 1;
    }

    cups_page_header2_t h;
    unsigned char *line = NULL, *pbm = NULL;
    bitmap_t src = {0}, img = {0}, tmp = {0};
    unsigned page = 0;
    int status = 0;

    while (cupsRasterReadHeader2(ras, &h)) {
        page++;
        unsigned w = h.cupsWidth, ht = h.cupsHeight;
        unsigned bpp = h.cupsBitsPerPixel;
        unsigned xres = h.HWResolution[0], yres = h.HWResolution[1];
        cups_cspace_t cs = h.cupsColorSpace;
        int one_bit = (bpp == 1 && (is_ink(cs) || is_lum(cs)));
        int eight_bit = (bpp == 8 && (is_ink(cs) || is_lum(cs)));
        unsigned need = one_bit ? (w + 7) / 8 : w * (bpp / 8);
        const char *how = "as is";

        if (!w || !ht ||
            h.cupsColorOrder != CUPS_ORDER_CHUNKED ||
            !(one_bit || eight_bit ||
              (is_rgb(cs) && bpp == 24) ||
              (is_cmyk(cs) && bpp == 32)) ||
            h.cupsBytesPerLine < need) {
            fprintf(stderr,
                    "ERROR: unsupported raster page %u: %ux%u, bpp=%u, colorspace=%d, order=%d, bytes/line=%u\n",
                    page, w, ht, bpp, cs, h.cupsColorOrder, h.cupsBytesPerLine);
            status = 1;
            break;
        }

        unsigned char *new_line = realloc(line, h.cupsBytesPerLine);
        if (!new_line) goto oom;
        line = new_line;

        /* 1. Decode the page into a 1-bit bitmap at its own resolution. */
        bm_free(&src);
        if (!bm_alloc(&src, w, ht)) goto oom;
        for (unsigned y = 0; y < ht; y++) {
            if (cupsRasterReadPixels(ras, line, h.cupsBytesPerLine) != h.cupsBytesPerLine) {
                fprintf(stderr, "ERROR: truncated raster page %u at row %u\n", page, y);
                status = 1;
                goto done;
            }
            for (unsigned x = 0; x < w; x++)
                if (pixel_black(line, x, one_bit, eight_bit, cs))
                    bm_set(&src, x, y);
        }

        /* 2. True size at 203 x 203 dpi. */
        unsigned out_w = at_b1_dpi(w, xres), out_h = at_b1_dpi(ht, yres);
        bm_free(&img);
        if (out_w == w && out_h == ht) {
            img = src;
            src.bits = NULL;
        } else {
            fprintf(stderr, "INFO: page %u is %ux%u dpi; resampled to 203x203 dpi (%ux%u dots) "
                    "so it prints at its true size\n", page, xres, yres, out_w, out_h);
            if (!resample(&src, out_w, out_h, &img)) goto oom;
        }

        /* 3. Physical orientation: a page wider than the paper whose length
         *    fits across it is a label lying on its side. */
        if (img.w > PAPER_DOTS && img.h <= PAPER_DOTS) {
            if (!rotate_ccw(&img, &tmp)) goto oom;
            replace(&img, &tmp);
            how = "turned 90 degrees (page wider than the paper)";
            fprintf(stderr, "INFO: page %u is %.1f x %.1f mm, wider than the B1 paper; turned 90 degrees "
                    "so its long side runs along the paper\n", page, out_w * 25.4 / B1_DPI,
                    out_h * 25.4 / B1_DPI);
        }

        /* 4. Fit the 384-dot head without cutting anything. */
        unsigned x0 = 0, dst_x0 = 0, cols = img.w;
        if (img.w > HEAD_DOTS) {
            unsigned side = (img.w - HEAD_DOTS) / 2;
            if (img.w <= PAPER_DOTS && !has_ink_cols(&img, 0, side) &&
                !has_ink_cols(&img, side + HEAD_DOTS, img.w)) {
                x0 = side;               /* blank side margins of a 50 mm page */
                cols = HEAD_DOTS;
            } else {
                unsigned nh = (unsigned)(((unsigned long long)img.h * HEAD_DOTS + img.w / 2) / img.w);
                if (!nh) nh = 1;
                fprintf(stderr, "WARNING: page %u is %.1f mm wide, more than the 48 mm the B1 head prints; "
                        "reduced to fit (proportions kept, nothing cut)\n", page, img.w * 25.4 / B1_DPI);
                if (!resample(&img, HEAD_DOTS, nh, &tmp)) goto oom;
                replace(&img, &tmp);
                cols = HEAD_DOTS;
                how = "reduced to the head width";
            }
        } else if (img.w < HEAD_DOTS) {
            dst_x0 = (HEAD_DOTS - img.w) / 2;
        }
        if (img.h > MAX_ROWS) {
            fprintf(stderr, "ERROR: page %u is %u dots long at 203 dpi; the B1 accepts up to %u\n",
                    page, img.h, MAX_ROWS);
            status = 1;
            break;
        }

        unsigned char *new_pbm = realloc(pbm, (size_t)HEAD_BYTES * img.h);
        if (!new_pbm) goto oom;
        pbm = new_pbm;
        memset(pbm, 0, (size_t)HEAD_BYTES * img.h);
        for (unsigned y = 0; y < img.h; y++) {
            unsigned char *drow = pbm + (size_t)y * HEAD_BYTES;
            for (unsigned i = 0; i < cols; i++)
                if (bm_get(&img, x0 + i, y)) {
                    unsigned d = dst_x0 + i;    /* PBM P4: bit 1 means black. */
                    drow[d / 8] |= (unsigned char)(0x80 >> (d & 7));
                }
        }

        if (printf("P4\n%u %u\n", HEAD_DOTS, img.h) < 0 ||
            fwrite(pbm, 1, (size_t)HEAD_BYTES * img.h, stdout) != (size_t)HEAD_BYTES * img.h ||
            fflush(stdout) != 0) {
            fprintf(stderr, "ERROR: writing PBM output failed\n");
            status = 1;
            break;
        }
        fprintf(stderr, "DEBUG: converted page %u: %ux%u dots at %ux%u dpi, %u bpp, colorspace %d "
                "-> PBM P4 %ux%u at 203 dpi (%s)\n", page, w, ht, xres, yres, bpp, cs, HEAD_DOTS, img.h, how);
    }
    goto done;

oom:
    fprintf(stderr, "ERROR: out of memory\n");
    status = 1;

done:
    cupsRasterClose(ras);
    if (fd) close(fd);
    free(line);
    free(pbm);
    bm_free(&src);
    bm_free(&img);
    if (!status && !page) {
        fprintf(stderr, "ERROR: no raster pages received\n");
        status = 1;
    }
    return status;
}
