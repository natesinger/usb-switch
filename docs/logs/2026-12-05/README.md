# Check run, 2026-12-05

The same checks as `tools/check_all.sh`, run on the committed files in the `kicad/kicad:10.0` container
(KiCad 10.0.8, ngspice 44.2).

| Check | Result |
|---|---|
| Schematic rules (`erc.rpt`) | 0 errors, 0 warnings |
| Board rules (`drc.rpt`) | 0 violations, 0 unconnected pads |
| Netlist against the design (`verify.log`) | 436 pins, 0 errors |
| Selection logic, every state (`simulate.log`) | 0 errors |
| Datasheet rules (`check_rules.log`) | 114 pass, 8 warn, 0 fail |
| Signal simulations (`check_spice.log`) | 12 pass, 3 warn, 0 fail |
| Power and backfeed (`check_power.log`) | 9 pass, 3 warn, 0 fail |
| Parts (`check_parts.log`) | **Incomplete.** 29 failures, all because LCSC's part data is not in the repo and the run was offline. The pin tables it could check from datasheets passed. The full run from 2026-12-03 is in `out/checks/check_parts.log` |
| Datasheet search (`datasheet-term-search.txt`) | Nothing that describes firmware, memory or a programming port in any chip. The reset chip's threshold is set at the factory |

The warnings are explained in [`docs/SECURITY.md`](../../SECURITY.md) and
[`out/checks/summary.md`](../../../out/checks/summary.md).
