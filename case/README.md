# HSM Key Selector: enclosure

A two-part 3D-printed case (lid and base) around the board. Its design goals:

- small and thin
- the keys sit in a framed well like a keyboard's
- a coloured light pipe in front of each key
- the board's lettering inlaid in the lid in a second colour

Everything is generated from the board file itself (`usb_switch.kicad_pcb`, read by `board_geom.py`). Every switch, port, LED, hole and the USB-C are taken at their real body centres, so the case follows the board when the board changes. `fit_check.py` then measures the board's own 3D models and fails if anything sits off-centre in its opening.

## Renders (Studio style, as ordered)

Rendered in FreeCAD from the actual manufacturing files (`out/lid.step` + `out/inlay.step` +
`out/base.step` + the keycaps + light pipes), in their real colors, with the real board
inside -- not a mockup. Regenerate with `case/show_case.py` after `build_case.py`; full set
in [`out/views/`](out/views/).

| | |
|---|---|
| ![](out/views/iso.png) 3/4 isometric | ![](out/views/front_low.png) Straight-on front |
| ![](out/views/rear.png) Rear 3/4 | ![](out/views/top.png) Top-down |
| ![](out/views/side.png) Side | ![](out/views/iso_no_lid.png) Isometric, lid off |
| ![](out/views/usba_closeup.png) USB-A port close-up | ![](out/views/usbc_angle.png) USB-C slot close-up |
| ![](out/views/section_co3.png) Cross-section (CO3 column) | ![](out/views/section_co3_pressed.png) Cross-section, key pressed |

## Three styles

All three styles fit the same board, use the same hardware and pass the same checks. Pick one, or mix: the keycaps and colours are independent of the case shape. To build one, set `CASE_STYLE` (the default is `studio`). Each style writes to `out/` (studio) or `out/variants/<style>/`, together with a FreeCAD file `<style>.FCStd` and views in `views/`.

| | Studio | Slab | Float |
|---|---|---|---|
| Look | One flat top. The keys are sunk in a framed well, like a high-end keyboard. | One flat top. The keys sit in a shallow well, almost flush. | The keys float above an open plate. The switch tops show. |
| Key area | Frame 2.5 mm above the keycap skirts | Frame level with the deck | Plate at switch-flange height |
| Keycaps | Sculpted (Cherry-like, cylindrical dish), in the PED key colours: CO black, SO blue, DOM red, OFF yellow | Tall uniform (XDA-like, spherical dish). Light grey caps with legends in the PED colours, and a yellow OFF cap. | Low uniform (DSA-like, spherical dish). Charcoal caps with coloured legends. |
| Case and lettering | Charcoal case with off-white lettering | Navy case with silver lettering | Light grey case with charcoal lettering. The light funnels are black liners, so the light case does not glow. |
| Board solder mask (suggested) | Black | Blue | White |

![studio](out/views/iso.png)
![slab](out/variants/slab/views/iso.png)
![float](out/variants/float/views/iso.png)

| | |
|---|---|
| Outside | 144.6 × 74.5 mm (W × D) for every style. Height without keycaps or feet: 20.7 mm in every style. To the keycap tops: 26.5 mm (Studio, caps 5.8 mm above the key frame), 27.1 mm (Slab), 25.7 mm (Float). The feet add 2.2 mm. |
| Lid | Shell, 2.0 mm walls, 1.8 mm deck. A flat top 13.5 mm above the board, just under the USB-A receptacle tops, so key tokens plug all the way in. |
| Key well | One well around the six keys with 0.75 mm around each 18 mm keycap and 2 mm corner radii. The well floor is a 1.3 mm "plate" at the standard MX plate height, 5.0 mm above the board, with a 16.6 mm square opening per switch. That is larger than the usual 14 mm plate cut-out: the switches are soldered to the board before the lid goes on, so each opening has to pass down over the switch's 15.6 mm flange (0.5 mm a side, so the ±0.2 mm and ±0.3 % of a resin print cannot close it at the end keys). The plate then frames the switches rather than clipping them; the board holds them. The keycap skirts sit ~2.5 mm below the frame at rest and still clear the plate when fully pressed. The rim is chamfered 0.6 mm at the back and both ends, but not along the front edge: each key's LED window is 0.65 mm in front of the well, and a chamfer there would leave a knife edge between them. |
| USB-A openings | Each port sits in its own sleeve, which holds it upright when a key is pushed in or pulled out. The opening is 14.1 × 6.75 mm at the top: 0.5 mm a side round the 13.1 × 5.75 mm shell (±0.1) for the top 4 mm, widening to 1.0 mm a side further down, so the lid drops on easily. In the worst case a resin print closes the 0.5 mm by about 0.3 mm (shell +0.1, opening −0.2, ±0.3 % scale over the 88 mm the ports span), which still leaves room for a port soldered a little off or leaning. The sleeve's wall is 1.4 mm and it ends 2 mm above the board, clear of the chips. The deck sits at 13.5 mm and the port tops at 13.7 mm, so a key plugs all the way in. |
| USB-A row support | The board is screwed down only at its corners, so on its own a key pushed into a port mid-board (USB 2.0 allows up to 35 N) would bend it by about 2 mm. The port row is held from both sides. Under it, two 1.6 mm ribs run wall to wall in the base, 0.15 mm below the board, one behind the pin row and one in front of the shell pegs, each 1.0 mm clear of the pads. Over it, pads under each sleeve come down to 0.15 mm above the board: the sleeve's full width in front of the port and its two back corners, clear of the chip and the VBUS test point behind each port. Three more stick-on feet under the port row (optional, see Buy) take a key pushed in straight to the desk; without them the base floor still flexes a little under the ribs. |
| USB-C opening | A rounded slot 9.44 × 3.76 mm that follows the receptacle shell, 0.25 mm a side, so there is no visible gap round the connector. It sits at the bottom of a shallow 13.55 × 7.7 mm pocket the size of the largest Type-C plug overmold (12.35 × 6.5 mm max) plus 0.6 mm a side. The pocket corners are 1.2 mm radius, so even a square-cornered overmold clears them. The pocket floor is 1.5 mm out from the receptacle's face. GCT's mating drawing for the USB4105 has a mated plug's overmold stop at least 1.85 mm out, so any plug seats fully with 0.35 mm to spare and never bottoms on the case. A 0.3 mm lead-in chamfer guides the plug into the slot. |
| Edges | 5 mm corner radius seen from above. 4.5 mm round-over on the front edge under the fingers, 1.8 mm on the other top edges, 1.2 mm on the bottom edge. |
| Lettering | Inlaid 0.6 mm deep, flush with the surface: <ul><li>title and credit in the back-left corner</li><li>"USB-C to HSM" by the connector</li><li>the port names behind the ports, and each key's name centred under its LED window. The case extends a few mm past the board's front edge so these names sit on flat surface, clear of the round-over.</li><li>FAULT and PWR</li><li>an outlined "NO PORT" over the empty sixth slot</li></ul> |
| LED windows | Ø3 mm light pipes with a Ø4 mm × 0.8 mm head that sits flush in the top surface. Each pipe sits inside an opaque light funnel: a Ø5.6 mm tube from the top surface down to 0.25 mm above the board, so one LED cannot light its neighbour's window. The pipe ends about 0.4 mm above its LED. The board keeps a clear circle of 3.2 mm radius round each LED for the funnel. In a light-coloured case the funnel is a separate black liner body (`liner.step`, printed in black in the same multi-material print). |
| Mounting | The board is clamped between four base standoffs (4 mm tall, room for the through-hole pins) and four lid pillars with M3 heat-set inserts. Four M3 × 10 countersunk screws go in from the bottom, near the corners, and finish flush with the bottom. Each stick-on foot goes straight over a screw head, so the screws are hidden and the bottom has no other holes or recesses. The base floor is 1.6 mm. A 1.2 mm lip on the base locates the lid. Each insert pocket leaves at least 1 mm of material under the top surface. |

## Parts to make

| Part | File(s) | Qty | Material and colour |
|---|---|---|---|
| Lid | `out/lid.step`, `out/lid.stl` | 1 | Dark grey (e.g. RAL 7016 / "charcoal"), matte. PETG, ASA or PLA+ on FDM, or a grey resin / PA12 if printed by a service. |
| Lettering | `out/inlay.step`, `out/inlay.stl` | 1 set | White, in the 0.6 mm pockets of the lid (see "Lettering" below) |
| Base | `out/base.step`, `out/base.stl`; `out/base_only.3mf` (in the lid's charcoal) | 1 | Same as the lid: the same material, colour and finish, so the halves match |
| Light pipes, keys | `out/lens_CO1/CO2/CO3.step` | 3 | Translucent white (natural/clear PETG, frosted; or clear resin, sanded) |
| | `out/lens_SO.step` | 1 | Translucent **blue** (SO = blue PED key) |
| | `out/lens_Domain.step` | 1 | Translucent **red** (Domain = red PED key) |
| | `out/lens_OFF.step` | 1 | Translucent **yellow** |
| Light pipes, status | `out/lens_FAULT.step`, `out/lens_PWR.step` | 2 | Translucent white (the LEDs are red and green) |

`out/case.3mf` holds every part with its colour (lid, inlay, base, lenses) for slicers and print services that read 3MF colours.
For a full-colour resin service such as JLC3DP (WJP), order `out/lid_only.3mf` (lid and lettering, made by `make_lid_3mf.py`) and `out/base_only.3mf` (made by `make_base_3mf.py`) as two items, with the same resin and finish. They are separate because in one file the two halves would fuse where they touch. A STEP file carries no colour, so the base goes as a 3MF too.

### Lettering: pick one method

1. **Multi-material FDM inlay (recommended).** On a printer with a material changer (Bambu Lab AMS, Prusa MMU, etc.), load `out/case.3mf` and print the lid together with its inlay bodies. The inlay is white; the lid is dark grey. The inlay is the top 0.6 mm (3 layers at 0.2 mm), so the colour change happens only in the last layers. Print the lid right side up, with supports from the build plate inside the cavity only, and ironing on top surfaces. The lettering ends up flush, durable and sharp.
2. **Printing service, engraved and filled.** Order the lid from a service (JLC3DP, PCBWay, Craftcloud; SLA resin or MJF PA12) as `lid.step`; the 0.6 mm lettering pockets are already in it. Fill them with white paint and wipe the surface clean. A paint pen or enamel model paint works.
3. **Full-colour resin.** Send `out/case.3mf` to a full-colour service, for example JLC3DP's full-colour resin printing. Confirm with them that they keep per-body colours from a 3MF.
4. **Pad or UV printing on a plain lid.** Set `INLAY = 0` in `build_case.py`, rebuild, and send the vendor the plain lid plus `out/artwork.svg`. The SVG is 1:1 lettering artwork in mm, with the case outline for registration.

### Buy

| Item | Qty | Notes |
|---|---|---|
| M3 brass heat-set inserts, short (3.0 mm long, Ø4.0 mm pilot) | 4 | For example CNC Kitchen "M3 short". Pockets are Ø4.0 mm and 3.9–5.0 mm deep, depending on the style and the pillar. For a different insert, change `INSERT_D`/`INSERT_DEPTH` and rebuild. |
| M3 × 10 countersunk hex socket screws (ISO 10642), black | 4 | From below, flush in a 90° × Ø6.9 mm countersink. They reach 2.8 mm into each insert in every style. |
| 3M Bumpon SJ5302 (Ø7.9 × 2.2 mm dome) | 4 (+3) | Stuck straight over each screw head. The foot overlaps the countersink by 0.5 mm all round and stays 0.65 mm clear of the rounded bottom edge. To open the case, peel a foot off and use a new one. Optional, recommended: three more under the USB-A row (x = 26, 70 and 114 mm from the board's left edge, 34.1 mm from its back edge; `parts.json` `feet.optional_at`), so a key pushed in rests on the desk instead of flexing the base floor. |
| MX keycaps, 1u | 6 | Either the custom caps below, or bought blanks in the matching profile (Cherry, XDA or DSA). |

**Printed light pipes (the default).** Each `lens_<name>.step` is a snap/press-fit insert (`PIPE_FIT` clearance) sized to match the lid bore and counterbore exactly, since both come from the same script constants. Print all 8 in one clear SLA resin (JLC3DP 8001 Resin, Transparent) and let the LED underneath supply the colour — the board's LEDs are already per-channel coloured (white/blue/red/yellow/green), so a tinted pipe is unnecessary and was dropped in favour of one uniform part. All 8 are the same part, 12.0 mm long, which is above JLC3DP's 10 mm SLA minimum.

**Off-the-shelf light pipes instead of printed ones.** The holes are Ø3.1 mm with a Ø4.1 × 0.8 mm counterbore. Clear or coloured Ø3 mm acrylic rod, cut to length, fits: 12.0 mm for all eight. Glue it in; there is no head, so the counterbore stays as a small bevel. Commercial press-fit light pipes also come in 3 mm sizes with coloured lenses: the Bivar PLP and VCC LPCR families. I could not get their datasheets here (the sites block automated downloads). Check the panel-hole size of the one you pick, set `PIPE_D`/`PIPE_HEAD_D` in `build_case.py` and rebuild.

## Keycaps

Each style has its own set of six MX keycaps with the legend inlaid 0.5 mm into the dished top: CO1, CO2, CO3, SO, DOM, OFF. (To change a legend, edit `LEGENDS` in `build_case.py`.) The files, in the style's output folder:

| File | What it is |
|---|---|
| `keycap_<name>.step/.stl` | The keycap, upright, skirt centre at the origin, with the legend pocket cut in |
| `keycap_<name>_legend.step/.stl` | The legend body that fills that pocket |
| `keycaps.3mf` | All six caps and legends with their colours, for multi-colour printing |
| `keycap_legends.svg` | 1:1 legend artwork, one 18 mm square per cap with the top outline dashed, for printing legends onto blank caps |
| `keycaps.step` | All caps in place on the board (used by the fit check) |

Every cap has a standard MX stem: Ø5.5 mm, a cross socket 4.15 × 1.35 mm, 4.0 mm deep. That is a slightly loose fit for printed resin. It leaves 0.67 mm of resin past each end of the cross, under the 1.0 mm JLC3DP asks for in full-colour resin, but the stem cannot be wider: when the key is pressed the stem goes down into the switch's top housing, whose opening is 6.4 mm wide in KiCad's MX model. Ø5.5 clears it by 0.45 mm a side; Ø6.4 jams after 0.62 mm of travel. **Print one cap first and try it on a switch**; if it is loose or tight, change `CROSS_W` by ±0.05 mm and rebuild.

The ways a supplier in China can make them, best value first:

1. **Blank PBT keycaps with dye-sublimated legends.** The best feel and durability for a small run. Custom-keycap shops (Taobao, AliExpress, 1688) sell blank PBT caps in Cherry, XDA and DSA profiles in many colours, and dye-sub or UV-print legends on single caps. Send them `keycap_legends.svg` and the cap and legend colours from the table above. The case is built around those standard profiles.
2. **Full-colour resin printing** (e.g. JLC3DP). Send `keycaps.3mf`: the legend is printed in its colour as part of the cap, with no post-processing. The caps use our exact profile.
3. **Resin (SLA) or MJF nylon, engraved and filled.** Order `keycap_<name>.step` (the legend pocket is already in it) in the cap colour, then fill the legends with paint and wipe them clean.
4. **Double-shot moulding** gives the most durable legends, but it needs a mould per legend. That only pays at hundreds of sets.


1. **Inserts.** Press the four heat-set inserts into the lid pillars from the inside. Use a soldering iron with an insert tip at the filament's recommended temperature, and keep each insert square.
2. **Light pipes.** Push them in from the top until the head is flush. Use a drop of UV or CA glue if one is loose. Colours: CO1–CO3 white, SO blue, Domain red, OFF yellow.
3. **Board into the base.** Lay the board on the base's four standoffs. The two ribs across the middle sit just under it.
4. **Lid.** Lower the lid straight down over the board. The switches pass through the plate and the USB-A receptacles through their openings; every opening clears the widest part of what passes through it, and the sleeves guide the ports straight. The USB-C ends up in its back-wall slot.
5. **Screws.** Turn the case over and drive the four M3 × 10 countersunk screws until they are flush and snug (the inserts strip if you overtighten).
6. **Feet.** Stick one foot centred over each screw head, and the three optional ones along the middle under the USB-A row.
7. **Keycaps.** Fit the keycaps last. They pass through the well opening.

## Checks

```
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/build_case.py   # build every part
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/fit_check.py    # fit against the board
/Applications/FreeCAD.app/Contents/MacOS/FreeCAD case/show_case.py               # open every style in FreeCAD, save views
python3 case/kicad_case.py                                                         # show the case in KiCad (3D viewer and User.Drawings)
```

`fit_check.py` loads KiCad's STEP export of the board (`out/usb_switch.step`, every component with its 3D model) and checks:

- **Same board:** the STEP has the same outline as the `.kicad_pcb` the case was built from (a stale STEP fails here).
- **Alignment:** each switch is centred in its plate hole and keycap, each USB-A receptacle in its deck opening, and the USB-C in its back-wall opening, all within 0.2–0.3 mm. Each LED sits centred under its light pipe.
- **Light funnels:** nothing on the board is in the way of a funnel's bottom ring.
- **No contact:** no case part touches the board or any part on it (each solid is checked).
- **Clearance to low parts:** the lid clears every low part by ≥ 0.3 mm.
- **Assembly:** each switch, USB-A receptacle and the USB-C is swept straight down from its widest outline, and the lid must clear every sweep by ≥ 0.2 mm, so the lid can be lowered over the soldered board.
- **Full key travel:** each switch's plunger and its keycap are moved down until they touch the switch housing or the case. The free travel must reach the switch's 4.0 mm, plus 0.3 mm, and at 4.0 mm there must still be ≥ 0.3 mm to the housing and to the case. (The spring is left out: it compresses.)
- **Keycaps:** they clear the lid and plate at rest and fully pressed.
- **Light pipes:** each one sits centred over its LED, 0.2–1.5 mm above it.
- **USB-A:** each receptacle's shell is measured from its model and must match `PORT_SHELL`. Each one must sit centred in its opening with ≥ 0.2 mm round it, and its top must reach the deck so plugs seat.
- **USB-C:** the connector is centred in its slot. The gap round the shell is measured in a section through the slot and must be 0.15–0.45 mm a side, so the slot follows the connector. The largest plug overmold, modelled as a square-cornered block pushed fully home (1.85 mm out from the receptacle), must clear the lid and base by ≥ 0.2 mm. The plug's metal shell, an 8.25 × 2.40 mm obround taken 0.05 mm over size, must clear the slot by ≥ 0.3 mm.
- **Screws:** the screw length gives enough thread in the inserts.
- **USB-A row support:** each base rib sits 0.05–0.3 mm under the board and ≥ 1.4 mm from every pin tail, and the pads under each sleeve stop 0.05–0.3 mm above the board.
- **Feet:** one foot over each screw head: it covers the countersink and stays on the flat of the bottom. The bottom has no openings but the four screw holes.

Prefix any of these with `CASE_STYLE=slab` (or `float`) for another style. The fit check writes `fit_report.txt` next to the style's parts. `show_case.py` opens one FreeCAD document per style, with the board in its suggested mask colour. It saves views (iso, front_low, rear, side, top, bottom, bottom_iso, iso_no_lid, and a section through the CO3 column) and close-ups (`usbc_closeup` and `usbc_angle`: the slot round the USB-C; `usba_closeup`: the CO3 opening over its receptacle; `section_co3_pressed`: the CO3 key held at the bottom of its travel) to each style's `views/`, and leaves the documents open.

In KiCad, `kicad_case.py` adds a board-only footprint `CASE1`. It carries no pads and is excluded from the BOM, the position files and DRC. It holds the lid (semi-transparent), base and keycaps as 3D models, so the 3D viewer shows the board inside its case. It also draws the case outline and every lid label on User.Drawings, so the PCB editor shows where each label lands over the board. It also saves the same footprint as `usb_switch.pretty/Case_<style>.kicad_mod`, so KiCad's library check in DRC finds it. Run it again after `tools/gen_pcb.py`, which rewrites the board file.

## Parameters

Every dimension is a named constant at the top of `build_case.py`. The ones you may want to change:

| | |
|---|---|
| `DECK_Z`, `FRAME_Z`, `STEP_Y` | Deck and key-frame heights, and where the step between them sits |
| `WELL_CLR` | Keycap-to-well clearance |
| `PLAN_R`, `FRONT_R`, `TOP_R` | Corner and edge radii |
| `SW_HOLE` | Plate opening per switch (must pass the 15.6 mm flange) |
| `PORT_SHELL`, `PORT_CLR` | USB-A receptacle shell size, and the opening's clearance round it near the top |
| `PORT_SNUG`, `PORT_CLR_LOW`, `SLEEVE_WALL`, `SLEEVE_Z0` | The sleeve round each port: how far down it stays snug, the clearance below that, its wall, and where it ends above the board |
| `RIB_W`, `RIB_BACK`, `RIB_FRONT`, `RIB_GAP`, `PAD_GAP`, `PAD_FRONT`, `PAD_BACK`, `PAD_BACK_IN`, `EXTRA_FEET_X` | The USB-A row support: base ribs under the board, pads under each sleeve over it, and where the optional extra feet go |
| `USBC_CLR`, `PLUG_C`, `PLUG_C_GAP`, `PLUG_C_MARGIN`, `PLUG_C_POCKET_R` | USB-C slot clearance; the plug overmold envelope, and how far out a mated plug stops |
| `PIPE_D`, `PIPE_HEAD_D`, `PIPE_FIT` | Light-pipe size and fit |
| `INSERT_D`, `INSERT_DEPTH` | Heat-set insert pilot hole |
| `INLAY` | Lettering depth (0 = no pockets) |
| `FUNNEL_Z0`, `TUBE_D` | How close the light funnels come to the board, and their size |
| `PROFILES`, `LEGENDS`, `CROSS_W` | Keycap shapes, legends and the stem fit |
| `STYLES` | Each style's parameters and colours |
