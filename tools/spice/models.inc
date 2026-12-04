* Shared models for the check_spice.py testbenches (tools/spice/*.cir.in).

* Key switch contact: closed 50 mOhm, open 10 GOhm, driven by a 0/1 V PWL control.
.model SWKEY sw vt=0.5 vh=0.1 ron=0.05 roff=1e10

* Input ESD clamp to GND (74LVC inputs are 5.5 V tolerant: no diode to VCC).
.model DCLAMP d is=1e-14 n=1 rs=10

* AP2112K-3.3 (Diodes DS32021 Rev. 9, Electrical Characteristics), behavioural:
*   EN tied to VIN: on when VIN > ven (VIL 0.4 V max .. VIH 1.5 V min), start-up ~20 us (tS),
*   output = min(vreg, VIN - 10 mV) (dropout 5-8 mV at 10 mA), foldback current limit from
*   50 mA at VOUT = 0 (ISHORT) to ~0.8 A at VOUT = vreg.
.subckt LDO vin vout params: ven=0.4 vreg=3.3
Bt tgt 0 V = (V(vin) > {ven}) ? min({vreg}, max(V(vin) - 0.01, 0)) : 0
Rs tgt int 1k
Cs int 0 7n
Bo 0 vout I = max(0, min(0.05 + 0.75*max(V(vout), 0)/{vreg}, (V(int) - V(vout))/0.2))
.ends

* One TMUXHS221 channel, one line of the pair (TI SLASF52A 6.5/6.6):
*   RON 5.4 ohm max at VI/O = 0 V, 8 ohm max at 2.4 V; CON 1.7 pF (ON capacitance to GND,
*   split half on each side of the switch); coff = the unselected channel's coupling into the
*   off branch, from OFF isolation -32 dB at 240 MHz (~0.17 pF per line; 0.2 pF used).
.subckt MUXLINE com sel off params: ron=8 con=1.7p coff=0.2p
Rn com sel {ron}
Cc com 0 {con/2}
Cs sel 0 {con/2}
Co com off {coff}
.ends

* USBLC6-2SC6 (ST DS5212 Rev 13, Characteristics): Ci/o-GND 3.5 pF max, Ci/o-i/o 1.7 pF max.
.subckt ESD2 dp dn params: cg=3.5p cx=1.7p
Cp dp 0 {cg}
Cn dn 0 {cg}
Cx dp dn {cx}
.ends

* USB connector contact, per line: ~1 nH and 0.5 pF (typical Type-A / Type-C signal contact).
.subckt CONN a b
L1 a b 1n
C1 b 0 0.5p
.ends
* The same without the inductance, for the low/full-speed benches (keeps the time step sane).
.subckt CONNC a b
R1 a b 1m
C1 b 0 0.5p
.ends
