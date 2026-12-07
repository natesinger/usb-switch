# HSM Key Selector: 5:1 USB 2.0 switch (firmware-free)

| ![HSM Key Selector, assembled](docs/images/case_top.png) | ![HSM Key Selector, bare board](docs/images/board_top.png) |
|---|---|

## Documentation

| Document | What it covers |
|---|---|
| [Security and compliance](docs/SECURITY.md) | **Start here for an HSM review.** Firmware and malware, USB 2.0, power and the HSM, what is not covered, and the checks to do before first use |
| [Schematic](docs/schematic/) | The circuit, block by block, with the full PDF |
| [Datasheets](docs/datasheets/SOURCES.md) | Every chip, connector and LED, with sources and checksums |
| [Build log](docs/BUILD-LOG.md) | Decisions, problems found and fixed, and what was checked |
| [Check results](out/checks/summary.md) | Design-rule, logic, signal and power checks; a second run is in [docs/logs/](docs/logs/) |
| [Case](case/README.md) | The enclosure and keycaps |

The board has not been built and tested yet. Check it as described in the security document before
connecting it to an HSM.

## In KiCad

| ![Schematic in KiCad](docs/images/screenshots/kicad_schematic.jpg) | ![PCB editor in KiCad](docs/images/screenshots/kicad_pcb_editor.jpg) |
|---|---|
| ![3D viewer, board in its case](docs/images/screenshots/kicad_3d_angled.jpg) | ![3D viewer, ray-traced](docs/images/screenshots/kicad_3d_raytraced.jpg) |

## What it is

Five vertical Type-A ports for the keys, one USB-C port to the HSM (the USB host), and a row of six
keys across the front: one key in front of each port (press it to connect that port) and an
**OFF** key in the sixth column, where an empty slot is marked on the silkscreen instead of a
port. Each key has its LED right in front of it. At most one Type-A port is ever connected:
USB 2.0 lines **and** VBUS. The logic can't select two ports, whatever state it is in or
however many keys are pressed (see "One port at most" below).
There's no microcontroller or firmware anywhere: every chip is plain logic or a fixed part.

The board is **USB 2.0 only** and passes low, full and high speed (1.5, 12 and 480 Mb/s). The
Type-A receptacles are black USB 2.0 parts with four contacts; a USB 3 device simply runs at USB 2.0
speed.

On the silkscreen the ports are named **CO1, CO2, CO3, SO** and **Domain**. The schematic,
the netlists and this README call them P1–P5: P1 = CO1, P2 = CO2, P3 = CO3, P4 = SO,
P5 = Domain.

```
      HSM ══USB-C══ J1 ── USBLC6 ── 4× TMUXHS221 tree (D+/D−) ──┬─ USBLC6 ─ J2  P1 CO1
          (USB4105, 5.1 k Rd                                    ├─ USBLC6 ─ J3  P2 CO2
           on CC1 and CC2)                                      ├─ USBLC6 ─ J4  P3 CO3
                                                                ├─ USBLC6 ─ J5  P4 SO
                                                                └─ USBLC6 ─ J6  P5 Domain
            VBUS ─┬─ AP2112 3.3 V
                  └─ 5× TPS2051C load switch ── only the selected port gets VBUS
  6 keys ─ RC ─ 74HC14 ─ 74HC148 priority ─ 74HC175 ─ 74HC238 decoder ─ PORT1..5_EN ─ VBUS switches,
 (P1..P5, OFF)            encoder        register   (0 = off, 1-5 = port)              mux SEL lines, LEDs
                                         NOR of all ports (NO_PORT) ─ root mux HS4 open when no port
```

## How it works

| Block | Part | What it does |
|---|---|---|
| Upstream USB-C | GCT **USB4105-GF-A-060** + 2× 5.1 kΩ | USB 2.0 receptacle. A 5.1 kΩ Rd on each CC line makes the board a sink, so a USB-C host (or a USB-A host through an A-to-C cable) turns VBUS on. No CC chip. A6/B6 (D+) and A7/B7 (D−) are tied together on the board, so the plug works either way round. |
| USB 2.0 switch | 4× **TMUXHS221** | 2:1 high-speed muxes (3.3 GHz −3 dB bandwidth, 3 Ω on, 1.7 pF) in a tree on D+/D− (see below); they carry LS/FS/HS. |
| Port power | 5× **TPS2051C** | 0.5 A load switch per port. Current limit 0.67 / 0.85 / 1.01 A (min / typ / max at 25 °C; 0.65–1.05 A over −40…85 °C), so a shorted or greedy device never draws much more than 1 A from the host. Output discharge when off, so the de-selected device is cleanly power-cycled, and reverse-current blocking when disabled (≤ 1 µA at 25 °C), so a device's own VBUS can't reach the host side. |
| Keys | 6× Cherry MX footprint (SW1–SW5 = P1–P5, SW6 = OFF) | Any MX-compatible PCB-mount switch (tactile, linear or clicky) and a 1u keycap. Each key has an asymmetric RC debounce (1 k / 100 nF to charge in ~0.1 ms, 47 k to discharge in ~5 ms) into a 74HC14 Schmitt trigger, so MX contact bounce (≤ 5 ms) gives one clean edge. |
| Select logic | **74HC148** + **74HC175** + **74HC238** + 74LVC2G14, 74LVC2G32, 74LVC1G27 | A priority encoder turns the pressed key into a number (OFF = 0, P1–P5 = 1–5); a 3-bit register stores it ~0.1 ms after the first key goes down; a 3-to-8 decoder turns the stored number into `PORT1_EN`..`PORT5_EN` (load-switch enables, mux selects, LEDs) and the OFF LED. The register's clear comes from the reset supervisor (next row), so the board starts with no port connected. |
| Reset | **LM809-2.93** supervisor (SOT-23) + 100 nF | Watches the 3.3 V rail and holds `POR_N` (the 74HC175's clear) low until it is above 2.93 V and for its reset timeout (140 ms min) after, and again on any brown-out. Push-pull output, valid from 1 V. The board powers up with no port selected, however slowly the host's VBUS rises and whether or not anything is plugged into the ports. LM809 / MAX809S / APX809 pinout (1 GND, 2 RESET#, 3 VCC); see "BOM notes". |
| Key LEDs | 6× KENTO 0603 + **74LVC06** | CO1–CO3 white, SO blue, Domain red, OFF yellow. Run from VBUS through 1 kΩ into the 74LVC06's open-drain outputs, 2–3 mA each. See "Status LEDs". |
| Status LEDs | 2× KENTO 0603 | FAULT (red) and PWR (yellow-green) behind the empty slot, 560 Ω from 3.3 V. |
| Power | **AP2112K-3.3** | 3.3 V for the logic and muxes, taken from host VBUS. The board is powered by the host alone: no external supply, no power switch (see "Power"). |
| ESD | 6× **USBLC6-2SC6** | One behind the USB-C and one behind each Type-A port, flow-through on D+/D− (no stubs), clamping VBUS too. |
| Test points | 20× 1.5 mm SMD pad, 3× GND through-hole (1.0 mm hole) | Grouped and labelled on the silkscreen: a 4 × 4 grid between the USB-C and the logic (VBUS, 3V3, 3× GND, `KEY_N`, `CLK`, `POR_N`, `FLT_N`, `EN1`–`EN5`, `SEL_HS`, `NOPORT`), D+/D− on the upstream lines, and VBUS next to each port. |

### Switch tree and select truth table

The decoder outputs (`PORTn_EN`) are one-hot, so each mux select is one enable line or an OR
of two (the 74LVC2G32). "Low / high" is the input a mux passes with SEL low / high. Each mux's
inputs are ordered so the board routes the whole tree on the top layer without a crossing.

```
HS1: P1 / P2 → L12    HS2: P4 / P5 → R45    HS3: L12 / P3 → L    HS4: L / R45 → common
```

| Selected | HS1 SEL (`PORT2_EN`) | HS2 SEL (`PORT5_EN`) | HS3 SEL (`PORT3_EN`) | HS4 SEL (`P4|P5`) | Switches in path |
|---|---|---|---|---|---|
| P1 | 0 | x | 0 | 0 | 3 |
| P2 | 1 | x | 0 | 0 | 3 |
| P3 | x | x | 1 | 0 | 2 |
| P4 | x | 0 | x | 1 | 2 |
| P5 | x | 1 | x | 1 | 2 |

D+/D− are never swapped. `tools/simulate.py` checks the table: for every port and both plug
orientations it traces the upstream D+/D− through the switches and confirms that only the
selected port's pins are reached, the right way round.

### One port at most, by construction

The selected port is stored as a binary number, not as a set of flags, and a 74HC238
binary decoder turns it into the five enables. A decoder drives exactly one output for
each input number, or none while it is disabled. Two `PORTn_EN` lines can't be high at
the same time, for any register state, including a garbage state after a power glitch,
and the keys can't ask for two ports at once: the 74HC148 is a *priority* encoder, so
several keys pressed together still give one number.
Every port's VBUS switch, every mux select and every LED comes from these five lines,
so power and data always agree on the same single port.

| Register | Selected | How it gets there |
|---|---|---|
| 0 | **none** (OFF) | OFF key; power-up or brown-out (the reset supervisor clears the register) |
| 1–5 | P1–P5 | That port's key |
| 6, 7 | none | Never stored: the encoder can't produce them. If a glitch put one there, the decoder selects nothing and any key press replaces it |

Keys pressed together: **OFF wins**, then P1 > P2 > P3 > P4 > P5. A key pressed while another
one is still held is ignored (the register only loads on the first key going down).

The data path has a second, physical guarantee. The tree is built from 2:1 muxes, and a
2:1 mux connects its output to one input or the other, never both. However the four select
lines are driven, the host can reach at most one port. `simulate.py` checks all 16
combinations.

With **no port selected**, a NOR gate (`NO_PORT`, the 74LVC1G27) opens the root mux HS4
(OEn high), so even a self-powered device's D+/D− are cut, and every VBUS switch is off.
The host sees nothing connected.

**Break-before-make.** While any key is held, the decoder is disabled, so every port is off.
The register takes the new number on the press; the new port connects ~5 ms after the key is
released, after the old device has lost VBUS. Pressing the key of the port that is already
connected disconnects it while held and reconnects it on release: a quick re-plug.

`simulate.py` evaluates the real netlist for every register state with every combination
of held keys (8 × 64). It checks the rules above and the press sequences: power-up from any
register contents (with or without a key held) → OFF, every key from every state, all 63
combinations of keys pressed together, a key pressed while another is held, and a re-press.

### Status LEDs

Each key has its LED 12.6 mm in front of the key centre (3.6 mm past the keycap's edge), with the key's name (CO1 … Domain, OFF) on
the silkscreen to its left. FAULT and PWR sit behind the empty sixth slot:

```
        CO1    CO2    CO3    SO   Domain │ FAULT  PWR    (red, yellow-green)
      [port] [port] [port] [port] [port] │ [ NO PORT ]
       [key]  [key]  [key]  [key]  [key] │  [key]
        led    led    led    led    led  │   led
      white  white  white   blue   red   │  yellow
```

* **1–5** hang on the same `PORTn_EN` lines that switch that port's VBUS and the muxes, so
  a lit LED *is* the connected port, not a separate status that could disagree.
* **OFF** is the decoder's Y0 output (register = 0). With no key held exactly one of the six
  key LEDs is lit; all six are dark while a key is held (the break-before-make gap).
  `simulate.py` checks this for every state.
* **Drive.** White and blue LEDs need ~2.7–3.1 V, too much for 3.3 V logic, so all six key
  LEDs run from VBUS (5 V) through 1 kΩ into a 74LVC06 open-drain inverter (3.3 V supply,
  outputs 5 V tolerant): input high → output sinks → LED on. That gives ≈ 2.9 mA for red and
  yellow and ≈ 1.9–2.0 mA for white and blue, clearly visible through a light pipe.
* **FAULT** lights while the selected port's VBUS switch is current-limiting or in thermal
  shutdown (a shorted or too-hungry device). The five switches' open-drain fault pins are
  tied together; only one switch is ever on, so one LED is unambiguous. The TPS2051C
  deglitches it (6–12 ms), so plugging in a device doesn't flash it.
* **PWR** (next to FAULT) shows that 3.3 V is up.
* The case puts an opaque light funnel (OD 5.6 mm) over every LED, so no other part body sits
  within 3.2 mm of an LED centre (`gen_pcb.py` checks this).

### Power

Everything runs from the host's port; there is no external supply and no power switch.
Unplug the USB-C cable to power the board off, or press OFF to disconnect every port (power
and data) while it stays plugged in. The board powers up with no port connected.

Only the selected port gets VBUS, so the budget is one device plus the board:

| | Typical | Worst case |
|---|---|---|
| USB 2.0 key / token | 20–100 mA | 500 mA (USB 2.0 maximum) |
| This board (muxes, logic, LEDs) | ≈ 6 mA | ≈ 10 mA |

A USB 2.0 host port supplies at least 500 mA. Each port's TPS2051C limits a fault to
0.65–1.05 A. The VBUS capacitance the host sees at attach is 4.7 + 1 + 6 × 0.1 µF = 6.3 µF,
under USB 2.0's 10 µF limit. Each port has 1 µF after its switch (plus the device's own
1–10 µF), so turning a port on draws little more from the host than plugging the device in
directly would. The TPS2051C has no control loop, so its output capacitor is not a stability
requirement; TI's suggested 10 µF is for undershoot on a cable's inductance, and here the
device plugs straight into the receptacle.

VBUS reaches the five switches over one 1.2 mm trunk on B.Cu (from the USB-C's VBUS via,
behind the ports' ESD parts, with a drop and via onto each switch's input capacitor):
21–39 mΩ of track from the USB-C to each switch (P1, the farthest, 39 mΩ; it was 198 mΩ when
Freerouting took VBUS there at 0.5 mm). At 500 mA the worst port (P1) sees 4.853 V from a
5.00 V host, 103 mV above the 4.75 V minimum (`tools/check_power.py`).

**Eject before you switch.** Every key press disconnects the current device the way pulling it
out does. Close whatever is using it first.

## Speed expectations

USB 2.0 low and full speed have plenty of margin. High speed (480 Mb/s) is what the layout is
built for: 90 Ω pairs, matched within each pair, no vias and no stubs on the main path, and
two or three TMUXHS221s (3.3 GHz bandwidth, 1.7 pF) between the host and any port. The longest
path, USB-C to the SO port, is 104 mm. Not yet verified on a built board.

## PCB layout

![front](out/board_front.png)

140 × 66 mm, 4 layers, 1.6 mm (JLC04161H-3313 stackup in the board file):

| Layer | Use |
|---|---|
| F.Cu | All parts. Every USB 2.0 pair, referenced to In1. GND pour. |
| In1 | Solid GND. Nothing routed on it. |
| In2 | +3V3 plane. |
| B.Cu | Logic, LEDs and power: the 1.2 mm VBUS trunk to the five port switches; the short D+ jumper for the flipped USB-C orientation. GND pour. |

* **Differential pairs.** 0.13 mm lines with a 0.13 mm gap (≈ 90 Ω on this stackup), 45°
  bends with the pair bending as a unit. The router matches D+ and D− within each net with
  small 45° bumps on the shorter line. From the USB-C to each port (`tools/pair_report.py`,
  `out/pair_lengths.csv`):

  | Path | D+ / D− mm | Skew | Vias | Plug flipped: D+ / D− mm | Skew | Vias D+ / D− |
  |---|---|---|---|---|---|---|
  | CO1 (P1) | 61.54 / 61.54 | 0 | 0 | 64.45 / 64.45 | 0 | 2 / 0 |
  | CO2 (P2) | 66.60 / 66.60 | 0 | 0 | 69.52 / 69.52 | 0 | 2 / 0 |
  | CO3 (P3) | 64.92 / 64.92 | 0 | 0 | 67.83 / 67.83 | 0 | 2 / 0 |
  | SO (P4) | 103.32 / 103.32 | 0 | 0 | 106.23 / 106.23 | 0 | 2 / 0 |
  | Domain (P5) | 93.07 / 93.07 | 0 | 0 | 95.98 / 95.98 | 0 | 2 / 0 |

* **USB-C pin rows.** The plug's D+/D− land on A6/A7 or on B6/B7, depending on its
  orientation. A6/A7 go straight down into the board. B7 (D−) loops over the A row on the top
  layer into A7; B6 (D+) drops to B.Cu and back up on the A6 line. The two loops are 2.9 and
  4.2 mm, and the jumper's legs are sized so both orientations stay matched (table above).
* **Placement follows the signal flow.** USB-C on the back edge at x = 59 with its CC
  resistors and USBLC6 right behind it; the four TMUXHS221s step down to the port row (HS4,
  HS3, HS1 left of the USB-C, HS2 on the right), each with its 100 nF on the 3.3 V pin.
  Six 22 mm columns run across the front: vertical USB-A receptacle (with its USBLC6 behind
  its pins, its TPS2051C and capacitors to its left), key, LED. The sixth column has the OFF
  key and a hatched "NO PORT" outline where a receptacle would be. The select logic runs
  across the back right, in signal order from the key RCs inward; the test-point grid sits
  between it and the USB-C, away from the keys (≥ 10 mm).
* **Keep-outs.** 3.6 mm radius around each mounting hole (no parts, copper or vias), the band
  between each keycap and its LED, and 3.2 mm around each LED for the case's light funnels.
  `gen_pcb.py` checks them on every run.
* **Routing split.** `tools/gen_pcb.py` places the parts and routes every USB pair (its own
  pair router, locked tracks), the USB-C breakout, the VBUS trunk and the planes.
  `tools/autoroute.py` sends the rest (logic, LEDs, the last few mm of VBUS into each switch)
  through Freerouting and pours the outer ground.
* **Silkscreen.** Each column is labelled next to its LED (CO1, CO2, CO3, SO, Domain, OFF),
  and each port's name sits again at its back-left corner. A name block in the back-left
  corner of the board reads "HSM KEY SELECTOR", then "5:1 USB 2.0 (LS/FS/HS)" and
  "no firmware | rev A", with the open source hardware logo and "designed by Nate Singer
  in New York City". The USB-C is marked "USB-C to HSM", every test point has its label.
* **DRC:** 0 errors, 0 warnings, 0 unconnected.

### Fab notes

* 4 layers, 1.6 mm, **impedance control on**, stackup JLC04161H-3313. Before ordering,
  put 90 Ω differential on the outer layer into JLCPCB's impedance calculator for this
  stackup. If it gives a different line/gap than 0.13/0.13 mm, change `WIDTH`/`GAP` in
  `tools/pairroute.py` and the USB net class in `tools/gen_sch.py`, then regenerate.
* Vias: 0.4 / 0.2 mm and larger. Copper-to-hole clearance is set to 0.19 mm because the GCT
  footprint itself has 0.194 mm between its A1/A12 pads and its locating-peg holes.
  Both are within JLCPCB's standard 4-layer capability.
* Through-hole parts: the five USB-A receptacles, the USB-C shell tabs (the signal pins are SMD) and the
  six key switches. The assembler solders them. The test points are bare pads (not in the BOM).

### BOM notes

Stock at LCSC on 2026-12-05. "Other Suppliers" are LCSC's partner sellers, a few days slower (last checked
2026-12-02):

| Ref | Part | LCSC | Note |
|---|---|---|---|
| J2–J6 | JMEconn USB-2.0AFZC13.7DDL-B | C55098024 | 435 in stock on 2026-12-05, 5 per board. Black, 13.7 mm tall. Don't accept a substitute without checking its height and hole pattern: the case and the board are made for this one |
| J1 | GCT USB4105-GF-A-060 | C3025063 | In LCSC stock. Same footprint as USB4105-GF-A (C3020560), with 0.60 mm shell stakes |
| D6 | KENTO 0603 yellow (OFF) | C2287 | 0 in stock. Any yellow 0603 LED of about 2 to 2.6 V works |
| U17 | SN74HC148DR | C6819 | Not in LCSC's own stock; available from Other Suppliers |
| U25 | LM809M3-2.93/NOPB | C414611 | In stock |
| U23 | SN74LVC06ADR | C7658 | 6 in stock: enough for up to 6 boards |
| SW1–SW6 | CPG151101D06 | C49234237 | In stock. Brown MX-style switch |

## Enclosure notes

The case is designed: see [`case/README.md`](case/README.md) for the manufacturer spec. It comes in three styles (Studio, Slab, Float), with keycaps labelled CO1, CO2, CO3, SO, DOM and OFF. `case/build_case.py` reads this board file directly, so the case follows the board whenever the board moves. `case/fit_check.py` then checks every opening, light funnel, keycap and screw against `out/usb_switch.step`. The case adds:
- a light funnel from each LED window down to 0.25 mm above its LED, with each key's name centred under its window;
- countersunk M3 screws near the corners, each hidden under a stick-on foot;
- openings sized for assembly: the lid goes on last, straight down over the soldered board, so each plate hole
  passes the 15.6 mm switch flange and each USB-A port slides into its own sleeve;
- ribs in the base under the USB-A row and pads over it, so pushing a key in or pulling it out does not bend the board;
- a USB-C slot that follows the connector (0.25 mm a side), in a shallow pocket that lets the largest Type-C plug
  seat fully.

`fit_check.py` also presses each key to the bottom of its travel against the case and lowers the lid over the
board's parts, so both are checked.

`case/kicad_case.py` adds the case to this board as a board-only footprint `CASE1`, which carries the 3D models and the lid lettering on User.Drawings.

The board is laid out for a case: nothing on the bottom side, M3 holes in the corners, all
user-facing parts (ports, keys, LEDs) on fixed, documented positions.
Coordinates are from the board's top-left corner (the USB-C edge), x to the right, y down,
in mm; `out/usb_switch.step` is the board with every part as a 3D model.

| Feature | Position | Notes |
|---|---|---|
| Board | 140 × 66 × 1.6, corner radius 2 | Origin = top-left corner, USB-C edge = back, keys at the front |
| Mounting holes | (3.5, 3.5), (136.5, 3.5), (3.5, 62.5), (136.5, 62.5) | 3.2 mm (M3), 7.2 mm keep-out circle (no parts or copper) for bosses/standoffs |
| USB-C to the HSM (J1) | centred x = 59 on the back edge; body x = 54.5 … 63.5, y = 0 … 7.35 | GCT USB4105, mouth flush with the back edge, 8.94 × 3.29 mm shell. A mated plug's overmold stops ≥ 1.85 mm out from the mouth (GCT drawing), so the wall round the opening must sit closer than that or be recessed. The case uses a slot 0.25 mm round the shell, in a 13.55 × 7.7 mm pocket whose floor is 1.5 mm out |
| USB-A ports CO1, CO2, CO3, SO, Domain (J2–J6), vertical | x = 15, 37, 59, 81, 103; housing y = 30.76 … 36.54 (centre y = 33.65) | Shell 13.1 × 5.75 mm, straight-sided, 13.7 mm tall, opening up (its legs reach 4.6 mm below the board's top). The case holds each one in a sleeve, 0.5 mm a side near the top, with ribs under the board and pads over it along the port row; its deck sits at 13.5 mm so plugs seat. 22 mm pitch: drives up to ~21 mm wide fit side by side |
| Empty slot (6th column) | x = 118.39 … 131.61, y = 30.76 … 36.54 | Silkscreen only, nothing mounted: leave the lid closed there, or emboss "NO PORT" |
| Keys CO1 … Domain, OFF (SW1–SW6) | centres y = 49.2; x = 15, 37, 59, 81, 103, 125 | Cherry MX: 14 × 14 mm housing, 18 × 18 mm keycap |
| Key LEDs (D1–D6) | y = 61.8; same x as the keys | 0603 top-emitting: CO1–CO3 white, SO blue, Domain red, OFF yellow. No other part body within 3.2 mm of the centre, for a light funnel (OD 5.6) |
| FAULT (D7), PWR (D8) | (121.0, 26.7), (129.0, 26.7) | Red, yellow-green; same 3.2 mm keep-out; behind the empty slot |
| All of the above | `out/mech.json` | Machine-readable: body-outline centres, LED colours, test points, and model boxes measured from `out/usb_switch.step` |

* **Keys:** use 5-pin PCB-mount MX switches (two extra plastic pegs); they stay square
  without a plate. A lid that goes on after the switches are soldered cannot clip them into
  a standard 14.0 mm plate; its openings must pass the 15.6 mm flange (the case uses 16.6 mm
  square openings in a plate 5.0 mm above the board).
* **Heights above the board:** USB-A receptacles 13.7 mm (a plugged drive stands above
  that), MX switch housing ≈ 11.6 mm (keycap top ≈ 18 mm), USB-C ≈ 3.3 mm, everything else
  ≤ 1.75 mm. The lid's top surface around the ports should sit at or below 13.7 mm so plugs
  go fully in.
* **Below the board:** only the through-hole pins of the USB-A receptacles, the keys and the
  USB-C shell tabs, ≤ 3.5 mm. Standoffs of ≥ 4 mm leave room.
* **3D models:** every part has one. The USB-A and MX switch models are
  in `3dmodels/` (see `3dmodels/SOURCES.md` for where they come from and the licence note); the rest are KiCad's own.

## Files

* `usb_switch.kicad_pro / .kicad_sch / .kicad_pcb`: KiCad 10 project, schematic (ERC: 0
  violations) and routed board (DRC: 0 errors, 0 warnings).
* `usb_switch.kicad_sym`: project symbol for the TMUXHS221.
* `usb_switch.pretty/`: project footprint for the vertical USB-A receptacle
  (`tools/make_footprints.py` writes it). `3dmodels/`: STEP models, see `SOURCES.md`.
* `out/`: schematic PDF, BOM CSV with the LCSC numbers and stock notes, ERC/DRC reports, exported netlist,
  `gerbers/` + `usb_switch-gerbers.zip` and `usb_switch-pos.csv` (placement file) for a fab
  quote, `usb_switch.step`, `mech.json` (positions for the case), `pair_lengths.csv` /
  `pair_paths.json` (USB pair lengths), `board_front.png` and six 3D renders
  (`board_3d_top`, `_bottom`, `_iso_front_left`, `_iso_back_right`, `_low_front`, `_low_side`).
* `tools/design.py`: **the design as data** (every part and every pin's net).
* `tools/gen_sch.py`: regenerates the schematic from `design.py`.
* `tools/gen_pcb.py`, `route_board.py`, `pairroute.py`, `pcblib.py`: board outline, stackup,
  placement and its keep-out checks, breakouts, the differential-pair router (with length
  matching), the VBUS trunk, the plane/zone setup and `out/mech.json`.
* `tools/autoroute.py`: Freerouting stage for the remaining nets.
* `tools/export_fab.sh`: DRC, Gerbers, drill, placement file, STEP (3D models from KiCad's
  library via `KICAD10_3DMODEL_DIR`, default `/Applications/KiCad/KiCad.app/Contents/SharedSupport/3dmodels`),
  BOM, schematic PDF, renders.
* `tools/step_boxes.py`: measures the parts in `out/usb_switch.step` for `out/mech.json`
  (runs in FreeCAD's `freecadcmd`; `export_fab.sh` calls it when FreeCAD is installed).
* `tools/pair_report.py`: per-pair and per-path length, skew and via count.
* `tools/verify.py`: checks KiCad's exported netlist against `design.py` pin by pin.
* `tools/simulate.py`: functional check of the select logic (every state, key sequences), plug
  orientation and signal paths.

Regenerate after editing `design.py` (KiCad's bundled Python for the board scripts; the
Freerouting stage needs Java 25+ and `freerouting-2.6.0.jar`):

```
KICAD_SHARE=/Applications/KiCad/KiCad.app/Contents/SharedSupport python3 tools/gen_sch.py
kicad-cli sch erc usb_switch.kicad_sch
kicad-cli sch export netlist --format kicadsexpr -o out/usb_switch.net usb_switch.kicad_sch
python3 tools/verify.py out/usb_switch.net
python3 tools/simulate.py
python tools/gen_pcb.py
JAVA=/path/to/java FREEROUTING_JAR=/path/to/freerouting-2.6.0.jar python tools/autoroute.py
kicad-cli pcb drc --refill-zones --save-board --severity-all usb_switch.kicad_pcb
KICAD_CLI=kicad-cli sh tools/export_fab.sh
python tools/pair_report.py
```

## Open items

1. **The 90 Ω data lines.** The repo has no record that the line width and gap were checked against the
   board maker's impedance calculator (see Fab notes).
2. **High speed (480 Mb/s)** is simulated, not measured. The first board is the real test. The PED keys
   it was designed for (SafeNet iKey 1000) use low or full speed.
3. **The USB-C CC lines** have no static protection, only 5.1 kΩ to ground. A TPD2E2U06 would add it.
4. **Reverse power on the selected port.** A power switch that also blocks reverse current while it is on
   would remove one of the risks in [docs/SECURITY.md](docs/SECURITY.md).

Closed on 2026-12-05: the TMUXHS221's NKG package fits the board's footprint (pin order and pads match TI's
land pattern).
