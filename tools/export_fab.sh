#!/bin/sh
# Fab outputs for a quote/order: DRC report, Gerbers + drill (zipped), placement file, BOM,
# schematic PDF, STEP, renders.
#   KICAD_CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli sh tools/export_fab.sh
set -e
cd "$(dirname "$0")/.."
K=${KICAD_CLI:-kicad-cli}
# the STEP export and the renders take the 3D models from here (KiCad's own library)
export KICAD10_3DMODEL_DIR=${KICAD10_3DMODEL_DIR:-/Applications/KiCad/KiCad.app/Contents/SharedSupport/3dmodels}
B=usb_switch.kicad_pcb
mkdir -p out/gerbers
rm -f out/gerbers/*

$K pcb drc --refill-zones --severity-all -o out/drc.rpt $B >/dev/null
$K pcb export gerbers -o out/gerbers/ \
    -l F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts \
    --subtract-soldermask --no-x2 $B >/dev/null
$K pcb export drill -o out/gerbers/ --format excellon --excellon-separate-th \
    --generate-map --map-format gerberx2 $B >/dev/null
(cd out/gerbers && rm -f ../usb_switch-gerbers.zip && zip -q ../usb_switch-gerbers.zip *)
$K pcb export pos --format csv --units mm --side both --exclude-dnp -o out/usb_switch-pos.csv $B >/dev/null
# Mechanical model for the case design: every part has a 3D model (3dmodels/, see SOURCES.md)
$K pcb export step --force -o out/usb_switch.step $B >/dev/null 2>&1 || echo "STEP export failed"
# out/mech.json: replace the model boxes with the extents of the solids in that STEP
# (python tools/gen_pcb.py --mech-only rewrites it from the board first, if it is stale)
FC=${FREECADCMD:-/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd}
if [ -x "$FC" ]; then PROJECT="$PWD" "$FC" tools/step_boxes.py 2>&1 | grep '^step_boxes'
else echo "FreeCAD not found: out/mech.json keeps the model boxes from gen_pcb.py"; fi
# BOM with the LCSC numbers (JLCPCB assembly) and the schematic as a PDF
S=usb_switch.kicad_sch
$K sch export bom --fields 'Reference,Value,Footprint,MPN,LCSC,${QUANTITY},${DNP},Note' \
    --labels 'Reference,Value,Footprint,MPN,LCSC,Qty,DNP,Note' --group-by 'Value,Footprint,MPN,LCSC,Note' \
    --exclude-dnp -o out/usb_switch_bom.csv $S >/dev/null
# The same two files in the column layout JLCPCB and PCBWay ask for, one row per part
python3 tools/order_files.py
# KiCad puts JavaScript pop-ups in its PDFs, which document scanners flag: leave the pop-ups out, then
# re-render the page as plain vectors (pdftocairo, from poppler) to drop the script that remains.
$K sch export pdf --exclude-pdf-property-popups -o out/usb_switch_schematic.pdf $S >/dev/null
if command -v pdftocairo >/dev/null 2>&1; then
    pdftocairo -pdf out/usb_switch_schematic.pdf out/.schematic.pdf && mv out/.schematic.pdf out/usb_switch_schematic.pdf
else echo "pdftocairo not found: out/usb_switch_schematic.pdf still carries KiCad's JavaScript"; fi
# 3D renders (with models, high quality): top, bottom, iso from front-left and back-right,
# a low view from the front and one from the right-hand side
R="$K pcb render --quality high --background opaque -w 2000"
$R -h 1600 --side top --zoom 0.95 -o out/board_3d_top.png $B >/dev/null
$R -h 1600 --side bottom --zoom 0.9 -o out/board_3d_bottom.png $B >/dev/null
$R -h 1250 --perspective --rotate -55,0,-35 --zoom 1.2 -o out/board_3d_iso_front_left.png $B >/dev/null
$R -h 1250 --perspective --rotate -55,0,145 --zoom 1.2 -o out/board_3d_iso_back_right.png $B >/dev/null
$R -h 1000 --perspective --rotate -82,0,0 --zoom 1.2 -o out/board_3d_low_front.png $B >/dev/null
$R -h 1000 --perspective --rotate -82,0,-90 --zoom 1.4 -o out/board_3d_low_side.png $B >/dev/null
echo "out/drc.rpt: $(grep -c '^\[' out/drc.rpt) items"
ls out/usb_switch-gerbers.zip out/usb_switch-pos.csv out/usb_switch.step out/usb_switch_bom.csv \
   out/usb_switch_schematic.pdf out/board_3d_*.png
