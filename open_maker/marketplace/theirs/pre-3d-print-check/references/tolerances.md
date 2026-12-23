# FDM tolerances and design limits

Defaults for evaluating joints and printability. Distilled from a literature and community review (manufacturer and print-service guides, slicer documentation, material datasheets, a few academic studies, community test prints). Treat them as starting points: a user's own calibrated values always replace them.

**Baseline conditions:** 0.4 mm nozzle · 0.2 mm layers · calibrated desktop printer (Bambu Lab / Prusa class) · hole axis vertical (perpendicular to the bed) · slicer XY hole/contour compensation = 0 · elephant-foot compensation on (factory profiles) · PLA.

**Convention:** **PS** = clearance per side (radial) · **DIA** = diametral clearance (= 2 × PS). Negative = interference.

**Confidence:** ●●● high (several agreeing sources, standard or datasheet) · ●●○ medium (one solid source or agreeing vendor guides) · ●○○ low (anecdotal, snippet-only, or researchers' inference without measured data) → recommend a test coupon before relying on it.

## Contents
0. Rules that prevent the worst mistakes
1. Clearance by joint type
2. Hardware
3. Snap-fits and flexures
4. Printability (design-level)
5. Global adjustments
6. Known gaps

---

## 0. Rules that prevent the worst mistakes

1. **Always state PS or DIA.** Many guides quote "0.5 mm" without saying which (Protolabs Network/Hubs, Formlabs, Xometry, Stratasys). Read as DIA it equals 0.25 PS, which matches desktop-printer guidance; read as PS it is very loose. Treat it as a safe ceiling for unknown printers, not a target.
2. **Don't double-count corrections.** The windows in section 1 are CAD values that already absorb the typical undersize of medium holes (~5–25 mm). Add an extra size correction only for vertical holes under 3 mm.
3. **Subtract slicer compensation:** effective DIA = designed DIA + 2·(hole compensation) − 2·(contour compensation of the mating pin). Slicers enter these per side.
4. **Calibration beats tables.** One study reached ISO H9/h9 fits (≈0.03 mm PS) in PLA after careful calibration; the usual 0.1–0.3 mm PS mostly pays for flow error, elephant foot and seams, not machine limits.

---

## 1. Clearance by joint type (PLA, per side)

| Joint | Clearance PS (mm) | Conf. |
|---|---|---|
| Press fit (rigid pin, static) | −0.05 to 0.00 | ●●○ |
| Snug / locating | 0.10 – 0.15 | ●●○ |
| Removable (friction) | 0.15 – 0.20 | ●●○ |
| Sliding (rail, dovetail) | 0.20 – 0.30 | ●●○ |
| Slot-and-tab / tongue-and-groove | 0.20 – 0.25 | ●○○ |
| Rotating (pin inserted after printing) | 0.15 – 0.25 | ●●○ |
| Free movement | ≥ 0.20 | ●●○ |
| Lid with snap around a box rim | 0.20 – 0.25 | ●●○ |
| Drop-in lid / tray, no latch | 0.30 – 0.50 | ●●○ |
| Snap-fit engagement face (hook vs catch) | 0.10 – 0.20 (sides ≥ 0.30) | ●●○ |
| Print-in-place hinge (XY) | 0.30 (range 0.25–0.40) · ERROR if < 0.20 | ●●● |
| Print-in-place ball joint | 0.35 – 0.50 | ●●○ |
| Print-in-place chain / linked parts | 0.30 – 0.40 | ●●○ |
| Print-in-place gap in Z | ≥ 2 layers (0.4 mm at 0.2 layers) · ERROR if < 1 layer; +0.10 under an overhang | ●●○ |
| Printed thread ≥ M10 | 0.20 – 0.40 | ●○○ |
| Unknown printer / print service | 0.25 – 0.50 (safe ceiling) | ●●○ |

**Any designed gap under 0.10 mm** can be closed by the slicer (gap-closing radius) → ERROR unless it is meant to be a press fit.

### Material adjustments (add to the PLA window)

| | PETG | TPU 95A |
|---|---|---|
| Clearance fits | **+0.05 PS** (warn up to +0.10) | **+0.10 to +0.15 PS** |
| Print-in-place hinge, standard | 0.25 – 0.35 PS | ≥ 0.50 PS ●○○ |
| Minimum print-in-place gap (ERROR below) | 0.25 PS | 0.40 PS ●○○ |
| Printed threads | up to ~0.5 (oozes, sticks) ●○○ | — |
| Rigid press fit | same as PLA | not suitable for precision press fits; the soft part tolerates interference (coupon) ●○○ |

### Hole behaviour (for interpretation)

| Factor | Typical effect | Conf. |
|---|---|---|
| Vertical hole Ø ≤ 2 mm | prints much smaller; add +0.3 to +0.5 DIA, or drill after printing | ●○○ |
| Vertical hole Ø 2–3 mm | add +0.15 to +0.25 DIA | ●○○ |
| Horizontal hole, no teardrop | vertical dimension 0.1–0.4 mm smaller than width (oval) | ●●○ |
| Elephant foot (uncompensated) | first layer 0.1–0.3 mm wider per side | ●●○ |
| Flow error 3 % | ≈ 0.05 mm per face | ●○○ |
| Z dimensions | snap to layer multiples (up to 1 layer) | ●●● |
| STL faceting | DIA loss ≈ d·(1 − cos(π/n)); flag if > 0.02 mm | ●●● |

---

## 2. Hardware (CAD hole diameters, vertical hole, PLA unless stated)

### Screws

| Item | Value (mm) | Conf. |
|---|---|---|
| Clearance hole, ISO 273 close / normal / loose — M3 | 3.2 / 3.4 / 3.6 | ●●● |
| — M4 | 4.3 / 4.5 / 4.8 | ●●● |
| — M2 · M2.5 · M5 · M6 | 2.2/2.4/2.6 · 2.7/2.9/3.1 · 5.3/5.5/5.8 · 6.4/6.6/7.0 | ●●○ |
| Recommended printed clearance hole | ISO normal + 0.1–0.2 (e.g., M3 3.4–3.5, M4 4.5–4.6) | ●●○ |
| Counterbore for socket head M2 / M2.5 / M3 / M4 | Ø 4.4 / 5.4 / 6.5 / 8.25 (M3 ISO 4762 head max Ø5.5 × 3) | ●●○ |
| Machine screw into plastic, PLA, **vertical** hole | M2 1.84 · M2.5 2.30 · M3 2.72 · M4 3.55 | ●●○ |
| — PLA, **horizontal** hole | M2 2.10 · M2.5 2.50 · M3 2.90 · M4 3.75 | ●●○ |
| — PETG HF, vertical / horizontal | M3 2.60 / 2.90 · M4 3.40 / 3.75 | ●●○ |
| Pilot outside 0.8·d – 0.95·d | WARNING: below cracks the boss, above grips poorly | ●●○ |
| Thread engagement into plastic | ≥ ~2·d | ●○○ |
| Wall around a screw-into-plastic hole | ≥ 1.2–1.6 mm (3–4 lines), solid perimeters | ●○○ |
| Printed threads | practical from ~M6–M8 with 0.4 nozzle; smaller → insert, tap, or self-tapping screw | ●○○ |

### Heat-set inserts (common "CNC Kitchen / Ruthex" type; depends on the insert model)

| Size | Insert length × OD | Hole Ø | Conf. |
|---|---|---|---|
| M2 | 3.0 × 3.6 | 3.2 | ●●○ |
| M3 | 5.7 × 4.6 | 4.0 (4.2 tested well) | ●●○ |
| M4 | 8.1 × 6.3 | 5.7 | ●●○ |
| M5 | 9.5 × 7.1 | 6.5 | ●●○ |

Hole depth = insert length + 1 mm · wall around the insert ≥ 1.6 mm (M3) · install at print temperature + 10–20 °C. Other insert families (tapered, "Voron" short M3) need different holes — ask which insert.

### Nuts, bearings, magnets, pins

| Item | Value | Conf. |
|---|---|---|
| Hex nut ISO 4032 across flats / height — M2, M2.5, M3, M4, M5, M6 | 4.0/1.6 · 5.0/2.0 · 5.5/2.4 · 7.0/3.2 · 8.0/4.7 · 10.0/5.2 | ●●● |
| Captive nut pocket | across flats + 0.2–0.3 · depth = nut height + 1 layer (0.2–0.4) | ●●○ |
| Bearing seat, **hand press** (bore printed vertical) | **measured OD + 0.15–0.30 DIA** (608: community 22.1–22.3; field test: 625 with measured OD 15.95 held well at Ø16.2 = +0.25 on a calibrated Bambu X1-C, PLA; +0.45 was loose) | ●●○ |
| Bearing seat, **heavy press** (vise/tool, long bore) | measured OD + 0.00–0.10 DIA (e.g. Prusa MK3 X-ends: LM8UU Ø15 in a Ø15.05 bore, PETG). In PLA, brittle — risk of cracking thin walls | ●●○ |
| Bearing seat, slip / removable | measured OD + 0.35–0.45 DIA | ●○○ |
| Magnet pocket | **measured** Ø + 0.2 (PLA) / + 0.3 (PETG) · depth = thickness + 0.05 | ●●○ |
| Metal pin / rod 3–8 mm | Ø + 0.1–0.2 DIA press · Ø + 0.3–0.4 DIA free rotation | ●○○ |
| Crush ribs | bore OD + 0.3–0.4 DIA · 3–6 ribs 0.4–0.8 wide · 0.2–0.35 PS intrusion | ●○○ |

Nominal sizes of magnets, bearings and screw heads often differ from the real part (an "8 mm" magnet measured 8.3). Use measured sizes when the user has them.

**TPU:** inserts and self-tapping screws are unreliable; for magnets or bearings in TPU, −0.1 to −0.3 DIA interference is a guess (●○○) → coupon.

---

## 3. Snap-fits and flexures

**Strain check (cantilever):** ε = h·y / (K·L²) — L beam length, h root thickness, y undercut (deflection), K = 0.67 constant section, 1.09 thickness tapered to h/2 at the tip (≈0.86 width tapered to b/4).
Deflection force P = (b·h²/6)·E·ε / L · mating force W = P·(µ + tan α) / (1 − µ·tan α), µ ≈ 0.5–0.6 (●○○).

| Rule | Value | Conf. |
|---|---|---|
| Allowable strain PLA, single / repeated assembly (in XY) | 2.0 % / 1.2 % | ●○○ |
| Allowable strain PETG, single / repeated | 3.0 % / 1.8 % | ●○○ |
| Arm bending across layers (long axis within ~30° of Z) | allowable × 0.5 | ●●○ |
| TPU 95A | strain not limiting; check retention force is enough | ●○○ |
| Fibre-filled (CF/GF) | lower the allowable strain (PETG-CF elongation in Z ≈ 4.7 %) | ●●○ |
| Root fillet | R ≥ 0.5·h (optimum ≈ 0.6·h), never < 0.4 mm | ●●● |
| Hook width | ≥ 5 mm | ●●○ |
| Arm thickness | ≥ 1.2 mm PLA · ≥ 0.8–1.0 mm PETG · ≥ 3 extrusion lines | ●●○ |
| Slenderness L/h | ≥ ~5 | ●○○ |
| Entry / return angle | ~30° / 90° permanent, ≤ 45° releasable | ●●○ |
| Residual preload once latched | should be zero; WARN in PLA (loses 11–14 % stress in 500 s under constant strain) | ●●○ |
| Service temperature, PLA flexures | WARN > 40 °C, not suitable > 50 °C (HDT ≈ 54 °C) | ●●○ |
| Living hinge, cycles to failure | PLA ≈ 160 (prototype only) · PETG ≈ 860 · TPU > 2 million | ●●○ |
| Living hinge geometry | 0.4–0.6 mm thick, ≥ 2 layers, width built along Z | ●●○ |

Worked example: PLA arm, constant section, L = 15, h = 1.6, ε = 2 % → y = 0.67·0.02·225/1.6 ≈ 1.9 mm (≈ 3.1 mm if tapered to h/2).

---

## 4. Printability (design-level only)

Supports, walls/infill, brim and overhang previews are the slicer's job. These thresholds cover what needs a CAD change or that the slicer gets wrong silently.

| Check | ERROR | WARNING | Conf. |
|---|---|---|---|
| Mesh | open edges, non-manifold edges, inverted normals, self-intersections, degenerate faces | more bodies than declared | ●●● |
| Bed fit | doesn't fit in any orientation | < 5 mm margin to the bed edge (heuristic) | ●●● / ●○○ |
| Wall, PLA/PETG | < 0.8 mm (~2 lines) | 0.8–1.0 mm | ●●● |
| Wall, TPU | < 0.6 mm | < 0.8 mm | ●○○ |
| Minimum feature | < 1 mm | — | ●●○ |
| Pin | Ø < 1 mm | 1–3 mm; < 5 mm along Z and load-bearing | ●●○ |
| Hole | Ø < 1 mm | functional vertical hole < 3 mm: compensate or drill | ●●○ |
| Horizontal hole Ø ≥ 5 mm without teardrop | — | suggest teardrop, roof ~45° (100–120° apex) | ●●○ |
| Embossed / engraved text | stroke < 0.8 / < 1.0 mm, height/depth < 0.5 mm | — | ●●○ |
| Joint surface needing support | — | any downward joint surface beyond ~45° from vertical | ●●● |
| Load-bearing feature along Z, < 5 mm | — | interlayer strength ≈ 60–67 % of in-plane (≈ 33 % if printed cold) → lie it flat, fillet, metal pin, or 100 % infill / more walls | ●●○ |
| STL faceting on a functional hole | — | DIA loss > 0.02 mm | ●●● |

---

## 5. Global adjustments

| Condition | Adjustment | Conf. |
|---|---|---|
| Older / uncalibrated printer | clearances × 1.5–2 | ●●○ |
| Unknown printer or print service | 0.25–0.50 PS | ●●○ |
| Nozzle 0.2 / 0.6 / 0.8 | × 0.6–0.75 / × 1.4–1.5 / × 1.8–2 (no measured data) | ●○○ |
| Linear shrinkage PLA / PETG / TPU | 0.46 % / 0.85 % / 1.19 % (matters on large parts) | ●●○ |
| Exterior XY accuracy, calibrated | ± 0.1 mm (± 0.2 unknown) | ●●○ |

### Material reference (Bambu Lab datasheets, printed specimens, XY / Z)

| | PLA | PETG | TPU 95A |
|---|---|---|---|
| Young's modulus (MPa) | 2580 / 2060 | 1460 / 1120 | 9.2 / 7.8 |
| Elongation at break | 12.2 % / 7.5 % | 11.2 % / 5.7 % | > 700 % |
| HDT at 1.8 MPa | 54 °C | 65 °C | — |
| Notes | stiff, brittle, creeps under sustained load | tougher (2–3× impact), less wear, oozes/strings | very flexible, gaps tend to fuse, supports hard to remove |

---

## 6. Known gaps

No controlled study compares PLA, PETG and TPU on the same joints; TPU press fits and print-in-place lack data; nozzles other than 0.4 mm lack measured data; printed threads, crush ribs for FDM, long-term press-fit retention and measured snap-fit strain limits are unverified. In all these cases, recommend a variant-plate coupon: cut out only the joint (+3–5 mm wall), keep the production orientation and settings, sweep 0.00 / 0.05 / 0.10 / 0.15 / 0.20 / 0.30 / 0.40 mm PS (TPU 0.2–0.6), mark variants with embossed dots, and read the result functionally (press · held · sliding · free · fused) with the real part, not just calipers.

---

**Main sources:** QIDI Tech and Sovol design guides (2025–2026); UAL Creative Computing Institute and University of Florida Libraries Makerspace clearance guides; Protolabs Network (Hubs), Formlabs, Xometry, Stratasys FDM design guides; Bambu Lab forum (screw-into-plastic table, hole measurements) and Bambu Lab technical datasheets; Prusa and OrcaSlicer documentation; Grgić et al., *Processes* 2023 (FDM ISO fits); MDPI *Polymers* 2024 (shrinkage); Bayer/Covestro snap-fit design guide; Bertocco et al., *Materials* 2022 (PLA stress relaxation); Balderrama-Armendariz et al. 2016 (living hinges); CNC Kitchen layer-adhesion tests; ISO 273, ISO 4032.
