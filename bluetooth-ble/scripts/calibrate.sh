#!/usr/bin/env bash
set -euo pipefail

# Calibrate a NIIMBOT B1 queue (Bluetooth LE driver), once per printer.
#   1. Length: prints a ruler (lines 0, 10 and 50 mm from the top, END bar at
#      the bottom); you measure it -> LengthScale (default 50 %).
#   2. Mode and check (when a correction is needed): the ruler is printed with
#      the correction; whether it comes out whole tells how the printer
#      behaves (LengthMode) and a second measurement fine-tunes LengthScale.
#   3. Top: after tearing the previous label at the tear bar, a label with a
#      ruler at its top; you read what is at the top edge -> StartFeed
#      ("Continuous Paper - Before First Label", default 5 mm).
# The feed of about 17 mm after a job on continuous paper comes from the
# printer firmware and is not changed. Values are saved as queue defaults
# and, if you agree, in the media profiles (/etc/niimbot-b1-ble/profiles.conf).
#   scripts/calibrate.sh [--queue NAME]
# Needs continuous paper loaded and the printer awake.

QUEUE=""
while (( $# )); do
    case "$1" in
        --queue) QUEUE="${2:?--queue needs a name}"; shift ;;
        -h|--help) sed -n '4,17p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;;
    esac
    shift
done
if [[ ! -t 0 ]]; then
    echo "Run this in a terminal: it asks you to measure the printed labels." >&2
    exit 1
fi
if [[ $EUID -eq 0 ]]; then SUDO=; else SUDO=sudo; fi

mapfile -t QUEUES < <(LC_ALL=C lpstat -v 2>/dev/null | sed -n 's/^device for \([^:]*\): niimbotble:.*$/\1/p' || true)
if [[ -z "$QUEUE" ]]; then
    if (( ${#QUEUES[@]} == 0 )); then
        echo "No NIIMBOT queue found. Add the printer first: scripts/auto-add-printer.sh"
        exit 1
    elif (( ${#QUEUES[@]} == 1 )); then
        QUEUE="${QUEUES[0]}"
    else
        echo "NIIMBOT queues:"
        for i in "${!QUEUES[@]}"; do echo "  $((i+1))) ${QUEUES[$i]}"; done
        read -r -p "Which one? [1] " n
        n="${n:-1}"
        [[ "$n" =~ ^[0-9]+$ ]] && (( n >= 1 && n <= ${#QUEUES[@]} )) || { echo "Invalid choice."; exit 1; }
        QUEUE="${QUEUES[$((n-1))]}"
    fi
fi
LC_ALL=C lpstat -v "$QUEUE" >/dev/null 2>&1 || { echo "Queue '$QUEUE' not found."; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
MM=2.834646   # PostScript points per millimetre
SCALE_MIN=25
SCALE_MAX=150

wait_job() {  # wait until the job printed (or failed)
    local job="$1"
    for _ in $(seq 1 240); do
        LC_ALL=C lpstat -o "$QUEUE" 2>/dev/null | grep -q "^$job " || return 0
        sleep 1
    done
    echo "The job is still waiting; check that the printer is on, then continue."
}

print_label() {  # file size options...
    local file="$1" size="$2"; shift 2
    local out job
    out="$(lp -d "$QUEUE" -o PageSize="$size" -o print-scaling=none -o LabelType=Continuous "$@" "$file")"
    job="$(grep -o "$QUEUE-[0-9]*" <<<"$out" | head -n1)"
    echo "Printing ($job)..."
    wait_job "$job"
}

is_number_in() {  # value min max
    [[ "$1" =~ ^[0-9]+(\.[0-9]+)?$ ]] && awk -v v="$1" -v a="$2" -v b="$3" 'BEGIN{exit !(v>=a && v<=b)}'
}

ask_number() {  # prompt default min max -> echoes the number
    local prompt="$1" def="$2" min="$3" max="$4" v
    while true; do
        read -r -p "$prompt [$def]: " v
        v="${v:-$def}"; v="${v/,/.}"
        if is_number_in "$v" "$min" "$max"; then echo "$v"; return; fi
        echo "Enter a number between $min and $max." >&2
    done
}

ask_optional_number() {  # prompt min max -> echoes the number, or nothing on Enter
    local prompt="$1" min="$2" max="$3" v
    while true; do
        read -r -p "$prompt: " v
        v="${v/,/.}"
        [[ -z "$v" ]] && return 0
        if is_number_in "$v" "$min" "$max"; then echo "$v"; return; fi
        echo "Enter a number between $min and $max, or just Enter." >&2
    done
}

ask_yes_no() {  # prompt -> exit status 0 for yes
    local v
    while true; do
        read -r -p "$1 [y/n]: " v
        case "$v" in
            [yYsS]*) return 0 ;;
            [nN]*) return 1 ;;
        esac
    done
}

clamp_scale() {  # percent -> integer within SCALE_MIN..SCALE_MAX
    awk -v s="$1" -v a="$SCALE_MIN" -v b="$SCALE_MAX" 'BEGIN{s=int(s+0.5); if(s<a)s=a; if(s>b)s=b; print s}'
}

# ---- Test labels ------------------------------------------------------------------
# Length ruler, 50 x 60 mm. Distances from the top edge (the end that comes out
# first): lines at 2 mm ("0"), 12 mm ("10") and 52 mm ("50"), END bar 57-59 mm.
cat > "$TMP/length.ps" <<PS
%!PS-Adobe-3.0
%%BoundingBox: 0 0 136 170
%%EndComments
<< /PageSize [136.06 170.08] >> setpagedevice
/mm { $MM mul } def
0 setgray 0.4 mm setlinewidth
/tick { /t exch def /y exch def
  5 mm y mm moveto 30 mm y mm lineto stroke
  /Helvetica-Bold findfont 4 mm scalefont setfont 32 mm y 1.4 sub mm moveto t show } def
58 (0) tick
48 (10) tick
8 (50) tick
5 mm 1 mm 38 mm 2 mm rectfill
/Helvetica-Bold findfont 3 mm scalefont setfont 32 mm 3.6 mm moveto (END) show
/Helvetica findfont 2.6 mm scalefont setfont
9 mm 38 mm moveto (B1 calibration: length) show
9 mm 34 mm moveto (measure line 0 to line 50) show
9 mm 30 mm moveto (centre to centre) show
showpage
PS

# Ruler at the TOP of a 50 x 40 mm label: the 0 line is its first row.
{
    echo "%!PS-Adobe-3.0"
    echo "%%BoundingBox: 0 0 136 113"
    echo "%%EndComments"
    echo "<< /PageSize [136.06 113.39] >> setpagedevice"
    echo "/mm { $MM mul } def"
    echo "0 setgray 0.25 mm setlinewidth"
    echo "20 mm 40 mm moveto 20 mm 25 mm lineto stroke"
    for d in $(seq 1 15); do
        if (( d % 5 == 0 )); then len=8; else len=4; fi
        echo "$((20 - len)) mm $((40 - d)) mm moveto 20 mm $((40 - d)) mm lineto stroke"
        if (( d % 5 == 0 )); then
            echo "/Helvetica-Bold findfont 3 mm scalefont setfont 22 mm $((40 - d)) mm 1 mm sub moveto ($d) show"
        fi
    done
    echo "0.5 mm setlinewidth 5 mm 39.75 mm moveto 43 mm 39.75 mm lineto stroke"
    echo "/Helvetica-Bold findfont 3 mm scalefont setfont 30 mm 36.4 mm moveto (0) show"
    echo "/Helvetica findfont 2.6 mm scalefont setfont"
    echo "4 mm 17 mm moveto (B1 calibration: top) show"
    echo "4 mm 13 mm moveto (read the number at the) show"
    echo "4 mm 10 mm moveto (top edge of this label) show"
    echo "showpage"
} > "$TMP/top.ps"

echo "Calibrating queue '$QUEUE' with continuous paper."
echo "Load continuous thermal paper, wake the printer and press Enter."
read -r _

# The length rulers start 6 mm lower so that a printer that cuts the top of
# a print (step 4) does not cut line 0.
RULER_FEEDS=(-o StartFeed=6)

# ---- Step 1: length -----------------------------------------------------------------
echo
echo "Step 1/3 - length. A 60 mm label with a ruler will be printed: lines marked"
echo "0, 10 and 50 (mm from the top) and a black END bar at the very bottom."
print_label "$TMP/length.ps" 50x60 -o LengthScale=100 "${RULER_FEEDS[@]}"
echo "Tear it off and measure centre to centre of the lines."
d50="$(ask_optional_number "Distance from line 0 to line 50 in mm (just Enter if line 50 is missing)" 10 200)"
if [[ -n "$d50" ]]; then
    SCALE="$(clamp_scale "$(awk -v d="$d50" 'BEGIN{print 5000/d}')")"
    measured="line 0 to 50 = $d50 mm"
else
    d10="$(ask_number "Distance from line 0 to line 10 in mm" 10 2 40)"
    SCALE="$(clamp_scale "$(awk -v d="$d10" 'BEGIN{print 1000/d}')")"
    measured="line 0 to 10 = $d10 mm"
fi
echo "Measured $measured -> length correction ${SCALE}%."
if (( SCALE <= 60 )); then
    echo "Your B1 prints about $(awk -v s="$SCALE" 'BEGIN{printf "%.1f", 100/s}')x as tall as it should. The driver sends"
    echo "rows exactly at 203 dpi; this comes from the printer's feed (seen with modified"
    echo "B1 firmware). The correction makes labels come out at the right size."
elif (( SCALE < 97 || SCALE > 103 )); then
    echo "Your B1's feed does not match its 203 dpi head; the correction compensates it."
fi

# ---- Step 2: mode and check -----------------------------------------------------------
MODE=Keep
if (( SCALE != 100 )); then
    echo
    echo "Step 2/3 - check. The ruler is printed again with the correction."
    if (( SCALE < 100 )); then
        # A shorter label is right for a printer that prints every row it gets
        # (it then comes out whole); a printer that stops at the label length
        # cuts it, and needs the length kept with the image fitted into it.
        print_label "$TMP/length.ps" 50x60 -o LengthScale="$SCALE" -o LengthMode=Shorten "${RULER_FEEDS[@]}"
        if ask_yes_no "Did the WHOLE ruler come out, line 50 and the black END bar included?"; then
            MODE=Shorten
        else
            MODE=Keep
            echo "Your B1 stops at the label length: printing again keeping the length."
            print_label "$TMP/length.ps" 50x60 -o LengthScale="$SCALE" -o LengthMode=Keep "${RULER_FEEDS[@]}"
        fi
    else
        print_label "$TMP/length.ps" 50x60 -o LengthScale="$SCALE" "${RULER_FEEDS[@]}"
    fi
    d50b="$(ask_optional_number "Distance from line 0 to line 50 now, in mm (just Enter if line 50 is missing)" 10 200)"
    if [[ -n "$d50b" ]]; then
        SCALE="$(clamp_scale "$(awk -v s="$SCALE" -v d="$d50b" 'BEGIN{print s*50/d}')")"
        echo "Fine-tuned length correction: ${SCALE}% (mode: $MODE)."
    else
        echo "Line 50 still missing: keeping ${SCALE}% (mode: $MODE). If labels are still"
        echo "cut, try Print Speed 1 (sudo lpadmin -p $QUEUE -o PrintSpeed=1) and run this again."
    fi
else
    echo "No length correction needed."
fi
LEN_OPTS=(-o "LengthScale=$SCALE" -o "LengthMode=$MODE")

# ---- Step 3: top -------------------------------------------------------------------------
echo
echo "Step 3/3 - top. Tear the last label off at the tear bar and leave the paper as"
echo "it is. A label with a ruler at its TOP will be printed (its thick 0 line is the"
echo "first row of the label)."
print_label "$TMP/top.ps" 50x40 "${LEN_OPTS[@]}" -o StartFeed=0
echo "Tear it off and look at its TOP edge."
echo "Which number of the ruler is at the top edge? 0 if the thick 0 line is there"
echo "complete (between numbers is fine, e.g. 3.5)."
top_cut="$(ask_number "Number at the top edge" 0 0 15)"
if awk -v c="$top_cut" 'BEGIN{exit !(c>0)}'; then
    START="$(awk -v c="$top_cut" 'BEGIN{f=int(c+0.999)+1; if(f>20)f=20; print f}')"
    echo "Your B1 pulls the paper back before printing and the first ${top_cut} mm were printed"
    echo "where there is no paper yet: prints will start ${START} mm lower (StartFeed +${START} mm)."
else
    START=0
    echo "The top is complete: StartFeed 0 mm."
fi

# ---- Save -----------------------------------------------------------------------
echo
read -r -p "Make continuous paper the default paper type of '$QUEUE'? [y/N] " make_default
OPTS=("${LEN_OPTS[@]}" -o "StartFeed=$START")
[[ "$make_default" =~ ^[yYsS] ]] && OPTS+=(-o LabelType=Continuous)
$SUDO lpadmin -p "$QUEUE" "${OPTS[@]}"
echo
echo "Saved for '$QUEUE': LengthScale=${SCALE}% LengthMode=$MODE StartFeed=${START} mm" \
     "$([[ "$make_default" =~ ^[yYsS] ]] && echo 'LabelType=Continuous')"

PROFILES=/etc/niimbot-b1-ble/profiles.conf
if [[ -f "$PROFILES" ]]; then
    read -r -p "Use LengthScale ${SCALE}% (all profiles) and StartFeed ${START} mm (continuous profile) in $PROFILES too? [y/N] " upd
    if [[ "$upd" =~ ^[yYsS] ]]; then
        $SUDO sed -i -E "s/^(LengthScale=).*/\1${SCALE}/" "$PROFILES"
        $SUDO sed -i -E "/^\[continuous\]/,/^\[/ s/^(StartFeed=).*/\1${START}/" "$PROFILES"
        echo "Profiles updated."
    fi
fi
echo "Change them any time in the print dialog or with: sudo lpadmin -p $QUEUE -o StartFeed=N"
