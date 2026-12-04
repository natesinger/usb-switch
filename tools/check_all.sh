#!/bin/sh
# Every pre-fab check in one go; writes out/checks/summary.md (one table) and exits 1 on any FAIL.
#
#   sh tools/check_all.sh            full run (SPICE takes a few minutes)
#   QUICK=1 sh tools/check_all.sh    SPICE on the worst USB port only, fewer debounce trials
#   OFFLINE=1 sh tools/check_all.sh  check_parts from tools/cache only (no LCSC/EasyEDA requests)
#
# Needs: kicad-cli (KICAD_CLI=...), ngspice on PATH, pdftotext (poppler) for datasheets,
# python3 for verify/simulate (PYTHON=...), and a python with easyeda2kicad + pillow for the
# check_*.py tools (CHECK_PY=...; if unset, one is made in out/checks/.venv).
# Writes only under out/checks/: erc.rpt, drc.rpt, usb_switch.net, *.log, check_*.json,
# spice/, usb_hs_eye.png, summary.md.  The board and schematic are only read.
set -u
cd "$(dirname "$0")/.."
O=out/checks
mkdir -p "$O"
: > "$O/steps.tsv"

K=${KICAD_CLI:-}
if [ -z "$K" ]; then
    if command -v kicad-cli >/dev/null 2>&1; then K=kicad-cli
    elif [ -x /Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli ]; then
        K=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli
    else echo "kicad-cli not found: set KICAD_CLI"; exit 2; fi
fi
PY=${PYTHON:-python3}
CPY=${CHECK_PY:-}
if [ -z "$CPY" ]; then
    if "$PY" -c "import easyeda2kicad, PIL" >/dev/null 2>&1; then CPY=$PY
    else
        if [ ! -x "$O/.venv/bin/python" ]; then
            echo "making $O/.venv (easyeda2kicad, pillow) ..."
            "$PY" -m venv "$O/.venv" && "$O/.venv/bin/pip" -q install easyeda2kicad pillow || {
                echo "could not make the venv: set CHECK_PY to a python with easyeda2kicad and pillow"; exit 2; }
        fi
        CPY=$O/.venv/bin/python
    fi
fi

# step NAME CMD...: run, log to out/checks/NAME.log, record the exit code
step() {
    name=$1; shift
    printf '%-12s ' "$name"
    "$@" > "$O/$name.log" 2>&1
    rc=$?
    printf '%s\t%s\t%s\n' "$name" "$rc" "$O/$name.log" >> "$O/steps.tsv"
    if [ $rc -eq 0 ]; then echo ok; else echo "exit $rc  ($(grep -v '^ *$' "$O/$name.log" | tail -1))"; fi
}
skip() {
    printf '%s\tskip\t\n' "$1" >> "$O/steps.tsv"
    echo "$1: skipped ($2)"
}

step erc      "$K" sch erc --severity-all -o "$O/erc.rpt" usb_switch.kicad_sch
step netlist  "$K" sch export netlist --format kicadsexpr -o "$O/usb_switch.net" usb_switch.kicad_sch
export CHECK_NETLIST="$PWD/$O/usb_switch.net"
step verify   "$PY" tools/verify.py "$O/usb_switch.net"
step simulate "$PY" tools/simulate.py
step drc      "$K" pcb drc --refill-zones --severity-all -o "$O/drc.rpt" usb_switch.kicad_pcb

if [ "${OFFLINE:-0}" = 1 ]; then step check_parts "$CPY" -u tools/check_parts.py --offline
else step check_parts "$CPY" -u tools/check_parts.py; fi
step check_rules "$CPY" -u tools/check_rules.py
if command -v ngspice >/dev/null 2>&1; then
    if [ "${QUICK:-0}" = 1 ]; then step check_spice "$CPY" -u tools/check_spice.py --quick
    else step check_spice "$CPY" -u tools/check_spice.py; fi
else
    skip check_spice "ngspice not on PATH"
fi
step check_power "$CPY" -u tools/check_power.py

echo
"$CPY" tools/check_summary.py > "$O/summary.log" 2>&1
rc=$?
echo "summary: $O/summary.md ($(grep -o 'Steps: .*' "$O/summary.md" 2>/dev/null))"
exit $rc
