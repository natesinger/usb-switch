"""
HSM key selector (5:1 USB 2.0 key selector) -- netlist as data.

One USB-C receptacle goes to the host: the Luna PED's USB-A key port (through an A-to-C
cable), which is the USB host and supplies VBUS. Five vertical Type-A receptacles take the PED
keys (SafeNet iKey 1000: USB 1.1, low/full speed). A row of six keys -- one in front of each
port, plus OFF -- picks the port; at most one port is connected (D+/D- and VBUS) at a time.
No microcontroller, no firmware.

USB 2.0 switch tree (TMUXHS221, D = common, DA = SEL low, DB = SEL high).  The order of each
mux's inputs is chosen so every mux's low/high outputs sit on the same side as the ports they
lead to (planar PCB routing):
  HS1: P1 / P2  -> L12     SEL = PORT2_EN
  HS2: P4 / P5  -> R45     SEL = PORT5_EN
  HS3: L12 / P3 -> L       SEL = PORT3_EN
  HS4: L / R45  -> common  SEL = SEL_HS = PORT4_EN | PORT5_EN, OEn = NO_PORT
  -> P1, P2 pass 3 switches; P3, P4, P5 pass 2.  The switches pass low, full and high speed.
The decoder is one-hot, so a mux whose ports are both unselected may point anywhere.
USB 2.0 D+/D- are never swapped.

The Type-A receptacles are USB 3 parts (Jing 916-162A205EY10200, the vertical part LCSC
stocks); their SuperSpeed pins are left unconnected and the GND drain pin goes to GND.

LCSC numbers: every assembled part carries its LCSC part number (`lcsc`), except the reset
supervisor, whose LCSC number still has to be picked (its `note` says what fits).  The MX key
switches (bought separately and hand-soldered) and the test points (bare copper) have none.
Parts LCSC showed no stock for on 2026-12-02 carry a `note` (BOM column) with alternates.
"""

NC = None
parts = []
_count = {}


def _ref(prefix):
    _count[prefix] = _count.get(prefix, 0) + 1
    return '%s%d' % (prefix, _count[prefix])


def part(prefix, lib, value, fp, pins, block, ds='', mpn='', note='', dnp=False, tag=None,
         lcsc='', bom=True):
    ref = _ref(prefix)
    parts.append(dict(ref=ref, lib=lib, value=value, fp=fp, pins=pins, block=block, ds=ds,
                      mpn=mpn, note=note, dnp=dnp, tag=tag, lcsc=lcsc, bom=bom))
    return ref


def tag(name):
    """Name the part just added, so the PCB generator can place it by role."""
    parts[-1]['tag'] = name


# ---- passives -------------------------------------------------------------
FP_R0402 = 'Resistor_SMD:R_0402_1005Metric'
FP_C0402 = 'Capacitor_SMD:C_0402_1005Metric'
FP_C0603 = 'Capacitor_SMD:C_0603_1608Metric'
FP_C0805 = 'Capacitor_SMD:C_0805_2012Metric'

# value -> (MPN, LCSC).  UNI-ROYAL 0402 1 % thick-film resistors, Samsung X5R/X7R MLCCs.
RES = {
    '560': ('0402WGF5600TCE', 'C25126'),
    '1k': ('0402WGF1001TCE', 'C11702'),
    '5.1k': ('0402WGF5101TCE', 'C25905'),
    '10k': ('0402WGF1002TCE', 'C25744'),
    '47k': ('0402WGF4702TCE', 'C25792'),
    '100k': ('0402WGF1003TCE', 'C25741'),
}
CAP = {
    ('10nF', FP_C0402): ('CL05B103KB5NNNC', 'C15195'),
    ('100nF', FP_C0402): ('CL05B104KO5NNNC', 'C1525'),
    ('1uF', FP_C0603): ('CL10A105KB8NNNC', 'C15849'),
    ('4.7uF', FP_C0603): ('CL10A475KO8NNNC', 'C19666'),
    ('10uF', FP_C0805): ('CL21A106KAYNNNE', 'C15850'),
    ('22uF', FP_C0805): ('CL21A226MAQNNNE', 'C45783'),
}


def R(value, a, b, block, fp=FP_R0402, dnp=False):
    mpn, lcsc = RES[value]
    return part('R', 'Device:R', value, fp, {'1': a, '2': b}, block, dnp=dnp, mpn=mpn, lcsc=lcsc)


def C(value, a, b, block, fp=FP_C0402):
    mpn, lcsc = CAP[(value, fp)]
    return part('C', 'Device:C', value, fp, {'1': a, '2': b}, block, mpn=mpn, lcsc=lcsc)


# Indicator LEDs: Hubei KENTO 0603 (LCSC basic parts).  Key LEDs: CO1-CO3 white, SO blue,
# Domain red, OFF yellow; FAULT red and PWR yellow-green.
LED_PARTS = {
    'White': ('KT-0603W', 'C2290'),          # InGaN, Vf 2.6-3.1 V
    'Blue': ('KT-0603B', 'C2288'),           # InGaN, Vf ~3.1 V
    'Red': ('KT-0603R', 'C2286'),            # AlGaInP, Vf ~2.0 V
    'Yellow': ('KT-0603Y', 'C2287'),         # AlGaInP, Vf ~2.0 V
    'Yellow-green': ('KT-0603YG', 'C2289'),  # AlGaInP, Vf ~2.0 V (runs from 3.3 V)
}


LED_NOTE = {
    'Blue': 'LCSC\'s own warehouse shows 0 on 2026-12-02; its partner-supplier (\"Other '
            'Suppliers\") listing for the same C2288 carries 103,050, 3-5 business days to '
            'LCSC, so JLCPCB/PCBWay sourcing reaches it without a substitute',
}


def LED(anode, cathode, block, value):
    # Device:LED pin 1 = K, pin 2 = A
    mpn, lcsc = LED_PARTS[value]
    return part('D', 'Device:LED', value, 'LED_SMD:LED_0603_1608Metric',
                {'1': cathode, '2': anode}, block, mpn=mpn, lcsc=lcsc,
                note=LED_NOTE.get(value, ''))


# ---- blocks ---------------------------------------------------------------
B_UP = 'Upstream USB-C (to the host: PED key port), Rd on CC1/CC2, ESD'
B_HS = 'USB 2.0 5:1 switch tree (4x TMUXHS221)'
B_DN = 'Downstream Type-A ports (vertical) + ESD'
B_PWR_SW = 'Per-port VBUS switches (only the selected port is powered)'
B_LOGIC = 'Port select logic: 6 keys -> 74HC148 encoder -> 74HC175 register -> 74HC238 decoder'
B_LED = 'Key LEDs: 74LVC06 open-drain sinks, LEDs from VBUS'
B_PWR = 'Power: VBUS from host, 3.3 V LDO'
B_TP = 'Test points'

TI = 'https://www.ti.com/lit/ds/symlink/'

# ===========================================================================
# Upstream USB-C receptacle (UFP / sink, USB 2.0 only): Rd = 5.1k on each CC line
# ===========================================================================
part('J', 'Connector:USB_C_Receptacle_USB2.0_16P', 'USB4105-GF-A',
     'Connector_USB:USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal', {
         'A1': 'GND', 'A12': 'GND', 'B1': 'GND', 'B12': 'GND',
         'A4': 'VBUS', 'A9': 'VBUS', 'B4': 'VBUS', 'B9': 'VBUS',
         'A5': 'CC1', 'B5': 'CC2',
         'A6': 'USBC_DP', 'B6': 'USBC_DP', 'A7': 'USBC_DN', 'B7': 'USBC_DN',
         'A8': NC, 'B8': NC,                  # SBU1/2 unused
         'SH': 'GND',
     }, B_UP, ds='https://gct.co/files/drawings/usb4105.pdf', mpn='GCT USB4105-GF-A',
     lcsc='C3020560', tag='J_UP',
     note='LCSC\'s own warehouse shows 0 on 2026-12-02; its partner-supplier listing for the '
          'same C3020560 carries 5,600, 5-7 business days. USB4105-GF-A-060 (LCSC C3025063, '
          'same family, 1,172 in LCSC\'s own stock) is a candidate, but its \"-060\" suffix '
          'sets the through-hole anchor-peg length and I could not confirm from GCT\'s drawing '
          'that it matches this 1.6 mm board; ask the assembler to confirm before substituting')
R('5.1k', 'CC1', 'GND', B_UP); tag('R_CC1')
R('5.1k', 'CC2', 'GND', B_UP); tag('R_CC2')
# I/O1 and I/O2 are identical; flow-through on both lines
part('U', 'Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', 'Package_TO_SOT_SMD:SOT-23-6',
     {'1': 'USBC_DP', '6': 'USBC_DP', '3': 'USBC_DN', '4': 'USBC_DN',
      '5': 'VBUS', '2': 'GND'}, B_UP, mpn='USBLC6-2SC6', lcsc='C7519', tag='ESD_UP_HS')

# ===========================================================================
# USB 2.0 tree: TMUXHS221  (D = common, DA = SEL low, DB = SEL high)
# ===========================================================================


def hs(name):
    return 'USBC' if name == 'COM' else name


def hs_mux(name, d, da, db, sel, oen='GND'):
    d, da, db = hs(d), hs(da), hs(db)
    pins = {'1': d + '_DP', '2': d + '_DN', '5': da + '_DP', '4': da + '_DN',
            '7': db + '_DP', '6': db + '_DN', '10': sel, '8': oen,
            '9': '+3V3', '3': 'GND'}
    part('U', 'usb_switch:TMUXHS221', 'TMUXHS221',
         'Package_DFN_QFN:Texas_RSW0010A_UQFN-10_1.4x1.8mm_P0.4mm', pins, B_HS,
         ds=TI + 'tmuxhs221.pdf', mpn='TMUXHS221NKGR', lcsc='C7362468', tag=name)
    C('100nF', '+3V3', 'GND', B_HS); tag('C_' + name)


hs_mux('HS1', 'L12', 'P1', 'P2', 'PORT2_EN')
hs_mux('HS2', 'R45', 'P4', 'P5', 'PORT5_EN')
hs_mux('HS3', 'L', 'L12', 'P3', 'PORT3_EN')
hs_mux('HS4', 'COM', 'L', 'R45', 'SEL_HS', oen='NO_PORT')  # root: open when no port

# ===========================================================================
# Downstream ports
# ===========================================================================
for n in range(1, 6):
    p = 'P%d' % n
    part('J', 'Connector:USB3_A', 'USB3_A',
         'usb_switch:USB3_A_Vertical_JingExtension_916-162A205EY10200', {
             '1': p + '_VBUS', '2': p + '_DN', '3': p + '_DP', '4': 'GND',
             '5': NC, '6': NC, '8': NC, '9': NC,      # SuperSpeed pins unused
             '7': 'GND', 'SH': 'GND',                 # GND_DRAIN, shell
         }, B_DN, mpn='Jing Extension 916-162A205EY10200 (vertical)', lcsc='C168720',
         tag='J_' + p)
    # I/O1 and I/O2 are identical; D- takes I/O1 so the lines don't cross
    part('U', 'Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6',
         'Package_TO_SOT_SMD:SOT-23-6',
         {'1': p + '_DN', '6': p + '_DN', '3': p + '_DP', '4': p + '_DP',
          '5': p + '_VBUS', '2': 'GND'}, B_DN, mpn='USBLC6-2SC6', lcsc='C7519',
         tag='ESD_%s_HS' % p)

# ===========================================================================
# Per-port VBUS load switches (enable = PORTn_EN).  TPS2051C (SLVSAU6I): 0.5 A rated, fixed
# current limit IOS 0.67 / 0.85 / 1.01 A (min / typ / max, 25 C; 0.65-1.05 A over -40..85 C), so
# a shorted or greedy device never pulls much more than 1 A from the PED's key port.  Active-high
# enable, output discharge when off, reverse current blocking when disabled (IREV <= 1 uA at
# 25 C), so a device's VBUS cannot reach the upstream side.  The open-drain fault outputs are
# tied together: only one switch is ever on, so one shared FAULT LED is unambiguous.
# Output: 1 uF ceramic per port (plus the device's own <= 10 uF), so switching a port on draws
# little more from the host than plugging the device straight in would.  The switch has no
# control loop that needs an output capacitor; TI's 10 uF suggestion is for undershoot with a
# cable's inductance on OUT, and here the device plugs straight into the receptacle.
# ===========================================================================
for n in range(1, 6):
    p = 'P%d' % n
    part('U', 'Power_Management:TPS2051CDBV', 'TPS2051C', 'Package_TO_SOT_SMD:SOT-23-5',
         {'5': 'VBUS', '2': 'GND', '4': 'PORT%d_EN' % n, '3': 'VBUS_FLT_N', '1': p + '_VBUS'},
         B_PWR_SW, ds=TI + 'tps2051c.pdf', mpn='TPS2051CDBVR', lcsc='C129581', tag='LS_' + p)
    C('100nF', 'VBUS', 'GND', B_PWR_SW); tag('CI_' + p)
    C('1uF', p + '_VBUS', 'GND', B_PWR_SW, fp=FP_C0603); tag('CO_' + p)

# ===========================================================================
# Select logic
# ===========================================================================
# Six keys in a row: P1..P5 (each in front of its port) and OFF.  A key press stores that key's
# number in a register (0 = OFF, 1..5 = P1..P5) and a 74HC238 3-to-8 decoder turns the stored code
# into PORT1_EN..PORT5_EN.  A binary decoder drives at most one output high for any input, so two
# ports can never be enabled at once -- not with keys pressed together, not from a corrupted
# register after a power glitch (codes 6 and 7 select nothing).  Every mux SEL line and every VBUS
# switch enable comes from these outputs, so the tree and VBUS always agree on the one port.
#
#   keys -> RC debounce -> 74HC14 -> 74HC148 priority encoder -> 74HC175 register -> 74HC238
#
# Debounce: a key ties its node to 3.3 V through 1k into 100 nF (charged in ~0.1 ms); 47k
#   discharges it in ~5 ms.  MX contact bounce (<= 5 ms) never lets the node fall back through
#   the Schmitt threshold, so each press is one clean edge.
# Priority: OFF > P1 > P2 > P3 > P4 > P5 when keys are pressed together.
# Register: clocked ~0.1 ms after the first key goes down (KEY_N through an RC into a Schmitt
#   gate), when the encoder output has long settled.  A key pressed while another is still held
#   doesn't clock it again.  Cleared to 0 (OFF) at power-up.
# Break-before-make: while any key is held the decoder is disabled (E3 = KEY_N), so every port
#   is off -- VBUS switches off, the tree root open.  The new port connects when the key is
#   released, about 5 ms after the contacts open.
#
# Keys: Cherry MX footprint, so any MX-compatible PCB-mount switch (tactile, linear or clicky,
# 3- or 5-pin) and any 1u keycap fit.  Bought separately and hand-soldered: no LCSC number.
KEYS = ['P1', 'P2', 'P3', 'P4', 'P5', 'OFF']
for k in KEYS:
    part('SW', 'Switch:SW_Push', k, 'Button_Switch_Keyboard:SW_Cherry_MX_1.00u_PCB',
         {'1': '+3V3', '2': 'KEY_' + k}, B_LOGIC, tag='SW_' + k,
         mpn='Cherry MX (any 5-pin PCB-mount MX switch)',
         note='Any Cherry MX-compatible PCB-mount switch + 1u keycap')
    R('1k', 'KEY_' + k, 'KRC_' + k, B_LOGIC); tag('R_KS_' + k)
    C('100nF', 'KRC_' + k, 'GND', B_LOGIC); tag('C_K_' + k)
    R('47k', 'KRC_' + k, 'GND', B_LOGIC); tag('R_KD_' + k)

# Six Schmitt inverters: debounced key node high (pressed) -> SEL_x_N low (active-low request)
part('U', '74xx:74HC14', '74HC14', 'Package_SO:SOIC-14_3.9x8.7mm_P1.27mm', {
    '1': 'KRC_OFF', '2': 'SEL_OFF_N', '3': 'KRC_P1', '4': 'SEL_P1_N', '5': 'KRC_P2', '6': 'SEL_P2_N',
    '9': 'KRC_P3', '8': 'SEL_P3_N', '11': 'KRC_P4', '10': 'SEL_P4_N', '13': 'KRC_P5', '12': 'SEL_P5_N',
    '7': 'GND', '14': '+3V3',
}, B_LOGIC, ds=TI + 'sn74hc14.pdf', mpn='SN74HC14DR', lcsc='C6820', tag='SCHMITT')
C('100nF', '+3V3', 'GND', B_LOGIC); tag('C_SCHMITT')

# Priority encoder.  Its code outputs are the active-low binary of the highest active input, so
# input I(7-n) gives code n: OFF on I7 -> 0, P1 on I6 -> 1 ... P5 on I2 -> 5.  GS is low while
# any key is held.
part('U', '74xx:74LS148', '74HC148', 'Package_SO:SOIC-16_3.9x9.9mm_P1.27mm', {
    '4': 'SEL_OFF_N', '3': 'SEL_P1_N', '2': 'SEL_P2_N', '1': 'SEL_P3_N', '13': 'SEL_P4_N',
    '12': 'SEL_P5_N', '11': '+3V3', '10': '+3V3',            # I1, I0 unused (inactive high)
    '5': 'GND',                                              # EI: always enabled
    '9': 'ENC_A0', '7': 'ENC_A1', '6': 'ENC_A2', '14': 'KEY_N', '15': NC,
    '8': 'GND', '16': '+3V3',
}, B_LOGIC, ds=TI + 'sn74hc148.pdf', mpn='SN74HC148DR', lcsc='C6819', tag='ENC',
   note='LCSC\'s own warehouse shows 0 on 2026-12-02; its partner-supplier listing for the '
        'same C6819 carries 43,062, 3-5 business days. A pin-compatible clone, '
        'SN74HC148DR(LX) (lingxingic, LCSC C41413103, SOP-16), has 5,790 in LCSC\'s own '
        'stock today if the assembler wants same-warehouse sourcing')
C('100nF', '+3V3', 'GND', B_LOGIC); tag('C_ENC')

# Clock delay: KEY_N -> 10k / 10 nF -> Schmitt gate A -> KEY_CLK rises ~0.1 ms after a press.
# Gate B is unused (input tied low).  The power-on clear (POR_N) comes from the reset
# supervisor in the power block.
R('10k', 'KEY_N', 'KEY_DLY', B_LOGIC); tag('R_DLY')
C('10nF', 'KEY_DLY', 'GND', B_LOGIC); tag('C_DLY')
part('U', '74xGxx:74LVC2G14', 'SN74LVC2G14DBV', 'Package_TO_SOT_SMD:SOT-23-6',
     {'1': 'KEY_DLY', '6': 'KEY_CLK', '3': 'GND', '4': NC,
      '2': 'GND', '5': '+3V3'}, B_LOGIC,
     ds=TI + 'sn74lvc2g14.pdf', mpn='SN74LVC2G14DBVR', lcsc='C12401', tag='INV')
C('100nF', '+3V3', 'GND', B_LOGIC); tag('C_INV')

# Register: three D flip-flops, common clock, async clear.
part('U', '74xx:74LS175', '74HC175', 'Package_SO:SOIC-16_3.9x9.9mm_P1.27mm', {
    '4': 'ENC_A0', '5': 'ENC_A1', '12': 'ENC_A2', '13': 'GND',
    '2': 'CODE0', '7': 'CODE1', '10': 'CODE2', '15': NC,
    '3': NC, '6': NC, '11': NC, '14': NC,
    '9': 'KEY_CLK', '1': 'POR_N',
    '8': 'GND', '16': '+3V3',
}, B_LOGIC, ds=TI + 'cd74hc175.pdf', mpn='CD74HC175M96', lcsc='C2677822', tag='REG')
C('100nF', '+3V3', 'GND', B_LOGIC); tag('C_REG')

# Decoder: Y1..Y5 = PORT1_EN..PORT5_EN, Y0 = OFF.  Disabled (all low) while any key is held.
part('U', '74xx:74HC238', '74HC238', 'Package_SO:SOIC-16_3.9x9.9mm_P1.27mm', {
    '1': 'CODE0', '2': 'CODE1', '3': 'CODE2',
    '4': 'GND', '5': 'GND', '6': 'KEY_N',                    # /E1, /E2, E3
    '14': 'PORT1_EN', '13': 'PORT2_EN', '12': 'PORT3_EN', '11': 'PORT4_EN', '10': 'PORT5_EN',
    '15': 'STATE_OFF', '9': NC, '7': NC,                     # Y0 = code 0 = OFF
    '8': 'GND', '16': '+3V3',
}, B_LOGIC, ds=TI + 'cd74hc238.pdf', mpn='CD74HC238M96', lcsc='C68225', tag='DEC')
C('100nF', '+3V3', 'GND', B_LOGIC); tag('C_DEC')

# Gate 1: PORT12_EN = P1 or P2 selected (one input of the NO_PORT NOR).
# Gate 2: HS4 picks R45 (P4/P5 side) when P4 or P5 is selected.
part('U', '74xGxx:74LVC2G32', 'SN74LVC2G32DCU', 'Package_SO:VSSOP-8_2.3x2mm_P0.5mm', {
    '1': 'PORT1_EN', '2': 'PORT2_EN', '7': 'PORT12_EN',
    '5': 'PORT4_EN', '6': 'PORT5_EN', '3': 'SEL_HS',
    '4': 'GND', '8': '+3V3',
}, B_LOGIC, ds=TI + 'sn74lvc2g32.pdf', mpn='SN74LVC2G32DCUR', lcsc='C91874', tag='OR')
C('100nF', '+3V3', 'GND', B_LOGIC); tag('C_OR')

# NO_PORT = no PORTn_EN high (OFF, a key held, power-up, an unused code).  It opens the root
# mux HS4 (OEn high), so nothing reaches the host -- not even the D+/D- of a self-powered device.
part('U', '74xGxx:74LVC1G27', 'SN74LVC1G27DBV', 'Package_TO_SOT_SMD:SOT-23-6',
     {'1': 'PORT12_EN', '3': 'PORT3_EN', '6': 'SEL_HS', '4': 'NO_PORT',
      '2': 'GND', '5': '+3V3'}, B_LOGIC,
     ds=TI + 'sn74lvc1g27.pdf', mpn='SN74LVC1G27DBVR', lcsc='C128410', tag='NONE')
C('100nF', '+3V3', 'GND', B_LOGIC); tag('C_NONE')

# ===========================================================================
# Key LEDs.  Each port key's LED hangs on the same PORTn_EN line that switches that port's
# VBUS and mux, so a lit LED is the port that is really connected; the OFF key's LED is the
# decoder's Y0 (code 0).  Exactly one of the six is lit whenever the board is powered and no
# key is held.  White and blue need ~3 V, so the LEDs run from VBUS (5 V) through 1k into a
# 74LVC06 open-drain inverter (3.3 V supply, outputs 5 V tolerant): input high -> output sinks
# -> LED on.  ~2.9 mA red/yellow (Vf ~2.0 V), ~1.9-2.3 mA white/blue (Vf ~2.7-3.1 V).
# ===========================================================================
KEY_LED = {'P1': 'White', 'P2': 'White', 'P3': 'White', 'P4': 'Blue', 'P5': 'Red',
           'OFF': 'Yellow'}
KEY_LED_IN = {'P%d' % n: 'PORT%d_EN' % n for n in range(1, 6)}
KEY_LED_IN['OFF'] = 'STATE_OFF'
DRV_GATES = (('1', '2'), ('3', '4'), ('5', '6'), ('9', '8'), ('11', '10'), ('13', '12'))
drv = {'7': 'GND', '14': '+3V3'}
for (a, y), k in zip(DRV_GATES, KEYS):
    drv[a] = KEY_LED_IN[k]
    drv[y] = 'LED_%s_K' % k
part('U', '74xx:74LS06', '74LVC06', 'Package_SO:SOIC-14_3.9x8.7mm_P1.27mm', drv, B_LED,
     ds=TI + 'sn74lvc06a.pdf', mpn='SN74LVC06ADR', lcsc='C7658', tag='LEDDRV')
C('100nF', '+3V3', 'GND', B_LED); tag('C_LEDDRV')
for k in KEYS:
    R('1k', 'VBUS', 'LED_' + k, B_LED); tag('R_LED_' + k)
    LED('LED_' + k, 'LED_%s_K' % k, B_LED, KEY_LED[k]); tag('LED_' + k)

# FAULT (behind the empty sixth slot) lights while the selected port's VBUS switch is
# current-limiting or in thermal shutdown (TPS2051C deglitch 6-12 ms).  Red, from 3.3 V through
# 560 ohm into the switches' shared open-drain fault line: ~2.3 mA.
R('560', '+3V3', 'LED_FLT', B_LOGIC); tag('R_LED_FLT')
LED('LED_FLT', 'VBUS_FLT_N', B_LOGIC, 'Red'); tag('LED_FLT')

# ===========================================================================
# Power
# ===========================================================================
# Total capacitance on the upstream VBUS stays under USB 2.0's 10 uF attach limit (7.2.4.1):
# 4.7 + 0.1 + 1 (LDO in) + 5 x 0.1 (switch inputs) = 6.3 uF.  The 1 uF port caps sit behind the
# switches, which soft-start and current-limit into them.
C('4.7uF', 'VBUS', 'GND', B_PWR, fp=FP_C0603); tag('C_VBUS_BULK')
C('100nF', 'VBUS', 'GND', B_PWR); tag('C_VBUS')
part('U', 'Regulator_Linear:AP2112K-3.3', 'AP2112K-3.3', 'Package_TO_SOT_SMD:SOT-23-5',
     {'1': 'VBUS', '3': 'VBUS', '2': 'GND', '5': '+3V3'}, B_PWR,
     mpn='AP2112K-3.3TRG1', lcsc='C51118', tag='LDO')
C('1uF', 'VBUS', 'GND', B_PWR, fp=FP_C0603); tag('C_LDO_IN')
C('4.7uF', '+3V3', 'GND', B_PWR, fp=FP_C0603); tag('C_LDO_OUT')
R('560', '+3V3', 'LED_PWR', B_PWR); tag('R_LED_PWR')       # power indicator, next to FAULT
LED('LED_PWR', 'GND', B_PWR, 'Yellow-green'); tag('LED_PWR')

# Power-on clear and brown-out: a 2.93 V reset supervisor on +3V3 holds POR_N (the 74HC175's
# clear) low while +3V3 is below its threshold and for its reset timeout (140 ms min) after,
# whatever the VBUS ramp.  Push-pull active-low output, valid from VCC = 1 V.  LM809 /
# MAX809S / APX809 pinout: 1 GND, 2 RESET#, 3 VCC.
part('U', 'Power_Supervisor:LM809', 'LM809-2.93', 'Package_TO_SOT_SMD:SOT-23',
     {'1': 'GND', '2': 'POR_N', '3': '+3V3'}, B_LOGIC, ds=TI + 'lm809.pdf',
     mpn='LM809M3-2.93/NOPB', lcsc='C414611', tag='SUP',
     note='')
C('100nF', '+3V3', 'GND', B_LOGIC); tag('C_SUP')

# ===========================================================================
# Test points: 1.5 mm pads on top (no BOM, no placement file), three GND pads with a 1.0 mm
# hole for a probe clip.  (net, silkscreen label, tag)
# ===========================================================================
TP_SMD = [('VBUS', 'VBUS'), ('+3V3', '3V3'), ('USBC_DP', 'D+'), ('USBC_DN', 'D-')] + \
         [('P%d_VBUS' % n, 'VBUS') for n in range(1, 6)] + \
         [('PORT%d_EN' % n, 'EN%d' % n) for n in range(1, 6)] + \
         [('NO_PORT', 'NOPORT'), ('KEY_N', 'KEY_N'), ('KEY_CLK', 'CLK'), ('POR_N', 'POR_N'),
          ('VBUS_FLT_N', 'FLT_N'), ('SEL_HS', 'SEL_HS')]
TP_LABEL = {}
for net, label in TP_SMD:
    t = 'TP_' + net.lstrip('+')
    part('TP', 'Connector:TestPoint', net, 'TestPoint:TestPoint_Pad_D1.5mm', {'1': net}, B_TP,
         bom=False, tag=t)
    TP_LABEL[t] = label
for i in range(3):
    part('TP', 'Connector:TestPoint', 'GND', 'TestPoint:TestPoint_THTPad_D2.0mm_Drill1.0mm',
         {'1': 'GND'}, B_TP, bom=False, tag='TP_GND%d' % (i + 1))
    TP_LABEL['TP_GND%d' % (i + 1)] = 'GND'

FLAGS = ['VBUS', 'GND']          # PWR_FLAG on nets only driven by passive pins
MOUNTING_HOLES = 4
