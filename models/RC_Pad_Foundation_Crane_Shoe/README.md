# RC_Pad_Foundation_Crane_Shoe

**Purpose:** Concrete stresses in a 600 mm reinforced-concrete crane pad (18.9 m x 13.1 m) under a crawler crane shoe at 150 kPa, and the soil pressure and settlement checked against the 100 kPa allowable soil bearing pressure.

**Building System:** Reinforced-concrete mat foundation (crane pad), 18.9 m x 13.1 m x 600 mm thick, bearing on soil with a 100 kPa allowable bearing pressure. One crawler crane shoe (11.7 m x 1.3 m) sits at the centre of the pad with its long side along the 18.9 m side, applying 150 kPa on its footprint.

**Model Description:** Linear elastic 3D plate model. The pad is ASDShellQ4 shell elements on a 0.5 m mesh (38 x 27 cells). The soil is a Winkler bed: one vertical spring per node to a fixed ground node, with stiffness ks times the node's tributary area. ks = 1.26 MN/m³ is calibrated so that a uniformly loaded flexible pad of the same size settles by the elastic half-space centre settlement (Bowles) for E_s = 20 MPa and nu_s = 0.3. Loads: self-weight of the pad (24 kN/m³) and the shoe pressure on its footprint, lumped to nodes by tributary area. The analysis is one linear static step. Outputs go to `output/` (git-ignored): an opstool ODB, V1–V5 HTML checkpoints, CSV tables, a contour plot and `validation.txt`.

| Field | Value |
|-------|-------|
| Dimensions | 3D |
| Material | RC, uncracked elastic plate (f'c 30 MPa assumed, E_c 25 742 MPa, nu 0.2); soil as Winkler springs (E_s 20 MPa assumed, nu_s 0.3) |
| Lateral System | NA (foundation under gravity loads) |
| Lateral Loading | Static gravity: pad self-weight and crane-shoe pressure |
| Earthquake Records | NA |
| Design Year | NA |
| File Format | .py |
| OpenSees Version | openseespy 3.8.0 with opstool 1.0.26 |
| Units | N, mm, MPa |

**Assumptions (not given in the brief; change them in the PARAMETERS section if known):**
- Soil: E_s = 20 MPa and nu_s = 0.3. The brief gives only the 100 kPa bearing capacity. Settlement depends strongly on E_s (see Results).
- Concrete: f'c = 30 MPa (E_c = 4700 sqrt(f'c)), nu = 0.2, bottom cover 75 mm, 20 mm bars, so d = 515 mm. No reinforcement is designed here.
- Shoe: centred on the pad, 11.7 m side along x (the 18.9 m side). The rotated case is in the sensitivity table.
- "Surcharge 150 kPa for now" is read as the shoe pressure on the shoe footprint only. The other reading, 150 kPa over the whole pad, is in the sensitivity table.
- Results are unfactored elastic service values: no load factors and no crane dynamic or impact allowance.

**Results (base case: E_s = 20 MPa, shoe 150 kPa on its footprint):**

| Quantity | Value | Comparison |
|---|---|---|
| Settlement, maximum (under the shoe centre) | 22.8 mm | includes 11.5 mm from the pad's own weight |
| Settlement, minimum (pad corner) | 13.6 mm | differential about 9.2 mm across the pad |
| Soil pressure, maximum (under the shoe) | 28.7 kPa | within 100 kPa |
| Soil pressure, average under the shoe footprint | 27.2 kPa | |
| Soil pressure, average over the pad | 23.6 kPa | total load 5 847 kN on 247.6 m² |
| Flexural stress, maximum (6M/h², tension on the bottom face under the shoe) | 3.69 MPa | cracking f_r = 3.40 MPa: exceeded |
| Bending moment under the shoe | 222 kN·m/m | cracking moment 204 kN·m/m |
| One-way shear, maximum (at the shoe end, d = 515 mm) | 0.155 MPa | v_c = 0.93 MPa: within |

**Sensitivity (`output/results_summary.csv`):**

| Case | Settlement max (mm) | Soil max (kPa) | Flexural max (MPa) | One-way shear max (MPa) |
|---|---|---|---|---|
| Base: E_s 20 MPa, shoe 11.7 m along x | 22.8 | 28.7 | 3.69 | 0.155 |
| E_s 10 MPa | 42.2 | 26.5 | 3.87 | 0.163 |
| E_s 40 MPa | 12.6 | 31.8 | 3.41 | 0.151 |
| Shoe rotated, 11.7 m along y | 23.6 | 29.7 | 4.60 | 0.164 |
| 150 kPa over the whole pad (alternative reading) | 130.8 | 164.4 (exceeds 100 kPa) | 0.00 (uniform load) | 0.00 |
| Mesh 0.25 m (76 x 54 cells) | 22.8 | 28.7 | 3.72 | 0.172 |

**Validation (`output/validation.txt`):** all pass/fail checks pass.
- Equilibrium: support reactions and spring forces equal the applied 5 847 kN to 6e-11.
- Patch test: self-weight alone gives the uniform settlement gamma·H/ks = 11.45 mm (relative deviation 9e-11).
- Symmetry about both centre lines: relative asymmetry 1e-10.
- Mesh convergence, 0.5 m vs 0.25 m cells: settlement 0.1 %, flexural stress 0.8 %, one-way shear 9.9 % (tolerances 5 %, 15 %, 15 %).
- Reference checks (reported, not pass/fail): a flexible half-space with no pad stiffness gives 33.4 mm at the shoe centre (shoe 22.0 mm plus self-weight 11.5 mm). The model gives less because the pad spreads the shoe load. A 1.3 m wide infinite strip on the same springs (Hetényi) gives 4.58 MPa; the 2D model gives 3.69 MPa, lower as expected for a finite shoe.

**References:**
- ACI 318 (current edition): E_c = 4700 sqrt(f'c), modulus of rupture 0.62 sqrt(f'c), simplified one-way shear strength 0.17 sqrt(f'c).
- Bowles, J. E., *Foundation Analysis and Design*: settlement at the centre of a flexible rectangle, and the subgrade modulus derived from it.
- Timoshenko, S. P. and Goodier, J. N., *Theory of Elasticity*: settlement of a uniformly loaded rectangle.
- Hetényi, M., *Beams on Elastic Foundation* (1946): beam-on-foundation cross-check.

**Suggested Citation:** NA (original model built for this repository; no published source).

**Notes:**
- The Winkler springs act independently, so soil shear interaction is ignored. The settlement is an estimate, and E_s is the main uncertainty (12.6 to 42.2 mm for 40 to 10 MPa). A site-specific E_s, or a plate-on-half-space analysis, would firm this up.
- The elastic flexural stress (3.69 MPa) exceeds the cracking strength (3.40 MPa) under the shoe. The concrete cracks there, so bottom reinforcement is required. As an indication only, the unfactored moment (222 kN·m/m) needs about 960 mm²/m of bottom steel at f_y 500 MPa and lever arm 0.9d, or about 1,100 mm²/m if the steel is stressed to 0.87 f_y. This is not a design, and the model has no reinforcement.
- The orientation matters: rotating the shoe raises the flexural stress by about 25 %. Check the crane's most unfavourable positions and orientations.
- The 100 kPa limit applies to the soil under the pad. The shoe bears on the concrete pad, not on soil.
- Element choice: in this OpenSeesPy build, ShellMITC4, ShellDKGQ and ShellNLDKGQ return zero stress resultants. ASDShellQ4 gives the correct tip deflection (within 1.2 %) and usable resultants. Solid bricks were too stiff in bending (stdBrick 24 %, bbarBrick 21 %), and bbarBrick returned zero stresses.
- The solve is one linear step, so the manual `ops.analyze` loop is the AGENT.md §3c/§10 exception. SmartAnalyze is not used, so `analysis.close()` does not apply.
- Approval: approved by the user on 2026-12-03, for this model only. The solve is the exception to audit item 22 for this model: a manual LoadControl and Linear `ops.analyze` loop with `odb.fetch_response_step()` (AGENT.md §3c and §10), one step (N_STEPS = 1). Recorded here, in the catalogue entry and in LESSONS 143.
- Run from the repository root: `PYTHONUTF8=1 .venv/Scripts/python.exe models/RC_Pad_Foundation_Crane_Shoe/model.py`.
