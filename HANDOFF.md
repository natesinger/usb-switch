# Handoff: HSM Key Selector, status on 2026-12-03

## Update, 2026-12-05: black USB 2.0 ports

J2-J6 are now black USB 2.0 receptacles (JMEconn USB-2.0AFZC13.7DDL-B, LCSC C55098024). **Anything ordered
before this change is out of date:** the board (new holes) and the lid (taller ports). The base, keycaps, key
light pipes, screws and feet are unchanged. The two status light pipes are now the same part as the key ones.

The board was changed in place, not regenerated: the ports were swapped on the routed board and only the
tracks in the way were re-routed. Running `gen_pcb.py` would discard that and need Freerouting again.

## Update, 2026-12-04: manufacturing and ordering is done

Everything this file's last section called "still open" has since been resolved, in a
later session. The rest of this file is kept as-is below for the design history and
reasoning; this section is the current state, which supersedes it:

- **Switch resolved**: not consigned. JLCPCB had a real in-stock drop-in part, **CPG151101D06**
  (Cherry MX Brown-equivalent, JLCPCB part C49234237) -- same footprint, no redesign.
- **Board PCBA**: ordered through JLCPCB (gerbers + BOM + CPL from `out/`), with the real
  switch assigned to all 6 switch positions in their Component Placements step.
- **Case**: ordered through JLC3DP as full-color multi-material resin prints (their WJP
  process), not SLA-plus-paint or glue-in two-part as this file originally planned --
  `lid.step` + `inlay.step` combined into one fused multicolor piece (the lettering is
  printed in, not glued or painted in after). The base is a separate job, `base_only.3mf`, in
  the same WJP full-colour resin, charcoal colour and oil-spray finish, so the two halves match
  (in one file they would fuse where they touch at the screw bosses).
- **Keycaps**: also full-color multi-material resin at JLC3DP, one job per keycap (cap +
  its own legend fused as one piece) rather than 12 separate glue-together parts -- no
  assembly step for the user at all.
- **2026-12-06 JLC3DP file review**: the lid had 0.05 mm between each key LED window and the well's
  rim chamfer; fixed by leaving the well's front edge unchamfered. The fixed `lid_only.3mf` went into
  order W2026120407319327 as D2026120720500284 on 2026-12-07, and JLC3DP was asked by email to cancel
  the superseded lid D2026120631500127 (base D2026120631500129 stays). JLC3DP also called the keycap stems thin (0.67 mm past the cross); they stay
  at the MX standard Ø5.5 because a wider stem jams in the switch housing (see `docs/BUILD-LOG.md`).
- **Light pipes**: printed (not acrylic rod) in clear/transparent resin at JLC3DP, all 8 the
  same part and process; color comes from the board's own per-channel LED colors, not
  tinted plastic. `PIPE_FIT` (the lid-bore-to-pipe clearance) was widened from 0.1 mm to
  0.4 mm in `case/build_case.py` so the pipes clear JLC3DP's print tolerance and drop in
  without reaming.
- **Hardware**: M3x10 countersunk hex-socket screws, 3M SJ5302 feet and a USB-C-to-USB-C
  cable bought on Amazon (not the A-to-C cable this file's exploration period assumed).
  **Check this against the HSM:** a C-to-C cable fits a Luna USB HSM 7. A Luna PED's key port is
  USB-A and needs an A-to-C cable (see `docs/SECURITY.md`, section 6).
- Everything above (board + case + keycaps + light pipes) is in one combined JLCPCB/JLC3DP
  cart, checked out or ready to check out; the switch's own batch is separately at the
  payment step. See `docs/SECURITY.md` for the compliance write-up and `docs/datasheets/`
  for every active part's datasheet, both added in that same later session.

## What this is

A small desk box for a Thales Luna HSM.

- Its USB-C port plugs into the HSM/PED. Five upright USB-A ports take the Luna PED keys: the **CO1, CO2, CO3** (crypto officer), **SO** (security officer) and **Domain** keys.
- A row of six mechanical keyboard keys picks which port is connected. The sixth key is **OFF**.
- Each key has a coloured LED in front of it.
- It has no microcontroller and no firmware.
- At most one port is ever connected, data and power, whatever the state or however many keys are pressed.

Everything is in `usb-switch/`. Read this file, then `README.md` (the board) and `case/README.md` (the enclosure and keycap spec, written for a manufacturer).

The next job is **manufacturing and ordering**. It has not been started; see the last section.

---

## How we got here (the conversation, in order)

The user built this with Claude over one long session on 2026-12-02/03. What they asked for, what was decided, and why:

1. **Start.** "Design a USB switcher: USB-A headers on the board, USB-C output, all in hardware, no firmware, in KiCad."
   - KiCad was installed with Homebrew.
   - Claude generated everything from Python scripts rather than editing in the GUI. The scripts rebuild the board file, so **GUI edits get overwritten**: tell the user that if they edit in KiCad.
2. **First design: USB 3, 10 Gb/s.** It used:
   - an HD3SS3220 for USB-C orientation
   - TMUXHS4212 + TMUXHS221 mux trees
   - a TUSB1002A redriver, added at the user's request
   - a 74HC4017 counter driven by a SELECT button
   The board was laid out on 4 layers.
3. **"A button for all disconnected, and it must never be possible to select more than one USB, ever."**
   - The logic was redesigned around a single stored number, a priority encoder → register → 3-to-8 decoder. A decoder physically can't enable two outputs.
   - Switching is break-before-make.
   - Every state was simulated (`tools/simulate.py`).
4. **LEDs reworked, then the layout reworked.** The user wanted:
   - one select key per USB port, with its LED right in front of it
   - the USB-A ports standing up vertically
   - a row of six keys, the sixth (no port behind it) being OFF, with a silkscreened "NO PORT" slot
   - **22 mm key pitch, kept on purpose** so thumb drives fit side by side (standard 19.05 mm was offered and declined)
   - a board made denser, so the case stays small
5. **Silkscreen.**
   - Title "HSM KEY SELECTOR", plus an open-hardware logo and the designer's name with "in New York City" (spelled out).
   - Ports renamed P1–P5 → **CO1, CO2, CO3, SO, Domain**.
   - "USB-C to HSM".
6. **"How do you know it works?"** The user wants as much validated automatically as possible, so they don't have to send it to someone else. That led to the automated check suite (`tools/check_all.sh`).
7. **Simplified to USB 2.0.** Claude looked up the Luna PED keys: they are USB 2.0 devices.
   - USB 3 and all its parts were removed: HD3SS3220, TUSB1002A, USB 3 muxes.
   - The board is now a **USB 2.0 (LS/FS/HS) switch**.
   - The user also wants to test with **ordinary USB flash drives**. USB 2.0 high speed (480 Mb/s) handles that; USB 3 drives just run at USB 2.0 speed.
   - **Test points** were added: a labelled 4 × 4 grid plus a VBUS point at each port.
8. **Power and HSM safety.** The user is worried about damaging the HSM.
   - Result: the board draws ~5–7.5 mA, and each port is current-limited to 0.65–1.05 A.
   - Nothing backfeeds the host; the USB-C side is a sink only, 5.1 k Rd.
   - **No external power and no power switch**, by decision.
   - The checks found a slow-power-up issue (fixed with the LM809 reset supervisor U25) and port inrush (port caps reduced to 1 µF).
9. **Case (FreeCAD).** The user asked for:
   - a design around the real KiCad board export
   - good standoffs; thin and small
   - **keyboard-grade ergonomics**: sunken keys, nice bevels
   - LED covers: **CO1–CO3 white, SO blue, Domain red, OFF yellow**
   - lettering inlaid like the board's silkscreen, "in the spec for the manufacturer" **and visible in KiCad**
   - **visual validation**
   Result:
   - three styles: **Studio** (default), **Slab**, **Float**
   - light funnels down to each LED, so light doesn't leak between channels, with each key's name centred under its LED window
   - heat-set inserts
   - a fit-check script
   - `case/kicad_case.py`, which puts the case into KiCad as footprint `CASE1`
10. **Keycaps.** Custom caps labelled **CO1, CO2, CO3, SO, DOM, OFF**, to be "manufactured by a supplier in China". Three profiles go with the three styles.
11. **"Visually inspect it from different angles; keycaps and USB ports look misaligned."**
    - Claude found and fixed real alignment bugs.
    - It now renders and *looks at* views from every side after changes: `tools/render_views.sh` and `case/show_case.py`.
    - **The user expects this visual check after every change.**
12. **Feet.** "Feet go straight over the screw holes; no extra feet recesses."
    - Done: countersunk M3 × 10 screws from below, with a 3M Bumpon over each head.
13. **Clearances.** Verified, with automated checks:
    - keys reach full depth
    - the lid can be lowered over the switch flanges and USB-A flares
    - the USB-C slot hugs the connector, and the largest plug seats fully
    Three real bugs were found and fixed: plate holes too small for the flange, USB-A openings too tight, and USB-C pocket corners.
14. **"Python keeps crashing"** (a macOS dialog). It was KiCad's Python crashing at exit.
    - Fixed by exiting with `os._exit` after flushing, and by using `RemoveNative()` instead of `Remove()` in the routing import.
    - FreeCAD scripts do the same.
15. **Now: manufacturing**, the request below. Then the user asked for this handoff.

Earlier answers the user got, still roughly true:

- **Cost.** JLCPCB-style assembly of 2 boards was estimated at **≈ $175–275**, before the USB 2.0 simplification; it is likely cheaper now. The user said **"I really only need one board, maybe a backup."**
- **Keys.** The user wants switches with **"a nice feel and good responsiveness."** Claude suggested:
  - tactile: Boba U4T / Holy Panda style
  - linear: Gateron Yellow / Cherry Red
  - clicky: Box Jade
  The footprint takes any 5-pin PCB-mount MX switch. **The user has not picked one yet.**

## Working with this user

- They want **things done, verified, and shown**:
  - automated checks wherever possible
  - visual inspection from several angles
  - the result opened in KiCad and FreeCAD for them to look at
- They're happy for Claude to **control the machine and the browser**, and will **log in** where needed.
  - FreeCAD was never granted for computer use: it is opened with `open -a`.
  - A FreeCAD left with unsaved documents blocks `osascript quit`, so kill it when it's one Claude launched.
- **Purchases:** confirm each order (item and total) with the user before placing it. Never type payment details or passwords: the user signs in, or use the password-manager flow. Ask before creating any account.
- LCSC part lookups were **blocked by the permission system** in an earlier sub-agent. Don't route around that; ask the user.
- Privacy: don't put the user's personal details into outside services unless they ask.

---

## Board: done and checked

| | |
|---|---|
| Source of truth | `tools/design.py` (parts and nets), `tools/gen_sch.py`, `tools/gen_pcb.py` + `route_board.py` (placement and routing). Running `gen_pcb.py` rewrites `usb_switch.kicad_pcb`; run `python3 case/kicad_case.py` afterwards to put `CASE1` back. |
| Board | 140 × 66 mm, 4 layers, 90 Ω USB pairs. Parts on the top only. |
| Checks | `sh tools/check_all.sh` (~70 s), which writes `out/checks/summary.md`. **0 FAIL.** The WARNs are understood: <ul><li>parts with no LCSC number or no stock</li><li>pin-name differences against JLC symbols</li><li>decoupling caps a little over 3 mm from their pins</li><li>USB LS/FS edges a little over spec only with the slowest legal device</li><li>HS: near-end Template 1 −27 mV, but the far-end mask passes by +95 mV</li><li>500 mA + 7 mA upstream</li><li>port inrush adds 1 µF, which is 44 mV more droop on a 120 µF host</li></ul> |
| Fab outputs | <ul><li>`out/usb_switch-gerbers.zip`</li><li>`out/usb_switch_bom.csv`: Reference, Value, Footprint, MPN, LCSC, Qty, DNP, Note; JLC/LCSC style</li><li>`out/usb_switch-pos.csv`</li><li>`out/usb_switch.step`</li><li>`out/usb_switch_schematic.pdf`</li></ul> Made by `KICAD_CLI=/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli sh tools/export_fab.sh`. They predate adding `CASE1` (board-only, no pads; copper/BOM/placement unchanged), but **re-export before ordering**. |
| Renders | `out/views/board_*.png` and `cased_*.png` come from `tools/render_views.sh`. Set `KICAD10_3DMODEL_DIR=/Applications/KiCad/KiCad.app/Contents/SharedSupport/3dmodels`. |
| Pair lengths | `out/pair_lengths.csv` needs KiCad's Python: `/Applications/KiCad/KiCad.app/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3 tools/pair_report.py`. |

### Board items still open before ordering (from `README.md`, "BOM notes" and "Open items")

- **U25** (LM809-2.93 reset) has **no LCSC number**. Pick LM809M3-2.93/NOPB, or any 2.93 V push-pull active-low SOT-23 supervisor with pinout 1 GND, 2 RESET#, 3 VCC.
- **LCSC stock 0 on 2026-12-02:**
  - J1 GCT USB4105-GF-A-060 (C3025063; ordered in place of USB4105-GF-A C3020560, which LCSC had 0 of)
  - D4 blue 0603 LED (C2288)
  - U17 SN74HC148DR (C6819)
  The BOM notes give alternates.
- **SW1–SW6 MX switches are not at LCSC.** The README says to hand-solder them. **The user wants no soldering at all and will pay for that**, so the assembler must source or accept consigned switches and do the THT assembly. The USB-A receptacles J2–J6 are THT too (JMEconn USB-2.0AFZC13.7DDL-B, C55098024).
- Check stock and package:
  - TMUXHS221 (TMUXHS221NKGR, C7362468; RSW footprint)
  - CD74HC175M96 (C2677822)
  - 5.1 k resistor (C25905)
- Confirm the 90 Ω differential line/gap with the fab's impedance calculator.
- Re-quote: the board is past the 100 × 100 mm price break.

## Case and keycaps: done and checked

| | |
|---|---|
| Build | `CASE_STYLE=<studio\|slab\|float> /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd case/build_case.py`. Studio's output goes in `case/out/`; the others go in `case/out/variants/<style>/`. |
| Fit check | `CASE_STYLE=... freecadcmd case/fit_check.py` (~25 min). **93 PASS / 0 FAIL for all three styles** against the final `out/usb_switch.step`. The report is `fit_report.txt` in each style folder. |
| Key results | <ul><li>Keys: 4.92 mm of free travel against the MX's 4.0 mm. Fully pressed, the cap is 0.45 mm from the switch housing and 0.44–1.80 mm from the case.</li><li>Plate holes are 16.6 mm (switch flange 15.6 mm). USB-A openings are 14.1 × 6.75 mm round the 13.1 × 5.75 mm shell (0.5 mm a side, 1.0 lower down), in sleeves; ribs in the base and pads under the sleeves hold the board along the port row. The lid lowers over the soldered board with 0.3 mm to spare.</li><li>USB-C slot: 0.25 mm per side round the shell, in a 13.55 × 7.7 mm pocket whose floor is 1.5 mm out. The largest Type-C overmold seats fully with 0.35 mm spare (GCT: a mated overmold sits ≥ 1.85 mm out).</li><li>Outside: 144.6 × 74.5 mm. Height 20.7 mm (Studio) or 18.5 mm (Slab/Float), plus 2.2 mm feet.</li></ul> |
| Views | `case/show_case.py` opens all three styles in the FreeCAD GUI and saves views, including the close-ups `usbc_closeup`, `usbc_angle`, `usba_closeup` and `section_co3_pressed`. Run: `open --env CASE_STYLES=float,slab,studio -a /Applications/FreeCAD.app --args "$PWD/case/show_case.py"`. FreeCAD's Python here has no pivy: cameras are set with `v.setCamera(<Inventor string>)`. |
| KiCad | `python3 case/kicad_case.py` adds `CASE1` (lid, base and keycaps as 3D models; lid lettering on User.Drawings). It also writes `usb_switch.pretty/Case_<style>.kicad_mod`, so DRC stays clean. |
| Files to make parts from | <ul><li>Lid and base: `lid.step/.stl`, `base.step/.stl`.</li><li>Lettering inlay: `inlay.step/.stl`, 0.6 mm, white.</li><li>`case.3mf` (multi-material lid).</li><li>Light-pipe lenses: `lens_<name>.step`.</li><li>Funnel liner: `liner.step`.</li><li>Keycaps: `keycap_<name>.step/.stl` + `_legend`, `keycaps.3mf`, `keycap_legends.svg`.</li><li>`artwork.svg` (lid lettering 1:1).</li></ul> |
| Hardware to buy | <ul><li>4 × M3 short brass heat-set inserts (Ø4.0 mm pilot, ~3 mm long)</li><li>4 × M3 × 10 ISO 10642 countersunk screws, black</li><li>4 × 3M Bumpon SJ5302 (Ø7.9 × 2.2 mm), plus 3 optional under the USB-A row</li><li>optional: Ø3 mm acrylic rod (12.3 mm per key LED, 10.1 mm per status LED) instead of printed light pipes</li></ul> |

The inserts are heat-pressed into the lid, which is iron work. To keep "no soldering", ask the print service to install them, or change the fastening.

---

## The new request: manufacturing (not started)

The user's message, condensed:

> Can I actually get it manufactured?
>
> Put together the full BOM and set up production, at **PCBWay specifically, or another manufacturer if that's better**, for the board, the case print and the keycaps.
>
> - LED colours: I assume those must be bought, not printed.
> - How do the white text inlays get made?
> - Feet, screws and the like probably come from Amazon.
>
> End goal: **a "Buy Now" button** to order the boards, case and auxiliary parts. I want the board **fully populated**, no soldering, and I'm willing to pay for that.
>
> You can control the machine and browser to set things up; I'll log in where needed.

### Answers and pointers

- **LED colours.**
  - The colour comes from the SMD LEDs on the board: CO1–CO3 white, SO blue, Domain red, OFF yellow; FAULT red, PWR yellow-green. They are in the BOM and get assembled.
  - The case only carries the light. That can be printed clear or tinted lenses (`lens_*.step`), bought Ø3 mm acrylic rod, or 3 mm press-fit light pipes (Bivar PLP or VCC LPCR families; check their hole size).
- **White inlays.** `case/README.md` gives four methods:
  1. multi-material FDM inlay (Bambu AMS / Prusa MMU; print services rarely offer it)
  2. engraved and paint-filled (any service, then a manual wipe)
  3. full-colour resin from `case.3mf` (e.g. JLC3DP; confirm they keep body colours)
  4. pad or UV printing on a plain lid (`INLAY = 0` + `artwork.svg`)
  For a hands-off order, (3) is the closest.
- **Assembler.** The BOM is built on LCSC numbers, so JLCPCB PCBA is the lowest-friction path. PCBWay turnkey sources by MPN (Digi-Key/Mouser), which helps with the MX switches and the out-of-stock parts, and PCBWay also does 3D printing. Compare both:
  - THT assembly of SW1–SW6 and J2–J6
  - MX switch sourcing
  - J1/D4/U17/U25
  - which BOM/CPL format each wants (re-export in it)
- **Decisions to get from the user:**
  - case style (Studio / Slab / Float)
  - quantity: they suggested 1 + a backup
  - key switch model
  - case material and lettering method
  - keycap route: custom dye-sub PBT shop, or JLC3DP/PCBWay resin
  - who installs the inserts
- **"Buy Now".**
  - No single checkout spans the board maker, a print service and Amazon.
  - Realistic plan: in each vendor (user logged in), build the order or cart ready to pay. Then make one page listing every cart with its link, quantity and quoted total.
  - The user confirms and pays each one.

## Where the files live

- The project is in a folder the app made for the original session. Deleting that session also deletes the folder.
- That session's transcript has the full detail, if needed.

---

## Manufacturing progress (2026-12-03, continued)

Picked up from "The new request: manufacturing (not started)" above. Status now:

### BOM finalized
- U25 (reset supervisor) now has an LCSC number: **LM809M3-2.93/NOPB, C414611** (198 in LCSC's own stock). Written into `tools/design.py`, schematic regenerated, fab re-exported.
- J1 (USB-C), D4 (blue LED), U17 (74HC148) all show 0 in LCSC's own warehouse, but **all three are actually available** through LCSC's partner-supplier ("Other Suppliers") listings for the same part number, with only a few extra days' lead time (irrelevant next to PCBA lead times). Notes in `tools/design.py` updated accordingly — these are not real blockers.
- The six MX switches (SW1–SW6) remain the one genuine sourcing gap: not on LCSC at all. This is the key reason PCBWay (not JLCPCB) is the lead candidate — see below.
- Re-exported: `out/usb_switch-gerbers.zip`, `out/usb_switch_bom.csv`, `out/usb_switch-pos.csv`, `out/usb_switch.step`. Full `sh tools/check_all.sh` rerun: still 0 FAIL.

### Real quotes obtained (browser-automated, Chrome via `mcp__claude-in-chrome__*` — the built-in browser has no file-upload capability, which is why Chrome was used for every step needing an upload)

**JLCPCB** (bare board only — instant quote, no account needed):
- Uploaded the real Gerbers; auto-rendered correctly (4-layer, 66×140mm, silkscreen visible, matches our board).
- **$30.70 web price / $28.70 desktop-app price for qty 5**, 4-layer FR-4, 3–4 day build.
- Getting a PCBA (assembly) quote requires signing in — blocked there for the user to do themselves at https://jlcpcb.com (Services → PCB Assembly, or re-upload at cart.jlcpcb.com/quote).
- They are running a "PCBA coupons up to $300 + 4 free parts" promo as of this date — worth checking before ordering.

**PCBWay** (assembly service — confirms the "no soldering" path is real):
- Their assembly form offers 3 modes: **Turnkey** (they source everything), **Kitted/Consigned** (you supply all parts), and **Combo** ("you supply some parts, we do the rest"). **Combo is the answer to "fully populated, no soldering"**: PCBWay sources everything via their LCSC/distributor turnkey for the SMD/THT parts they can get, and we consign just the 6 MX switches (buy them yourself, ship to PCBWay with the order).
- Configured: Combo, Single pieces, Top side only (our board has parts on top only), qty 2 (1 + backup, per your earlier "I really only need one, maybe a backup"), accept Chinese alternates = Yes, 35 unique parts / 91 SMD / 11 through-hole (counted from the final BOM).
- **Assembly labor only: $88 for 2 boards ($44/ea)** — this excludes the bare PCB and the real component cost, which only firm up after Gerbers/BOM are uploaded and reviewed (no instant all-in price for PCBA, this is normal).
- Getting the exact total requires clicking through PCBWay's content-policy agreement to submit the file upload for review — **that click was blocked by a safety check in this session** (agreeing to terms needs your explicit go-ahead), so it's left for you: go to pcbway.com → PCB Assembly → fill in the same settings above → upload `out/usb_switch-gerbers.zip` + `out/usb_switch_bom.csv` + `out/usb_switch-pos.csv` → agree → submit, and PCBWay will come back with a firm quote.

**PCBWay 3D printing (case, SLA resin)** — real per-part instant prices from our actual files:
- `lid.step`: **$5.16** (144.60 × 74.50 × 17.10 mm, confirmed to match our Studio-style lid)
- `inlay.step`: **$4.98**
- `base.step`: came back "RFQ" (their auto-render failed on it, probably the standoff/countersink geometry) — needs manual quote, likely similar (~$5–8)
- So: **roughly $15–20 total** for the three case-shell parts in Standard White resin (UTR 8360), SLA process, qty 1. Material color is selectable (black/dark grey available) and doesn't change pricing much, though I didn't re-run per-color pricing.
- Confirms method 3 from `case/README.md` (SLA print engraved, paint-filled) or the glue-in two-part method (below) both work fine here.

**JLC3DP (case/keycaps, full-color claim corrected)**:
- **Important correction to `case/README.md`'s "Full-colour resin printing (e.g. JLC3DP)" note**: JLC3DP's self-service instant-quote tool does **not** support per-body color from a 3MF. Uploading `keycaps.3mf` (all 6 caps + 6 legends) rendered fine and showed a colorful thumbnail, but it only ever prices/prints as **one single selected material color** for the whole file (there is no "full color"/multi-material process offered in their `3D Technology` list: SLA, MJF, SLM, FDM, SLS, WJP, BJ — single color each). Don't rely on sending them the combined 3MF expecting per-cap colors.
- **The fix, already supported by our existing files**: each keycap body and its legend insert are already separate files designed to glue together (same two-part approach as the case lid + inlay). Print each `keycap_<name>.step` in its cap color and each `keycap_<name>_legend.step` in white, then glue the legend into its pocket — exactly like the case lid/inlay.
- Per-part instant pricing confirmed from real files: **$0.32 per keycap body** (SLA, 9600 Resin). This is much cheaper than PCBWay's ~$5/part minimum, so route keycaps through JLC3DP as 12 individual single-color parts, not through PCBWay.
- The two legend files I tried (`keycap_CO1_legend.step`, `keycap_SO_legend.step`) came back "Assembly detected. Please split it before placing your order" — **this is a JLC3DP tool quirk, not a defect in our files.** Each legend is a compound of separate letter/digit solids (e.g. "C", "O", "1" don't physically touch each other) — this is correct and expected for inlaid lettering, and PCBWay's quote tool accepted an equivalent multi-body file (our `inlay.step`, which is the whole lid's lettering, also multi-letter) without complaint. At JLC3DP, use their own "Split Assembly Online" button per legend file to get an instant price, or expect a short manual-quote delay.
- Rough estimate for all 12 keycap pieces at JLC3DP: likely **$3–6 total** in SLA resin, standard build time, once legends are split or manually quoted.

### Hardware — real current listings found on Amazon (not purchased; nothing added to cart)
- **M3×3×4mm brass heat-set inserts** (3mm long, 4mm OD — exactly our spec): **$5.69 for 100pcs**. We need 4.
- **M3×10mm flat-head hex-socket countersunk screws, black oxide**: **$8.99 for 160pcs**. We need 4.
- **3M SJ5302 Bumpon** (the exact part number specified): **$9.99 for a 96-count blister pack**. We need 4.
- **Ø3mm clear acrylic rod** (for the light pipes, as an alternative to the printed `lens_*.step` parts): search hit Amazon's bot-check ("I am human" checkbox) — **not completed, per the standing rule against solving CAPTCHAs/bot-detection.** Search `amazon.com` for "3mm clear acrylic rod" yourself, or ask again later in a fresh browsing session.
- MX switches: not re-shopped this session. Standing suggestions from earlier (tactile: Boba U4T / Holy Panda style; linear: Gateron Yellow / Cherry Red; clicky: Box Jade) still apply. **You haven't picked one yet** — needed before the PCBWay Combo order can be placed, since you'd buy and ship these to PCBWay yourself.

### What's still open / needs you
1. **Pick a switch.** Buy 6 (+ a couple spares) once chosen; these get shipped to PCBWay for the Combo assembly.
2. **Finish the PCBWay PCBA quote**: sign in (or go as guest, if offered), re-upload the same 3 files, agree to their content policy, submit — they'll come back with a firm price including parts + bare board + assembly.
3. **Finish the JLCPCB PCBA quote** if you want to compare: sign in at jlcpcb.com, go to PCB Assembly, upload the same files.
4. **Case**: decide SLA white-resin-plus-paint vs. the two-color glue-in (lid/base in one color, inlay in white) — get the firm PCBWay RFQ for `base.step`, and optionally re-quote in black resin.
5. **Keycaps**: submit the 12 individual keycap/legend STEP files to JLC3DP (splitting the two "assembly detected" legends via their own tool), sign in, submit.
6. **Amazon**: add the 4 exact-match items above to a cart yourself (I didn't add anything to cart — no account was used); finish the acrylic-rod search if you want printed light pipes replaced with rod.
7. Once all of the above have real totals, I can assemble a single page listing every cart/quote link and its total, so you have one place to review before paying each vendor.

No purchase has been made anywhere. No account was created. Nothing was added to any cart.
