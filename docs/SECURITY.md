# Security and compliance: HSM Key Selector

The HSM Key Selector connects one of five USB keys at a time to a Thales Luna HSM or Luna PED. It sits
between the HSM and its authentication keys, so this document covers three questions: whether it can
carry malware, whether it follows USB 2.0, and whether it can harm the HSM through power.

**Short answers**

| Question | Answer |
|---|---|
| Can it run or store malware? | **No, as designed.** All 25 chips have fixed functions. None has a processor, firmware, writable storage or a programming port. A built board still has to be checked against the design (section 5). |
| Does it follow USB 2.0? | **Yes in simulation, with five small exceptions at the limits** (section 3). It has not been measured on a built board or certified by USB-IF. |
| Can it harm the HSM through power? | **The risk is limited, not zero.** It can't supply power itself, and a shorted key is limited to about 1.06 A. Two risks remain, and both come from what is plugged into it (section 4). |
| What does it not protect against? | **A malicious key or cable.** The selected key talks directly to the HSM, as if plugged straight in (section 2). |

**Do not connect it to a production HSM until it has passed the checks in section 5.**

## 1. No firmware

| Chips | What they do | What they remember |
|---|---|---|
| U2–U5, TMUXHS221 | Connect the USB data lines, like a relay | Nothing |
| U11–U15, TPS2051C | Switch and limit power to each port | Nothing |
| U16, U17, U18, U20, U21, U22, U23 (74HC and 74LVC logic) | Fixed logic: read the keys, pick the port, drive the LEDs | Nothing |
| U19, 74HC175 | Holds the number of the selected port | **3 bits**, lost when power is removed and cleared at every power-up |
| U24, AP2112K-3.3 | 3.3 V regulator | Nothing |
| U25, LM809-2.93 | Clears U19 at power-up | Nothing. Its 2.93 V threshold is set at the factory and has no pin to change it |
| U1, U6–U10, USBLC6-2SC6 | Static protection | Nothing |

Evidence:

* Each chip's datasheet is in [`datasheets/`](datasheets/). All of them were searched for firmware,
  memory, programming and bus terms; [the results](logs/2026-12-05/datasheet-term-search.txt) contain
  nothing that describes such a feature in the part itself.
* Every pin of every part is listed in [`tools/design.py`](../tools/design.py). The schematic's netlist
  matches it on all 411 pins (`out/checks/verify.log`).
* The board has no USB identity of its own. A computer sees the selected key and nothing else.

## 2. Malware risks

| Risk | Covered? | Detail |
|---|---|---|
| Malware stored on the selector | Yes | There is nowhere to store it and nothing to run it |
| Malware spreading from one key to another through the selector | Yes | Only one port is connected at a time, and the selector keeps no data. A compromised HSM or computer could still write to each key in turn |
| Two keys connected at once | Yes, as designed | Doesn't happen in any of the 512 simulated register and key states (`tools/simulate.py`) |
| Firmware update attack | Yes | There is no firmware to update |
| A malicious or infected device in a port | **No** | It reaches the HSM as if plugged in directly. Only PED keys should go in the ports while an HSM is connected. Ordinary flash drives should only be tested with a spare computer |
| A cable with a chip in it | **No** | Some USB-C cables contain a small chip (an e-marker), and malicious cables exist. Use a plain USB 2.0 cable rated for 3 A or less, from a trusted source |
| Parts added or swapped during manufacturing | **Partly** | The design can't prove what was built. Section 5 covers inspection |
| Tampering after delivery | **No** | The case has no tamper seal. Add one if the site requires it |

## 3. USB 2.0

The data path is a set of analog switches. They don't read, store or repeat the signal, so the HSM and
the key communicate directly at whatever speed they agree on.

Results from the simulations and calculations in `out/checks/`. WARN means outside the limit in the worst
case.

| Requirement | Limit | Result | Status |
|---|---|---|---|
| USB-C port takes power only | 5.1 kΩ on CC1 and CC2 | 5.1 kΩ on both | PASS |
| D+ and D− reach the right port, either way up | No swaps | Correct for all 5 ports, both orientations | PASS |
| Capacitance when plugged in | 10 µF | 6.3 µF | PASS |
| Voltage at the key, 500 mA load | 4.75 V from a 5.00 V host | 4.854 V | PASS |
| Voltage at the key, low host | 4.40 V from a 4.75 V host | 4.604 V | PASS |
| High speed signal at the receiver (480 Mb/s) | Receiver mask | Clears it by 94 mV | PASS |
| High speed signal against the transmitter mask | Transmitter mask | Misses by 28 mV | WARN |
| Full speed edges (12 Mb/s) | 4–20 ns | 6.1–21.7 ns | WARN |
| Low speed edges (1.5 Mb/s) | 75–300 ns | 76.3–304.3 ns | WARN |
| Surge when a port is switched on | 10 µF, 50 µC | 11 µF, 58 µC | WARN |
| Total current with a 500 mA key | 500 mA | 506.9 mA | WARN |

Four of the five WARN results only occur with a key at the edge of what USB 2.0 allows. The fifth, the
transmitter mask, applies at the transmitter and not after the board, where the receiver mask applies. USB
receivers also accept edges slowed by a cable. The PED keys the board was designed for (SafeNet iKey 1000)
use low or full speed, so the high speed results don't affect them.

The 90 Ω data-line impedance should be confirmed with the board maker's calculator. No field solver has
been run.

## 4. Power and the HSM

**What the design ensures**

* **It never supplies power.** There is no battery, boost converter or other supply on the board.
* **A faulty key is limited.** Each port's power switch limits current to 0.65–1.05 A, typically within
  2 µs. With the board's own 9.8 mA, the HSM then sees at most 1.06 A.
* **Unselected ports are isolated.** Their power switches block reverse current (20 µA at most), and
  their data lines are disconnected.
* **It starts with nothing connected.** Every power-up and brown-out clears the selection.
* **It switches off one key before connecting the next.**
* **Normal load is small.** The board draws about 5–7 mA on top of the key.

**What remains**

1. **A shorted key can still overload the HSM's port.** Thales does not publish a current limit for the
   key port. 1.06 A is more than the 500 mA USB 2.0 allows, so the HSM's own protection has to handle it,
   as it would with the faulty key plugged in directly. A Luna USB HSM 7 that runs from a computer's USB
   port may reset.
2. **A key that supplies its own power can feed the HSM.** The power switches block reverse current only
   when they are off, so the selected port conducts both ways. If the HSM is turned off while such a
   device is selected, the device could keep the board running and feed the HSM's port. PED keys have no
   power source, so this needs a faulty or malicious device. *(The log notes the reverse path. The case
   with the HSM turned off follows from the circuit and has not been simulated.)*

The static protection (USBLC6-2SC6, 8 kV contact) is for static only. It won't stop a device built to
destroy USB ports.

**Switching during use.** Pressing any selector key disconnects the current USB key, even if it is the
key already selected. Don't press one while the HSM is reading or writing a key. Keep a duplicate of every
PED key.

## 5. Checks before first use

Use a spare computer for every step, never the HSM.

| # | Check | Pass |
|---|---|---|
| 1 | Compare the board with [`out/board_3d_top.png`](../out/board_3d_top.png) and the placement list [`out/usb_switch-cpl.csv`](../out/usb_switch-cpl.csv) | 102 parts, all on the top side, 25 of them chips. Nothing extra, and no chip on the bottom |
| 2 | Read the markings on the chips under magnification | They match the BOM, or the assembler's approved substitutes |
| 3 | Plug it in with OFF selected, and list the USB devices before and after (`lsusb` on Linux) | No new device. **Any new device means the board must not be used** |
| 4 | Measure the current with a USB power meter, OFF selected | About 5–7 mA |
| 5 | Plug an ordinary USB drive into each port in turn and select it | Only that drive appears, and only while its port is selected |
| 6 | Select a port with a drive in it, unplug the USB-C cable, and measure the VBUS test point | It falls to 0 V |
| 7 | Keep photos of both sides of the board with the date | Stored with the device record |

## 6. Which cable

| HSM | Port for the keys | Cable |
|---|---|---|
| Luna USB HSM 7 | USB-C ([Thales](https://thalesdocs.com/gphsm/luna/7/docs/usb/Content/install/usb_hw_install/usb_hardware_functions.htm)) | USB-C to USB-C |
| Luna PED | USB-A ([Thales](https://thalesdocs.com/gphsm/luna/7/docs/network/Content/admin_hsm/PED_Auth/PED_hardware.htm)) | USB-A to USB-C |

## 7. Not covered

* **Thales approval.** Thales has not reviewed this device. Confirm with Thales and the site's compliance
  owner that a device may sit between the HSM and its keys, especially where FIPS 140 applies.
* The security of the HSM, the PED keys and the computer, and physical access to the device.

## Evidence

| What | Where |
|---|---|
| Schematic, explained block by block | [`schematic/`](schematic/) |
| Datasheets and checksums | [`datasheets/`](datasheets/) |
| All check results in one table | [`out/checks/summary.md`](../out/checks/summary.md) |
| Power and backfeed checks | [`out/checks/check_power.log`](../out/checks/check_power.log) |
| USB signal simulations | [`out/checks/check_spice.log`](../out/checks/check_spice.log), [eye diagram](../out/checks/usb_hs_eye.png) |
| Selection logic, every state | [`out/checks/simulate.log`](../out/checks/simulate.log) |
| Second run of the checks, on the board before its USB-A ports were changed | [`logs/2026-12-05/`](logs/2026-12-05/) |
| Decisions and problems found | [`BUILD-LOG.md`](BUILD-LOG.md) |
