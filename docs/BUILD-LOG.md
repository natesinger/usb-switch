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

## Problems found and fixed

| Date | Problem | Fix |
|---|---|---|
| 2026-12-02/03 | Case openings were too small for the key switches and the USB-A ports, and the USB-C pocket had tight corners | Openings enlarged; `case/fit_check.py` now checks them |
| 2026-12-03/04 | The case print file contained only 1 of its 140 lettering pieces, so the lid would have printed almost blank | The script now includes every piece (`case/make_case_3mf.py`) |
| 2026-12-03/04 | The lid and base were in one print file and touched, so they would probably have printed as one solid block | Ordered separately: lid with lettering (`case/out/lid_only.3mf`) and base (`case/out/base.step`) |
| 2026-12-05 | `docs/SECURITY.md` said the HSM could not be overloaded or backfed, which the check logs did not support | Rewritten to match the logs, with the remaining risks listed |
| 2026-12-05 | The voltage-drop check gave results that differed by 2 mV from run to run | `tools/check_power.py` now reads the board layers in a fixed order |
| 2026-12-05 | The schematic PDF contained JavaScript | Exported again without it; `tools/export_fab.sh` now does this each time |

## Checks on 2026-12-05

These were run on the committed files on a second machine (KiCad 10.0.8, ngspice 44.2). Results are in
[`docs/logs/2026-12-05/`](logs/2026-12-05/).

* The Gerbers, drill files, placement file and BOM were exported again from the committed design and
  match the committed copies exactly, apart from date and version lines. The files in
  `out/usb_switch-gerbers.zip` match too.
* TI's land pattern for the TMUXHS221's NKG package was compared with the board's pads. Pin order and
  spacing are the same, and the pads cover TI's pattern to within 0.05 mm.
* Every chip's datasheet was searched for memory, firmware and programming terms. See
  [`datasheet-term-search.txt`](logs/2026-12-05/datasheet-term-search.txt).

## Not recorded here

* Order numbers and delivery dates.
* Measurements on a built board. None has been tested yet.
