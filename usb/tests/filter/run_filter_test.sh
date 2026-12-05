#!/usr/bin/env bash
# Builds the raster filter and checks every supported colour format and page
# width and resolution: the centred 8-dot x 20-row bar must land on head dots
# 188..195 over exactly 20 rows every time (no stretching at any resolution).
set -euo pipefail
HERE="$(cd -- "$(dirname -- "$0")" && pwd)"
ROOT="$(cd -- "$HERE/../.." && pwd)"
OUT="$(mktemp -d)"; trap 'rm -rf "$OUT"' EXIT
# shellcheck disable=SC2046  # cups-config output must be word-split into flags
cc -O2 -Wall -Wextra -Werror -o "$OUT/filter" "$ROOT/filter/niimbotb1usb-raster.c" $(cups-config --cflags --libs)
# shellcheck disable=SC2046
cc -O2 -o "$OUT/mkraster" "$HERE/mkraster.c" $(cups-config --cflags --libs)
fail=0
check() {  # name bpp colorspace width [file|"xres yres"]
    local res=(); [[ "${5:-}" =~ ^[0-9]+\ [0-9]+$ ]] && read -r -a res <<<"$5"
    "$OUT/mkraster" 2 "$2" "$3" "$4" "${res[@]}" > "$OUT/in.ras"
    local rc=0
    if [[ "${5:-}" == file ]]; then
        "$OUT/filter" 1 u t 1 "" "$OUT/in.ras" > "$OUT/out.pbm" 2>"$OUT/err" </dev/null || rc=$?
    else
        "$OUT/filter" 1 u t 1 "" < "$OUT/in.ras" > "$OUT/out.pbm" 2>"$OUT/err" || rc=$?
    fi
    if (( rc != 0 )); then echo "FAIL $1 (filter exit $rc)"; sed 's/^/     /' "$OUT/err"; fail=1; return; fi
    if python3 - "$OUT/out.pbm" 2>"$OUT/err" <<'PY'
import sys
data = open(sys.argv[1], "rb").read()
pages = data.split(b"P4\n384 20\n")[1:]
assert len(pages) == 2, f"{len(pages)} pages"
expected = bytearray(48); expected[23] = 0x0F; expected[24] = 0xF0
for p in pages:
    assert len(p) == 48 * 20, len(p)
    for y in range(20):
        assert p[48*y:48*y+48] == expected, (y, p[48*y:48*y+48].hex())
PY
    then echo "OK   $1"; else echo "FAIL $1 (wrong output)"; tail -1 "$OUT/err" | sed 's/^/     /'; fail=1; fi
}
check "1-bit K, 384 dots"            1 3 384
check "1-bit W, 384 dots"            1 0 384
check "8-bit K (ink), 384 dots"      8 3 384
check "8-bit W (luminance)"          8 0 384
check "8-bit sGray"                  8 18 384
check "24-bit sRGB"                  24 19 384
check "32-bit CMYK"                  32 6 384
check "narrow page 380 dots, centred" 1 3 380
check "50 mm page, blank side margins dropped" 1 3 400
check "raster file given in argv[6]" 1 3 384 file
check "406x406 dpi page, same size"  1 3 384 "406 406"
check "203x406 dpi (not stretched)"  1 3 384 "203 406"
check "406x203 dpi (not stretched)"  8 0 384 "406 203"

# ---- page geometry (1.0.0): never cut, never distort ---------------------------
# shellcheck disable=SC2046
cc -O2 -o "$OUT/mkpage" "$HERE/mkpage.c" $(cups-config --cflags --libs)
geom() {  # label width height expected: "WxH corner"
  local label="$1" w="$2" ht="$3" want="$4" got
  "$OUT/mkpage" "$w" "$ht" > "$OUT/p.ras"
  "$OUT/filter" 1 u t 1 "" < "$OUT/p.ras" > "$OUT/p.pbm" 2>"$OUT/p.err" || { echo "FAIL $label (filter error)"; fail=1; return; }
  got="$(python3 - "$OUT/p.pbm" <<'PY'
import sys
data = open(sys.argv[1], "rb").read()
parts = data.split(b"\n", 2)
w, h = map(int, parts[1].split()); bits = parts[2]
stride = (w + 7) // 8
def ink(x, y): return (bits[y * stride + x // 8] >> (7 - x % 8)) & 1
cols = [x for x in range(w) if any(ink(x, y) for y in range(h))]
x0, x1 = cols[0], cols[-1]
frame = all(ink(x0, y) or ink(x0 + 1, y) for y in range(2, h - 2)) and \
        all(ink(x1, y) or ink(x1 - 1, y) for y in range(2, h - 2)) and \
        all(ink(x, 0) or ink(x, 1) for x in range(x0 + 2, x1 - 2)) and \
        all(ink(x, h - 1) or ink(x, h - 2) for x in range(x0 + 2, x1 - 2))
def block(xa, ya):
    return all(ink(x, y) for x in range(xa, xa + 3) for y in range(ya, ya + 3))
corner = ("top-right" if block(x1 - 4, 2) else "top-left" if block(x0 + 2, 2) else
          "bottom-left" if block(x0 + 2, h - 5) else "bottom-right" if block(x1 - 4, h - 5) else "?")
print(f"{x1 - x0 + 1}x{h} {corner}" + ("" if frame else " frame-cut"))
PY
)"
  if [[ "$got" == "$want" ]]; then echo "OK   $label: $got"; else echo "FAIL $label: got '$got', want '$want'"; fail=1; fi
}
geom "48 x 30 mm page, as is"                     384 240 "384x240 top-right"
geom "50 x 30 mm page with ink at the edges, reduced" 400 240 "384x230 top-right"
geom "30 x 20 mm page, centred"                    240 160 "240x160 top-right"
geom "80 x 48 mm custom page, turned 90 degrees"   640 384 "384x640 top-left"
geom "80 x 50 mm custom page, turned and fitted"   640 400 "384x614 top-left"
geom "80 x 80 mm page, reduced (no side fits)"     640 640 "384x384 top-right"
geom "48 x 1000 mm continuous page"                384 7992 "384x7992 top-right"
exit $fail
