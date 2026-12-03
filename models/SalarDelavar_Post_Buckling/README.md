# SalarDelavar_Post_Buckling

**Purpose:** Nonlinear static pushover / post-buckling analysis of a 2D reinforced-concrete
frame with initial geometric imperfection (half-sine, ε = 0.1% of column length),
comparing rebar **without** vs **with** strain hardening (Steel01 vs Hysteretic).
Converted to opensy standard (N-mm-MPa, SmartAnalyze, opstool ODB + V1–V4 + §0–14).

**Building System:** 2D 3-DOF RC moment frame; 100 dispBeamColumn elements per column
(500×500 mm, 500 mm height... 3000 mm column) + top beam (500×300 mm, 7000 mm span);
fixed bases; confined core + unconfined cover concrete (Concrete01); 25 mm / 18 mm rebar.

**Model Description:** Corotational geometry; half-sine imperfection in X at column tops'
mirror columns; reference −1 N load at both column tops + displacement control DOF2 downward
−8 mm in 0.005 mm steps (1600 steps); two runs `STEEL_KIND=1` (Steel01 b=0) & `=2`
(Hysteretic hardening). SmartAnalyze (`NormDispIncr`-class recipe, KrylovNewton-first
`[40,10,20,30]`, relaxation 0.5, minStep 1e-2, loose-tol; see AGENT.md §12as-3) replaces
source manual retry ladder + raw `ops.analyze`. Per-step reactions/displacements/rotation +
stiffness (KA/KS/KI) recorded; ODB per kind; CSV `SalarDelavar_Post_Buckling_results.csv`.

| Field | Value |
|-------|-------|
| Dimensions | 2D |
| Material | RC (Concrete01 core/cover + Steel01 or Hysteretic rebar) |
| Lateral System | Moment frame (2-column + beam), imperfection-triggered buckling |
| Lateral Loading | Static displacement-controlled pushover (−8 mm, 1600 steps) — post-buckling |
| Design Year | NA |
| File Format | .py |
| OpenSees Version | Standard OpenSeesPy (N-mm-MPa) |
| Units | N, mm, MPa |

**References:**
Original: Salar Delavar Ghashghaei (Qashqai), `salardelavar/OPENSEES_SALAR`
`CONCRETE_FRAME_EXAMPLES/POST_BUCKLING` — verbatim source preserved in `py_ref/`
(`CONCRETE_FRAME_POST_BUCKLING.py`, `CONCRETE_SECTION_FUN.py`, `ANALYSIS_FUNCTION.py`,
`PLOT_2D.py`, `BILINEAR_CURVE.py`, `PDF_CONCRETE_FRAME_POST_BUCKLING.pdf`, `COVER.png`,
`PPT_CONCRETE_FRAME_POST_BUCKLING.pptx`). See `py_ref/PDF_CONCRETE_FRAME_POST_BUCKLING.pdf`.

**Suggested Citation:**
Salar Delavar Ghashghaei. Post-Buckling Analysis of Concrete Frame. OPENSEES_SALAR,
CONCRETE_FRAME_EXAMPLES/POST_BUCKLING. https://github.com/salardelavar/OPENSEES_SALAR

**Running:**
```bash
conda activate opensy
python model.py            # OPENSEES_HEADLESS=1 to skip HTML; PYTHONIOENCODING=utf-8 (Win)
```
Outputs in `output/`: `output/steel01/`, `output/hysteretic/` (ODB + V1–V4/V5 HTML) +
`SalarDelavar_Post_Buckling_results.csv`.

**Notes / known flags:**

- **Source preserved verbatim + conversion decisions** (`AGENT.md §7b`):
  - `nonlinearBeamColumn` (5 IP) → `dispBeamColumn` + `Lobatto` integrationTag (same section,
    same 5 IP); this openseespy requires `element dispBeamColumn tag i j transfTag
    integrationTag`. Model logic unchanged.
  - `Steel01` / `Hysteretic` rebar args preserved verbatim (pinchX=0.8 pinchY=0.5 damage=0
    β=0.1; fu=1.1818·fy; esu=ey·75.2; `Bs` computed but unused in source — kept).
  - `Concrete01` core/cover; `CONCRETE_SECTION_FUN.CONFINED_CONCRETE_SECTION` ported
    (NUMFIBERS=20; 3+3 corner rebar; beam adds 2 face rebars; col adds mid-face... see code).
  - Fiber section `cover=50 mm`; `AsC=π·25²/4`, `AsB=π·18²/4`.
  - Imperfection: N=100; dy=L/100=30 mm; ε=0.001·3000=3 mm; half-sine `±ε·sin(πy/L)`
    (column-01 −X, column-02 +X mirror).
  - Node numbering: col1 1..101, col2 102..202; bases 1 & 102 fixed; tops 101 & 202;
    beam tag 4000. Source node tags renamed to TAG registry constants.
  - Loads: `timeSeries Linear` + `pattern Plain`; reference `−1.0 N` at both tops; no gravity
    pattern; `ops.loadConst` not used (single displacement-controlled pattern).
  - **Source displacement-control quirk:** source issues `integrator('DisplacementControl',
    NODE_TOP_1,2,DINCR)` then `integrator('DisplacementControl', NODE_TOP_2,2,DINCR)` in the
    same step; OpenSees keeps only the **second** (NODE_TOP_2). Conversion controls a single
    top node; verified numerically (see below).
- **UNITS:** source is **already N-mm-MPa** (unlike RathjeEllen kN-m-kPa) — values carried
  with explicit `* mm / * MPa / * N` multipliers; nothing rescaled. 
- **⚠ `fy = 4000 MPa` (N/mm²) preserved verbatim from source** (rebar yield 4 GPa vs
  `Es=200 GPa`; `fu=1.1818·fy`; `ey=0.02`; `esu=ey·75.2`). Source label says `[N/mm²]`
  4000; not reinterpreted (AGENT.md "a source label can name another unit than the numbers
  beside it"). Numeric match vs original confirms it reproduces original behaviour, but
  **check `py_ref/PDF_CONCRETE_FRAME_POST_BUCKLING.pdf`** — if the report intends
  `fy = 400 MPa`, this is the knob. Flag `[UNIT_UNKNOWN]`.
- **Post-buckling verification** (original run unmodified, compare outputs): runs complete
  both kinds, 1600/1600 converged; my CSV row count = original `DATA_TOTAL` (1600);
  **DISP_X / DISP_Y / ROTATION / axial-force match to ~1e-9**; base **shear + base moment
  match only to ~1e-3 noise floor** (both ~0 vs ~1.4e7 N axial — global equilibrium;
  source controls NODE_TOP_2 vs conversion NODE_TOP_1). opstool `SmartAnalyze` (v1.0.18)
  uses `EnergyIncr`@`1e-10`, `testIterTimes=10`+`tryAddTestTimes`, KrylovNewton-first —
  stricter than source `NormDispIncr`@`1e-6`/5000; results identical.
- **opensy deviations:** raw `ops.analyze(1)` + custom retry ladder (`ANALYSIS_FUNCTION`) →
  **`opst.anlys.SmartAnalyze`** (post-buckling recipe §12as-3; `Dino_Buckling`);
  `ops.constraints('Plain')`→`Transformation`; `ops.numberer('Plain')`→`RCM`;
  source matplotlib 12-plot + Excel `BILINEAR_CURVE`/`PLOT_2D` post-processing → opstool
  **ODB** + per-step **CSV** (originals in `py_ref/`; no `ops.recorder`; bilinear/R-factor
  extraction in source `BILINEAR_CURVE` not re-implemented — history preserved in CSV);
  original GPU/CuPy noop stripped; `ops.printModel` dropped; §0–14 layout; tag registry;
  `mkdir`; main guard; no absolute paths.
- `Units` field N-mm-MPa; folder name == UniqueID == catalogue UniqueID. `num_models=1`.
