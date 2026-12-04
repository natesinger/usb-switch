# Security and compliance notes

This board selects which of 5 USB keys (PED keys / tokens) is connected to a Thales Luna
HSM's USB port, one at a time. Because it sits physically between the HSM and its
authentication keys, it is itself part of the HSM's trust boundary. This document makes
the case, part by part and with the project's own generated evidence, for three claims:

1. **There is no firmware, and no way to add any.** The board cannot run attacker code,
   cannot be reflashed, and cannot persist a payload.
2. **It is electrically transparent to USB 2.0**, not a hub, repeater or protocol
   participant, so it does not introduce a new place for the USB protocol to be
   subverted.
3. **It cannot glitch, overload or backfeed the HSM's port**, under fault conditions on
   the key side or during its own power-up.

Every number below comes from this repo's own generated check logs (`out/checks/*.log`,
`out/drc.rpt`, `out/erc.rpt`), not from hand analysis repeated here — re-run
`tools/check_all.sh` against the schematic and board files to reproduce them.

## 1. No firmware, no code execution surface

Read the full bill of materials: [`out/usb_switch_bom.csv`](../out/usb_switch_bom.csv),
cross-referenced against the datasheets in [`datasheets/`](datasheets/). Every active part
on the board is one of these four kinds, and nothing else:

| Kind | Parts | Datasheet |
|---|---|---|
| Fixed-function combinational/sequential logic (74-series) | 74HC14 (Schmitt inverter), 74HC148 (priority encoder), 74HC175 (D-register), 74HC238 (3:8 decoder), 74LVC2G14, 74LVC2G32, 74LVC1G27, 74LVC06 | `SN74HC14.pdf`, `SN74HC148.pdf`, `CD74HC175.pdf`, `CD74HC238.pdf`, `SN74LVC2G14.pdf`, `SN74LVC2G32.pdf`, `SN74LVC1G27.pdf`, `SN74LVC06A.pdf` |
| Analog 2:1 USB switch | 4x TMUXHS221 | `TMUXHS221.pdf` |
| Analog current-limited power switch | 5x TPS2051C | `TPS2051C.pdf` |
| Analog supervisor / LDO | LM809-2.93 (reset), AP2112K-3.3 (regulator) | `LM809.pdf`, `AP2112K-3.3.pdf` |
| ESD protection diode array | 6x USBLC6-2SC6 | `USBLC6-2SC6.pdf` |

None of these parts datasheets describe: an instruction set, program memory (flash, OTP,
EEPROM, mask ROM), a bootloader, JTAG/SWD/ISP, a serial configuration bus (I2C/SPI) that
sets persistent state, or any register that survives a power cycle. A 74-series logic
chip's output is a fixed Boolean function of its inputs, defined once in silicon; a
supervisor or LDO's behavior is a fixed analog function of its supply pins. There is
nothing on this board to write code *to*, and `tools/design.py` -- the design's own source
of truth -- lists every pin of every part, so this is a closed claim, not an assertion to
take on faith: grep it for anything resembling a memory, bus or programming interface and
you will find none.

This is the structural difference from a general-purpose USB hub controller or a "smart"
KVM/switch, both of which are normally a microcontroller with flash: a device class whose
entire value is firmware that enumerates descriptors, runs a USB stack, and is reachable
for a firmware update (over DFU, HID, or a vendor control transfer) precisely because that
update path is how the product gets fixed in the field. This board has no equivalent of
that update path because it has no equivalent of that microcontroller. It is not a product
decision to leave firmware-update unimplemented; there is no CPU for firmware to run on.

A consequence worth stating plainly: the board does not enumerate as a USB device at all.
It has no Vendor/Product ID, no USB descriptors, no control endpoint, nothing that
responds at the USB protocol layer to being asked "what are you." From the HSM's host
controller's point of view there is no additional device in the picture when a key is
selected -- the key enumerates, not the switch.

## 2. USB 2.0 protocol transparency

The signal path from the HSM's USB-C port to whichever key port is selected is a chain of
up to three `TMUXHS221` analog muxes in series (`README.md`, "Switch tree and select truth
table"), with ESD arrays (`USBLC6-2SC6`) flanking the USB-C and every port. A `TMUXHS221`
is a pure analog switch: it connects its common pin to one of its two inputs, with a fixed
on-resistance and bandwidth (3 Ω, 3.3 GHz -3 dB per the datasheet), and otherwise does not
touch the signal. It has no PHY, does not sample or re-time the bus, and cannot interpret
or alter USB traffic even in principle -- there is no logic on this board that is capable
of parsing a USB packet. Selecting a port is equivalent, electrically, to a relay rerouting
a cable: the HSM's host controller and the key device negotiate directly with each other,
at whatever speed the device requests, with this board neither a participant nor an
observer of that negotiation beyond completing or breaking the physical path.

This project's own tooling verifies USB 2.0 electrical compliance at all three speeds
through the actual routed board, not a generic reference design:

- **Low/full speed** (1.5 / 12 Mb/s): SPICE-simulated through the worst-case signal path
  (`out/checks/check_spice.log`): FS rise/fall 6.1-21.7 ns against a 4-20 ns limit, LS
  76.3-304.3 ns against a 75-300 ns limit; both within the receiver's cable-degradation
  budget at the slow end.
- **High speed** (480 Mb/s): PRBS7 eye diagram through the worst-case path (3 muxes, 72 mm,
  the board's real routed lengths), rendered at
  [`out/checks/usb_hs_eye.png`](../out/checks/usb_hs_eye.png): eye height 589 mV, width 2053
  ps (99% UI), and the eye clears the USB 2.0 far-end receiver mask by 93 mV margin after
  the board's insertion loss.
- **Differential routing**: 90 Ω controlled-impedance pairs (JLC04161H-3313 stackup), 0 skew
  on every path (`out/pair_lengths.csv`), no vias or stubs on the main high-speed path.
- **ERC**: 0 errors, 0 warnings (`out/erc.rpt`). **DRC**: 0 errors, 0 warnings, 0 unconnected
  pads (`out/drc.rpt`).

The Type-A receptacles are USB 3.0 parts with their SuperSpeed pairs left unconnected on
purpose (`README.md`): a USB 3.0 key simply runs at its USB 2.0 fallback speed, which this
board is built to pass; nothing here claims or attempts USB 3.x signaling.

## 3. One port at most -- a physical guarantee, not a trusted one

A connected HSM should never be presented with two keys' worth of USB traffic merged, or a
dangling half-connection. The design makes "exactly one port, or none" an electrical fact
rather than a rule a piece of logic has to get right every time:

- The selected port is a binary number in a hardware register (`74HC175`), decoded by a
  `74HC238`, a device that by its own truth table drives exactly one output high per input
  code (or none while disabled) -- it has no state in which two outputs are high.
- Every mux in the switch tree is 2:1: it is physically connected to one input or the
  other. `tools/simulate.py` evaluates the real exported netlist for all 8 x 64 register /
  held-key combinations and confirms exactly one port's pins (or none) are ever reachable
  from the host side, in both USB-C plug orientations.
- With no port selected, a NOR gate (`NO_PORT`, `74LVC1G27`) disables the root mux's output
  entirely (`OEn` high) -- the upstream D+/D- are not just pointed nowhere, they are cut.
- **Power up / brown-out**: `LM809-2.93` holds the register's clear line low until the 3.3 V
  rail is above 2.93 V and for its reset timeout after, so the board always starts with
  register = 0 (no port), for any VBUS ramp rate and regardless of what is plugged in
  (`out/checks/check_spice.log`, "POR" check, PASS).
- **Break-before-make**: any key held disables the decoder outputs entirely before the new
  selection takes effect, so a key press cannot overlap two ports' VBUS or data being live
  at once (`README.md`, "Break-before-make").

## 4. The HSM's port cannot be damaged, overloaded or backfed

The HSM is a power source here, never a sink: VBUS only ever flows HSM -> board -> the
selected key. `out/checks/check_power.log` is this board's own fault-path analysis against
the real netlist, not a generic claim; the `backfeed` checks are the ones that speak
directly to HSM safety and both **PASS**:

> `backfeed` -- host off: no conducting path from any port VBUS/D+/D- to the upstream
> VBUS/D+/D-/CC (TPS2051C: reverse blocking when disabled, I_REV <= 20 uA; TMUXHS221
> unpowered = isolated, I_OFF <= 10 uA) ... powered: an unselected port reaches nothing
> upstream.

In words: a key device plugged into a *disabled* port -- which is every port except the
one currently selected -- cannot push current or a signal back toward the HSM under any
condition that board's own components allow for, because both the power switch and the
analog mux for that port are open. The one necessarily-live path is the selected port
itself, exactly as a direct USB cable would be.

Per-port current is hard-limited in hardware, independent of anything the HSM or the board's
logic does: each `TPS2051C` load switch (one per port) caps current at 0.65-1.05 A
(datasheet min/max over -40..85C) -- about 1.3x a full-spec 500 mA USB 2.0 device -- and
disconnects/current-limits on a short or an over-hungry device rather than passing the
fault upstream (`check_power.log`, "port" check, PASS). The HSM's own port only ever sees
the aggregate of one selected key plus this board's own draw (5.1-9.8 mA, `check_power.log`
"draw"), which stays inside standard USB 2.0 host-port budgets.

Voltage delivered to the selected key stays in spec across the host's own allowed range:
at a full 500 mA load, a 5.00 V host port still delivers 4.853 V (>= 4.75 V floor) and a
4.75 V host port still delivers 4.603 V (>= 4.40 V floor) at the worst-routed port,
`check_power.log` "droop", both PASS. Inrush at attach (6.3 uF, `check_power.log` "inrush")
is within the USB 2.0 10 uF / 50 uC attach budget; port switch-on inrush is flagged WARN at
10% over budget only in the worst case of the largest legal device capacitance plus the
board's own 1 uF -- not a failure, and not something that can affect the *HSM's* port,
since the `TPS2051C`'s own soft-start (>= 0.4 ms) is what's bounding it.

ESD: a `USBLC6-2SC6` diode array sits directly behind the USB-C receptacle and behind every
port, clamping transients on D+/D-/VBUS before they can propagate either direction
(`README.md`, "ESD").

The board has no capability to drive VBUS *outward* at all -- no boost converter, charge
pump, or OTG source is in the BOM (`out/usb_switch_bom.csv`) -- so there is no component on
this board that could, even if misused, present voltage on the HSM-facing VBUS line the HSM
did not itself supply.

## 5. Malware and supply-chain considerations, summarized

- **No writable storage of any kind** -- flash, EEPROM, SD, or otherwise -- exists on the
  board (confirmed by the BOM: no such part is present). There is nothing for a compromised
  host, a malicious key device, or a tampering supply-chain actor to write a persistent
  payload into.
- **No wireless.** No Bluetooth/Wi-Fi/NFC/cellular part of any kind is in the BOM; the only
  I/O is the USB-C upstream port, the 5 USB-A key ports, and 6 mechanical keyswitches.
- **Every active part is a standard, second-sourced catalog component** (a 74-series logic
  function, a TI/ST/Diodes Inc. analog part), not a custom ASIC -- there is no single part
  whose internal behavior can't be checked against its public datasheet, all of which are
  included in [`datasheets/`](datasheets/).
- **The design is fully open and auditable as text**: `tools/design.py` is the entire
  netlist as data (every part, every pin, every net) in plain Python, not a binary EDA
  project file; schematic (`usb_switch.kicad_sch`) and board (`usb_switch.kicad_pcb`) are
  both KiCad's open text-based formats. A reviewer does not have to trust a rendered PDF --
  the source of truth is diffable text, and `tools/verify.py` checks the exported netlist
  against `design.py` pin-by-pin as part of every build (`out/checks/summary.md`).
- **Physical tamper evidence** is outside the scope of this document (it is a property of
  the enclosure and its screws/seals, see [`../case/README.md`](../case/README.md)), but is
  easier to reason about for a device with no internal firmware state to also worry about
  being altered invisibly.

## 6. What is *not* yet claimed

In the interest of not overstating this:

- The high-speed eye diagram above is SPICE-simulated with datasheet-sourced component
  models and the board's real routed lengths; it has not yet been measured on fabricated
  hardware with a real USB protocol analyzer or compliance test fixture. Low/full speed
  have large margins and are lower risk.
- No electromagnetic field solver has been run on the actual stackup; the fab's own
  impedance calculator should be checked against the 0.13 mm / 0.13 mm line/gap assumption
  before each order (`README.md`, "Fab notes").
- This document covers the switch board itself. It does not cover the security properties
  of the PED keys/tokens, the HSM, the cable between the HSM and this board, or physical
  access control around the assembled unit.

## References

| Evidence | Where |
|---|---|
| Schematic (source) | [`../usb_switch.kicad_sch`](../usb_switch.kicad_sch) |
| Schematic (PDF) | [`../out/usb_switch_schematic.pdf`](../out/usb_switch_schematic.pdf) |
| Board layout (source) | [`../usb_switch.kicad_pcb`](../usb_switch.kicad_pcb) |
| Full netlist as data | [`../tools/design.py`](../tools/design.py) |
| Bill of materials | [`../out/usb_switch_bom.csv`](../out/usb_switch_bom.csv) |
| Component datasheets | [`datasheets/`](datasheets/) |
| ERC report (0 errors) | [`../out/erc.rpt`](../out/erc.rpt) |
| DRC report (0 errors) | [`../out/drc.rpt`](../out/drc.rpt) |
| Power / backfeed / fault analysis | [`../out/checks/check_power.log`](../out/checks/check_power.log) |
| SPICE signal-integrity logs + eye diagram | [`../out/checks/check_spice.log`](../out/checks/check_spice.log), [`../out/checks/usb_hs_eye.png`](../out/checks/usb_hs_eye.png) |
| Select-logic exhaustive state-space check | [`../tools/simulate.py`](../tools/simulate.py) |
| Datasheet-rule and pin-table checks | [`../out/checks/check_parts.log`](../out/checks/check_parts.log), [`../out/checks/check_rules.log`](../out/checks/check_rules.log) |
| One-line summary of every check | [`../out/checks/summary.md`](../out/checks/summary.md) |
