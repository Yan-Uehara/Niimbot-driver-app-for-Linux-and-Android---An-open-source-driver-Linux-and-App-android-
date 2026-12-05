/* Test helper: write CUPS raster pages with a centred black bar that is 8 dots
 * wide and 20 rows long at 203 dpi (scaled to the raster's resolution).
 * usage: mkraster PAGES BPP COLORSPACE(3=K,0=W,18=SW,19=sRGB,6=CMYK) WIDTH203 [XRES YRES] > out.ras
 * WIDTH203 is the page width in 203-dpi dots. */
#include <cups/raster.h>
#include <stdlib.h>
#include <string.h>
int main(int argc, char **argv) {
  if (argc != 5 && argc != 7) return 2;
  int pages = atoi(argv[1]), bpp = atoi(argv[2]), cs = atoi(argv[3]);
  unsigned xres = argc == 7 ? atoi(argv[5]) : 203, yres = argc == 7 ? atoi(argv[6]) : 203;
  unsigned w = atoi(argv[4]) * xres / 203, rows = 20 * yres / 203, bar = 8 * xres / 203;
  cups_raster_t *r = cupsRasterOpen(1, CUPS_RASTER_WRITE);
  cups_page_header2_t h; memset(&h, 0, sizeof h);
  h.cupsWidth = w; h.cupsHeight = rows; h.HWResolution[0] = xres; h.HWResolution[1] = yres;
  h.cupsBitsPerPixel = bpp; h.cupsBitsPerColor = bpp >= 24 ? 8 : bpp; h.cupsColorOrder = CUPS_ORDER_CHUNKED;
  h.cupsColorSpace = (cups_cspace_t)cs; h.NumCopies = 1;
  h.cupsBytesPerLine = bpp == 1 ? (w + 7) / 8 : w * (bpp / 8);
  int ink = cs == CUPS_CSPACE_K || cs == CUPS_CSPACE_CMYK;
  unsigned char *line = malloc(h.cupsBytesPerLine);
  for (int p = 0; p < pages; p++) {
    cupsRasterWriteHeader2(r, &h);
    for (unsigned y = 0; y < h.cupsHeight; y++) {
      memset(line, (bpp == 1 || ink) ? (ink ? 0 : 0xFF) : 0xFF, h.cupsBytesPerLine);
      for (unsigned x = w / 2 - bar / 2; x < w / 2 + bar / 2; x++) {   /* black bar */
        if (bpp == 1) { if (ink) line[x / 8] |= 0x80 >> (x & 7); else line[x / 8] &= ~(0x80 >> (x & 7)); }
        else if (bpp == 8) line[x] = ink ? 255 : 0;
        else if (bpp == 24) memset(line + x * 3, 0, 3);
        else { memset(line + x * 4, 0, 3); line[x * 4 + 3] = 255; }
      }
      cupsRasterWritePixels(r, line, h.cupsBytesPerLine);
    }
  }
  cupsRasterClose(r); free(line); return 0;
}
