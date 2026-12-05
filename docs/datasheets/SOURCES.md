# Component datasheets

The datasheet for every chip, connector and LED on the board, and where each one came from. The
reference designators match [`out/usb_switch_bom.csv`](../../out/usb_switch_bom.csv), which also has the
LCSC part numbers.

[`SHA256SUMS`](SHA256SUMS) lists a checksum for each file. To check that none has changed, run
`sha256sum -c SHA256SUMS` in this folder. None of the PDFs contains JavaScript or embedded files
(checked with `pdfinfo` and `pdfdetach` on 2026-12-05).

| File | Part | Reference designators | Source |
|---|---|---|---|
| `SN74HC14.pdf` | SN74HC14DR, hex Schmitt-trigger inverter | U16 | ti.com/lit/ds/symlink/sn74hc14.pdf |
| `SN74HC148.pdf` | SN74HC148DR, 8-to-3 priority encoder | U17 | ti.com/lit/ds/symlink/sn74hc148.pdf |
| `CD74HC175.pdf` | CD74HC175M96, quad D flip-flop register | U19 | ti.com/lit/ds/symlink/cd74hc175.pdf |
| `CD74HC238.pdf` | CD74HC238M96, 3-to-8 decoder | U20 | ti.com/lit/ds/symlink/cd74hc238.pdf |
| `SN74LVC2G14.pdf` | SN74LVC2G14DBVR, dual Schmitt-trigger inverter | U18 | ti.com/lit/ds/symlink/sn74lvc2g14.pdf |
| `SN74LVC2G32.pdf` | SN74LVC2G32DCUR, dual 2-input OR gate | U21 | ti.com/lit/ds/symlink/sn74lvc2g32.pdf |
| `SN74LVC1G27.pdf` | SN74LVC1G27DBVR, single 3-input NOR gate | U22 | ti.com/lit/ds/symlink/sn74lvc1g27.pdf |
| `SN74LVC06A.pdf` | SN74LVC06ADR, hex inverter buffer (open-drain) | U23 | ti.com/lit/ds/symlink/sn74lvc06a.pdf |
| `TMUXHS221.pdf` | TMUXHS221NKGR, 2:1 USB high-speed analog mux | U2-U5 | ti.com/lit/ds/symlink/tmuxhs221.pdf |
| `TPS2051C.pdf` | TPS2051CDBVR, current-limited power distribution switch | U11-U15 | ti.com/lit/ds/symlink/tps2051c.pdf |
| `AP2112K-3.3.pdf` | AP2112K-3.3TRG1, 600 mA fixed 3.3 V LDO | U24 | diodes.com/assets/Datasheets/AP2112.pdf (Diodes Inc. family datasheet; covers the 3.3 V option used here) |
| `LM809.pdf` | LM809M3-2.93/NOPB, 2.93 V push-pull voltage supervisor | U25 | ti.com/lit/ds/symlink/lm809.pdf |
| `USBLC6-2SC6.pdf` | USBLC6-2SC6, ESD protection for two data lines and VBUS | U1, U6-U10 | st.com/resource/en/datasheet/usblc6-2.pdf |
| `GCT_USB4105-GF-A.pdf` | GCT USB4105-GF-A, USB-C receptacle (upstream, to the HSM) | J1 | LCSC hosted datasheet for C3020560 |
| `JingExtension_916-162A205EY10200.pdf` | Jing Extension 916-162A205EY10200, vertical USB 3.0 Type-A receptacle | J2-J6 | LCSC hosted datasheet for C168720 |
| `KENTO_0603_LED_White.pdf` | KENTO KT-0603W, 0603 white LED | D1-D3 | LCSC hosted datasheet for C2290 |
| `KENTO_0603_LED_Blue.pdf` | KENTO KT-0603B, 0603 blue LED | D4 | LCSC hosted datasheet for C2288 |
| `KENTO_0603_LED_Red.pdf` | KENTO KT-0603R, 0603 red LED | D5, D7 | LCSC hosted datasheet for C2286 |
| `KENTO_0603_LED_Yellow.pdf` | KENTO KT-0603Y, 0603 yellow LED | D6 | LCSC hosted datasheet for C2287 |
| `KENTO_0603_LED_YellowGreen.pdf` | KENTO KT-0603YG, 0603 yellow-green LED | D8 | LCSC hosted datasheet for C2289 |
| `Cherry_MX_switch.pdf` | Cherry MX1A-1xxx, a generic reference for the MX footprint. **Not the switch that was ordered.** | SW1-SW6 | Distributor copy of Cherry's datasheet |
| *missing* | CPG151101D06, the switch that was ordered | SW1-SW6 | [JLCPCB part page, C49234237](https://jlcpcb.com/partdetail/HanElectricity-CPG151101D06/C49234237); no manufacturer datasheet found yet |

All 5 KENTO LED colors (white/blue/red/yellow/yellow-green) are the same 0603 package on
different LCSC part numbers, each with its own hosted datasheet (different die, different
forward-voltage figures used directly in `tools/check_spice.py`'s LED current checks).

Passive parts (resistors, capacitors, mounting hardware, test points) are standard
catalog values and are not separately documented here; their values and LCSC part numbers
are in the BOM.
