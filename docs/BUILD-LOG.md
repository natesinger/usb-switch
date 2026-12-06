# Build log

What was decided, what went wrong and what was checked, oldest first. The full design history is in
[`HANDOFF.md`](../HANDOFF.md), and the raw check output is in [`out/checks/`](../out/checks/) and
[`docs/logs/`](logs/).

## Decisions

| Date | Decision | Reason |
|---|---|---|
| 2026-12-02/03 | No microcontroller anywhere; selection is done with plain logic chips | The device sits next to an HSM, so there must be nothing on it that can run or store code |
| 2026-12-02/03 | The selected port is one stored number that goes through a decoder | A decoder can't switch on two ports, whatever the keys or the register do |
| 2026-12-02/03 | USB 3 removed; the board is USB 2.0 only | The Luna PED keys are USB 2.0 or older, and fewer parts are easier to review |
| 2026-12-02/03 | Powered from the HSM's USB port only | A second supply would be a way to feed power back into the HSM |
| 2026-12-02/03 | Reset chip (U25) added | The checks showed the port register might not clear if the HSM's power came up slowly |
| 2026-12-02/03 | Port capacitors reduced to 1 µF | To keep the current surge small when a port is switched on |
| 2026-12-04 | Key switch changed to CPG151101D06 (LCSC C49234237) | JLCPCB stocks it and can solder it, so no hand soldering is needed |
| 2026-12-05 | The five key ports changed from blue USB 3 parts to black USB 2.0 parts (JMEconn USB-2.0AFZC13.7DDL-B, LCSC C55098024) | Blue ports look like USB 3, and the board is USB 2.0 only. The extra USB 3 pins were never connected |
| 2026-12-05 | The case's rear deck raised from 11.3 to 13.5 mm, with a sleeve round each port | The new ports are 2.2 mm taller, and the sleeves stop them rocking when a key is pushed in or pulled out |
| 2026-12-05 | USB-A openings 0.3 → 0.5 mm a side (1.0 lower down), switch holes 16.2 → 16.6 mm | JLC3DP's full-colour resin is ±0.2 mm and ±0.3 %, which could close 0.3 mm to nothing at the end ports and keys |
| 2026-12-05 | Ribs in the base under the USB-A row, pads under each sleeve over it; three optional extra feet under the row | The board was held only at its corners, so a key pushed into a middle port would bend it about 2 mm |

## Problems found and fixed

| Date | Problem | Fix |
|---|---|---|
| 2026-12-02/03 | Case openings were too small for the key switches and the USB-A ports, and the USB-C pocket had tight corners | Openings enlarged; `case/fit_check.py` now checks them |
| 2026-12-03/04 | The case print file contained only 1 of its 140 lettering pieces, so the lid would have printed almost blank | The script now includes every piece (`case/make_case_3mf.py`) |
| 2026-12-03/04 | The lid and base were in one print file and touched, so they would probably have printed as one solid block | Ordered separately: lid with lettering (`case/out/lid_only.3mf`) and base (`case/out/base.step`) |
| 2026-12-06 | The base was ordered in black SLA resin and the lid in charcoal full-colour WJP resin, so the two halves would not have matched; the JLC order also still held the lid and base from before the 12-05 changes | Both reordered from the current files in the same WJP full-colour resin, charcoal and oil-spray finish; the base goes as `case/out/base_only.3mf` (`case/make_base_3mf.py`) because a STEP file carries no colour |
| 2026-12-05 | `docs/SECURITY.md` said the HSM could not be overloaded or backfed, which the check logs did not support | Rewritten to match the logs, with the remaining risks listed |
| 2026-12-05 | The voltage-drop check gave results that differed by 2 mV from run to run | `tools/check_power.py` now reads the board layers in a fixed order |
| 2026-12-05 | The schematic PDF contained JavaScript | Exported again without it; `tools/export_fab.sh` now does this each time |

## Checks on 2026-12-05

These were run on the board before its USB-A ports were changed, on a second machine (KiCad 10.0.8, ngspice 44.2). Results are in
[`docs/logs/2026-12-05/`](logs/2026-12-05/).

* The Gerbers, drill files, placement file and BOM were exported again from the committed design and
  match the committed copies exactly, apart from date and version lines. The files in
  `out/usb_switch-gerbers.zip` match too.
* TI's land pattern for the TMUXHS221's NKG package was compared with the board's pads. Pin order and
  spacing are the same, and the pads cover TI's pattern to within 0.05 mm.
* Every chip's datasheet was searched for memory, firmware and programming terms. See
  [`datasheet-term-search.txt`](logs/2026-12-05/datasheet-term-search.txt).

## Checks after the port change (2026-12-05)

Run on the board with the black USB 2.0 ports. Results are in [`out/checks/summary.md`](../out/checks/summary.md)
and [`case/out/fit_report.txt`](../case/out/fit_report.txt).

* Schematic, netlist, selection logic and board design rules: no errors. Every other check: no failures.
  The warnings are listed in the summary.
* Case against the new board: 93 checks, no failures.
* Pin 1 of the new port was confirmed against three sources: the maker's drawing, the drawing of the port it
  replaces, and the library footprint of a similar part (LCSC C456015).
* The maker's drawing labels two holes "Ø9.0", which must mean 0.9 mm. The board uses 1.0 mm.
* The lid was rebuilt on Linux, so its lettering is in Liberation Sans Bold instead of Arial Bold.

## Not recorded here

* Order numbers and delivery dates.
* Measurements on a built board. None has been tested yet.
