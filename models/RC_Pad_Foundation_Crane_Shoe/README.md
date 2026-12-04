# RC_Pad_Foundation_Crane_Shoe

**Purpose:** Linear elastic check of a 650 mm reinforced-concrete crawler crane foundation (19.04 m x 13.33 m slab with a 5.75 m x 1.5 m counterweight block), taken from the design report DOC-P103-DES-CF-0290-RD. It gives soil pressure, settlement, slab moments and one-way shear for the report's SLS and ULS cases on a subgrade of ks = 10 MN/m³, set beside the report's SAFE results.

**Building System:** Reinforced-concrete crane foundation slab, 19.04 m x 13.33 m x 650 mm, with a 5.75 m x 1.5 m counterweight block on its south edge (from x = 0 to 5.75 m, as set in the model from the report's figures). The 650T crawler crane is represented by two load patches: PA (11.7 m x 2.0 m, 2 m width distribution) and PB (13.5 m x 6.0 m, 6 m width distribution). The slab bears on soil with ks = 40 x SF x qa = 10 MN/m³ (SF 2.5, qa 100 kPa).

**Model Description:** Linear elastic 3D plate model. The slab and counterweight block are ASDShellQ4 shells on a 0.5 m mesh, with cell edges at every load patch, steel mat and block edge; a 0.25 m mesh is the convergence check. The soil is a Winkler bed: one vertical linear spring per node to a fixed ground node, with stiffness ks times the node's tributary area. Loads are self-weight (25 kN/m³ over 0.65 m), the steel-mat self-weight on its footprint, and the track and counterweight patch loads of the report, uniform or linear, lumped to nodes by tributary area. Eight combinations are solved, each as one linear static step; the base case is SLS-8. Outputs go to `output/` (git-ignored): an opstool ODB, V1–V5 HTML checkpoints, CSV tables (`results_summary.csv`, `safe_comparison.csv`, `shear_sensitivity.csv`, `nodes_results.csv`, `elements_results.csv`), a map figure `pad_maps.png` and `validation.txt`.

| Field | Value |
|-------|-------|
| Dimensions | 3D |
| Material | RC, uncracked elastic plate (fck 32 MPa, E_c 31 467 MPa, ν 0.20); soil as linear Winkler springs (ks 10 MN/m³) |
| Lateral System | NA (foundation under gravity loads) |
| Lateral Loading | Static gravity: slab and block self-weight, steel-mat self-weight, 650T crawler crane track and counterweight loads (SLS-3/4/7/8, ULS-3/4/7/8) |
| Earthquake Records | NA |
| Design Year | 2026 (design report DOC-P103-DES-CF-0290-RD) |
| File Format | .py |
| OpenSees Version | openseespy 3.8.0 with opstool 1.0.26 |
| Units | N, mm, MPa |

**Assumptions (report values where stated; the rest are assumptions, set in the PARAMETERS section of `model.py`):**
- Slab 19.04 m x 13.33 m x 650 mm (report Table 1.2, PDF 46). Counterweight block 5.75 m x 1.5 m on the south edge, 650 mm thick (assumed). Patch and block positions are as set in the model from the report's figures.
- Track patches (Tables 2.2 and 2.3, PDF 47; Table 2-4, PDF 9): PA with Live-3 uniform 233.2 kPa, or Live-7 linear 224.94 − 27.57 x kPa; PB with Live-4 uniform 67.4 kPa, or Live-8 linear 66.31 − 7.07 x kPa (x in metres from the slab centre). Counterweight block 115.6 kPa uniform with Live-3 and Live-4, or 174.8 − 22.42 x kPa with Live-7 and Live-8. The patch totals reproduce Table 2-4: 545.7 t (uniform) and 494.2 t (non-uniform). Table 2.1 names the patterns 234.01 kPa and 66.04 kPa, but Table 2-4 gives 233.2 and 67.4 kPa; the model uses the Table 2-4 values, which match the totals.
- Steel mats (Table 2-3, PDF 8; Table 2-4, PDF 9; GBP calculation, PDF 23–24): six mats of 2.3 m x 6 m under the crawler, each 6.00 t and 13.8 m², so 36 t in all and a self-weight of 0.43 t/m² (4.3 kPa). The model applies the 4.3 kPa on the mat footprint only: six mats side by side along x under the 6.0 m track band PB (13.8 m against PB's 13.5 m), 82.8 m² and 356 kN. The report does not draw the layout. An earlier version spread the load over the whole slab, which added about 0.73 MN.
- Concrete self-weight 25 kN/m³ (Table 2-3). Concrete fck 32 MPa, E_c 31 467 MPa, ν 0.20 (Table 2-1, PDF 8). Bottom bars H32 at 200 mm, cover 40 mm, d = 594 mm (flexural design table, PDF 74). These bars enter only the EC2 shear resistance; the model has no reinforcement.
- Combinations (Table 2.5, PDF 47; the text of this table is jumbled, so the factors are as read): SLS 1.0 x (dead, steel mat, live); ULS 1.35 x (dead, steel mat) + 1.5 x live.
- Soil: ks = 40 x SF x qa = 10 MN/m³ (Section 4, PDF 11: SF 2.5; Appendix 2, PDF 36–37: the required bearing pressure is above 100 kN/m²; Table 1.3, PDF 46: Soil3 = 10 000 kN/m³, compression only). The model's springs are linear, so they can carry tension (see Notes).
- D-walls: the report says the foundation is supported by the D-wall on two sides (Section 1, PDF 6). The design sections (PDF 74–75) and the slab-to-wall details (for example Detail-1 East, PDF 80) are labelled East and West. The SAFE model includes a 250 mm shell wall section (Wall1, Table 1.2, PDF 46), but the report gives no wall extent, height or stiffness. The base model has no walls. The wall lines are sensitivities with an assumed line stiffness of 10⁶ kN/m per m of edge. A line support under the centre strip is a separate sensitivity (see Central strip support, below).
- Critical section for moments and shear: cells at least 1.0 m from the two re-entrant corners where the counterweight meets the slab (see Notes).
- Tonnes follow the report's convention, 1 t = 10 kN.

**Results (base case SLS-8, 0.5 m mesh):**

| Quantity | Model | Report (SAFE) | Comment |
|---|---|---|---|
| Settlement, maximum | 6.45 mm | not compared | the report's text gives no settlement results |
| Settlement, minimum | 0.33 mm | | |
| Soil pressure, maximum | 64.5 kPa | 29.0 kPa (Appendix 4, PDF 261) | model 2.22 x SAFE |
| Soil pressure, average over slab and block (262.4 m²) | 40.1 kPa | | total 10 514 kN, equal to the soil reaction |

**SLS cases (unfactored):**

| Case | Settlement max (mm) | Soil max (kPa) | SAFE soil max (kPa) | Model / SAFE | Flexural stress at critical section (MPa), f_ctm 3.02 |
|---|---|---|---|---|---|
| SLS-3 | 7.38 | 73.8 | 33.0 | 2.23 | 4.89, cracks |
| SLS-4 | 6.39 | 63.9 | 38.0 | 1.68 | 2.26 |
| SLS-7 | 7.31 | 73.0 | 22.4 | 3.26 | 5.39, cracks |
| SLS-8 | 6.45 | 64.5 | 29.0 | 2.22 | 2.57 |

**ULS cases (factored):**

| Case | Soil max (kPa) | Moment at critical section (kN·m/m) | SAFE M_ED (kN·m/m) | Model / SAFE | One-way shear at critical section (kN/m) | SAFE V_Ed (kN/m) | Model / SAFE |
|---|---|---|---|---|---|---|---|
| ULS-3 | 107.8 | 514.2 | 838 | 0.61 | 474 (0.5 m) / 608 (0.25 m) | 525 | 0.90 / 1.16 |
| ULS-4 | 92.9 | 236.4 | 540 | 0.44 | 467 (0.5 m) | 472 | 0.99 |
| ULS-7 | 106.7 | 567.0 | 408 | 1.39 | 605 (0.5 m) | 410 | 1.48 |
| ULS-8 | 93.9 | 269.7 | 391 | 0.69 | 598 (0.5 m) | 410 | 1.46 |

The unreinforced EC2 shear resistance is 314 kN/m (the report's VRd,c), so every ULS critical shear exceeds it. The report marks these cases "Shear Reinf Required" (PDF 75).

**Sensitivity (SLS-8, `output/results_summary.csv`):**

| Case | Settlement max (mm) | Soil max (kPa) | Soil total (kN) | Wall total (kN) | Soil springs in tension |
|---|---|---|---|---|---|
| Base, no walls | 6.45 | 64.5 | 10 514 | 0 | 0 |
| Walls on N and S edges, 10⁶ kN/m per m | 5.96 | 59.6 | 7 270 | 3 244 | 46 |
| Walls on E and W edges, 10⁶ kN/m per m | 6.55 | 65.5 | 9 636 | 878 | 8 |
| Mesh 0.25 m, no walls | 6.45 | 64.5 | | | |

Wall stiffness scan (SLS-8, 0.5 m mesh, on the corrected steel-mat model; line stiffness in kN/m per m of edge):

The 10⁶ row is the saved run. The 10⁵ and 10⁷ rows come from runs with `K_WALL` in `model.py` set to those values; they are not saved in `output/`.

| Line stiffness (kN/m per m) | E and W: soil max (kPa) | E and W: wall total (kN) | E and W: tension springs | N and S: soil max (kPa) | N and S: wall total (kN) | N and S: tension springs |
|---|---|---|---|---|---|---|
| 10⁵ | 65.4 | 746 | 3 | 60.6 | 2 599 | 6 |
| 10⁶ | 65.5 | 878 | 8 | 59.6 | 3 244 | 46 |
| 10⁷ | 65.5 | 893 | 7 | 59.4 | 3 332 | 47 |

**Central strip support (SLS soil pressure, scratch sensitivity, not in `model.py`):**

The SAFE soil plots (PDF 54–57, printed pages 47–50) show about zero soil pressure along a strip at x −1.2 to 0 m, running the full length of the slab beside the counterweight block. The zero zone holds in SLS-3, where the PA track crosses the strip, and in SLS-8 outside PB, where only the dead loads act (Live-8 is on PB only). The report has a separate "D-wall Centre portion" design section (PDF 76–77) with large top steel, which fits a line support there. The report gives no stiffness for it.

The scratch runs remove the soil springs on the strip's nodes and give them a line stiffness of band_k x ks x tributary area. "Rigid" is band_k = 1000, which is 1.2 x 10⁷ kN/m per m of strip. band_k = 80 (about 10⁶ kN/m per m) gives the same SLS-8 peak, 35.9 against 35.8 kPa. The runs call the functions in `model.py`. The scripts are not in the repository, and the numbers are not saved in `output/`.

| Case | SLS-3 | SLS-4 | SLS-7 | SLS-8 |
|---|---|---|---|---|
| SAFE, East & West side slab (Appendix 4, PDF 261) | 33.0 | 38.0 | 22.4 | 29.0 |
| As built (this model) | 73.8 (2.23) | 63.9 (1.68) | 73.0 (3.26) | 64.5 (2.22) |
| Strip rigid, no edge walls | 37.5 (1.14) | 43.7 (1.15) | 33.1 (1.48) | 35.8 (1.23) |
| Strip rigid, edge walls 10⁴ kN/m per m | 33.9 (1.03) | 34.9 (0.92) | 28.5 (1.27) | 28.9 (1.00) |
| Strip rigid, edge walls 10⁵ kN/m per m | 29.9 (0.91) | 30.5 (0.80) | 24.9 (1.11) | 25.3 (0.87) |
| Strip 80 x ks, edge walls 10⁴ kN/m per m | 36.4 (1.10) | 37.3 (0.98) | 30.7 (1.37) | 31.1 (1.07) |

Whole-slab peak soil pressure in kPa, with the ratio to SAFE in brackets. 0.5 m mesh, linear springs. The ratios are not like for like, because SAFE's values are for the East & West side slab. The side-slab comparison is in the next table.

**Side-slab maxima (kPa), the basis of the report's values.** The report does not state the zone boundary in its text, so three candidate boundaries are used: outside the PB track (x ≤ −6.00 or x ≥ 7.50 m), outside the PA track (x ≤ −5.35 or x ≥ 6.35 m), and the outer 3 m (|x| ≥ 6.5 m). Each cell gives the range over the three. 0.5 m mesh; compression-only springs give the same values.

| Case | SLS-3 | SLS-4 | SLS-7 | SLS-8 |
|---|---|---|---|---|
| SAFE, East & West side slab (Appendix 4, PDF 261) | 33.0 | 38.0 | 22.4 | 29.0 |
| As built | 43–49 | 43–50 | 44–57 | 43–54 |
| Strip rigid, no edge walls | 37–38 | 44 | 33 | 36 |
| Strip rigid, edge walls 10⁴ kN/m per m | 31–34 | 34–35 | 27–28 | 27–29 |
| Strip rigid, edge walls 10⁵ kN/m per m | 22–28 | 22–28 | 21–23 | 21–24 |
| Strip rigid, edge walls 10⁶ kN/m per m | 19–26 | 19–26 | 19–21 | 19–21 |
| Edge walls 10⁶ kN/m per m, no strip | 37–45 | 35–42 | 34–52 | 33–49 |

- With a rigid strip and no edge walls, the SLS-3 peak is just beyond the east end of PA (x 6.7 m, y 1.25 m; PA ends at x 6.35 m), the SLS-4 peak is on the east edge (x 9.5 m, y 1.75 m), and the SLS-7 and SLS-8 peaks are on the west edge (x −9.5 m). SAFE puts its SLS-3, SLS-4 and SLS-8 peaks in the same places. Its SLS-7 peak is on the east edge, so SLS-7 does not match.
- With edge walls at 10⁴ kN/m per m and an 80 x ks strip, the SLS-4, SLS-7 and SLS-8 peaks sit at the south edge where the block meets the slab (x 5.5–5.75 m, y −6.67 m), on both meshes. SAFE's plot is much lower there. Those fits match the size of the peaks but not their place.
- Strip stiffness (SLS-8): no support 76.5 kPa; 10 x ks 39.6 kPa; 80 x ks 35.9 kPa; 1000 x ks 35.8 kPa. Stiffer than 80 x ks changes the peak by 0.1 kPa or less.
- Mesh: at 0.25 m the as-built whole-slab peaks change by 0.3% or less, and the as-built side-slab maxima by 3.7% or less (the outer 3 m most). With the rigid strip (compression-only springs) the whole-slab peaks change by 0.6% or less, and with an 80 x ks strip and edge walls at 10⁴ kN/m per m (linear springs) by 2.4% or less.
- Compression-only springs (SAFE's setting, report page 39): no effect at 0.5 m. No node lifts in the as-built model, and the strip cases are unchanged to 0.01 kPa.
- Soil stiffness alone does not close the gap. For SLS-8, ks x 0.5 gives 57.8 kPa, ks x 2 gives 72.6 kPa, and removing the soil under the block gives 68.9 kPa. In the as-built model, E x 0.5 gives the same soil pressures as ks x 2, because only the slab-to-soil stiffness ratio sets them and the settlements double.
- Load share: with a rigid strip, the strip carries 5 913 kN of the 10 514 kN SLS-8 load (56%), and the soil carries 4 601 kN. SAFE's support reactions were not available to check this.
- Effective surcharge on the side slabs (largest case less 12.35 kPa, against the 30 kPa control): report 25.7 (SLS-4, passes); as built 35 to 45 (fails for every zone choice); rigid strip, no walls, 31.4 (fails, marginal); rigid strip with edge walls at 10⁴ kN/m per m, 22.0 to 22.6 (passes); with walls at 10⁵ or 10⁶ kN/m per m, 7 to 16 (passes); edge walls at 10⁶ kN/m per m with no strip, 24 to 40 (passes only for the outer 3 m definition). The verdict depends on the supports, which the report does not quantify.
- Open: with the rigid strip, no single wall stiffness fits all four side-slab maxima. At 10⁴ kN/m per m, SLS-3, SLS-4 and SLS-8 are within about 10% of the report, but SLS-7 is 1.2 to 1.3 times it. At 10⁵, SLS-7 matches but SLS-4 is 0.6 to 0.75 times it. Mirroring the Live-7 load on PA makes SLS-7 worse: as built the east side rises to 58 kPa and the west falls to 35. With the strip and 10⁶ walls, the modelled direction gives 21 on both sides, close to SAFE's 22.4 east and about 18 west (by eye from the plot), while the mirrored one gives 31 east and 9 west. The load direction as modelled is therefore not the cause. A strip support could go into `model.py` only after its stiffness, and the wall stiffness, are taken from the project's D-wall design, which the report does not give. SAFE's support reactions would settle the split.

Recorded as LESSONS 153–157.

**Shear by distance from the counterweight corners (ULS, `output/shear_sensitivity.csv`, kN/m):**

| Case | Mesh | Global maximum | Beyond 0.6 m | Beyond 1.0 m (used in the comparison) | Beyond 2.0 m |
|---|---|---|---|---|---|
| ULS-3 | 0.5 m | 1 003 | 646 | 474 | 280 |
| ULS-3 | 0.25 m | 1 473 | 841 | 608 | 358 |
| ULS-4 | 0.5 m | 964 | 628 | 467 | 287 |
| ULS-7 | 0.5 m | 1 230 | 797 | 605 | 389 |
| ULS-8 | 0.5 m | 1 197 | 781 | 598 | 394 |

**Validation (`output/validation.txt`): RESULT: SOME CHECKS FAILED (one check).**
- PASS: equilibrium of all eight cases. Reactions and soil plus wall forces equal the applied load to 2e-11 relative or better.
- PASS: patch load totals against Table 2-4. Live-3 545.7 t (report 545.7), Live-7 494.1 t (494.2), Live-4 545.9 t (545.7), Live-8 494.2 t (494.2).
- PASS: steel-mat load, 356 kN against 360 kN (six 6.00 t mats), 1.1 % apart.
- PASS: patch test. Self-weight alone gives the uniform settlement γH/ks = 1.625 mm (relative deviation 4e-11).
- PASS: mesh convergence, 0.5 m against 0.25 m cells: settlement 0.1 %, soil pressure 0.1 %, critical flexural stress ULS-3 1.9 % (tolerances 5 %, 15 %, 15 %).
- FAIL: mesh convergence, critical one-way shear ULS-3: 22.0 % against 15 % (0.80 against 1.02 MPa, that is 474 against 608 kN/m). The shear is not converged at the counterweight corners (see Notes).

**References:**
- Design report DOC-P103-DES-CF-0290-RD, 650T crawler crane foundation. Page numbers are PDF pages, with the printed footer number in brackets:
  - Section 1, D-wall on two sides: PDF 6 (printed 4).
  - Table 2-1 (concrete) and Table 2-3 (dead loads): PDF 8 (printed 6).
  - Table 2-4 (imposed loads, steel mats): PDF 9 (printed 7).
  - Section 4 (subgrade, ks = 40 SF qa, SF 2.5): PDF 11 (printed 9).
  - Appendix 2 (bearing capacity, required above 100 kN/m²): PDF 36–37 (printed 29–30).
  - Appendix 3: flexural design table PDF 74 (printed 67); shear design table PDF 75 (printed 68).
  - Table 1.2 (slab, Wall1) and Table 1.3 (Soil3, compression only): PDF 46 (printed 39).
  - Tables 2.1 to 2.5 (load patterns, area loads, combinations): PDF 46–47 (printed 39–40).
  - GBP calculation (steel mats, 6.00 t each): PDF 23–24 (printed 21–22).
  - Appendix 4 surcharge summary (soil pressures and effective surcharge): PDF 261 (printed 254).
- Eurocode 2, SS EN 1992-1-1:2008: the f_ctm expression (Table 3.1) and the shear resistance without links (6.2.2).

**Suggested Citation:** NA (original model built for this repository from the design report; no published source).

**Notes:**
- **Soil pressure does not match the report.** The report's soil maxima (Appendix 4) are for the East & West side slab. The model's whole-slab peaks are 1.7 to 3.3 times them, and its side-slab maxima are 1.1 to 2.5 times them (see Central strip support, below). If 29 kPa were the slab maximum, the SLS-8 soil total is at most 7 610 kN (29 kPa over 262.4 m²), so at least 2 903 kN of the 10 514 kN must be carried by something other than the soil springs. Walls on the north and south edges can supply that load (3 244 kN at 10⁶ kN/m per m). They bring the average soil pressure to 27.7 kPa, close to the report's 29 kPa, but the peak stays at 59.6 kPa, about twice the report's, and 46 springs go into tension. Walls on the east and west edges, the more likely position from the report's labels, carry only 878 kN, and the peak stays at 65.5 kPa. The wall scan shows that stiffer walls do not lower the peaks further (10⁵ to 10⁷ kN/m per m: 65.4 to 65.5 kPa east and west; 60.6 to 59.4 kPa north and south). The report's soil pattern therefore differs from this model's. The SAFE plots show about zero soil along a strip at x −1.2 to 0 m, and the report says the slab is supported by the D-wall on two sides (Section 1). Neither support is in the model. Adding both brings three of the four side-slab maxima close to the report, but no single stiffness fits all four (see Central strip support, below). SAFE's compression-only springs were tested and make no difference. Still untested: SAFE slab or spring modifiers, and the load layout or averaging in SAFE. The SAFE support reactions, which were not available, would settle it.
- **Effective surcharge.** The report's convention is soil pressure less 19 kN/m³ x 0.65 m (12.4 kPa), against a 30 kPa control (Section 1, PDF 6; Appendix 4, PDF 261). The SAFE SLS-8 peak gives 16.7 kPa. On the side slabs, where the report gives its surcharge values, the as-built model gives 35 to 45 kPa effective, above the 30 kPa control (see Central strip support, below). The verdict depends on the supports, which the report does not quantify.
- **Shear is singular at the counterweight corners.** The two corners are 270° re-entrant corners of the plate. The one-way shear rises toward them about as r^(−½). The global maximum (ULS-3: 1 003 kN/m on the 0.5 m mesh, 1 473 kN/m on the 0.25 m mesh) is not a design value. The comparison uses the maximum beyond 1.0 m, which is a choice; at 1.0 m the ULS-3 value still changes by 22 % between meshes, so that check fails. For ULS-3 the critical value (474 to 608 kN/m) brackets the report's 525 kN/m. For ULS-7 and ULS-8 it is about 1.5 times the report's 410 kN/m.
- **Moments are element averages.** Each cell's moment is the mean over its four Gauss points, and the larger of |M11| and |M22| is compared. The critical moments are 0.44 to 0.69 times the report's design moments for ULS-3, ULS-4 and ULS-8, and 1.39 times for ULS-7.
- **Cracking.** Elastic flexural stresses under the SLS-3 and SLS-7 track loads (4.89 and 5.39 MPa) exceed f_ctm = 3.02 MPa, so those sections would crack. SLS-4 and SLS-8 (2.26 and 2.57 MPa) do not. The report's bottom bars (H32 at 200, 4 021 mm²/m) are not in the model.
- **Settlement** is not compared, because the report's text gives no settlement results.
- **Element choice:** in this OpenSeesPy build ShellMITC4, ShellDKGQ and ShellNLDKGQ returned zero stress resultants (LESSONS 139). ASDShellQ4 gives the stress resultants used here.
- **Solve:** one linear step per case, so the manual `ops.analyze` loop is the AGENT.md §3c/§10 exception. SmartAnalyze is not used, so `analysis.close()` does not apply.
- Approval: approved by the user on 2026-12-03, for this model only. The solve is the exception to audit item 22 for this model: a manual LoadControl and Linear `ops.analyze` loop with `odb.fetch_response_step()` (AGENT.md §3c and §10), one step (N_STEPS = 1). Recorded here, in the catalogue entry and in LESSONS 143.
- Run from the repository root: `PYTHONUTF8=1 .venv/Scripts/python.exe models/RC_Pad_Foundation_Crane_Shoe/model.py`.
