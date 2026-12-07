# Schematic

The full sheet is [`out/usb_switch_schematic.pdf`](../../out/usb_switch_schematic.pdf), a plain vector
PDF with no embedded scripts. The editable source is [`usb_switch.kicad_sch`](../../usb_switch.kicad_sch)
(KiCad 10). The images below are the same sheet, one block at a time.

Net names connect the blocks: two pins with the same label are the same wire. Ports are called P1 to P5
here and CO1, CO2, CO3, SO and Domain on the board and case.

## 1. USB-C port to the HSM

VBUS comes in from the HSM. R1 and R2 (5.1 kΩ from CC1 and CC2 to ground) mark the board as a device
that takes power and never supplies it. U1 is the ESD protection.

![USB-C port](1-upstream-usb-c.png)

## 2. USB data switch

Four analog 2:1 switches in a tree. Each one joins its D+/D− pair to one of two others, never both. U5
is the root: `NO_PORT` opens it when no port is selected, which disconnects the HSM's data lines.

![USB data switch](2-usb-switch-tree.png)

## 3. Key ports

Five USB-A receptacles, each with its own ESD protection. The SuperSpeed pins are not connected.

![Key ports](3-key-ports.png)

## 4. Power switch for each port

One current-limited switch per port. Only the selected port's `PORTn_EN` is high, so only that port
gets power.

![Port power switches](4-port-power-switches.png)

## 5. Selection logic

Six keys, debounced, go to a priority encoder (U17), a 3-bit register (U19) and a decoder (U20). The
decoder can only drive one output high. U25 clears the register at power-up, so the board always starts
with no port connected.

![Selection logic](5-select-logic.png)

## 6. Key LEDs

Each LED is driven by the same `PORTn_EN` line that powers the port, so a lit LED is the connected port.

![Key LEDs](6-key-leds.png)

## 7. Board power

A 3.3 V regulator fed from the HSM's VBUS. There is no battery and no other supply.

![Board power](7-power.png)

## 8. Test points

Bare pads for a meter or scope probe. None of them is a programming or debug port; the board has no
part that could use one.

![Test points](8-test-points.png)
