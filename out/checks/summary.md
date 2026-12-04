# Pre-fab checks: summary

Generated 2026-12-03 14:24 by `tools/check_all.sh`. Steps: 5 pass, 4 warn, 0 fail.

| Check | Result | Numbers / details |
|---|---|---|
| Schematic ERC (kicad-cli) | PASS | 0 errors, 0 warnings |
| Netlist export (kicad-cli) | PASS | 129 components, 112 nets exported to out/checks/usb_switch.net |
| Netlist vs design.py, pin by pin (verify.py) | PASS | checked 436 design pins, 112 nets, 0 errors |
| Select logic, every state (simulate.py) | PASS | errors: 0 |
| Board DRC (kicad-cli) | PASS | 0 violations (0 errors, 0 warnings), 0 unconnected pads, 0 footprint errors |
| Parts: LCSC/JLC symbol + footprint, datasheet pin tables (check_parts.py) | WARN | 78 pass, 16 warn, 0 fail |
| Datasheet rules on netlist + board (check_rules.py) | WARN | 114 pass, 8 warn, 0 fail |
| SPICE: debounce, POR, clock, LEDs, USB LS/FS/HS (check_spice.py) | WARN | 12 pass, 3 warn, 0 fail |
| &nbsp;&nbsp;datasheet | PASS | all 28 datasheet constants used here found in the cached datasheet text |
| &nbsp;&nbsp;debounce | PASS | SW1, SW2, SW3, SW4, SW5, SW6 (R3 1k C15 100nF R4 47k): 80 random bounce trials x 3 threshold corners (low VT+ 1.14/VT- 0.84 V, mid VT+ 1.74/VT- 1.44 V, high VT+ 2.35/VT- 1.75 V): every trial exactly one edge on press and one on release; press -> edge 43-1013 us, release -> edge 2.9-10.8 ms; limits: a contact gap > 1.5 ms right after the node first reaches VT+ (VT+ 1.14/VT- 0.84 V), or a re-closure >= 50 us more than 2.9 ms after release (VT+ 2.35/VT- 1.75 V), would give a second edge |
| &nbsp;&nbsp;POR | PASS | U25 LM809-2.93 on +3V3 drives POR_N (U19.1, TP18.1): it holds the clear low while +3V3 is below 2.93 V and for its reset timeout (140 ms min) after, so the register starts cleared for any VBUS ramp, 0.1-100 ms and slower, and clears again on a brown-out; output valid from VCC = 1.0 V, below the 74HC parts' 2 V minimum; threshold 2.93 V sits under the regulator's 3.3 V output, so it does not trip in normal running |
| &nbsp;&nbsp;clock | PASS | R15 10k / C23 10nF, 74LVC2G14 VT- corners: clock 84-159 us after KEY_N falls; needed: encoder I->A tpd + register tSU = 190 ns at 3.3 V (325 ns with the 2 V figures): margin x259; shortest debounced press in (a) 21.1 ms > clock delay |
| &nbsp;&nbsp;D1 | PASS | White white: 1.66-2.70 mA (Vf 2.60-3.10 V at 5 mA, LCSC C2290 Vf 2.6V~3.1V; R16 1k; VBUS -> U23.2 74LVC06) |
| &nbsp;&nbsp;D2 | PASS | White white: 1.66-2.70 mA (Vf 2.60-3.10 V at 5 mA, LCSC C2290 Vf 2.6V~3.1V; R17 1k; VBUS -> U23.4 74LVC06) |
| &nbsp;&nbsp;D3 | PASS | White white: 1.66-2.70 mA (Vf 2.60-3.10 V at 5 mA, LCSC C2290 Vf 2.6V~3.1V; R18 1k; VBUS -> U23.6 74LVC06) |
| &nbsp;&nbsp;D4 | PASS | Blue blue: 1.38-2.52 mA (Vf 2.79-3.41 V at 5 mA, LCSC C2288 Vf 3.1V; R19 1k; VBUS -> U23.8 74LVC06) |
| &nbsp;&nbsp;D5 | PASS | Red red: 2.36-3.55 mA (Vf 1.80-2.40 V at 20 mA, LCSC C2286 Vf 1.8V~2.4V; R20 1k; VBUS -> U23.10 74LVC06) |
| &nbsp;&nbsp;D6 | PASS | Yellow yellow: 2.13-3.19 mA (Vf 2.16-2.64 V at 20 mA, LCSC C2287 Vf 2.4V; R21 1k; VBUS -> U23.12 74LVC06) |
| &nbsp;&nbsp;D7 | PASS | Red red: 1.35-2.84 mA (Vf 1.80-2.40 V at 20 mA, LCSC C2286 Vf 1.8V~2.4V; R22 560; +3V3 -> U11.3 TPS2051C) |
| &nbsp;&nbsp;D8 | PASS | Yellow-green yellow-green: 2.06-2.61 mA (Vf 2.00-2.20 V at 20 mA, LCSC C2289 Vf 2V~2.2V; R23 560; +3V3 -> GND) |
| &nbsp;&nbsp;USB FS | WARN | 5 paths x 2 directions x 3 driver corners (worst path J3: 3 muxes, 72 mm, lengths from csv); rise/fall 6.1-21.7 ns (limit 4-20), crossover 1.42-1.84 V (limit 1.3-2.0); slowest compliant driver: 21.7 ns at the receiver (+1.7 ns from the board) (a device at the very slow end of the spec ends up 1.7 ns over at the host; USB receivers tolerate cable-degraded edges, so this is within the cable budget) |
| &nbsp;&nbsp;USB LS | WARN | 5 paths x 2 directions x 2 driver corners (worst path J3: 3 muxes, 72 mm, lengths from csv); rise/fall 76.3-304.3 ns (limit 75-300), crossover 1.41-1.83 V (limit 1.3-2.0); slowest compliant driver: 304.3 ns at the receiver (+4.3 ns from the board) (a device at the very slow end of the spec ends up 4.3 ns over at the host; USB receivers tolerate cable-degraded edges, so this is within the cable budget) |
| &nbsp;&nbsp;USB HS | WARN | 480 Mb/s PRBS7, 5 paths x 2 directions (worst J3: 3 muxes, 72 mm): eye height 589 mV, width 2053 ps (99 % UI); Template 1 mask margin -29 mV, far-end (+-175 mV) mask margin +93 mV (worst J3 host->port); RON 5.4, CON 1.7 pF, COFF 0.2 pF, USBLC6 3.5 pF/line, lossy 45 ohm lines, routed lengths from csv; eye: out/checks/usb_hs_eye.png. Template 1 is the transmitter's near-end eye; at the receiver, after the board, the far-end mask applies and it passes. Main loss: 3 x RON in series with the 45 ohm terminations shrinks the swing, plus the ESD/mux capacitance rounding the edges |
| Power budget and host safety (check_power.py) | WARN | 9 pass, 3 warn, 0 fail |
| &nbsp;&nbsp;datasheet | PASS | all 16 datasheet constants used here found in the cached datasheet text |
| &nbsp;&nbsp;draw | WARN | quiescent: regulator + logic + muxes + ESD 145 uA typ / 602 uA max; 5 power switches 65 uA enabled (one) + 0.04 uA disabled typ / 90 + 40 uA max; no datasheet figure for U25 (100 uA max assumed each) |
| &nbsp;&nbsp;port | PASS | 5 ports, TPS2051C current limit 0.65-1.05 A (min 1.3x a 500 mA drive) |
| &nbsp;&nbsp;upstream | WARN | upstream: 500 mA drive + 6.9 mA board (max, one port + its LED) = 506.9 mA vs. 500 mA USB 2.0 default (5.1k Rd: the board cannot detect a 1.5/3 A Type-C source): 6.9 mA (1.4 %) over, only if the drive really draws its full 500 mA (drives usually draw 100-300 mA; the host port's own limit is typically >= 0.9 A) |
| &nbsp;&nbsp;droop | PASS | host 5.00 V -> port 4.853 V (>= 4.75 V needed, drop 147 mV); worst J2 via U11: Type-C contacts 20 mOhm, VBUS tracks 39 mOhm up + 9 mOhm to the port, TPS2051C RDS(on) max 154 mOhm, Type-A contacts 60 mOhm, GND return ~5 mOhm x2, at 500 mA |
| &nbsp;&nbsp;droop | PASS | host 4.75 V -> port 4.603 V (>= 4.40 V needed, drop 147 mV); worst J2 via U11: Type-C contacts 20 mOhm, VBUS tracks 39 mOhm up + 9 mOhm to the port, TPS2051C RDS(on) max 154 mOhm, Type-A contacts 60 mOhm, GND return ~5 mOhm x2, at 500 mA |
| &nbsp;&nbsp;backfeed | PASS | host off: no conducting path from any port VBUS/D+/D- to the upstream VBUS/D+/D-/CC (TPS2051C: reverse blocking when disabled, IREV <= 20 uA; TMUXHS221 unpowered = isolated, IOFF <= 10 uA; U1 VBUS pin on VBUS; U10 VBUS pin on P5_VBUS; U6 VBUS pin on P1_VBUS; U7 VBUS pin on P2_VBUS; U8 VBUS pin on P3_VBUS; U9 VBUS pin on P4_VBUS); powered: an unselected port reaches nothing upstream; the selected port's VBUS and D+/D- connect by design (an enabled switch is a closed FET: a device that illegally drives VBUS could feed the host while selected) |
| &nbsp;&nbsp;backfeed | PASS | +3V3 has no connector pin; it is made only by the regulator from VBUS |
| &nbsp;&nbsp;CC | PASS | CC1 (CC1): only Rd R1 5.1k to GND: a sink, never Rp |
| &nbsp;&nbsp;CC | PASS | CC2 (CC2): only Rd R2 5.1k to GND: a sink, never Rp |
| &nbsp;&nbsp;inrush | PASS | attach: 6.3 uF on the upstream VBUS (C11 100nF, C13 100nF, C30 4.7uF, C31 100nF, C32 1uF, C5 100nF, C7 100nF, C9 100nF) -> 33 uC at 5.25 V vs. USB 2.0 7.2.4.1 10 uF / 50 uC |
| &nbsp;&nbsp;inrush | WARN | port switch-on (each of 5 ports): 1.0 uF on the port side (C6 1uF) + up to 10 uF in the device = 11 uF -> 58 uC drawn from the host over the TPS2051C soft-start (tR >= 0.4 ms): 144 mA charging + 100 mA unconfigured device + 7 mA board = 251 mA peak for <= 0.4 ms; a device plugged straight into the host may present only 10 uF / 50 uC: with the largest allowed device the host sees 11.0 uF / 58 uC, 10 % over the attach budget; the board's 1.0 uF adds 44 mV of droop on a host with the spec-minimum 120 uF (the device alone: 438 mV) |

USB 2.0 HS eye at the receiver, worst mux path: [usb_hs_eye.png](usb_hs_eye.png)

## Every FAIL and WARN

- WARN `check_parts` no LCSC number: 6 assembled parts have none, so no second-source check: SW1 SW2 SW3 SW4 SW5 SW6
- WARN `check_parts` D4 Blue: LCSC stock 0 < 10 needed for 10 boards (as of 2026-12-02)
- WARN `check_parts` J1 USB4105-GF-A: LCSC stock 0 < 10 needed for 10 boards (as of 2026-12-02)
- WARN `check_parts` J1 USB4105-GF-A: symbol: 12 pins agree, 9 differ (names only; datasheet check decides): 1: ours None / JLC EH; 2: ours None / JLC EH; 3: ours None / JLC EH; 4: ours None / JLC EH; A6: ours D+ / JLC DP1; A7: ours D- / JLC DN1; B6: ours D+ / JLC DP2; B7: ours D- / JLC DN2 ...
- WARN `check_parts` J2..J6 USB3_A: symbol: 4 pins agree, 8 differ (names only; datasheet check decides): 10: ours None / JLC 10; 11: ours None / JLC 11; 5: ours SSRX- / JLC SSTX+; 6: ours SSRX+ / JLC SSTX-; 7: ours DRAIN / JLC GND_DRAIN; 8: ours SSTX- / JLC SSRX+; 9: ours SSTX+ / JLC SSRX-; SH: ours SHIELD / JLC None
- WARN `check_parts` U11..U15 TPS2051C: symbol: 4 pins agree, 1 differ (names only; datasheet check decides): 4: ours EN / JLC EN(EN#)
- WARN `check_parts` U16 74HC14: symbol: 2 pins agree, 12 differ (names only; datasheet check decides): 1: ours / JLC 1A; 10: ours / JLC 5Y; 11: ours / JLC 5A; 12: ours / JLC 6Y; 13: ours / JLC 6A; 2: ours / JLC 1Y; 3: ours / JLC 2A; 4: ours / JLC 2Y ...
- WARN `check_parts` U17 74HC148: LCSC stock 0 < 10 needed for 10 boards (as of 2026-12-02)
- WARN `check_parts` U17 74HC148: symbol: 5 pins agree, 11 differ (names only; datasheet check decides): 1: ours I4 / JLC 4; 10: ours IO / JLC 0; 11: ours I1 / JLC 1; 12: ours I2 / JLC 2; 13: ours I3 / JLC 3; 2: ours I5 / JLC 5; 3: ours I6 / JLC 6; 4: ours I7 / JLC 7 ...
- WARN `check_parts` 74HC148 (U17): datasheet sn74hc148: UNPARSED, pin table not readable from the PDF text (0/16 matched) -- check by eye
- WARN `check_parts` U18 SN74LVC2G14DBV: symbol: 2 pins agree, 4 differ (names only; datasheet check decides): 1: ours / JLC 1A; 3: ours / JLC 2A; 4: ours / JLC 2Y; 6: ours / JLC 1Y
- WARN `check_parts` U20 74HC238: symbol: 8 pins agree, 8 differ (names only; datasheet check decides): 10: ours Y5 / JLC Y5(Y5#); 11: ours Y4 / JLC Y4(Y4#); 12: ours Y3 / JLC Y3(Y3#); 13: ours Y2 / JLC Y2(Y2#); 14: ours Y1 / JLC Y1(Y1#); 15: ours Y0 / JLC Y0(Y0#); 7: ours Y7 / JLC (Y7#)Y7; 9: ours Y6 / JLC Y6(Y6#)
- WARN `check_parts` U21 SN74LVC2G32DCU: symbol: 2 pins agree, 6 differ (names only; datasheet check decides): 1: ours / JLC 1A; 2: ours / JLC 1B; 3: ours / JLC 2Y; 5: ours / JLC 2A; 6: ours / JLC 2B; 7: ours / JLC 1Y
- WARN `check_parts` U22 SN74LVC1G27DBV: symbol: 2 pins agree, 4 differ (names only; datasheet check decides): 1: ours / JLC A; 3: ours / JLC B; 4: ours / JLC Y; 6: ours / JLC C
- WARN `check_parts` U23 74LVC06: symbol: 2 pins agree, 12 differ (names only; datasheet check decides): 1: ours / JLC 1A; 10: ours / JLC 5Y; 11: ours / JLC 5A; 12: ours / JLC 6Y; 13: ours / JLC 6A; 2: ours / JLC 1Y; 3: ours / JLC 2A; 4: ours / JLC 2Y ...
- WARN `check_parts` U25 LM809-2.93: package: LCSC says SOT-23-3, footprint is Package_TO_SOT_SMD:SOT-23
- WARN `check_power` draw: quiescent: regulator + logic + muxes + ESD 145 uA typ / 602 uA max; 5 power switches 65 uA enabled (one) + 0.04 uA disabled typ / 90 + 40 uA max; no datasheet figure for U25 (100 uA max assumed each)
- WARN `check_power` upstream: upstream: 500 mA drive + 6.9 mA board (max, one port + its LED) = 506.9 mA vs. 500 mA USB 2.0 default (5.1k Rd: the board cannot detect a 1.5/3 A Type-C source): 6.9 mA (1.4 %) over, only if the drive really draws its full 500 mA (drives usually draw 100-300 mA; the host port's own limit is typically >= 0.9 A)
- WARN `check_power` inrush: port switch-on (each of 5 ports): 1.0 uF on the port side (C6 1uF) + up to 10 uF in the device = 11 uF -> 58 uC drawn from the host over the TPS2051C soft-start (tR >= 0.4 ms): 144 mA charging + 100 mA unconfigured device + 7 mA board = 251 mA peak for <= 0.4 ms; a device plugged straight into the host may present only 10 uF / 50 uC: with the largest allowed device the host sees 11.0 uF / 58 uC, 10 % over the attach budget; the board's 1.0 uF adds 44 mV of droop on a host with the spec-minimum 120 uF (the device alone: 438 mV)
- WARN `check_rules` U25: no supply rule for LM809-2.93 LM809M3-2.93/NOPB: pin 3 VCC on +3V3
- WARN `check_rules` U11: TPS2051C pin 5 (IN): nearest cap C5 100nF at 3.6 mm; needs >= 100 nF within 6 mm: C5 (> 3.0 mm)
- WARN `check_rules` U12: TPS2051C pin 5 (IN): nearest cap C7 100nF at 3.6 mm; needs >= 100 nF within 6 mm: C7 (> 3.0 mm)
- WARN `check_rules` U13: TPS2051C pin 5 (IN): nearest cap C9 100nF at 3.6 mm; needs >= 100 nF within 6 mm: C9 (> 3.0 mm)
- WARN `check_rules` U14: TPS2051C pin 5 (IN): nearest cap C11 100nF at 3.6 mm; needs >= 100 nF within 6 mm: C11 (> 3.0 mm)
- WARN `check_rules` U15: TPS2051C pin 5 (IN): nearest cap C13 100nF at 3.6 mm; needs >= 100 nF within 6 mm: C13 (> 3.0 mm)
- WARN `check_rules` U16: 74HC14 pin 14 (VCC): nearest cap C22 100nF at 7.1 mm (> 3.0 mm)
- WARN `check_rules` U18: SN74LVC2G14DBV pin 5 (VCC): nearest cap C24 100nF at 3.5 mm (> 3.0 mm)
- WARN `check_spice` USB FS: 5 paths x 2 directions x 3 driver corners (worst path J3: 3 muxes, 72 mm, lengths from csv); rise/fall 6.1-21.7 ns (limit 4-20), crossover 1.42-1.84 V (limit 1.3-2.0); slowest compliant driver: 21.7 ns at the receiver (+1.7 ns from the board) (a device at the very slow end of the spec ends up 1.7 ns over at the host; USB receivers tolerate cable-degraded edges, so this is within the cable budget)
- WARN `check_spice` USB LS: 5 paths x 2 directions x 2 driver corners (worst path J3: 3 muxes, 72 mm, lengths from csv); rise/fall 76.3-304.3 ns (limit 75-300), crossover 1.41-1.83 V (limit 1.3-2.0); slowest compliant driver: 304.3 ns at the receiver (+4.3 ns from the board) (a device at the very slow end of the spec ends up 4.3 ns over at the host; USB receivers tolerate cable-degraded edges, so this is within the cable budget)
- WARN `check_spice` USB HS: 480 Mb/s PRBS7, 5 paths x 2 directions (worst J3: 3 muxes, 72 mm): eye height 589 mV, width 2053 ps (99 % UI); Template 1 mask margin -29 mV, far-end (+-175 mV) mask margin +93 mV (worst J3 host->port); RON 5.4, CON 1.7 pF, COFF 0.2 pF, USBLC6 3.5 pF/line, lossy 45 ohm lines, routed lengths from csv; eye: out/checks/usb_hs_eye.png. Template 1 is the transmitter's near-end eye; at the receiver, after the board, the far-end mask applies and it passes. Main loss: 3 x RON in series with the 45 ohm terminations shrinks the swing, plus the ESD/mux capacitance rounding the edges

Full reports: `out/checks/check_*.json`, logs `out/checks/*.log`, SPICE decks and waveforms `out/checks/spice/`.
