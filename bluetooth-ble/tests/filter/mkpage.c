/* Test helper: one 1-bit K CUPS raster page, WIDTH x HEIGHT dots, with a
 * 2-dot frame on every edge (cropping removes part of it) and a 10x10 block
 * in the top-right corner (shows where the page's corner ended up).
 * usage: mkpage WIDTH HEIGHT > out.ras */
#include <cups/raster.h>
#include <stdlib.h>
#include <string.h>
int main(int argc, char **argv) {
  if (argc != 3) return 2;
  unsigned w = atoi(argv[1]), ht = atoi(argv[2]);
  cups_raster_t *r = cupsRasterOpen(1, CUPS_RASTER_WRITE);
  cups_page_header2_t h; memset(&h, 0, sizeof h);
  h.cupsWidth = w; h.cupsHeight = ht; h.HWResolution[0] = h.HWResolution[1] = 203;
  h.cupsBitsPerPixel = h.cupsBitsPerColor = 1; h.cupsColorOrder = CUPS_ORDER_CHUNKED;
  h.cupsColorSpace = CUPS_CSPACE_K; h.NumCopies = 1; h.cupsBytesPerLine = (w + 7) / 8;
  unsigned char *line = malloc(h.cupsBytesPerLine);
  cupsRasterWriteHeader2(r, &h);
  for (unsigned y = 0; y < ht; y++) {
    memset(line, 0, h.cupsBytesPerLine);
    for (unsigned x = 0; x < w; x++) {
      int ink = y < 2 || y >= ht - 2 || x < 2 || x >= w - 2 || (y < 10 && x >= w - 10);
      if (ink) line[x / 8] |= 0x80 >> (x & 7);
    }
    cupsRasterWritePixels(r, line, h.cupsBytesPerLine);
  }
  cupsRasterClose(r); free(line); return 0;
}
