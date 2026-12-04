#!/bin/sh
# Render the board from every side for a visual review, bare and (if case/kicad_case.py has added
# CASE1) inside its case.  Writes out/views/board_*.png and out/views/cased_*.png.
#   KICAD_CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli sh tools/render_views.sh [basic|high]
set -e
cd "$(dirname "$0")/.."
K=${KICAD_CLI:-kicad-cli}
Q=${1:-high}
B=usb_switch.kicad_pcb
mkdir -p out/views
# a copy of the board without the case footprint, for the bare-board views (same folder, so
# ${KIPRJMOD} model paths still resolve)
BARE=.render_bare.kicad_pcb
python3 - "$B" "$BARE" <<'EOF'
import sys
src = open(sys.argv[1]).read()
i = src.find('(property "Reference" "CASE1"')
if i >= 0:
    s = src.rfind('(footprint ', 0, i)
    d, j = 0, s
    while True:
        c = src[j]
        d += c == '('
        d -= c == ')'
        if c == ')' and d == 0:
            break
        j += 1
    src = src[:s] + src[j + 1:]
open(sys.argv[2], 'w').write(src)
EOF
r() {  # name, board file, args...
    n=$1; f=$2; shift 2
    $K pcb render --quality "$Q" -w 2000 -h 1300 --background opaque "$@" -o "out/views/$n.png" "$f" >/dev/null 2>&1 \
        || echo "render $n failed"
}
r board_top            $BARE --side top --zoom 0.95
r board_bottom         $BARE --side bottom --zoom 0.95
r board_iso_front_right $BARE --rotate '-50,0,-35' --zoom 0.85 --perspective
r board_iso_front_left  $BARE --rotate '-50,0,35' --zoom 0.85 --perspective
r board_iso_back_left   $BARE --rotate '-50,0,145' --zoom 0.85 --perspective
r board_iso_back_right  $BARE --rotate '-50,0,-145' --zoom 0.85 --perspective
r board_front_low       $BARE --rotate '-80,0,0' --zoom 0.9
r board_front_closeup   $BARE --rotate '-65,0,-20' --zoom 2.2 --perspective
r board_side            $BARE --rotate '-85,0,90' --zoom 1.8
if grep -q '"Reference" "CASE1"' $B; then
    r cased_iso_front  $B --rotate '-50,0,-35' --zoom 0.85 --perspective
    r cased_iso_back   $B --rotate '-50,0,150' --zoom 0.85 --perspective
    r cased_top        $B --side top --zoom 0.9
fi
rm -f $BARE
ls out/views/board_*.png out/views/cased_*.png 2>/dev/null
