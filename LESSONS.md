# Lessons Learnt — Dino conversion sessions

Running record of non-obvious findings from converting Dino Tcl references to
the opensy standard. Each entry states the evidence so it can be re-checked.

## 2026-10-07 — HingedLinks / ElasticShell / SeamConnection / SinglePressure

### 1. Tcl recorder `localForce` vs Py `eleResponse("localForce")`: shear sign flips
- Evidence: `Dino_HingedLinks` (EXAM12) — axial/torsion/moments ratio +1.000,
  Vy/Vz ratio −1.000 across all 36 `dispBeamColumn`s; displacements exact.
- Rule: assert signs per component against the reference; flip sim shears
  (idx 1,2,7,8) before diffing and document it. Never assume sign conventions.

### 2. `dispBeamColumn` needs explicit `beamIntegration` in Py
- Tcl `element dispBeamColumn tag i j nIP secTag transfTag` becomes
  `beamIntegration("Lobatto", integTag, secTag, nIP)` +
  `element("dispBeamColumn", tag, i, j, transfTag, integTag)`.
  Passing nIP inline raises `BeamIntegrationRule - none found`.
- Rule: one Lobatto object per section; transfTag == eleTag preserved.

### 3. 3D `section Fiber` requires `-GJ` in Py (Tcl defaulted it)
- Evidence: `ops.section("Fiber", 1)` alone raises `torsion not specified`.
- Rule: supply open-section `GJ = G·Σ(bt³)/3`; exact value is immaterial when
  torsion is inactive — note the estimate in the README.

### 4. Source recorder files can be corrupt — check before trusting
- Evidence: SeamConnection `ele33axialForce.out` is byte-identical to the
  pseudo-time column (stray control byte in the Tcl recorder line);
  `ele33deformation.out` is 0 bytes.
- Rule: diff every ref file against siblings (time columns!) before choosing
  anchors. Corrupt → nodes authoritative, sim-only reporting + README note.

### 5. Bare `loadConst 0` is version-specific bookkeeping, not physics
- Evidence: SinglePressure `co.tcl` line `loadConst 0` (missing `-time`).
  Standard `loadConst("-time", 0.0)` reproduces every displacement (24×3×200)
  and every hanger force (11×200) to ≤0.0001%, but phase-2 pseudo-time
  diverges. No-op and bare-`loadConst()` variants reproduce at most the first
  phase-2 step.
- Rule: keep the standard call; validate physics, report time split-by-phase,
  document the `loadConst 0` root cause. Time is bookkeeping.

### 6. `ENT` (compression-only) works in Py with Tcl-identical args
- Evidence: `uniaxialMaterial("ENT", 1, E)` parents hanger trusses;
  SinglePressure hangers start ≈ −800 N and go slack (0 N) in the lateral tail.
- Rule: query truss force via `eleResponse(tag, "axialForce")[0]` — note [0].

### 7. `float()` on a 1-list throws — index `eleResponse` results
- Evidence: `float(ops.eleResponse(33, "axialForce"))` → TypeError → silent NaN
  fallback hid it; `float(...[0])` fixed it (SeamConnection, SinglePressure).
- Rule: always index/single-unpack element responses; treat unexpected NaN as
  a query bug, not a model result.

### 8. Count assertions catch transcription errors immediately
- Evidence: `N_FIX = 11` failed — source has 12 fix lines (node 3 + 11 bases).
- Rule: keep `assert n == N_*` after every regex-replay loop.

### 9. Catalogue dumps must preserve `\uXXXX` escaping
- Evidence: `json.dump(..., ensure_ascii=False)` rewrote ~120 lines of
  `opensees_catalogue.json`; default `ensure_ascii=True` keeps the diff a pure
  append (+21/−0).
- Rule: dump with `indent=2` and default ascii; verify diff is additions-only.

### 10. Ramp single-step linear cases for the slider without changing results
- Evidence: ElasticShell `analyze 1` → 100× `LoadControl 0.01`; final state
  identical (linear), `vis_06_slider.html` now shows the deflection evolving.
- Rule: free visualisation win for linear statics; note the ramp in README.

## 2026-10-08 — ReticulatedShell (Exam09 snap-through buckling)

### 11. Tcl-omitted `-GJ` + Aggregator T ⇒ fiber `-GJ 1.0`, NOT G·Σ(A·r²)
- Evidence: `Dino_ReticulatedShell` — Tcl `section Fiber 1 {...}` omits `-GJ`,
  torsion governed solely by Aggregator T (2.738e10 N·mm²). Py `-GJ 1.0`
  reproduces `node7.out` bit-exactly at all 200 steps (peak 1966.81, valley
  425.35, final 4967.45). The §12au-style polar recipe G·Σ(A·r²) = 5.05e12
  (184× the Aggregator T) over-stiffened the post-buckling branch by ~6.5%
  (valley 453 vs 425, final 5287 vs 4967) while the pre-buckling peak still
  matched (1970 vs 1967) — torsion only bites after snap-through.
- Rule: when the source omits `-GJ` and an Aggregator supplies `T`, pass a
  negligible `-GJ` (1.0) so the Aggregator governs alone. Reserve computed GJ
  for bare fiber sections with genuinely active torsion. Refines item 3.

### 12. Snap-through valleys are post-peak minima, not global minima
- Evidence: Exam09 load factor starts at 105.9 (step 1), peaks at 1966.8,
  unloads to 425.4 — `argmin` over the full history returns step 1.
- Rule: locate the valley as `argmin` over `ref[peak:]`; report peak / valley
  / final checkpoints for buckling runs.

### 13. Tolerance mirroring is not always the discrepancy driver
- Evidence: switching SmartAnalyze `NormDispIncr 1e-8` → source-mirrored
  `EnergyIncr 1e-6 / 200 iter` changed Exam09 results not at all (identical
  LF to 2 dp) — the 6.5% gap was entirely the GJ formulation (item 11).
- Rule: when a gap survives tolerance mirroring, suspect formulation
  (section/transformation defaults), not convergence.

## 2026-10-08 — LowCycleSteel (Exam08 4000-step reciprocation)

### 14. SmartAnalyze flag 40 is KrylovNewton, NOT Newton (10 = plain Newton)
- Evidence: Exam08 `.SmartAnalyze-OpenSees.log` shows
  `AcceleratedNewton::solveCurrentStep()` with default `algoTypes=[40, …]`;
  `_setAlgorithm` map: 10 = `("Newton",)`, 40 = `("KrylovNewton",)`.
  KrylovNewton exploded at steps 532/1015 (Norm 1e4 vs tol 0.1) where plain
  Newton (flag 10) passes — all prior Dino models ran KrylovNewton
  unknowingly (harmless there: elastic or mild plasticity).
- Rule: when the source says `algorithm Newton`, pass `algoTypes=[10]`.
  Read the flag map, never assume 40 == Newton.

### 15. Loose test tolerance fabricates softening — tighten to find the truth
- Evidence: `Dino_LowCycleSteel` (Steel01+b=0.001, Linear geometry — no
  softening mechanism exists): source-mirrored `NormDispIncr 0.1` produced a
  virgin peak 6637 @ UX~50 then spurious softening to 6253 (xls block A,
  "degrading" to 5900 by phase 4). Tight `1e-6` recovered the TRUE hardening
  curve = xls block B, bit-exact at all 4010 steps (mean rel err 1e-6;
  peaks 6706.9/-6727.2/6755.4/-6779.0). Block A is a loose-tol artifact.
- Rule: when a hardening-material + Linear-geometry model softens, suspect
  the TEST first, not the physics. Run tight; if tight == a reference block
  and loose == another, the loose block is the artifact — anchor the tight
  one and document the deviation from the source tolerance.

### 16. Solver-switch rescues branch-jump — validate per-step, don't assume
- Evidence: Exam08 reversal deaths retried with ModifiedNewton/KrylovNewton/
  BFGS then Newton restored: run "completed" but UX err 0.13 mm, LF err up
  to 861x — rescued steps jumped equilibrium branches and poisoned the rest
  of the path. Unrecorded bisection (down to seg/16) stalled identically.
- Rule: a rescue that changes the solver (or step) invalidates the whole
  downstream path. Any rescue experiment must be followed by full-length
  per-step validation; on mismatch, discard the rescue, don't keep it.

### 17. Linear-solver roundoff decides knife-edge Newton convergence
- Evidence: Exam08 step 532 (virgin capacity, UX~53) failed Newton with
  `BandGeneral`, passed with source-mirrored `UmfPack` — all else equal.
- Rule: mirror the source `system` (UmfPack/RCM here) before blaming the
  model; roundoff-level differences are decisive at limit points.

### 18. Legacy `.xls` references need xlrd (installed to `.venv`, env-only)
- Evidence: Exam08 `result.xls` (BIFF8, 4010×9: cols A–D vs F–I two-run
  comparison) unreadable by openpyxl; `uv pip install --python .venv/... xlrd`
  (pure-python, git-ignored env) reads it. Dual-block sheets: validate
  against EACH block separately and anchor explicitly (here: right block).
- Rule: never assume which block/sheet is authoritative — let the
  verification decide, and name the anchor (cols F–I) in README + header.

## 2026-10-08 — FrameTH (Exam07 GM transient)

### 19. `nonlinearBeamColumn` IS `forceBeamColumn` (prove it, don't assume it)
- Evidence: `Dino_FrameTH` — Tcl `nonlinearBeamColumn` replayed as
  `forceBeamColumn` matches node59 to ~1% pre-yield; a `dispBeamColumn`
  trial was 8x worse (mean 28% vs 1.3%, UXmax 27 vs 40 mm — disp locks).
- Rule: legacy name = force-based element. Run the disp-counterfactual
  once when the mapping is uncertain; keep the result in the README.

### 20. Recorder/eleResponse shear signs are ORIENTATION-dependent (refines 1)
- Evidence: Exam07 base columns (vertical, vecxz 0,0,1): Py `eleResponse`
  Vz (idx 2,8) is the negative of the Tcl `localForce` recorder, Vy/M/N
  agree — flips [2,8], NOT item-1's [1,2,7,8]. Totals prove it:
  ΣVz raw = −ref (554k vs 554k mirrored); flipped ΣVz peak +2.2%.
- Rule: resolve the flip set empirically per orientation from a static row
  (gravity/first-step), then apply globally. Never port a flip set across
  orientations. In-plane N/Vz/My then matched to ~1% (means).

### 21. `wipeAnalysis()` after `loadConst` so Newmark sets cleanly
- Evidence: without it, `ops.integrator("Newmark")` while the gravity
  Static analysis exists warns "can't set transient integrator in static
  analysis" and falls back to the default integrator (here identical
  Newmark 0.5/0.25 by luck — same parameters, same results).
- Rule: `ops.wipeAnalysis()` right after gravity `loadConst`; then eigen →
  rayleigh → GM pattern → transient setup (source order).

### 22. Multi-level xlsx: derive factors from elastic ratios, verify each
- Evidence: Exam07 `result_all.xlsx` (小/中/大 shear+disp, no factors
  stated): elastic-shear ratio 455:910:2002 with 大=0.6072 (committed Tcl)
  gives 小/中 = 0.13803/0.27606 (≈50/100/220 gal); both level-runs match
  to ~1–2% (peaks +0.07%/+0.4%), confirming factors AND model jointly.
  大 sheet col B ≡ node59.out row-for-row.
- Rule: cross-check sheets against .out files first (identity → same run),
  derive missing scales from linear-regime ratios, validate every level.
  Env-only level driver (sets GM_FACTOR, custom outdir) keeps model.py
  canonical — never commit variant outputs.

### 23. Deep-plastic transient drift is version-level, not settings-level
- Evidence: Exam07 大震 matches (UX, N/Vz/My ~1%) through first deep yield
  (~t=4 s), then branch-diverges (sim +29.9 vs ref −0.9 at t≈4.03 s) and
  Newton dies at t=8.7 s. Exhausted: Newton/Krylov/BFGS/ModifiedNewton,
  tol 0.1/1e-6 (identical paths — item 15 n/a here), BandGeneral/UmfPack,
  bisection to seg/16, algo-switch rescues (branch-jump, item 16).
  Mild regimes stay version-robust (elastic shell bit-exact; 小/中 ~1%).
- Rule: for GM transients, validate per-regime (gravity/small/moderate/deep)
  and report the breakdown honestly with the boundary (here: first deep
  yield). Death-after-divergence is a consequence, not a second problem —
  fix the divergence or document it, don't chase the death.

## 2026-11-14 — Dino_FramePushover (Exam04 3D RC Frame Pushover)

### 24. Provenance cross-check catches misnamed folders
- Evidence: Folder named `Elastic Time History Analysis of Frame Structure`, but
  `ref/EXAM04.s2k` header reads `实例4_框架结构推覆分析` and `co.tcl` implements
  gravity + 100-step displacement-controlled pushover (`node8.out`).
- Rule: always verify header comments and load patterns in `.tcl` / `.s2k`
  sources rather than assuming folder names reflect the actual analysis type.

### 25. Lateral reference pattern ordering with `loadConst`
- Evidence: defining lateral pattern before gravity causes `ops.loadConst("-time", 0.0)`
  to freeze the reference lateral vector to λ=0, leading to DisplacementControl failure.
- Rule: strictly define lateral pushover patterns AFTER `run_gravity()` and
  `loadConst("-time", 0.0)`.

### 26. Fast SmartAnalyze convergence on 3D RC fiber frames
- Evidence: `Dino_FramePushover` with 47 `nonlinearBeamColumn` elements and 4 fiber
  aggregators solved 10 gravity steps + 100 pushover steps to 300 mm in 0.48 s.
  Nodal displacement matched `node8.out` within 0.00045 mm (0.00015%).
- Rule: mirroring the source's `EnergyIncr 1e-3` / 1000 iter tolerance under
  SmartAnalyze provides fast convergence and bit-accurate tracking on RC frames.

## 2026-11-15 — Dino_RC_Column_4Elem_3D_Pushover (video 03/04 frame column)

### 27. Early load-factor offset against a Tcl reference: rule out the solver, then document it
- Evidence: `Dino_RC_Column_4Elem_3D_Pushover` (tcl_ref/opensees2/co.tcl). Node 1 UX matches exactly and UZ within 4.8e-6 mm, but the replayed load factor is 13% high at step 1 (16.50 vs 14.60 kN) and 2.6 kN high at step 3, falling to a 0.11% mean error from step 10. A plain-Newton replay matches the SmartAnalyze run to 1.5e-10 kN, and a similar early offset (about 15% at step 1) appears in `Dino_SRC_Column_3D_Pushover`.
- Rule: when displacements match and only the early load factors differ, run a plain-Newton literal replay to rule out the solver, then state the offset in the README and catalogue. Do not tune the model toward the reference.

## 2026-11-15 — Dino_Beam_Exam03_Pushdown (Example 03: reference outputs unusable)

### 28. Check that a reference is non-degenerate before converting; if it is not, validate analytically and say so
- Evidence: `Exam03.tcl` (tcl_ref/opensees) has a `node0.out` whose 600 displacement entries are all zero, and its node5.out and element outputs are missing. The conversion was therefore checked only against elastic beam theory: the first three steps match cracked-section theory to 0.13%. For cracked sections the sign of the load matters: with asymmetric reinforcement (780 mm^2 top, 1470 mm^2 bottom), sagging and hogging stiffnesses differ (6.05e13 vs 3.68e13 N mm^2).
- Rule: before converting, count the nonzero entries in each reference file. If the references are empty or zero, convert anyway if useful, record "analytic only" in the README and catalogue, and state the basis of the check.

## 2026-11-15 — Dino_Truss_Bridge_Ex01 (Example 01: zero-energy mode in the truss)

### 29. A zero-energy mode makes some displacements non-unique: find the null vector before chasing a mismatch
- Evidence: `Dino_Truss_Bridge_Ex01` (ref/Exam01.tcl). Element forces and every displacement match the source to about 0.0003 %, except UY of the eight top-chord nodes, which differ by one common value (+0.0973 mm at step 100, the same for all eight to 6e-7 mm). The free stiffness is singular to round-off (smallest eigenvalue -1.7e-10 N/mm vs 3.5e6 N/mm), and its null vector is uniform UY on nodes 11-18: no member joins the top chord to the bottom chord in Y.
- Rule: when a family of DOFs differs by one common constant, compute the stiffness null vector before tuning anything. If it matches the difference, document it, compare with that mode removed, and state that both solutions satisfy equilibrium.

## 2026-11-16 — opensy_ref.py status notes (Examples 37, 40)

### 30. A reference list's status notes go stale; check the repo before recording an example as "not done"
- Evidence: `opensy_ref.py` said Example 40 was "Not done on opensy" and Example 37 "Check this might done in opensy". The repo already had both: `models/Dino/Sectional Analysis of Pushover curves/model.py` (catalogued as `Dino`, which breaks the `Dino_*` pattern) and `models/Dino/Buckling analysis of Shell element steel column` (`Dino_Buckling`). For Example 02, searches for its dinochen id (151) and title found nothing in the repo except `opensy_ref.py`.
- Rule: before recording an example as "not done", match its title against folder names, README headings and catalogue text. Most catalogue entries carry no dinochen URL and some IDs break the `Dino_*` pattern, so the id alone is not enough.

## 2026-11-16 — Geo_example_1 (OpenSees geotechnical Example 1, SI to N-mm)

### 31. units.py mass constants are 1000x off: `kg` is one tonne, and `tonne` is 1000 tonnes
- Evidence: `standards/units.py` sets `kg = N*sec**2/mm` (one tonne in the N-mm-s system) and `tonne = 1000*kg`. So `DENSITY_STEEL = 7850*kg/m**3` comes out 1000x too heavy. In `Geo_example_1` the source density 2.0 t/m^3 is written as `2.0 * (N*sec**2/mm) / m**3` = 2.0e-9 N.s^2/mm^4, and the displacement and acceleration histories match the source to 1.6e-6 and 1.4e-6 of their peaks. A 1000x density error would change the period by about 32x.
- Rule: for SI masses, write the N.s^2/mm value explicitly (t/m^3 divided by 1e9). Do not use `kg` or `tonne` from units.py for mass until they are fixed. The AGENT.md §3a copy of units.py also differs from the file: its `Pa` is 1e-6 N/mm^2, but the file's `Pa` is 1 MPa.

### 32. The current PressureIndependMultiYield takes 11 values; older Tcl lines that omit the last four fail
- Evidence: openseespy 3.8.0 rejects the source line `nDMaterial PressureIndependMultiYield 2 2 $massDen $G $B $cohesion $peakShearStrain` with "invalid PressureIndependMultiYield double inputs", then "invalid PressureIndependMultiYield numberOfYieldSurf". The accepted order is `(tag, nd, rho, G, B, cohesion, peakShearStrain, frictionAng, refPress, pressDependCoe, numberOfYieldSurf)`. The recommended values 0, 100 kPa, 0 and 20 were used. The element stays elastic (peak in-plane shear 10.4 kPa against 30 kPa cohesion), so they do not change the result. `updateMaterialStage -stage 0` prints "no effect" for this material.
- Rule: when porting an older multi-yield material line, supply the recommended values, then check that the response never reaches yield before relying on the elastic result.

### 33. A Tcl `recorder Element ... material N` takes a Gauss-point index, not a material tag
- Evidence: `example_1.tcl` records `material 1` and `material 3` on element 1. The file defines only material tags 1 (FluidSolidPorous, never used by the element) and 2 (PIMY). The ODB Gauss points 1 and 3 match the source stress and strain recorders to 4.7e-6 and 1.6e-6 of the reference peaks.
- Rule: when a recorder's `material` index matches no defined tag, read it as a Gauss-point number, then confirm against the source values.

### 34. Stress columns come in a different order in the source recorder and in opstool; match them by name
- Evidence: the source `stress*.out` columns are (sigma11, sigma22, sigma33, sigma12, para). opstool's `Stresses` stores (sigma11, sigma22, sigma12, sigma33, para#1). Matching by position puts sigma12 against sigma33 and is off by about 3 kPa at Gauss point 1. Matching by name gives 4.7e-6.
- Rule: map each recorder column to its ODB component by name (see `compare_with_reference()` in `models/Geo_example_1/model.py`). Never assume the two orders agree.

### 35. SmartAnalyze's success line crashes a Windows console; `printPer=0` does not stop it
- Evidence: with `printPer=0` and `testPrintFlag=0`, the analysis finished, and then opstool's `_print_status` raised `UnicodeEncodeError` (cp1252) on the final emoji line. `PYTHONIOENCODING=utf-8` fixed it. This refines AGENT.md §12az-3, which treats `printPer=0` as enough.
- Rule: on Windows, run SmartAnalyze models with `PYTHONIOENCODING=utf-8`, and say so in the README.

## 2026-11-16 — Geo_example_1 source link (opensy_ref.py)

### 36. Look up the source link in the reference list before converting; a file's own credit line does not give the link
- Evidence: `example_1.tcl` credits Zhaohui Yang (UCSD) but gives no URL. I converted it first and set the catalogue URL to `NA`. Afterwards `opensy_ref.py` line 5643 ("Jinchi Lu and Zhaohui Yang") linked to the OpenSees wiki page PressureDependMultiYield02-Example_1, and the "Arduino, Pedro" entry (line 829) linked to DesignSafe PRJ-1901. The WebFetch tool was unavailable (model error), and the search summaries disagree on whether the non-02 wiki Example 1 page uses PIMY or PDMY. The file-level match is therefore unverified.
- Rule: before converting, search the reference list for the author name and the material name. Put the link in the catalogue, and mark a file-level match as unverified when the source page could not be opened.

## 2026-11-16 — SalarDelavar_Aggregated_Column_Pushover (GitHub 2D column pushover)

### 37. A reference figure can come from different parameters than its script; check the yield moment before accepting the model
- Evidence: the script sets FI_Y = 1.474e-6 1/mm, so MY = 1.131e9 N.mm. The figure's first yield kink is about 0.91e9 N.mm, its peak moment about 1.24e9 and its end shear about 247 kN. A diagnostic copy outside the repo with FI_Y = 1.18e-6 1/mm gives MY 9.05e8, peak moment 1.232e9, end shear 246.4 kN and end axial 446.4 kN at -0.1421 mm, which match the figure. The initial stiffness (18,413 N/mm) is the same in both runs, so only the post-yield curvature differs.
- Rule: compare the first yield moment and the peak with the figure before accepting a model. If they differ, run a diagnostic copy outside the repo, report the value, and keep the script's value in the deliverable.

### 38. A pushover reference pattern with a vertical part adds axial load as the lateral load grows
- Evidence: the source pattern is (1 N lateral, -1 N vertical) per unit load factor, so the axial force rises from 200 kN to about 447 kN at 1750 mm. The figure's end axial force of about 450 kN and axial shortening of -0.142 mm agree with this.
- Rule: read the axial force plot first. If it rises with the lateral load, the reference pattern has a vertical part, and that part must be kept.

### 39. Source comments can contradict the code; convert the code and record the mismatch
- Evidence: `Weight = 200000.0  # [kg]` is used as a load in N (200 kN). `ops.fix(1, 1, 1, 1)` is commented "free theta" but fixes all three DOFs. The fall-back ladder names 'RaphsonNewton', which OpenSees does not define. The reference-list entry gives Material "RC" for a steel section.
- Rule: convert the code, not the comments. Record each mismatch in the README, and check every algorithm and material name in the source against OpenSees.

### 40. After wipeAnalysis, SmartAnalyze warns and falls back to default handlers; re-set the source's handlers first
- Evidence: the first run of `SalarDelavar_Aggregated_Column_Pushover` printed "no ConstraintHandler / Numberer / LinearSOE specified" warnings at every SmartAnalyze step, because `wipeAnalysis` had cleared the handlers. After `ops.constraints("Plain")`, `ops.numberer("Plain")` and `ops.system("BandGeneral")` were set between `wipeAnalysis` and `SmartAnalyze`, the log had no warnings, and the end state matched to roundoff (top shear 307,733 N, base moment 1.5387e9 N.mm).
- Rule: after `wipeAnalysis`, set the source's constraints, numberer and system again before `SmartAnalyze`, and grep the log for "no ... specified". This refines AGENT.md §12w, item 4, which covers the case with no `wipeAnalysis`.

## 2026-11-18 — SalarDelavar_Bridge_Viscous_Damper_SDOF (GitHub bridge viscous damper)

### 41. A "kg" label on a mass can hide a 1000x unit difference; check the period against the time step and the figure
- Evidence: `Ms = 1000  # [kg]` and `Mb = 500  # [kg]` are used in OpenSees as N.s^2/mm, and 1 N.s^2/mm = 1000 kg. Read as kg, the masses would be 1.0 and 0.5 N.s^2/mm. The undamped period would then be 9 ms, shorter than the 10 ms step, and the dashpots alone would overdamp the chain (all four eigenvalues are real). With the values as written, u0 = 0.1 mm reproduces the figure's displacement peak to 2e-6 (LESSON 47), so the values are kept.
- Rule: before converting a mass labelled kg, compute the period and the damped eigenvalues under each reading. Keep the values the figure supports, and record the reading in the README.

### 42. Rayleigh coefficients in the source: a0 = 2*DR has no 1/s, and PERIOD = pi/Omega is half the period
- Evidence: `a0 = (2 * Omega01 * DR) / Omega01` cancels Omega, so a0 = 0.04 with no unit. The mass term would need 2*DR*Omega = 0.89 1/s to give 2 % in mode 1; as written it gives 0.09 %. `PERIOD = np.pi / Omega01` is T1/2 = 0.1405 s, while T1 = 2*pi/Omega1 = 0.2810 s.
- Rule: check the units of each Rayleigh coefficient and of each period formula. Keep the source's values, and report the modal damping the run actually has.

### 43. OpenSees ignores the Rayleigh stiffness term on zeroLength elements unless -doRayleigh is given
- Evidence: a single spring-mass test with a zeroLength spring and `ops.rayleigh(0, betaK, 0, 0)` gave the undamped response (end displacement 0.0939 mm), while a numpy Newmark with C = betaK*K gave 0.0067 mm. Adding `-doRayleigh` to the same element gave 0.006726 mm, which matches numpy. The mass term (alphaM) is applied at the domain level and acts without the flag. In the bridge model the stiffness term (a1 = 1.79e-3 s) is therefore inactive, and the damping is the dashpots alone: modal xi = 19 % and 72 %. The model keeps the source's behaviour (`link_rayleigh = False`). With `link_rayleigh = True`, the two-mass run matches the numpy replica with a1*K to 1e-16 mm.
- Rule: when a source uses Rayleigh damping with zeroLength elements, test whether the stiffness term acts, and report the modal damping of the run rather than the nominal DR.

### 44. opstool cannot draw one-component nodal loads; ndm = 1 fails at the V3 and V4 stages
- Evidence: `opst.vis.plotly.plot_model(show_nodal_loads=True)` on a 1D model raises `IndexError` at `data[1]` in `opstool/post/_get_model_data_base.py` (`_make_nodal_load`), so V3 and V4 cannot run. The model was rebuilt as ndm = 2, ndf = 2 with the y DOF restrained at every node. The equations are unchanged, and all four stages then run.
- Rule: model 1D motion as ndm = 2, ndf = 2 with the y DOF fixed, so that the mandatory V3 and V4 stages work.

### 45. zeroLength elements with spread display coordinates warn once per element but give the same response
- Evidence: spreading the nodes to x = 0, 1000 and 2000 mm for the plots gives `ZeroLength::setDomain(): Element ... has L= 1000, which is greater than the tolerance` for each element. The displacement histories with coincident and spread nodes agree to the printed precision, and the spread run agrees with the numpy replica to 3e-17 mm.
- Rule: keep the source's coincident nodes unless the plots need separation. If you separate them, expect the warnings, and confirm the response against coincident nodes.

### 46. A displacement-controlled static step leaves the nodal accelerations at zero, so the first Newmark steps start unbalanced
- Evidence: after the 0.3 mm deck step, the equilibrium acceleration of Mb at t = 0 is -200 mm/s^2 (from M a = -K u), but OpenSees starts the transient from zero acceleration. The run matches a Newmark replica that also starts from zero, to 3e-17 mm. Against the exact continuous solution the error is 0.0215 mm (7 % of u0) at t = 0.07 s. With the consistent start, a0 = -inv(M) K u0, the error falls to 0.0020 mm, which is the Newmark error.
- Rule: after a static step that is followed by a transient, compare the start acceleration with the equilibrium value. Keep the source's behaviour, and report the difference in validation.txt.

### 47. A figure can match the script's equations with a different initial displacement; test the peaks before accepting a parameter
- Evidence: the figure's displacement peak, 0.098615 mm, is its first sample, so the deck starts near 0.1 mm, while the script has u0 = 0.3 mm. The same equations with u0 = 0.1 mm give 0.0986156 mm (2e-6 relative), 1.3841 mm/s (0.1 % low), 55.376 mm/s^2 (0.02 % low) and 7270 N (0.15 % low). The model keeps 0.3 mm, and validation.txt reports the 0.1 mm replica.
- Rule: when a figure's peaks match only under another parameter, run a diagnostic outside the deliverable, report the result, and keep the script's value. This extends LESSON 37.

## 2026-11-20 — SalarDelavar_Cable_Suspension_Bridge_04 (truss-only mechanism; converted with added deck beam stiffness, LESSONS 49-53)

### 48. A truss-only model has a singular initial stiffness; the source's fallback runs it, but equilibrium fails
- Evidence: the source builds the cables, deck and hangers only as `corotTruss` elements. With 22 nodes per cable there are 21 top + 21 deck + 22 hanger members = 64 members, and the four end nodes are fixed, which leaves 80 free DOFs. Each member adds one rank-1 term to K, so rank(K) is at most 64 < 80 and the undeformed stiffness is singular. The source's first pushover algorithm (ModifiedNewton with EnergyIncr) fails at step 1 (load factor -nan). The source's retry ladder (KrylovNewton with NormDispIncr) recovers step 1, and steps 2 to 10 then converge with the first algorithm. The load factor grows roughly as the cube of the displacement, which suggests the stiffness comes from cable tension (not verified). But the support reactions are not in equilibrium: the horizontal reactions sum to +63.6 N, -63.6 N and +63.6 N at steps 2, 5 and 8, where the applied load is vertical only. The cause is not confirmed. The reference figure's 51-node version has the same count: 151 members for 196 free DOFs.
- Rule: before converting a truss-only source, count members against free DOFs. Then run the source's own loop and check global equilibrium at each step before trusting any output. Convert the code as written and record the mismatch. Do not add elements without the author's intent.

## 2026-11-20 — SalarDelavar_Cable_Suspension_Bridge_04 (conversion with added deck beam stiffness)

### 49. OpenSees ignores the Rayleigh stiffness term on corotTruss elements; elasticBeamColumn does apply it
- Evidence: a single spring-mass test with a corotTruss element and `ops.rayleigh(0, 0, 0, betaK)` gave the same end displacement as the undamped run (-0.098926 mm). The same test with an elasticBeamColumn matched a numpy Newmark run with C = betaK*K to 1e-16 mm (end 0.006726 mm, undamped 0.093907 mm). A zeroLength element needs `-doRayleigh` for the same term (LESSON 43).
- Rule: in a truss-only model, Rayleigh damping gives mass-proportional damping only. Check each element type with a one-element test before reporting a damped response, and state which elements carry the stiffness term.

### 50. A stabilizing beam stiffness can set the response; check the first period against the time step
- Evidence: the source gives the deck only an area and an equivalent diameter (145.6 m). Adding bending stiffness from the same solid circle (I = pi*D^4/64 = 2.2e19 mm^4, EI = 4.6e26 N.mm^2) makes deck flexure the first mode, with T1 = 0.0197 s. OpenSees and numpy agree on this period. With dt = 0.01 s the response is aliased (T1/dt is about 2). The pushover becomes linear, with a stiffness of about 2.4e12 N/mm. For the deck mode, T scales with I^(-1/2).
- Rule: when a stabilizing assumption is needed, state its basis, compute the first period, and compare it with the time step before trusting any dynamic result. Do not choose the value to fit a figure.

### 51. SmartAnalyze costs about 5.8 ms per static step, against 0.5 ms for raw ops.analyze; plan the run time
- Evidence: 1000 static displacement-control steps took 5.8 s in SmartAnalyze and 0.5 s with raw `ops.analyze`, on the same model and settings. Reading the reactions every step added nothing measurable. The source's 250,000-step pushover therefore takes about 25 minutes, and the ODB fetches were limited to 100 calls.
- Rule: time one step inside SmartAnalyze before writing a long protocol. Limit ODB fetches for long analyses, and state the run time in the README.

### 52. A source's "damped" run can equal the undamped run when the damping call sits behind an unset flag
- Evidence: in the source's dynamic function, the Rayleigh call is inside `if periodTF:`, and both dynamic runs set `periodTF = False`. The `damping` argument is never used, so the two runs are identical by construction. The conversion runs the dynamic analysis once.
- Rule: check that each damping option reaches the solver, and compare the damped and undamped outputs before reporting any effect of damping.

### 53. SmartAnalyze can stop a long displacement-control pushover early; a raw loop with the same test can run to the target
- Evidence: in the converted cable model, SmartAnalyze reports a failed step at step 16,881 (control node -168.8 mm, load factor 4.07e14 N). The same step with raw `ops.analyze`, with EnergyIncr 1e-6 and a persistent ModifiedNewton, converges for 250,000 steps. Calling `support_reactions()` after each step does not change the failure. Re-creating the integrator or the analysis object at each step, as SmartAnalyze does, fails at step 6 in the raw replay, although SmartAnalyze itself reaches step 16,880. The exact mechanism is not identified.
- Rule: after each SmartAnalyze run, compare the last step with the protocol's target. If the run stops early, replay the window with raw OpenSees to see whether the state is solvable. Report the mechanism as unidentified when it is not found, and do not change the solver settings without a decision.
- Outcome: the user approved a raw `ops.analyze` loop for this pushover on 2026-11-20, as an exception to AGENT.md §3c. The loop keeps the source's EnergyIncr 1e-6 test, ModifiedNewton algorithm and 0.01 mm increment, and reaches the 2500 mm target.

## 2026-11-23 — SalarDelavar_Cable_Suspension_Foot_Bridge_01 (truss-only footbridge; beam stiffness added to the deck)

### 54. A Rayleigh damping from an assumed frequency is not the structure's damping; check where the coefficients come from
- Evidence: the source's free-vibration and seismic functions set omega1 = sqrt(K_ref / M), with K_ref = 1 N/mm in the free run and 1000 N/mm in the dynamic run (the source's KE), and omega2 = 2 omega1. The Rayleigh coefficients for a 5 % ratio are then computed from these assumed frequencies, not from the modes. The result is alpha = 9.4e-5 1/s and beta = 23.6 s for the free run, which makes the stiffness term large against the deck.
- Rule: when a source computes Rayleigh coefficients, check whether the frequencies come from the modes (eigen) or are assumed. If they are assumed, report the damping the run actually has, from the modal ratios of the matrices, and not the nominal ratio.

### 55. A mass labelled kg but used as N.s^2/mm can push the first period into thousands of seconds; the ground-motion responses then become small
- Evidence: the foot-bridge source's TOTAL_MASS = 500000 is labelled kg but used as N.s^2/mm, which is 5e8 kg. The first period is 1963 s. The largest vertical response to 10 s of ground motion is 0.015 mm, and it occurs at 30 s, after the record ends. Read as kg, the mass would be 1000 times smaller and the first period about 62 s. This extends LESSON 41.
- Rule: before reading any dynamic result, compare the first period with the length and frequency content of the record. If the period is far longer than the record, the response is not informative. Keep the source's value, record both readings, and leave the choice to the author or the user.

### 56. A linear numpy replica of a corotational model differs by the geometric stiffness; soft structures show differences of 1e-4 to 1e-3
- Evidence: in the foot bridge 01 run, the first pushover step differs from a linear solve by 1.0e-4 (relative), and the free-vibration history differs by 1.5e-3 mm, which is 0.08 % of the 2 mm initial displacement. The cable model, whose deck is stiff, differed by 4e-13 at the same step. The linear replica takes its initial state from a linear static solve and omits the geometric stiffness of the cables. That stiffness is likely significant when the structure's stiffness is low (about 10 N/mm here).
- Rule: when a corotational model is checked against a linear replica, measure the difference at the first step and report it. A difference of this size is geometric, not a model error, and the replica should not be used to validate beyond it.

### 57. A hand-built stiffness matrix for a sloped beam must include the element orientation; a horizontal shortcut gave a 0.2 % period error
- Evidence: in the sub-model 02 deck, which follows the sloped cable, the segments are not horizontal. The first numpy check built each beam segment as if it were horizontal, and its periods were about 0.2 % from the OpenSees values. After each segment matrix is rotated into the global frame (T' k T), the periods agree to six digits (OpenSees 1968.561662 s, numpy 1968.561661 s, and the same for the other three). The OpenSees model did not change; only the check did. Sub-model 01 has a horizontal deck, so its periods were not affected.
- Rule: when a validation builds element matrices by hand, rotate each element into the global frame, or confirm that every element is horizontal before using the shortcut.

### 58. A truss chain with fewer members than free DOFs can report success at its first steps while equilibrium fails
- Evidence: sub-model 03 as written has 50 truss members and 98 free translational DOFs, so its tangent stiffness has rank 50. In a scratch run, OpenSees returned a zero error flag at steps 1 and 2, but the sum of the support reactions differed from the load factor by about 1e-5 N, where the load factor was about 1e-13. Step 4 then failed to converge (NaN after 50,000 iterations, error flag -3).
- Rule: before running a source whose stiffness may be singular, compare its member count with its free DOFs and check the rank. Then check the reaction sum against the load factor at every step. A zero error flag is not evidence of equilibrium. This extends LESSON 48.

### 59. Converting truss members to beams changes what the same Rayleigh coefficients damp
- Evidence: the source damps through corotTruss members, which ignore the stiffness term (LESSON 49), so its coefficients damp only the mass. After sub-model 03 is converted to beams, the same coefficients also damp the stiffness term. The first-mode ratio becomes 284.6 % in the free run and 9.62 % in the dynamic run, against 0.0195 % and 0.617 % for mass-only damping. The free damped run is overdamped and decays without oscillating.
- Rule: when a conversion changes the element type, compute the modal ratios that the coefficients give in the source model and in the converted model. Report both, and leave the choice to the user.
- Outcome: on 2026-11-24 the user chose to keep the source's coefficients as written. The model therefore carries the stiffness-proportional damping, and the mass-only case was not run.

### 60. A time step can be longer than the shortest period of a chain; check the short periods as well as the first
- Evidence: sub-model 03 has 34 of its 98 translational modes with periods shorter than dt = 0.01 s; the shortest is 0.00455 s. The source's truss chain has the same shortest period and the same count, because they come from its axial stiffness EA/L and nodal mass as written, so the beam conversion did not create them. The undamped seismic run has a peak horizontal support reaction of 11.0 kN, more than six times the rigid-body inertia of the record (about 1.7 kN).
- Rule: list the shortest periods before reading a dynamic result. If any is shorter than dt, state which outputs it can affect, and do not read the reactions as physical until the time step has been checked.

### 61. A replica of a transient run must start from the solver's initial state: zero acceleration and the source's initial velocity
- Evidence: in the concrete column joint model, a linear Newmark replica that computed the initial acceleration from the ground force at t = 0 differed from the OpenSees seismic run by 1.6e-4 mm in the first 2 s (0.85 % of the largest response; about 2.8 times too large at the first step). OpenSees starts from zero acceleration with the initial velocity iv0 (5e-5 mm/s, the source's -vel0). With that start the replica agrees to 3e-10 mm (x) and 7e-8 mm (y). A one-step shift of the force made the difference about ten times larger, so the time alignment was already correct.
- Rule: before judging a replica of a dynamic run, match its initial acceleration and velocity to the solver's convention, and test a one-step shift to confirm the time alignment.

### 62. A log-decrement estimate of a forced response is not a damping ratio; use the modal ratio from the matrices
- Evidence: the source estimates damping from the displacement peaks of the whole 10 s ground-motion record. The record is forced, and the run ends 0.02 s after it, so the peaks are not free decay. The conversion gives -1.07 %. The numpy modal ratios of the two lowest modes are 2.50 % and 2.51 % as written, and 5.00 % when the springs also carry the stiffness term.
- Rule: report the modal ratios computed from the matrices, and do not use a log-decrement of a forced response as a damping estimate. This extends LESSON 54.

### 63. A joint spring much stiffer than the column carries almost all of the lateral load; the column's base shear then does not show the total load
- Evidence: in the concrete column joint model the top lateral spring has 1.26e9 N/mm. A cantilever of the same bending stiffness (3EI/L^3 with EI = 9.4e14 N.mm^2) would have about 1e5 N/mm, so the spring is more than 10^3 times stiffer. At 5 mm top displacement the spring carries 6.3 GN and the column base shear is 0.36 MN (0.006 % of the load). At 520 mm the spring carries 68.9 GN and the base shear is 1.45 MN (0.002 %). The source's pushover plots the base shear, so its curve shows the column's share, not the total load.
- Rule: before interpreting a pushover base shear, compare each support spring force with the applied load, and report which path carries the load.

### 64. A mass labelled as a weight moves the period by a factor of 100 and can fall below the time step; check the label against its use
- Evidence: the source labels its top-node masses "[N]" (2.0e6) and uses them as N.s^2/mm (2e9 kg). Read as a weight, the mass is 2.0e6 N / 9810 mm/s^2 = 204 N.s^2/mm, and the two lowest periods become 0.00253 s and 0.00252 s, which the time step of 0.01 s does not resolve. As written, the periods are 0.2503 s and 0.2495 s (25 steps per period). This extends LESSON 55.
- Rule: check each mass label against the way the code uses it, and compare the resulting period with the time step before reading any dynamic result.

## 2026-11-24 — SalarDelavar_Composite_Section_FRP_or_Plate (2D fibre portal frame, Concrete01 and a steel-plate jacket)

### 65. A Concrete01 frame is cracked from its first step: a gross-section check is 2.6 times too stiff
- Evidence: the first pushover step of the source's frame has load factor 270.5 in OpenSees. A linear numpy frame with the uncracked sections gives 698.9 (762.7 with the plate), 2.6 times the OpenSees value. Concrete01 has no tensile strength, so its tension fibres carry no stiffness, and every section is cracked under any bending moment. The first version of the model's check used the gross section and failed for this reason.
- Rule: before choosing a reference for a first step, check each material's tension behaviour. A model whose concrete has no tension needs a cracked-section reference.

### 66. A zero-axial-force cracked section misses 1.7 % of the first step; the check must use the section state at each integration point
- Evidence: with a cracked section at zero axial force, the numpy frame gives 266.0 at the first step, 1.7 % below OpenSees (270.5). The vertical loads put about -237 N of axial force in each column at the first step, and the cracked section's axial-bending coupling depends on that force. A force-based element whose section flexibility follows the state at each of its five Lobatto points, iterated to convergence, gives 270.5248 without the plate (relative difference 4.7e-5) and 349.2369 with it (9.6e-6). A 5-point Gauss-Legendre rule gives 4.6e-4 and 4.1e-4 instead, so the integration rule must match the OpenSees element. The remaining 5e-5 is of the order of the displacement tolerance.
- Rule: for a frame with cracked fibre sections, check the first step with the state-dependent force-based element and the solver's integration rule. Show the Gauss-Legendre variant to expose the sensitivity, and do not use a cracked section taken at zero force.

### 67. A patch described by a comment can sit elsewhere: the source's "bottom" plate of the beam is on a width face
- Evidence: the source's beam plate is `patch('rect', ..., -(y1 + T), -z1 - T, y1 + T, -z1)`, with the comment "Bottom plate". Its depth range covers the full height plus the plate thickness, and its width range lies outside the -z face. The plate is therefore a 10 mm strip on one width face spanning the depth, and in the 2D frame it stiffens the beam like a web (uncracked EI +1.8 %). The column patches, by contrast, cover the four faces as intended.
- Rule: check each source patch against its coordinates, not its comment. Keep the geometry as written, and state in the README where the plate actually is.

### 68. A pushover that controls one node and records another reports a smaller displacement than its target; the ductility then refers to the recorded node
- Evidence: the source controls node 4 to 175 mm and records node 3. At the last step the node-3 displacement is 167.0 mm without the plate and 167.5 mm with it. The source's bilinear fit, ductility and R are computed from the node-3 displacement, so mu = 3.52 and 3.72 refer to node 3, not to the 175 mm control.
- Rule: state in the README which node gives the ductility, and do not read the last control value as the recorded displacement.

## 2026-11-24 — SalarDelavar_Confinement_Nonconstant_Elastic_Or_Inelastic_Frame (2D fibre frame, elastic and inelastic pushover and time history)

### 69. OpenSees lumps the element mass for `-mass`: m·L/2 at each end, with no rotational inertia
- Evidence: a single elastic cantilever element (L = 1000 mm, m = 6.25 N·s²/mm², EI = 10^14 N·mm², EA = 10^9 N) has eigenvalues 96 and 320 rad²/s². These equal 6EI/(mL^4) and EA/(mL/2), the lumped values. The consistent mass of the same element gives 199.7. For the ten-node frame, the six lowest finite eigenvalues of the lumped numpy model, with the massless rotational DOFs condensed out, agree with OpenSees to six decimal places, and the inelastic element starts with the same eigenvalues as the elastic one.
- Rule: check the element mass convention on one element before comparing periods. Build the numpy eigenproblem with the lumped mass, condense the massless DOFs, and state the convention in the README.

### 70. The ground excitation applies the full element mass at each free end, not the lumped half
- Evidence: a single mass on a spring matches the textbook Newmark step exactly (unit test: −2.000 x 10^-5, −8.400 x 10^-5, −1.608 x 10^-4), so the integrator is standard. For the frame, the first step of the node-3 displacement is 1.298 times the textbook value M·r·a. For one cantilever element, the free-end displacement is 2.01 times the textbook value without a nodal mass and 1.208 times with a 12,000 nodal mass; both match the rule that the free end receives the full element mass m·L. The replica with the force Σ(nodal mass) + Σ(m·L at each free end) reproduces the first four steps to seven digits and the linear-geometry OpenSees run over 5000 steps to 3.6 x 10^-11. The textbook force M·r differs by 41 % over 1000 steps. The eigenvalues and the effective mass keep the lumped mass (LESSON 69).
- Rule: do not assume the excitation force uses the same mass as the eigen analysis. Match the force to the solver's first steps (one DOF first, then the model), and state the rule that is found.

### 71. Source masses labelled [kg] are used in N·s²/mm, and the element masses do not match the density of concrete (extends LESSON 55 and 64)
- Evidence: the source's nodal mass 12000 is labelled [kg], and its element masses come from the factors 0.000025·B·H (6.25 for the column, 3.75 for the beam). In the N-mm-s system the total mass is 87,750 N·s²/mm and the four lowest periods are 7.58, 2.44, 1.83 and 1.03 s. Read as kg, each mass is 1000 times smaller and each period 0.0316 times these, down to 0.033 s, which is 3.3 steps of dt = 0.01 s. In N-mm-s, the element mass per unit length is about 10^4 times that of a 500 x 500 mm concrete column at 2500 kg/m³.
- Rule: check each mass label against the unit system the code uses and against the density of the material, and check the shortest period against the time step before reading any transient. Keep the source's value and report both readings.

### 72. A replica of a corotational transient agrees only while the displacement is small; a linear-geometry run of the same model attributes the rest (extends LESSON 56)
- Evidence: the elastic run (corotational) agrees with the linear replica to 1.3 x 10^-8 while |u| <= 1 mm and to 2.1 x 10^-4 while |u| <= 10 mm. Over the full record the difference is 2.5 %, and the peak displacement is 328.7 mm against 325.5 mm with a linear transformation. The same model with a linear transformation agrees with the replica to 3.6 x 10^-11 over 5000 steps, so the residual is geometric.
- Rule: compare a replica only over the window where the displacement is small, report the whole-record difference separately, and attribute it to the geometry only after a linear-geometry run of the same model confirms it.

### 73. A Linear time series grows with time in a transient analysis, so a static load in a dynamic pattern is a ramp
- Evidence: in a transient analysis, a unit horizontal load in a `Linear` pattern gives tip displacements 8.64 x 10^-5, 1.728 x 10^-4 and 2.592 x 10^-4 mm at t = 1, 2 and 3 s, so the load is t N. The source adds such a load to the time-history run, where it reaches 50 N at 50 s.
- Rule: when a static load is placed in a `Linear` pattern that is used in a transient analysis, the load is a ramp in time. Check the time dependence of every load in a dynamic pattern.

## 2026-11-25 — SalarDelavar_Confinement_Nonconstant_Elastic_Inelastic_Impact (2D fibre frame under a harmonic nodal load)

### 74. A time series built on one time axis and applied at another spacing runs at a different frequency: the source's harmonic load runs at 0.1 times its intended frequency
- Evidence: the source computes 5000 values of 1 MN sin(0.65 ω_n t) on load_time = linspace(0, 5 s, 5000), a spacing of 0.0010002 s, and applies them as a Path series with -dt 0.01 s. The applied frequency is 0.32971 rad/s (period 19.06 s), not 3.29648 rad/s (period 1.906 s). The first zero crossing comes at 9.53 s, not 0.953 s, and the values last 49.99 s. The elastic run follows the applied series: the replica agrees with it to 8.0 x 10^-7 over the first 83 steps (|u| <= 1 mm).
- Rule: when a time series is computed on one time axis and applied at a fixed dt, compare the two spacings, and the period of the applied series with the stated frequency, before reading any response. Keep the source's values and state the mismatch in the README.

### 75. A Path series of nodal forces is not scaled by mass, unlike UniformExcitation: the replica applies only the load values
- Evidence: the source applies the values as nodal loads of 1.0 in X at nodes 3 and 4 in a Plain pattern, with no ground motion. A replica that applies F(t) at those DOFs, with the gross stiffness, the lumped mass with the nodal masses and the Rayleigh damping, agrees with OpenSees to 8.0 x 10^-7 over the first 83 steps (|u| <= 1 mm), 3.1 x 10^-4 over 189 steps (|u| <= 10 mm) and 3.3 x 10^-3 over the whole 100 s. The same model with a linear transformation agrees to 1.5 x 10^-11 over all 10,000 steps, so the rest is the corotational geometry (LESSON 72).
- Rule: the force a pattern applies depends on its type. UniformExcitation applies the element and nodal masses to the free DOFs, while a nodal load applies only its value. Build the replica from the pattern the solver uses, then run the same model with a linear transformation before attributing the residual to geometry.

### 76. A Path series is zero after its last value
- Evidence: the source's values end at 49.99 s with -0.699 MN, and the run lasts 100 s. OpenSees agrees with a replica that applies zero force after the last value: the largest |u| after 50 s is 38.24 mm (OpenSees) and 38.34 mm (replica), a difference of 2.7 x 10^-3 of the maximum. A replica that holds the last value settles near -31 mm and differs from OpenSees by 1.59 times the maximum.
- Rule: check how the solver evaluates a time series beyond its last value before reading the response after the data end, and test the replica with the other convention.

### 77. A natural frequency typed into a source script need not be the frame's first frequency
- Evidence: the source sets omega_n = 5.0715 rad/s (period 1.2389 s) as a constant, and its script has no eigen analysis. This frame's first two periods are 7.584 s and 2.441 s (lumped masses in N·s²/mm, LESSON 71), so 5.0715 rad/s matches neither. The source's target 0.65 omega_n (3.30 rad/s) is about four times this frame's first frequency (0.83 rad/s).
- Rule: compare a hard-coded frequency with the model's own eigenvalues before using it to set a load frequency, and report the difference.

### 78. On Windows a path longer than 259 characters fails in the ODB writer, so a long model folder name can stop a run after both analyses have finished
- Evidence: a run under a 75-character UniqueID stopped in `odb.save_response()` with FileNotFoundError on a zarr partial file of the pushover ODB. The path was 265 characters (`models\<UniqueID>\output\RespStepData-pushover_elastic.odb\part_1.zarr\ModelInfo\FixedNodalData\FixedNodalData\.zarray.<hash>.partial`). The 63-character UniqueID of the first sub-model has a deepest final output file of 216 characters. With a 61-character UniqueID, the same model ran to exit code 0 and wrote all its CSV, text and figure files.
- Rule: keep the UniqueID, which is also the folder name, at 61 characters or fewer for this stack, and check the longest output path (including the temporary zarr files) before the first long run. Rename the folder before running if the name is longer.

## 2026-11-25 — SalarDelavar_Ductility_Damage_Index_Confinement_Enhancement (2D fibre frame, ductility damage index)

### 79. A sub-model of the same source series can change a scale factor, so each sub-model's parameters are read from its own script
- Evidence: the first sub-model's main sets `SSF_X = 10.0`, and the ductility sub-model's main sets `SSF_X = 0.01` for the same record (the two X records are identical files, byte for byte). The ductility sub-model also has no elastic branch in its `PD_ANALYSIS`. Its inelastic time history peaks at 0.35 mm, where the first sub-model's peaks at 445.9 mm.
- Rule: read the scale factors, the element branches and the durations from each sub-model's own script. Do not reuse a previous sub-model's parameter set, even when the record files are identical.

### 80. A helper with the same name can change between sub-models: port each version and check its guards against the record
- Evidence: `DAMPING_RATIO_FUN.py` differs between the first sub-model and the ductility sub-model. The first returns 0 when there are fewer than two peaks or a non-positive peak. The second has no such check and returns NaN. On the ductility time history, 7 of the 24 local maxima of the node-3 displacement are zero or negative, so the log-decrement ratio is undefined there: the second version returns NaN, and the first would return 0.
- Rule: diff each helper file against the version already ported before reusing a port, and state in the README what the helper returns for a record it cannot evaluate. Two versions can disagree on the same input.

### 81. A period helper that takes the minimum over four eigenvalues returns NaN when one eigenvalue is negative, and a finite-value summary hides it
- Evidence: in the inelastic time history of the impact-load sub-model, 4 of 10,000 steps have a negative tangent-stiffness eigenvalue, the first at 15.67 s, so the source helper's `np.min` and `np.max` return NaN at those steps. The first report took `np.min` over the whole run, and the range printed as NaN for the whole run. Over the finite steps the range is 1.39 s to 102.5 s.
- Rule: count the NaN results before summarising a range, use NaN-aware reductions, and report the count and the time of the first NaN step.

## 2026-11-25 — SalarDelavar_Ductility_Damage_Index_Confinement_Rigid_Roof (2D fibre frame with a rigid roof)

### 82. A "rigid roof" in a source can be a rotation restraint at the roof nodes, not a rigid diaphragm: read the flags of each fix()
- Evidence: the source's `ops.fix(3, 0, 0, 1)`, `ops.fix(4, 0, 0, 1)`, `ops.fix(9, 0, 0, 1)` and `ops.fix(10, 0, 0, 1)` restrain the third flag, the rotation, and leave the translations free. With the restraints, the two top nodes move together in X: node 3 reaches 675.000 mm, the same as the control node 4. The first pushover load factor rises from 299.8 to 1041.3, about 3.5 times. A numpy model with the same restraints reproduces the first step (relative difference 1.6 x 10^-4), the Rayleigh coefficients (to six digits) and the periods of the two targeted modes (4.480435 s and 1.247120 s).
- Rule: name a restraint by the DOFs it removes, not by the word in the source's comment. Re-derive the numpy free-DOF set from the restraint flags before comparing with OpenSees.

### 83. A bilinear fit of a softening pushover gives a negative post-yield tangent and an over-strength factor below 1, and a damage index below 0
- Evidence: in this sub-model the base shear peaks at 3.33 MN and falls to 3.04 MN at 675 mm, so the post-yield tangent of the fit is -133.4 N/mm and Omega_0 = 0.9743. The damage indices are -0.0848 in X and -0.1605 in Y, because the peak displacements (24.1 mm and 3.4 mm) lie below the yield displacements of the fits (75.0 mm and 8.8 mm). The source's formula is not clipped.
- Rule: check the sign of the post-yield stiffness before reading Omega_0 and the damage index, and report a negative index as computed, with its reason, instead of clipping it.

## 2026-11-26 — SalarDelavar_Optimization_Confinement_Enhancement_Ratio (2D fibre frame, confinement ratio search)

### 84. A branch that the source's main script never calls is not part of the analysis: list the calls before converting
- Evidence: the source's `PD_ANALYSIS` has a DYNAMIC branch (an HHT integrator, Rayleigh damping from its two lowest modes, and a Path ground motion), but the main script calls `PD_ANALYSIS` only with `ANA_KIND='PUSHOVER'`, in the three search calls. The branch is not converted, and the README says so.
- Rule: before converting a source file, list every call of each function and each branch. A branch with no call is documented as not converted, not converted silently.

### 85. Analyses run in separate processes must not share a working folder: opstool's set_odb_path removes the results folder of that folder
- Evidence: three worker processes started from the model folder failed in `opstool.post.set_odb_path` with PermissionError (WinError 5) in `shutil.rmtree`. opstool fixes its results folder when it is imported (`RESULTS_DIR = Path(os.getcwd()) / ".opstool.output"`), so each worker removed the folder that the others were using. With each worker started from its own folder under `output/.work`, the three pushovers of each iteration completed, and the final run wrote 16 ODB sets.
- Rule: start each parallel analysis process from its own working folder before it imports opstool, and call `set_odb_path` only inside that process.

### 86. A source's exported results come from its last call in a loop, not from its optimum: run the optimum itself
- Evidence: the source's Excel export and plots use the variables of the last `PD_ANALYSIS` call in its loop, which is at X + ESP in the last iteration. The conversion adds one pushover at the optimum X* = 2.147387. Its ductility is 5.500000 (a difference of 3 x 10^-13 from the target), and its own results are written.
- Rule: when the source reports 'the optimum', check which call produced its outputs, and run the optimum explicitly.

### 87. A fibre mesh across the width of a patch does not change an in-plane response with a one-dimensional concrete law
- Evidence: at X = 1.25 the ductility is 5.751466871648777 with one fibre across the width and 5.751466871638407 with five (a difference of 1 x 10^-11). The first pushover step and the equilibrium agree to rounding. With one fibre across, each pushover took 48 to 90 s.
- Rule: refine or coarsen a mesh only in the directions that enter the constitutive law, and test one analysis before and after a mesh change. A change along the depth of a section does change the result, so it is a separate decision.

### 88. A long search must save each completed iteration and resume from it
- Evidence: a search run stopped during its fifth iteration when the session ended. Its first four iterations existed only in memory, so their values and the final pushover were lost, and the run had to start again from the beginning.
- Rule: write each completed iteration to disk at once, and let a restarted run continue from the last saved iteration, after removing the partial output of the iteration it was in.

### 89. Run times measured while another model run shares the machine are not comparable: record the load with each timing
- Evidence: the same pushover (Kc = 1.25, whose results agree with the first sub-model's CSV to the last digit) took 625.6 s in the identity check. That check ran while another session's `model.py` was using the machine, and the first sub-model's own pushover took 3 min 28 s (its README).
- Rule: take a timing only when no other run is active, or record the other load next to it, and compare times only between runs made under the same load.

### 90. opstool writes an empty `.opstool.output` folder into the working folder, and the repository's .gitignore does not cover it
- Evidence: empty `.opstool.output` folders appeared inside model folders during several runs (the first sub-model's, and the optimisation search's). The .gitignore covers only `Opensees_references/**/.opstool.output/`, so the folder shows as untracked and would be committed with its model if it were staged.
- Rule: before staging a model folder, check for `.opstool.output` and remove it. A `.gitignore` rule for `models/**/.opstool.output/` would prevent this; that rule is not added here.

## 2026-11-26 — Impact from Pipe 300 Pad Stress (2D stress under a pad foundation; quad elements, gmsh size fields)

### 91. A gmsh Box size field returns its outside value everywhere beyond its transition, so a Min over fields caps the whole mesh
- Evidence: the first pad field was a Box with the pad size inside and 250 mm outside. Min over the fields took that 250 mm everywhere, so the 0.3 m pad case meshed to 939,350 quads instead of about 12,300. A Box with a very large outside value, plus a Threshold band with `StopAtDistMax = 1`, gave 12,314 quads.
- Rule: when a Box or Threshold value goes into a Min, check its value outside its own region: a finite outside value becomes a cap on the whole mesh. Use a very large outside value, or a Threshold with `StopAtDistMax`, and count the quads after meshing. A count far above the estimate means a field is capping the mesh.

### 92. OpenSees returns too few values from `resistingForce` for a 4-node quad, so nodal forces from quads have to come from the element stiffness
- Evidence: `ops.eleResponse(tag, "resistingForce")` returned fewer values than the four nodes need, and the run stopped with IndexError right after the gravity step (converged in 2.4 s). The `stress` response works for quads. The 8 x 8 stiffness from the 2 x 2 Gauss rule, times the change in nodal displacement, reproduces the closed-form nodal forces of a unit rectangle to 1e-12.
- Rule: for quad nodal forces, use K times the change in displacement, and test the routine on a rectangle with a known uniform strain before using it on a model.

### 93. Nodal contact forces from element-average stress missed a uniform load by 5 to 20 %; K times the change in displacement gives the applied load exactly
- Evidence: in the flexible case the exact contact is 75 kPa at every ground node. Element-average stress gave 71.3 to 90.3 kPa at those nodes and 364.2 N in total against 368.6 N applied. K times the change in displacement gives 75.000 kPa at every node, and 368.591 N in all five cases.
- Rule: test a contact routine on a uniform surface load first. Every nodal value must equal the applied pressure and the total must equal the applied force, before the routine is used under a pad.

### 94. With all-quad subdivision gmsh makes elements about half the size target, so count the elements before the run
- Evidence: the 25 mm pipe target gave 76 nodes on the 942 mm outer circumference, about 12.4 mm each. The fine model's 12.5 mm target gave 152 nodes, about 6.2 mm. A 75 mm target in the 0.3 m pad gave 8 rows through its thickness (1,056 quads).
- Rule: with `SubdivisionAlgorithm = 1`, expect elements about half the target. Check the node count on a short edge, here the pipe circumference, or the quad count in one region against the count wanted, and set the target from that.

### 95. Bin averages at a corner are mesh-dependent too: a finer pad held within 1%, but coarser zones moved the edge bins by up to 25%, so only the middle bins and the depths are robust
- Evidence: for the 0.3 m pad, halving the pad element size moved the largest corner-node contact from 757 to 980 kPa, and the 0.5 m edge bins by under 1% (127.5 to 127.8 kPa and 136.3 to 137.0 kPa). Halving the zone size (500 to 250 mm target) moved the bins by under 0.7 kPa. Coarser zones (pad target 1000 mm, wider zone 2000 mm, pad thickness / 2) moved the edge bins by 6 to 7% for three pads and by 25% for the 1.2 m pad, where the coarse run was lopsided (141 kPa on the left, 191 kPa on the right). The middle bins moved by at most 2.6% and the depths by at most 4.2%. The current study has a 7 to 8% right-to-left edge difference in three of four pads. The 0.3 m pipe-level stress moved by 34% under the coarse zones.
- Rule: test edge bins at two mesh sizes, including one coarser than the study, before trusting them. Use the left-to-right difference under a symmetric load as the noise floor. Report the middle bins and the depths as the main results; treat the single-node peaks, the edge bins and the pipe-level values as indicative.

### 96. A depth profile is only as good as the elements at that depth: refine to at least twice the depth of interest before reading it
- Evidence: the first refinement stopped 2 m below ground, so the 4 m far-field elements governed from about 5 m down. The flexible load then read 33 kPa at 10 m, against 22.5 kPa from the closed-form strip solution. Refining to 12 m, with 250 mm and 500 mm elements, gave 22.5 kPa at 10 m (closed form 22.53 kPa). The flexible profile is then within 3 % at 1, 3, 5 and 10 m.
- Rule: before reading a stress at depth, refine the mesh to at least twice that depth, and check the flexible or uniform case against a closed form.

### 97. A linear elastic model with a linear load ramp has frames equal to the final stress times the load fraction, so its animation shows build-up, not a change of shape
- Evidence: in all five cases each frame matched the final stress times its load fraction to within 1e-6 kPa (deviations 6e-9 to 1e-6 kPa). The animation therefore shows the same pattern at a smaller scale at each step.
- Rule: check the frames against the load fraction before describing an animation of a linear run, and say in its caption that the shape does not change. A shape change needs a non-linear material or staged construction.

### 98. A cell-based stress map drawn with edgecolors='none' shows white seams between cells; edgecolors='face' with a thin linewidth removes them
- Evidence: the maps and animation frames drawn with `edgecolors="none"` showed thin white lines along every cell edge. With `edgecolors="face"` and `linewidths=0.15` the same figures show no seams.
- Rule: draw cell-based stress maps with `edgecolors="face"` and a thin linewidth, and check the figure at full size before reporting it.

### 99. A bonded pad with a modulus 1000 times the soil's concentrated the contact at its edges even when thin, which the plate stiffness index does not predict; the interface has not been varied
- Evidence: the 0.3 m pad (K = 0.02) carried 127.5 and 136.3 kPa in its two edge half-metre bins and 59.0 kPa in the middle. The 0.6 m pad at E 3 GPa (also K = 0.02) gave 132.6 and 142.4 kPa at the edges and 59.3 kPa in the middle. A flexible-plate expectation is near-uniform contact at small K. The frictionless case has not been run, so the cause is open.
- Rule: do not read a plate stiffness index as the contact shape of a bonded pad. Run the frictionless interface, or report the edge pattern as unconfirmed.

## 2026-11-26 — SalarDelavar_Sensitivity_Confinement_Enhancement_Ratio_Rebar (2D fibre frame, rebar and confinement grid)

### 100. A ratio the source derives from its geometry must be checked against the bars its own section places
- Evidence: the source's RO_COL = 8 As / (Hc Bc) and RO_BE = 6 As / (Hb Bb). Its CONFINED_CONCRETE_SECTION places six bars in a column (three on each face) and eight in a beam (three, two and three). At 20 mm column rebar the stated ratios are 0.010053 (column) and 0.008042 (beam); the bars the sections have give 0.007540 and 0.010723. So the stated column ratio is 8/6 of the six-bar value, and the stated beam ratio is 6/8 of the eight-bar value.
- Rule: when a source derives a quantity (ratio, area, mass) from a section, count the bars in that section's own calls and compare. Where they differ, convert the source's formula as written and report both values, naming the count the section uses.

### 101. A sub-model that looks like an earlier one can use other section offsets: read each source's section calls
- Evidence: on the same 500 x 500 mm column and 500 x 300 mm beam, the sensitivity source sets the middle column, the beam and the middle beam at Kfc - 0.05, - 0.10 and - 0.15; the optimisation source sets them at Kc - 0.15, - 0.10 and - 0.20. Reusing the optimisation's section list would have changed every section's confinement ratio silently.
- Rule: before reusing a section list, parameter set or helper from an earlier conversion, compare the calls of the new source with the earlier model line by line.

### 102. A source's label or printed value can name a different quantity than the array it uses: check each one
- Evidence: the source prints a Y-direction 'Ductility Ratio' as YY[2]/YY[1], where YY is the absolute axial force, not the ratio X[2]/X[1] of its Y fit. Its stiffness scatter plots label the x axis as lateral stiffness while plotting rotational stiffness there, and its step plots label moments in kN.mm for values in N.mm. The table column AXIAL_RIGIDITY holds the maximum absolute axial force, the same values as AXIAL_FORCE.
- Rule: check every printed value and axis label against the array it is applied to. The converted model computes each quantity from the array its name describes, and the README records each difference from the source.

### 103. opstool's SmartAnalyze log is written to the working folder, so the main process should run from output/
- Evidence: the scratch smoke test ran from its own output folder, and `.SmartAnalyze-OpenSees.log` appeared there next to the ODB files. The repository's .gitignore covers models/**/output/** only, so a log written to the model folder would be untracked.
- Rule: change into output/ before the first analysis of a model run whose analyses write logs to the working folder. The converted sensitivity model does this in its main block.

### 104. A single-case equilibrium check can miss isolated bad steps: check the base reactions against the load at every step, in every case
- Evidence: the optimisation sub-model's one-case check agreed at every step (1.5 x 10^-11 and 5.9 x 10^-11). The sensitivity grid's 25 pushovers show isolated steps in five cases where the base reactions depart from the applied load by up to 1.4 x 10^-3 of the largest load: 3.4 kN in the axial reaction at one step of the 28 mm, 1.25 case, and 64 N in the shear at a few neighbouring steps. The displacement-increment test (tolerance 10^-6) was met at those steps. Setting them to equilibrium changes the ductility and the over-strength factor by at most 1 x 10^-8, so the fits are not affected here.
- Rule: in each pushover's validation, compare the base reactions with the applied load at every step, report the largest departure and its step, and repeat the check for every case of a grid rather than for one. A convergence test on displacement increments does not bound the force error of a step.

## 2026-11-26 — SalarDelavar_Sensitivity_Cdepth_Confinement_Free_Vibration (2D fibre frame, pushover and free vibration grid)

### 105. A logarithmic decrement from every local maximum is undefined when a two-mode free decay has negative secondary peaks: report the count, and do not quote a value from a short record
- Evidence: the source's damping helper takes the log of the ratios of consecutive local maxima of node 3's displacement. In the free vibration of the 18 cases the maxima include 2 to 6 negative values (secondary peaks of the two-mode response), so the log of a negative ratio is undefined, and the port returns NaN in all 18 cases. Using only the positive peaks gives 1.5 to 7.2 %, over a 20 s record that holds two to three cycles of the first mode, so those values depend on the record length. The Rayleigh ratios as set (5 % and 3 %) are exact.
- Rule: before quoting a logarithmic decrement, count the peaks and their signs, and check that the record covers several cycles of the mode of interest. Report the NaN as it is, and check the damping against the Rayleigh coefficients.

### 106. A mass that is off by a factor 10^4 moves the shortest period by its square root (100), so the time step has to be checked under each reading
- Evidence: the source's element masses are 10^4 times the density of concrete per unit area. The shortest period of the lumped-mass frame is 0.110 to 0.118 s with them as written and 1.11 to 1.19 ms with the density of concrete, a ratio of about 100, while the first period differs by a factor of 46 to 48 because the nodal mass also differs (12000 against 12). The time step of 0.001 s resolves the shortest period 110 times as written, but only about once with the density reading.
- Rule: when a mass reading is uncertain, compute the shortest period under each reading before choosing the time step. This extends LESSON 71.

### 107. A case that two sub-models share is a cross-check of the shared conversion, and it must reproduce the same results
- Evidence: the case 500 mm, 28 mm, Kfc 1.25 of the seventh sub-model has the same frame and sections as the 28 mm, Kfc 1.25 case of the sixth. Both give a ductility of 5.738404, R 7.0480 and the same residual steps (8420 and 10746 to 10750), so the section code and the solver path agree across the two conversions.
- Rule: where two sub-models of one source share a case, compare that case between them before reporting either, and record the agreement.

## 2026-11-26 — SalarDelavar_Sensitivity_Cdepth_Free_Vibration_Parallel (parallel computing version of the seventh sub-model)

### 108. A source folder can list a script that imports a module the folder does not contain: check every import against the folder listing before converting
- Evidence: the source's `PARALLEL_COMPUTING` script imports `PLOT_2D` and calls `PLOT_2D_FRAME`, but its folder has no `PLOT_2D.py`, so the script cannot run from the folder as published. The conversion takes `PLOT_2D.py` from the seventh sub-model's `py_ref/`. The six helper files the folder shares with that sub-model are byte-identical to it, which supports the copy, and the README records which copy is used.
- Rule: before converting a script, list each `import` and check it against the folder listing. Where a module is missing, take it from the nearest sibling folder, record the copy used, and compare the files the two folders share.

### 109. A parallel version's main process holds no model, so its post-processing writes empty outputs that a conversion must not take as results
- Evidence: the source's parallel script calls `ops.printModel` and `PLOT_2D_FRAME` in its main process, after the jobs have run. In a fresh main process the model has no nodes and no elements, and `printModel` writes a 391-byte file with no model in it (checked with openseespy 3.8.0). The conversion does not reproduce those outputs, and its README says so.
- Rule: in a parallel or multi-process version, check which calls run in the main process and what model they see. A call on an empty model produces an empty output, which is not a result.

## 2026-11-26 — SalarDelavar_CQC_Response_Spectrum_Analysis (response spectrum analysis with CQC combination, 2D frame)

### 110. A source label can name another unit than the numbers beside it, and an unconverted mass can put the period outside the given spectrum: check both before choosing a reading
- Evidence: the source's spectrum plot labels Sa in g, but its values are in m/s2: the plateau 4.903 is 0.5 x 9.806, and 1.9612 and 3.72628 are 0.2 and 0.38 x 9.806. Its mass is labelled [kg] and used as written, which is 500000 N.s^2/mm per node; the first period is then 38.3 s, beyond the 6 s end of the spectrum. Reading the mass in kg (divided by 1000) and the spectrum in m/s2 (times 1000) gives a first period of 1.21 s, inside the range. The as-written run is kept as a check.
- Rule: check each label against its numbers (a plateau that is a round multiple of g in m/s2 shows the unit), and check that the implied period falls inside the given data before adopting a reading. State the adopted reading as a judgement for the user, and keep the literal result.

### 111. A variable reused for an output file name makes a source read the wrong quantity: trace which file each printed result comes from
- Evidence: the source assigns `filename` to three recorder files in turn, so when its TEST 00 and TEST 01 read the file, it is the beam's file (element 3), not the column's, while its docstring and its TEST 02 report the column base moment. Its TEST 01 prints the same values as TEST 00, because the list it reads is built from a file that still holds the TEST 00 rows first.
- Rule: when a source reuses a variable for output paths, find the file each read uses, and check each printed value against the quantity its label names. A repeated printed value is a finding to trace, not a confirmation.

### 112. A response-spectrum call over all modes stores no element response: read each mode with its own call
- Evidence: after `responseSpectrumAnalysis` without `-mode`, `eleResponse` returns -5.6 x 10^-7 N.mm for the column moment, in both the Path and the list forms, while the mode-by-mode calls return the mode responses (-1.5447 x 10^9 N.mm for mode 1 with the converted inputs). The source's all-modes values exist only in its recorder, which AGENT.md §4 forbids.
- Rule: after a combined analysis call, read the element response once to see what it stores. When the source relies on a recorder for per-mode values, convert to a per-mode loop with one ODB step per mode.

### 113. A combination coefficient built on an eigenvalue ratio: check its argument against the formula, and check whether the affected modes take part
- Evidence: the source's CQC function passes b = lambda_i / lambda_j, a ratio of eigenvalues (omega^2), where the standard coefficient takes the frequency ratio omega_j / omega_i. The converted model keeps the source's function and checks the standard form. Both give 1.5446530596 x 10^9 N.mm here, because the second mode has no X participation (Gamma_2 = 0), so the error does not change this result.
- Rule: check a correlation or combination coefficient's argument against its published formula. Where the argument is wrong, check which modes take part: if none of the affected pairs do, the error has no effect on the result, and the README should say so.

### 114. A linear modal calculation runs no solver iteration, so the source's solver setup need not be carried over: state the exception to the SmartAnalyze rule
- Evidence: the source sets constraints, numberer, system, test, algorithm, integrator and analysis("Static") before its modal and spectrum calls. A probe with the analysis object set and without it gave the same column moment to 1 x 10^-15 (relative). AGENT.md §10 lists one exception, for LoadControl gravity, and none for this calculation, so the conversion calls no ops.analyze, takes one ODB step per mode, and records the choice in the README for the user to confirm.
- Rule: before carrying over a source's solver setup, check whether the command iterates at all. Where it does not, leave the setup out, and state in the README that SmartAnalyze does not apply.

## 2026-11-26 — SalarDelavar_Creep_And_Shrinkage_Analysis (creep and shrinkage of a 2D RC frame under a time-scaled load)

### 115. A Linear load series advanced by a LoadControl time step scales the load with the analysis time: check the load factor against the stated loads before reading the response
- Evidence: the source's loads sit on a Linear time series, and its analysis advances the time with LoadControl steps of 25 days, so the load factor is the analysis time, 28 + 25n. At every step the base shear and axial force equal 2 N and 20 kN times that factor, so the stated 10 kN per node has grown to 1853 times its value at 5 years, and the concrete passes its compressive strain limit from day 203.
- Rule: for a time-dependent analysis, check the load factor against the stated loads at each step before reading the response. A load that scales with the analysis time is a modelling choice to state and check, not a default.

### 116. A helper that receives an argument and overrides it: reproduce the source's printed values to find which value it used
- Evidence: the source's section function takes Kfc as an argument, but its first lines set Kfc = 1.2, so the beam's call (1.1) has no effect. The source's printed values are reproduced exactly only with 1.2 for the beam, which confirms what the function does. The conversion uses the named value and keeps a check run at 1.2 that reproduces the source to 1 x 10^-9.
- Rule: check that each argument a helper receives is used. Where a call's value and the helper's computed value differ, reproduce the source to see which one it used, then state the value adopted and its effect.

### 117. A first analysis whose return code is not tested can carry an unconverged state forward: give every analysis the same convergence check
- Evidence: the source does not test its first analysis, at the creep age (load factor 28). With the beam at Kfc 1.1 that analysis returns -3 on OpenSees' default test, and the steps that follow start from it. The conversion gives it the source's fallback ladder, which converges on the first attempt. The check run (Kfc 1.2) converges on the default test and matches the source exactly, so the added check changes nothing where the source converges.
- Rule: test the return code of every analysis, including the first, and record the attempts. Keep a check run that follows the source's path, to show that the added check changes nothing where the source converges. (Qualified by LESSON 127 and LESSON 130: where the source does not test an analysis and its own results depend on the unconverged state, reproduce that state instead (LESSON 127). For a run the source does not perform, compare its early response with a converging run before accepting an unchecked start (LESSON 130). The creep model's main runs keep the ladder.)

### 118. A corotational analysis applies loads at deformed positions: a moment check about the origin must use the displaced positions of the loaded nodes
- Evidence: with the loads at their undeformed positions, the moment balance about the origin has a relative residual of 5.8 x 10^-5 in every run. With the loaded nodes at their displaced positions (node 3 at (u_3x, 3000 + u_3y) and node 4 at (7000 + u_4x, 3000 + u_4y)) the residual is 5 x 10^-13. The difference is the moment of each vertical load through its node's sideways displacement.
- Rule: for a large-displacement analysis (corotational or P-delta), check moment equilibrium with the displacements of the loaded nodes. Report the undeformed residual as a displacement effect, not as an error.

## 2026-11-26 — SalarDelavar_Creep_And_Shrinkage_Period_Analysis (structural periods during creep and shrinkage)

### 119. A period labelled as the minimum or maximum of several computed modes names a mode: say which mode each one is
- Evidence: the source's period plot labels its curves as the minimum and maximum periods, computed as the smallest and largest of four modes from the eigenvalue analysis. The smallest is a vertical mode of the top nodes (about 0.0132 s, nearly constant over the 5 years), and the largest is the first sway mode (0.133 to 0.155 s). A reader would take the minimum for the shortest period of the lateral response, which it is not.
- Rule: when a result is the minimum or maximum over several modes, state which mode it is, from the mode shapes, and check it against the lateral and vertical periods separately.

### 120. A figure's x and y must come from the same analysis: check the run of each array before reading the figure
- Evidence: the source plots the Steel01 displacements against the periods of the Hysteretic run, because its call for the Steel01 run discards its period results (`_, _`). The two runs have identical periods here, so the figure looks right, but it would show wrong pairs for any run that differed. The conversion plots each run against its own displacement.
- Rule: for each x-y pair in a figure, check that both arrays come from the same analysis. This extends LESSON 102.

### 121. A generalised eigenvalue solver with massless DOFs: check its finite eigenvalues against static condensation of the massless DOFs
- Evidence: the source's periods use `ops.eigen('-fullGenLapack', 4)` with zero rotational masses. On an elastic check frame with the same nodes, members and masses, the four eigenvalues agree with numpy's static condensation of the massless DOFs to 3.6 x 10^-14 (relative), for the SI mass and for the source's mass, and they scale exactly as 1/mass.
- Rule: where a model has massless DOFs, compute the finite eigenvalues by static condensation in numpy and compare them with the solver on the same frame. Use an elastic frame of the same layout, so that the check does not depend on the nonlinear state.

## 2026-11-27 — SalarDelavar_Reversed_Cyclic_Pushover_Frame (reversed cyclic pushover of a reinforced-concrete frame)

### 122. An imposed history: check its peak against the amplitude the source names before reading the response
- Evidence: the source builds each cycle's amplitude as i^2 times a scale, and it subtracts the previous cycle's whole array before the arrays are concatenated. The increments therefore accumulate to a peak of 410.7 mm, while the source's `max_value` names 80 mm. The converted model reproduces the peak exactly, so the README states the protocol's effect rather than the amplitude the source names.
- Rule: for a protocol built from arrays, check the peak of the imposed history against the stated amplitude before reading the response, and say which one the run imposes.

### 123. A solver's recovery settings persist after the first recovery: reproduce the settings in force, not the helper's defaults
- Evidence: the source's fallback ladder runs once, at the first zero increment, and sets the test (NormDispIncr, 1e-6, 5000 iterations) and the algorithm (KrylovNewton with `-initial`) for the rest of the run. The converted model first used the helper's default test (EnergyIncr, 1e-10), which gave a step-2 base shear 1e-3 N away from the source. With the source's settings, steps 2 and 3 agree to 1e-16, and all 30,000 steps of both runs agree with the source's table.
- Rule: when a converted solver replaces a source's recovery path, find which settings the source has in force after the recovery and start from those, not from the helper's defaults. Check against the source at the first few steps.

### 124. Pass the source's increments unchanged: a difference of cumulative targets rounds them and can move the solver's path
- Evidence: the first version passed the difference between two cumulative displacement targets (SmartAnalyze's static_split). That rounds each increment at about 10^-13 mm. The two versions agreed for the first 1501 steps and first differed at step 1502, and the difference then grew to about 2 x 10^-7 of the peak responses. Passing each increment unchanged removed the difference over the full run.
- Rule: pass the source's increments to the solver exactly as the source passes them. Increments derived as differences of accumulated values can differ at the rounding level, and a loose convergence test can turn that into a different converged state.

### 125. A force-balance check must use the solver's own convergence tolerance, not a tighter value
- Evidence: the source's test (NormDispIncr at 1e-6) bounds the displacement increments, not the force unbalance, so the base reactions balance the reference load only to about the displacement tolerance times the stiffness. The residuals are 10^-8 to 2 x 10^-7 relative. A check at 10^-9 would fail on the source's own settings, for a reason unrelated to the conversion.
- Rule: set the tolerance of a balance check to the test the solver uses, and state that tolerance in the check's report line.

### 126. Python floats and numpy differ at zero: a ratio with a zero denominator raises in Python but gives NaN or inf in numpy
- Evidence: the cyclic source computes its secant stiffnesses with numpy, so the first zero increment gives 0/0 = NaN without an error. The converted model's Python floats raised ZeroDivisionError at step 1 of the first run. The fix is a helper that uses numpy's division, which gives the same NaN and inf as the source.
- Rule: where a converted script takes a ratio that the source computes with numpy, use numpy's division (or check the denominator), so that a zero gives the source's NaN or inf rather than an exception.

## 2026-11-27 — SalarDelavar_Creep_And_Shrinkage_Sensitivity_Rebar_Cdepth (sensitivity of creep and shrinkage to rebar diameter and column depth)

### 127. An analysis the source does not check can leave an unconverged state for the steps that follow: reproduce that state, and do not add a check that changes the results
- Evidence: the source's analysis at the creep age is unchecked. It does not converge in 10 of the 36 cases (return code -3), and the load steps then start from its unconverged state, which the source's table reflects. The first converted sweep ran a ladder there, as the creep model does (LESSON 117). That changed those 10 cases by up to about 7 % in the over-strength factor and 13 % in R, and the sweep stopped matching the source. Keeping the source's behaviour and recording each return code reproduces all 36 cases exactly.
- Rule: before adding a check to an analysis the source does not check, compare the sweep with the source. If the source's results depend on the unconverged state, keep that state, record the return codes, count the cases, and put the choice to the user.

### 128. Python prints and the solver's C output interleave in a redirected file: attribute a solver message by the solver's own step, not by its line position
- Evidence: in the source's stdout, redirected to a file, the solver's failure messages sat after Python lines that belong to a later case. Python buffers its prints and the solver writes directly, so the file's order differs from the order of the run. Counting messages per case by line position therefore gave the wrong cases. The solver's own load factor (53 at the first load step) identified the case and the step.
- Rule: when attributing solver messages to a case or a step in a redirected log, use the solver's own step or load factor, not the position of the line, and do not trust the order of lines written through different buffers.

### 129. To find where two codes first disagree in a sweep, rule out carry-over with one case run alone, then compare every solver call of that case
- Evidence: four of the 36 cases disagreed with the source's table. Running the source's own function for one of them in a fresh process reproduced its table value, so the source's results do not depend on the earlier cases. Recording every analysis call of that case in both codes showed the first difference at the creep-age call: both returned -3, and only the converted model re-solved it. The fix followed from that call, not from the fitted values.
- Rule: when two codes disagree in a sweep, run one case alone in each to rule out carry-over between cases, then record every solver call of that case in both and compare the first call that differs.

## 2026-11-27 — SalarDelavar_Creep_And_Shrinkage_Analysis (revision of LESSON 117 under the source's unchecked creep-age analysis)

### 130. A source-faithful policy applied to a run the source does not perform can dominate that run: compare its early response with a run that converges before accepting it
- Evidence: the creep model's main runs use the beam's named confinement value of 1.1, which the source never computes (its effective value is 1.2). Applying the source's unchecked creep-age analysis to them (LESSON 127) left the first load steps from an unconverged state. The displacement at day 53 fell from 0.479 mm (in the check run at 1.2, and in the earlier version with the ladder) to 0.0078 mm, and the fitted Steel01 ductility rose from 1.78 to 1.90. The equilibrium checks still pass, because each step is in equilibrium with its own state. The ladder was restored for these runs on review. The sensitivity sweep keeps the source's unchecked behaviour, because its own table depends on it (LESSON 127).
- Rule: when a source-faithful policy is applied to a run the source does not perform, compare that run's early response with a run that converges, such as the check run, before accepting the policy. Treat equilibrium checks as necessary, not sufficient.

## 2026-11-27 — Approval of the AGENT.md §3c exception for the creep-family models (creep, period and sensitivity)

### 131. A permitted exception needs its approval recorded where the model is documented: record the date and the scope in the README, the catalogue entry and the lessons
- Evidence: the creep, period and sensitivity models run load-controlled steps as manual `ops.analyze` loops, because SmartAnalyze's static mode forces displacement control (LESSON 53). AGENT.md §3c and item 22 allow such a loop only with documented approval. The user approved it for the three models on 2026-11-27. The approval is recorded in each model's README (Note 3) and in its catalogue notes, as LESSON 53 records its own approval.
- Rule: when a permitted exception is approved, record the date and the scope (the models and the loops it covers) in each affected README and catalogue entry, and add the approval to LESSONS, so that the audit item can be checked against the record.

## 2026-11-28 — SalarDelavar_Ductility_Damage_Index_Confinement_Constant (2D fibre frame, pushover and time history with a ground-motion initial velocity)

### 132. A transient that re-creates its analysis at every step applies a ground motion's initial velocity again at every step: compare the first steps with the velocity offset before anything else
- Evidence: `SmartAnalyze.TransientAnalyze` calls `ops.analysis(...)` before each step, which re-applies the `UniformExcitation -vel0` (IV0_X = 5e-4 mm/s). The converted displacement after k steps is larger than the source's by k x DT x IV0_X (k x 5e-6 mm for k = 1 to 5), and the velocity at step 1 is larger by IV0_X. A plain `ops.analyze` loop in the source's order reproduces the source's full 1501-row table to 6e-15 of each column's peak. Eight other converted models combine `TransientAnalyze` with a `-vel0` pattern (the Foot Bridges 01 to 03, Cable Suspension Bridge 04, Concrete Column Joints Contact, Confinement Nonconstant Elastic Or Inelastic Frame, DDI Confinement Enhancement and DDI Confinement Rigid Roof); they have not been checked.
- Rule: when a converted transient differs from the source by an offset that grows with the step and matches the initial velocity times the step, suspect the per-step re-creation of the excitation first, and test a plain loop in the source's order. A plain loop is a manual-loop exception under AGENT.md §3c, so it needs the user's approval.
- Qualified by LESSON 137: the velocity is not re-applied at every step. It acts once, when the converted run creates its analysis after the pattern, and the source's order does not apply it (see LESSON 137).

### 133. A check placed in a branch the record cannot take is no check: give that branch a synthetic case
- Evidence: the damping closed form was compared with `fsolve` only when the record had two or more positive local maxima. This record has 23 local maxima, six of them zero or negative, so the source's guard applied and the comparison never ran; the validation passed on the guard alone. A synthetic record with a log decrement of 0.2 now exercises the closed form in every run, and it agrees with `fsolve` to the printed digits.
- Rule: when a reference case cannot reach a validation branch, add a synthetic case that does, and count it as a check. Report a check that did not run as not run, not as passed.

### 134. A ratio whose divisor passes through zero differs by the divisor's relative difference: judge it by its driver before looking for a model error
- Evidence: the secant stiffnesses |V/u|, |N/v| and |M/theta| differ from the source's table by up to 8 % of their peaks, while the displacements and forces agree to 1e-4 of their peaks. At the worst rows the divisor is 0.005 mm, 9e-5 mm and 4e-6 rad, and each stiffness differs by the same order of relative amount as its divisor (2.9 % against 2.8 %, 33 % against 49 %, 5.9 % against 6.4 %). The ratio inherits the absolute difference of its divisor and divides it by a value near zero.
- Rule: when a derived ratio differs from the reference more than its inputs do, compare the ratio's relative difference with its divisor's at the same row. If they match, the ratio is an amplified input difference, and the comparison should be made on the inputs.

### 135. A comparison that reads a step-keyed log must take the first printed line of each step and check the number of steps found
- Evidence: the source's stdout held later lines of the form `12000 0 0`. My comparison kept the last match for each step, so step 12000 was compared with zero and showed a difference of 588.5 mm, where the model agrees with the source to 1e-16. A line for step 13380 also carried a warning on the same line, so an end-anchored pattern dropped it. Taking the first match for each step and matching the numbers by prefix made all 13,500 steps agree.
- Rule: when comparing with a step-keyed log, take the first printed line for each step, match the numbers by prefix, and assert how many steps were found before comparing. A single large mismatch is a parsing fault until the raw line shows otherwise.

## 2026-11-28 — Approval of the AGENT.md §3c exception for the DDI-family transients (constant, rigid roof, enhancement, nonconstant)

### 136. A permitted exception needs its approval recorded where the model is documented: the transient of four models becomes a manual loop in the source's order
- Evidence: on 2026-11-28 the user approved switching the transient of four DDI-family models to a manual `ops.analyze` loop, with the analysis created in the source's order (before the Rayleigh call and the ground-motion pattern) and NormDispIncr and Newton set explicitly. The scope is the transient of the constant, rigid roof, enhancement and nonconstant models (the nonconstant elastic and inelastic runs). Their pushovers and the other models keep SmartAnalyze. The reason is LESSON 137: SmartAnalyze's transient applies the ground motion's initial velocity, which the source's order does not apply.
- Rule: record the approval, its date and its scope in each affected README and catalogue entry, and here (LESSON 131), so that the audit item can be checked against the record.

### 137. An offset that matches an input can be tested by removing the input: set the initial velocity to zero, and compare with the plain loop in the source's order
- Evidence: LESSON 132 attributed the offset to re-applying the initial velocity at every step, and that was wrong. Re-creating the analysis before every step gave the same run as creating it once. With the initial velocity set to zero, the SmartAnalyze run of each DDI-family model equals the plain loop in the source's order, with zero difference in every column. The initial velocity is therefore the whole difference. In the source's order it has no effect; in the converted order (the pattern and the eigen call before the analysis is created) it acts, and the first-step displacement offset is the initial velocity times the step (5.0e-6 mm). The plain loop reproduces the constant model's source table to 6e-15 of each peak. The nonconstant numpy replica had started from the initial velocity to match the SmartAnalyze run; it now starts from zero velocity, as the plain loop does. Concrete_Column_Joints_Contact and Bridge_04 apply the velocity in their source's order as well, so their SmartAnalyze runs agree with their plain loops.
- Rule: when a converted run differs from its source by an offset that matches an input, set that input to zero in the converted run. If the run then equals the plain loop, the input explains the offset. Compare the order in which the source creates its analysis with the order of its patterns and eigen calls before attributing the offset to the solver.

## 2026-11-28 — Plain transient loops need a step-count check (the four DDI-family models)

### 138. A plain transient loop has no convergence retry: check the recorded step count, or a failed step shortens the record without an error
- Evidence: SmartAnalyze retries a failed step with other algorithms, test settings and smaller steps. A plain `ops.analyze` loop breaks at the first failed step and returns a shorter history, which the report would otherwise accept silently. The four switched transients now compare the recorded step count with the requested count in their validation (a check in the constant model, PASS/FAIL lines in the rigid roof, enhancement and nonconstant models). All of them completed every step: 1,501 of 1,501, and 5,000 of 5,000 for each of the other runs.
- Rule: every plain transient loop must check its recorded step count in its validation and report a shortfall as FAIL, and its README must say that the count is checked.

## 2026-12-03 — RC_Pad_Foundation_Crane_Shoe (3D ASDShellQ4 pad on Winkler springs under a crane shoe)

### 139. A shell's stress output needs its own check: a correct tip deflection does not show that the stress resultants are recovered
- Evidence: on a cantilever strip (L 4000, b 1000, h 600 mm, P 1000 N), ShellMITC4, ShellDKGQ and ShellNLDKGQ gave tip deflections within 3 % of beam theory, yet their stress resultants were zero at every Gauss point of a loaded element. ASDShellQ4 with ElasticMembranePlateSection gave a tip deflection 1.1 % below beam theory and a root moment of 3805 N.mm/mm, against 3894 from statics (P(L - x)/b at the Gauss points' x). Its 32 values are 4 Gauss points x 8 resultants: N11, N22, N12, M11, M22, M12, Q13, Q23.
- Rule: before a shell element is used for stresses, check its stress resultants on a cantilever against statics (the root moment per unit width P(L - x)/b at the Gauss points), not only its deflection. A zero from an element with no stress output is a missing result, not a zero stress.

### 140. A solid brick locks in bending, and inverted nodes reverse its sign: check the tip direction, then deflection and root stress against beam theory
- Evidence: a stdBrick strip (8 x 2 x 3 elements, the same cantilever, nodes 5-8 above nodes 1-4) deflected 0.03551 mm against beam theory 0.04679 mm (bending plus shear; ratio 0.759), and its root-element Gauss-point sigma_xx averaged about 0.78 of beam theory at the same points. bbarBrick deflected 0.03693 mm (ratio 0.789) and returned zero stresses. With nodes 5-8 below nodes 1-4 the elements are inverted: both bricks then moved upward under a downward load (+0.0355 and +0.0369 mm), and those magnitudes match the correctly ordered runs.
- Rule: order brick nodes so that 1-4 run counterclockwise seen from the side that 5-8 lie on (right-hand rule). Then test a solid element on a cantilever: check that the tip moves the right way, and compare its deflection and root stress with beam theory. A stiff tip shows shear locking, and a missing stress output is a missing result.

### 141. A Winkler bed calibrated to a flexible rectangle's centre settlement must pass a uniform-load patch test before its stresses are read
- Evidence: ks = 1/s_c, where s_c is the centre settlement of the flexible 18.9 x 13.1 m rectangle under unit pressure (Bowles; the Timoshenko and Goodier corner form), gives ks = 1.2573 MN/m3 at E_s = 20 MPa. With self-weight alone every node settles gamma H / ks = 11.453 mm, with a relative deviation of 9e-11. The support reactions balance the applied 5.847 MN to 6e-11, and so do the spring forces.
- Rule: for a plate on Winkler springs, run the patch test (a uniform load gives the uniform settlement q/ks at every node) and the reaction balance before reading any stress. A failure there means the springs or the loads are assembled wrongly, whatever the stresses look like.

### 142. A 2D plate on springs under a strip-like load needs a 1D beam-on-foundation magnitude check, and the strip value is not a bound
- Evidence: an infinite strip 1.3 m wide on the same springs (D = E h^3/(12(1 - nu^2)) = 4.83e11 N.mm, beta = (ks/(4D))^(1/4) = 1.60e-4 /mm, Hetenyi's solution) has a centre moment of 274.6 kN.m/m and a flexural stress of 4.58 MPa. The 2D model gives 3.69 MPa with the shoe's 11.7 m side along x, and 4.60 MPa with it along y. The strip value lies between the two orientations, so it is a magnitude check, not a bound.
- Rule: compare a 2D plate result under a strip-like load with the infinite-strip value on the same springs. Agreement in magnitude is a check. A large departure needs an explanation before the result is accepted.

### 143. A permitted exception needs its approval recorded as given or pending: do not write it as approved until the user approves it
- Evidence: the pad model solves one linear step with a manual `ops.analyze` loop (LoadControl and Linear), the AGENT.md 3c/10 exception. Audit item 22 asks for its documented approval. The user had not approved it when the model was built, so the README, the catalogue notes and this entry first recorded it as pending. On 2026-12-03 the user approved it for this model only, and the three records now give that approval with its date and scope. LESSONS 131 and 136 record earlier approvals in the same form.
- Rule: when a model uses a permitted exception, record its status in the README, the catalogue entry and here, either as approved with its date and scope or as pending. Write "approved" only after the user gives the approval.

### 144. An elastic concrete stress above the cracking strength is not a design stress: report the moment against the cracking moment and state that the section cracks
- Evidence: the pad's elastic bottom-fibre stress under the shoe is 3.69 MPa (M = 221.6 kN.m/m), above the cracking strength f_r = 3.40 MPa (cracking moment f_r h^2/6 = 203.8 kN.m/m). The model reports the uncracked value and flags it as cracking. A draft README gave an indicative steel area of about 1,100 mm2/m with "f_y 500 MPa, lever arm 0.9d". Those inputs give about 960 mm2/m (221.6 kN.m/m over 500 MPa times 0.9 x 515 mm); 1,100 needs a steel stress of 0.87 f_y, which was not stated.
- Rule: for a plate section whose elastic stress exceeds f_r, report the moment against M_cr = f_r h^2/6 and state that the section cracks. Quote any steel area with every input (f_y, lever arm, steel stress), label it indicative, and recompute it from those inputs before it is written down.

## 2026-12-04 — RC_Pad_Foundation_Crane_Shoe report-faithful update (650T crawler crane foundation, DOC-P103-DES-CF-0290-RD)

### 145. OpenSeesPy rejects numpy integer tags: cast grid indices to int before any ops call
- Evidence: the first run stopped at the first spring material with "WARNING invalid tag for uniaxialMaterial Elastic" and then OpenSeesError. The tag was built from numpy integers returned by np.argwhere. Casting the node and element tag helpers to int let the run finish.
- Rule: wrap every index passed to an ops call (node, element, material or load tag) in int(). Read the first warning in the log before the traceback.

### 146. A linear load's slope term must be scaled to the model's length unit: a slope term lost by a 1000-fold unit slip moved the total by its own integral
- Evidence: in an earlier version the slope terms of the linear track and counterweight patterns were 1000 times too small, so each linear pattern kept only its uniform part. The SLS-8 total was then 12 234 kN, against 11 249 kN with the slopes (both with the whole-slab steel-mat load of LESSON 151). The 985 kN difference equals the Live-8 slope on PB (7.07 kPa/m x 60.75 m3 = 430 kN) plus the counterweight slope (22.42 kPa/m x 24.80 m3 = 556 kN), so the terms were lost. After the fix the four patch totals match Table 2-4 to within 0.04 %.
- Rule: check each load pattern's total against the report's own totals before reading any response. validation.txt now has a patch-total check (tolerance 0.5 %). The report's tonnes use 1 t = 10 kN.

### 147. An index-0 boundary condition is wrong when the grid extends beyond the body: select edge nodes by coordinate
- Evidence: the grid's first row was the counterweight block's south edge (y = -8.165 m). So node index (0, 0) was not the slab corner and was not an active node. The restraints and the wall edges now use the slab edge coordinates.
- Rule: find restraint and edge indices with np.argmin on the coordinate, not with the fixed index 0, whenever the mesh extends beyond the body.

### 148. A re-entrant corner makes the one-way shear maximum singular: report it beyond a stated distance, not as a converged value
- Evidence: the counterweight meets the slab at two 270-degree re-entrant corners. The shear resultant rises toward them about as r^(-1/2): 1 003 kN/m on the 0.5 m mesh and 1 473 kN/m on the 0.25 m mesh at the corner (ULS-3). Beyond 1.0 m the values are 474 and 608 kN/m (a 22 % change, failing the 15 % check). Beyond 2.0 m they are 280 and 358 kN/m. Flexure converges to 1.9 % and settlement to 0.1 %.
- Rule: with a re-entrant corner in the mesh, do not compare the global shear maximum with a design value. Report the maximum beyond a stated distance, show its sensitivity to that distance and to the mesh, and record a failing convergence check as a failure.

### 149. Cite the PDF page the user sees, not the printed footer: the offset between footer and PDF index changes inside the report (+2 up to PDF 24, +7 from PDF 35)
- Evidence: the report's footers read "Page N of 255" (printed numbers). The PDF has 262 pages. Footers checked: printed 4, 6, 7, 9, 21 and 22 are PDF 6, 8, 9, 11, 23 and 24 (+2); printed 28 to 31, 39, 40, 67, 68 and 254 are PDF 35 to 38, 46, 47, 74, 75 and 261 (+7). PDF 29 to 31 have no footer. So printed 67 is PDF 74, printed 68 is PDF 75, and printed 254 is PDF 261. The flexural design table (ULS-3 838, ULS-4 540, ULS-7 408, ULS-8 391 kN.m/m) is on PDF 74 (printed 67). The extracted text joined the ULS-8 label onto the 838 line, so the rendered PDF 74 was read to confirm the row labels. The shear table is on PDF 75 (printed 68), and the surcharge summary is on PDF 261 (printed 254).
- Rule: the user refers to PDF pages. Locate each table by its PDF page index with a text search, confirm the values on the rendered page when extracted text joins labels to values, and cite the PDF page with the printed number in brackets. The offset is not constant, so read the footer on each cited page rather than applying one offset.

### 150. A Winkler bed can match the total and miss the peak: test the peak against the average and the report's bound before blaming the plate
- Evidence: the model's SLS-8 total soil reaction (10 514 kN, in equilibrium) is correct, but its peak (64.5 kPa) is 2.2 times the report's 29 kPa. If 29 kPa is the slab maximum, the soil total cannot exceed 7 610 kN, so at least 2 903 kN must be carried outside the soil. Walls on the north and south edges take 3 244 kN and bring the average soil pressure to 27.7 kPa, but the peak stays at 59.6 kPa, and 46 soil springs go into tension. Walls on the east and west edges take 878 kN and leave the peak at 65.5 kPa (LESSON 152).
- Rule: when a total matches and a peak does not, compare the peak with the average and with the report's bound before changing the plate. Linear springs need a check for tension. A compression-only spring would need iteration, which the approved one-step linear solve does not do.

### 151. A dead load must follow the report's footprint: the steel mats cover 82.8 m2 under the crawler, not the whole slab
- Evidence: the model spread the steel-mat self-weight (0.43 t/m2, 4.3 kPa) over the whole 253.8 m2 slab, which is 1.09 MN. Table 2-4 gives the crawler's support as six steel mats of 2.3 m x 6 m, and the GBP calculation gives 6.00 t and 13.8 m2 per mat: 36 t (0.36 MN) on 82.8 m2. Table 2.2 applies the SDL pattern to two area objects, whose outline the report does not give. The model now places the six mats side by side under the 6.0 m track band PB. That layout is an inference. The change lowers the SLS-8 load from 11 249 kN to 10 514 kN.
- Rule: check each dead-load pattern's total against the weight the report gives (here 36 t), and place it on the footprint the report gives. State any inferred layout.

### 152. A support that saturates cannot explain a peak: scan its stiffness before crediting it with the difference
- Evidence: for SLS-8 the wall reaction levels off as the line stiffness rises. On the east and west edges the wall takes 746, 878 and 893 kN at 1e5, 1e6 and 1e7 kN/m per m, and the peak stays at 65.4 to 65.5 kPa. On the north and south edges the wall takes 2 599 to 3 332 kN, and the peak falls only from 60.6 to 59.4 kPa. A wall node at 1e6 is about 200 times a soil node, so further stiffness adds little.
- Rule: scan a support's stiffness over several decades before crediting it with a difference. When the load and the peak stop changing, the support is not the cause.

### 153. A zero-reaction zone in a report's contour plot marks a support, not a soft spring: find it before tuning the soil
- Evidence: the SAFE soil plots for SLS-3, SLS-4, SLS-7 and SLS-8 (PDF 54 to 57, printed pages 47 to 50) show about zero soil pressure along a strip at x −1.2 to 0 m, for the full slab length. In SLS-3 the zero zone holds under the PA track. The as-built model has soil springs under the strip, so its peaks sit beside it at 64 to 74 kPa (the report's East & West side-slab maxima are 22 to 38 kPa). Doubling ks moved the SLS-8 peak by 13% only. The strip's stiffness scan, which LESSON 152 asks for, runs from no support to 1000 x ks: 76.5 kPa with none, 39.6 at 10 x ks, 35.9 at 80 x ks and 35.8 at 1000 x ks. The peak changes across that range, so the strip accounts for most of the gap, and its stiffness matters only up to about 80 x ks. A line support of that stiffness gives SLS-3, SLS-4 and SLS-8 side-slab maxima of 1.13 to 1.23 times the report, at SAFE's places.
- Rule: before tuning soil stiffness to a report's peak, read the zero-reaction zones of its contour plots. Loaded ground with no reaction is carried by a support, and the springs around it then carry too much. Scan that support's stiffness as LESSON 152 requires.

### 154. A harness that changes the model must reproduce the saved base before its variants are read
- Evidence: the first run of a new check script removed the strip springs in every case, including the base. Its "as built" rows gave 76.5 kPa for SLS-8, which is the no-support case; the saved base is 64.5 kPa. The variant rows looked plausible, and the mismatch showed only when the base was compared with the saved summary. After the fix, the as-built values matched the saved ones to 0.1 kPa.
- Rule: before reading any variant from a new harness, run the saved base through it and compare each saved value (peak, location, totals) with the saved summary. A harness that changes the spring set must apply the change only when the case asks for it.

### 155. Halving the slab modulus E gives the same soil pressures as doubling ks, because only the ratio E/ks sets them
- Evidence: in the as-built model, halving E alone and doubling ks alone gave the same SLS-8 soil pressures (peak 72.6 kPa, and every SLS case identical). Both changes halve E/ks. The stiffness matrix is one term in E plus one term in ks, and the gravity loads depend on neither, so the E-halved settlements are twice the ks-doubled ones. KS is doubled in the ks case, so the soil pressures (KS times settlement) match. The sensitivity table then had two identical rows, which looked like a copy error.
- Rule: when two sensitivity rows agree exactly, check whether the two changes scale the same stiffness ratio before suspecting the code. The identity holds while every stiffness term is proportional to E or to ks. Edge walls, set as an absolute line stiffness, are not, so it fails once they are present.

### 156. A peak must match in place as well as in size: an edge-wall fit with its peak in the wrong place is not evidence for a support (extends LESSON 150)
- Evidence: with edge walls at 10⁴ kN/m per m and an 80 x ks strip, the SLS-4, SLS-7 and SLS-8 peaks matched SAFE's sizes to within 0.98 to 1.37 times, but they sat at the south edge where the block meets the slab (x 5.5 to 5.75 m, y −6.67 m). SAFE's plot is much lower there. The rigid strip without edge walls is 1.14 to 1.23 times SAFE for SLS-3, SLS-4 and SLS-8, at SAFE's places, but 1.48 times for SLS-7, where the place does not match.
- Rule: compare the location of each peak with the report's contour plot as well as its size. A fit whose peak sits where the report's plot is low is a coincidence, not evidence for the support. LESSON 150 asks for the same comparison of the peak with the report's bound.

### 157. Compare a model peak with a report value over the same zone: the report's maxima may cover one zone only
- Evidence: the report's soil maxima (22.4 to 38.0 kPa) are for the East & West side slab (Appendix 4, PDF 261). The first comparison in this record took the whole-slab peak, which sits in the centre, and gave 1.7 to 3.3 times the report. Over the side slab, the as-built model is 1.1 to 2.5 times the report for all four cases and for three candidate zone boundaries (the report's boundary is not in its text). A centre strip alone does not close the gap, and no single wall stiffness fits all four cases. The as-built side-slab surcharge is 35 to 45 kPa effective, not the 51.5 kPa from the centre peak.
- Rule: before comparing a model peak with a report value, find the region the report uses for that value (zone, load case and units), take the model's maximum over that same region, and state the ratio for that region only. A ratio across two regions is not evidence for either model.

## 2026-12-08 — RC_Pad_Foundation_Crane_Shoe soil-pressure sensitivity (centre-strip D-wall variant)

### 158. An unreported support stiffness must sit on the flat part of its scan: the assumed 14 m D-wall depth gives about 225 x ks, past the 80 x ks where the peak stops changing (extends LESSON 153)
- Evidence: `model_variant_dwall_centre.py` takes the centre D-wall's axial stiffness as E/h with h = 14 m, the report's excavation depth. The report gives no wall stiffness. With E = 31 467 MPa the value is 2.25 N/mm3, about 225 x ks (10 MN/m3). The strip carries 46 to 62 % of the applied load in every run in the tables, for example 5 532 of 10 513 kN for SLS-7 with the block disconnected and E+W walls at 1e4 kN/m per m. The stiffness would fall to 80 x ks only at h of about 39 m.
- Rule: when the report gives no value for a support, check that the assumed value sits on the flat part of its scan (LESSON 152). If it does, the unreported value does not set the result. State the assumed value as an assumption.

### 159. A block option that fits one feature of a contour plot can break another: test each option against every feature the plot shows, not only the peak
- Evidence: with the centre strip and E+W walls at 1e4 kN/m per m, three block options give these results. (a) Block on its own ground, still connected to the slab: block soil 201 to 221 kN, and the peak is at the south edge (y -6.67 m, where the block meets the slab), 0.98 to 1.38 times SAFE. (b) No ground under the block, still connected: block soil is zero, as SAFE shows, but the south-edge peak rises to 1.18 to 1.69 times SAFE. (c) Block disconnected from the slab, on its own ground: the peak is 0.96 to 1.24 times SAFE and moves into the slab (y +1.25 to +1.75 m), but the block carries 1 092 to 1 137 kN on its springs, peaking at 132 to 190 kPa, where SAFE shows no soil pressure on the block.
- Rule: list every feature of the report's plot for the region (zero zones, the peak's place and size, the side maxima) and test each option against all of them. Record which feature each option fails. An option that fits the peak but puts load where the plot shows none is not accepted on the peak alone.

### 160. A wall side that the report's text and drawings place differently must be tested both ways: E+W and N+S walls give different peak places and sizes, so the side stays open until the drawings' north is confirmed
- Evidence: the variant's edge walls follow the report text, which labels them East and West. Drawings SK1361-C and SK1360-D (in Downloads, not in the repo) hatch the D-wall along the top and bottom edges of the plan, which are north and south in the figure frame. The 1200 mm centre segment on SK1361-C lines up with SAFE's zero-reaction strip at x -1.2 to 0 m (LESSON 153). The figures have no north arrow, so their compass direction is not checked. With the block disconnected at 1e4 kN/m per m, E+W walls give 0.96 to 1.24 times SAFE's peak in the four cases, with the peak inside the slab at y +1.25 to +1.75 m. N+S walls give 1.16 to 1.44 times, with the peak at the east or west end of the slab (x +6.4 to +9.5 m, or -9.5 m).
- Rule: test a wall placement on both the peak's size and its place. Do not switch the model's sides on one source. Record the choice as open until the user confirms the north of the drawings.

### 161. Mirroring an asymmetric load tests its orientation: the mirror moves the peak to the other end and raises it by about 60 %, so the orientation that fits the report's plot is kept
- Evidence: with the block disconnected and E+W walls at 1e4 kN/m per m, SLS-7 with Live-7 as modelled peaks at 27.8 kPa at x -5.67 m. Its outer 3 m (the candidate side-slab zone in the variant) reaches 27.1 kPa, 1.21 times SAFE's SLS-7 maximum of 22.4 kPa. With Live-7 mirrored, the peak is 44.9 kPa at x +5.75 m and the outer 3 m reaches 42.9 kPa, 1.92 times SAFE. At 1e5 and 1e6 kN/m per m the outer 3 m is 19.8 and 17.1 kPa as modelled, and 33.5 and 29.9 kPa mirrored.
- Rule: when an asymmetric load's orientation is in doubt, run its mirror through the same case and compare the peak's place and size with the report's plot. Keep the orientation that fits, and record the mirror result beside it.

### 162. A verified load leaves its gap in the response: compare the change between two cases on the same footprint with the report's change at the same points, not the levels
- Evidence: Live-3 is uniform and Live-7 linear over the same 11.7 x 2.0 m PA footprint (model.py lines 66, 82 and 84). SLS-3 and SLS-7 differ in that pattern and in the counterweight pattern that goes with it (CWT_UNI with Live-3, CWT_LIN with Live-7). With E+W walls at 1e4 kN/m per m and the block disconnected, the model's PA west-end maximum rises from 20.6 kPa (SLS-3) to 27.7 kPa (SLS-7), a change of +7.1 kPa. Its east-end maximum falls from 35.0 to 22.0 kPa, a change of -13.0 kPa. An earlier reading of SAFE's plots at the west end showed a fall, not a rise; it was not measured again here. The Live-7 definition is verified: its linear coefficients give 372.4 and 49.8 kPa at PA's ends and the 494.2 t total of Table 2-4.
- Rule: once a load is verified against the report's end values and totals, compare the change between two cases at the same points with the change in the report's plot. A level gap alone does not show whether the load or the response is wrong.

### 163. A drawn load box can be longer than the report's own numbers allow: take a patch's extent from its end pressures and linear coefficients, and read the drawn box as a check
- Evidence: Figure 4-3 draws the PA box 12.4 m long. Table 2-4's end pressures (372.5 and 49.9 kPa), with the linear coefficients, fix PA at x -5.35 to 6.35 m, which is 11.7 m (model.py lines 63 to 66). The 494.2 t total then checks that extent. The drawn PB and block footprints agree with the model to about 0.2 m, as read from the rendered figures.
- Rule: when a drawing and the report's numbers disagree on a patch's size, derive the size from the numbers and record the drawn value as the discrepancy.

### 164. A figure-measurement script can split one region when a dark zone interrupts its fill: check each measured extent against the drawn figure and read it by eye where they disagree
- Evidence: the grey-fill script used to measure the report's figures (kept outside the repo) finds each slab from its fill runs. On page 14 (Figure 4-6) a dark PB zone split those runs, so the measured slab extents were wrong. The figure's geometry was read visually instead.
- Rule: check every extent a script measures against the rendered figure before using it. Where they disagree, use the visual reading and say so.

### 165. A colour band read from a contour plot counts only above a pixel threshold, after the overlay wash and the labels are removed
- Evidence: the SAFE plots were sampled against their 15-band legend. The grey overlay wash, about alpha 0.19 per layer, was corrected first. A band counted only when it covered at least 2 % of the slab's pixels, and the labels and glyphs were excluded. These steps keep anti-aliased edges and glyphs from counting as bands.
- Rule: sample each band after the overlay and the labels are removed, apply a pixel threshold, and report the threshold with the result.

### 166. A layout-mode text extraction can misalign a table's columns: read the rows from the raw text and confirm each value on the rendered page
- Evidence: pdftotext 4.00 has no `-bbox` option. The `-layout` output of SAFE Tables 2.3 and 2.5 (report PDF pp. 47 to 48) was misaligned. The rows were read from the `-raw` output, which keeps their order, and the values were confirmed on the rendered pages.
- Rule: where `-layout` misaligns a table, use `-raw` for the row order, and confirm each value used in a comparison on the rendered page. Cite the PDF page as LESSON 149 requires.

## 2026-12-08 — RC_Pad_Foundation_Crane_Shoe north and south edge walls and block connection (south-wall fit)

### 167. A block connected to the slab carries its load through the slab and the edge walls, so an edge stiffness fitted with the block disconnected does not carry over to the connected block
- Evidence: with north and south D-walls at 1e6 kN/m per m, connecting the block changes its soil reaction from 1 092 to 1 137 kN (block on its own ground, disconnected) to 16 to 22 kN, and the N+S wall force from 974 to 1 254 kN to 2 146 to 2 514 kN. The south maximum rises from 0.78 to 0.88 kPa to 2.28 to 2.61 kPa (+1.5 to +1.7 kPa), and the disconnected value is below SAFE's south band in all four cases. The east and PA_E maxima fall by 1.0 to 1.2 kPa, the west and PA_W maxima rise by 0.05 to 0.12 kPa, and the north maximum does not change. With the block disconnected and the south wall at 1e5 kN/m per m (north 1e6), the south maximum is 4.96 to 5.44 kPa, in band for SLS-3 and SLS-8 only. Equilibrium is 1e-11 or less in every run compared.
- Rule: fit an edge stiffness with the block option that the model uses (connected, with its ground springs, as in `model.py`), and do not carry a value fitted under one block option to the other. Report the block soil and the edge-wall force beside each edge maximum, since they show where the block's load goes.

### 168. The block's own ground springs change only the south edge, by 0.25 to 0.29 kPa at 3e5 kN/m per m, and that moves SLS-7 out of its SAFE band
- Evidence: with the block connected, north 1e6 and south 3e5 kN/m per m, the south maxima are 6.76, 6.84, 5.89 and 5.93 kPa with the block on its ground (45 to 49 kN on its springs), and 7.02, 7.09, 6.18 and 6.20 kPa with no ground under it, for SLS-3, SLS-4, SLS-7 and SLS-8. The east maxima differ by 0.07 kPa and the PA_E maxima by 0.05 to 0.06 kPa; the west, PA_W and north maxima differ by 0.01 kPa or less. SLS-7's south value is 0.11 kPa below its band (6 to 8 kPa) with ground, and inside it without.
- Rule: state the block's ground option with every south-edge value, and test each option against every SAFE band before choosing one. Here the option decides SLS-7's south band.

### 169. A south-wall sweep is smooth in log-log, so two bracketing runs predict an intermediate run to within 0.1 kPa, and the prediction is a check on that run
- Evidence: with the block connected on its ground, the SLS-3 south maximum is 8.96 kPa at 2e5 and 4.59 kPa at 5e5 kN/m per m. The log-log slope p = ln(S_2e5 / S_5e5) / ln 2.5 is 0.73 for SLS-3 and SLS-4 and 0.71 for SLS-7 and SLS-8. From those two runs, the SLS-3 maxima at 2.5e5 and 3e5 are predicted at 7.61 and 6.66 kPa; the runs give 7.69 and 6.76 kPa. In all four cases the runs sit 0.07 to 0.10 kPa above the prediction, so the curve lies slightly above its chord in log-log space. The SLS-3 south maximum falls at every step: 8.96, 7.69, 6.76 and 4.59 kPa at 2e5, 2.5e5, 3e5 and 5e5, and 2.58 kPa at 1e6 (connected). Over 2e5 to 5e5 the east, west and PA maxima move by 0.4 kPa or less.
- Rule: predict an intermediate point of a stiffness sweep in log-log from the two runs that bracket it, and record the difference. A difference larger than the 0.07 to 0.10 kPa seen here is a reason to check the run before reading it.

### 170. A mean miss over six bands cannot rank fits within the reading precision: the south-3e5 options differ by 0.4 points on the mean, and their band membership differs more
- Evidence: as a summary measure of my own (not a report value), the mean |model/SAFE − 1| over six bands and four cases is 15.3 % for the south 3e5 run with the block on its ground, 14.9 % for the same run without ground, and 15.8 % for 2.5e5 without ground. The three means lie within 0.9 points. The SAFE south bands are 2.0 to 3.0 kPa wide (half-widths 1.0 to 1.5 kPa), about 15 to 20 % of the values. Band membership separates the options: with ground, the south 3e5 run is in band for SLS-3, SLS-4 and SLS-8 and 0.11 kPa below SLS-7's band; without ground, all four are in band.
- Rule: rank fits by band membership first, and use a mean only to order fits whose band results agree. Do not rank options whose means differ by less than the reading precision, and show the band table beside any mean.

### 171. A new harness parameter must reproduce the saved run it generalises before its values are read: the per-edge stiffness dict matches the saved N+S connected runs with both block options (extends LESSON 154)
- Evidence: `assemble` now takes a dict of edge stiffnesses in kN/m per m (N and S may differ). With both edges at 1e6, the dict path reproduces the saved tuple-path rows, `output_dwall_wall_sides_connected` and `..._noblock`, in all 16 compared fields for each case. Both checks print `CHECK PASSED` (`asym_check.log`, `ns_check.log`). Equilibrium is 1e-11 or less. Earlier in this record, a check that printed FAILED still exited with status 0.
- Rule: when a harness gains a parameter, run it at the saved value and compare each saved field before using new values. In a scripted check, test the printed PASS line, not the exit status.

### 172. A gap that no wall or block option moves lies outside the supports: SLS-7's west and PA_W maxima stay 40 to 90 % above SAFE in every run with north and south walls (extends LESSON 162)
- Evidence: in all eleven runs with a north and a south edge wall in this window (block disconnected or connected, with or without ground, south wall 1e5 to 1e6 kN/m per m), SLS-7's west maximum is 29.5 to 29.8 kPa against SAFE's 21.0 (+40 to +42 %), and its PA_W maximum is 28.4 to 28.5 kPa against 15.0 (+90 %). SLS-8's PA_W is 27.7 to 27.8 kPa against 23.75 (+17 %) in every run. The E+W run at 1e4 gave 27.7 kPa for SLS-7's PA_W (LESSON 162). The north row is 26 to 34 % below SAFE's midpoints in every run and does not move with the south wall; whether that is within its band's reading precision is not checked here.
- Rule: when a gap survives every support option tested, look outside the supports before tuning them again: check the load's place in that zone against the report's plot (LESSON 162) and the ground response there. The cause is not yet isolated.

### 173. A south-wall stiffness fitted to SAFE's bottom row is a calibration, and it holds only if that row is the plan's south edge, which is still open (extends LESSON 160)
- Evidence: the south wall at 2.5e5 to 3e5 kN/m per m (north 1e6) is fitted to the south band of the SAFE plots, the bottom row of each figure. The report gives no edge D-wall stiffness. `K_WALL` in `model.py` (1e6 kN/m per m) is a sensitivity parameter and is unchanged. The report's text places the D-walls on the east and west. The fit agrees with that only if the figures are turned 90 degrees, and the figures have no north arrow (LESSON 160). `EDGES` stays `("E", "W")`.
- Rule: record a fitted support value as a calibration with its assumption, and keep it out of `model.py` until the assumption is confirmed. Here the assumption is the drawings' north.

## 2026-12-08 — ELASTIC_CONCRETE_FRAME: displacement-controlled gravity and the achieved load factor

### 174. Under displacement control the gravity phase ends at its achieved load factor, so reactions are checked against total load times that factor, not the nominal load
- Evidence: the converted ELASTIC_CONCRETE_FRAME drives node 3 to the linear full-gravity displacement, -7.5224e-4 mm. The run's vertical response per unit load factor is 2.05e-7 (relative) above the linear value, so the gravity phase ends at load factor 0.999999795274. The base axial sum is 2,499.999488 N, which is 2,500 x 0.999999795274, and it matches that product to 1.4e-8 N at every gravity step. A check against the nominal 2,500 N failed by 5.1e-4 N in the first run (tolerance 1e-9 relative); against the achieved factor it passes at 2e-12 relative. The cyclic base sum moves by up to 2.19e-6 N (9e-10 relative) along the lateral cycles. In equilibrium the reactions sum to the applied vertical load, so this movement is the residual of the solver's convergence test; its size at a tighter tolerance was not measured. A 1e-6 N absolute tolerance on it fails. The tolerance was then set to a relative 1e-9 of the total load at the achieved factor (2.5e-6 N), a decision made after that result; on the saved history the check passes at 2.19e-6 N, a margin of about 12 % from one run.
- Rule: under displacement control, read the achieved load factor from the record and compare reactions with the total load times that factor. Compare displacements with the linear reference only at a tolerance above the factor's offset. Give reaction-sum tolerances relative to the total load, and set them before the run rather than from the first residual it produces. If a tolerance changes after a run, record the observed value beside the new one and the reason. When a check is revised after a run, keep the first run's validation output and say which checks changed and why.

## 2026-12-09 — SalarDelavar_Explosion_And_Thermal: a source helper that is defined but never called

### 175. A source helper that defines a sub-step and never calls it changes what the section contains, so the conversion reproduces the omission and asserts it rather than adding the missing fibres
- Evidence: the source's `CONFINED_CONCRETE_SECTION_THERMAL` (`py_ref/CONCRETE_THERMAL_SECTION_FUN.py`, lines 31 to 41) defines `add_cover_fibers` for the four cover strips and never calls it. The helper goes on to the rebar layers and returns, so each section holds core concrete and rebar only: the 50 mm cover has no fibres. The converted `section_fibres` reproduces this, and `check_build` raises if any fibre carries the cover material, so the omission is asserted rather than assumed. Its core areas are 160,000 mm² for the column and 80,000 mm² for the beam, with six and eight rebars. Nothing was run, so the effect on the response is not measured.
- Rule: when a source helper defines a sub-step that the source never calls, reproduce the source's behaviour, state the omission in the README, and assert it in the build check. Do not add the missing piece silently. Whether the author meant to include it is the author's decision, and the response changes if it is added.

## 2026-12-09 — SalarDelavar_Explosion_And_Thermal: a load-controlled phase that is not gravity

### 176. The AGENT.md LoadControl exception names load-controlled gravity, so a thermal LoadControl phase needs its own documented approval before its manual loop runs
- Evidence: the source's thermal phase is an 800-step LoadControl run of a non-gravity load: `eleLoad -beamThermal` at 900 deg C on all 12 elements. AGENT.md §3c permits a manual `ops.analyze()` loop for "load-controlled gravity" and gives three conditions for it: LoadControl is needed, an algorithm that needs direct control is used, and SmartAnalyze Static with DisplacementControl fails or misapplies the load factor. §5 item 22 requires "documented approval". None of the three conditions is shown for this phase, since the model has not been run, and no approval is recorded. The converted `run_thermal` therefore stays marked as approval pending in the header, the README and the catalogue.
- Rule: when a source phase needs LoadControl for a load that is not gravity, record which §3c conditions it meets, with run evidence such as a SmartAnalyze attempt that fails or misapplies the load factor. The user gives the approval, and it is recorded in the README before the manual loop runs. Do not cite the gravity exception for a different load.

## 2026-12-10 — SalarDelavar_Explosion_And_Thermal: first run and its checks

### 177. A source comment or label can disagree with the call it describes: the thermal comment asks for a gradient the calls do not apply, and PERIOD_01 is labelled "first" but is the shorter period (extends LESSON 175)
- Evidence: source line 429 says "A linear thermal gradient is applied", but the `eleLoad -beamThermal` calls on lines 436 to 447 give 900 deg C at both edges of every section, so the load is uniform (README Note 7). Line 344 sets `Omega01` to the larger eigenvalue, so `PERIOD_01` (line 351), printed as the "First Period" (line 353), is the shorter period (README Note 6).
- Rule: convert what each call does, and check every comment and label against the call it describes. Record each mismatch in the README with its line, and keep the source's values.

### 178. A logarithmic-decrement ratio needs two peaks, so a record with one early blip returns nan: count the peaks before quoting a ratio
- Evidence: the explosion record of `disp_x_mm` (`output/history_explosion.csv`) has one local maximum, 3.0 x 10^-6 mm at step 51, and then falls monotonically to -0.295 mm at 15 s. The source takes the local maxima as its peaks (line 414), so `delta` is empty and `EQUATION` (lines 687 to 701) returns nan. `results.txt` prints it as nan (line 5).
- Rule: before you quote a logarithmic-decrement ratio, count the peaks in the record. With fewer than two, print nan and say that the damping is the input value (here DR = 0.05, through Rayleigh damping).

### 179. Summed base reactions are zero by mirror symmetry for a symmetric frame under a symmetric load, so they check nothing: check the total reaction in the loaded direction instead
- Evidence: the largest base shear is 7.0 x 10^-8 N in the transient and 2.1 x 10^-8 N in the thermal phase, and the largest base moment is below 6 x 10^-5 N.mm (README Note 12). `results.txt` prints 0.000000 N for the thermal base shear. The vertical reaction sum is 52,473 N at 15 s, against 7.5 N/mm x 7000 mm = 52,500 N, a difference of 0.05 % (README Note 10).
- Rule: a zero sum over symmetric supports under a symmetric load shows symmetry, not a correct model. Use the total reaction in the loaded direction as the equilibrium check, and read each support's own reaction where the split between supports matters.

### 180. A load removed between phases leaves the displacement where it was until the next solve, so the carry-over is set by the first step of the next phase, not by the removal
- Evidence: in the probe behind README Note 11 (temporary output, task b65zj8rub), the X displacement stayed at -0.4035 mm after `loadConst`, `remove loadPattern` and `wipeAnalysis`, and before the first `analyze` call. The run without the transient started from 0.0 mm. After one thermal step the two runs agreed to 1.7 x 10^-5 mm.
- Rule: when a later phase must not carry an earlier state, judge the carry-over at the first solved step of that phase, and name that step in the README. The removal call alone does not unload the frame.

### 181. OpenSeesPy can print "ERROR: No ConvergenceTest yet specified" and return normally, so a probe must read its console and its call order, not only its return values
- Evidence: a probe that called `ops.algorithm` before any `ops.test` printed that error for KrylovNewton, SecantNewton, NewtonLineSearch, RaphsonNewton and PeriodicNewton, but not for Newton, BFGS or Broyden. Every call returned without an exception. The model sets its test first (`run_thermal`, model.py line 493), and the run's console shows no such error.
- Rule: read the console of every probe, and check its call order against the source, before reading a probe result as a model fault. Set the convergence test before the algorithm, as the source does (its test on line 334, its algorithm on line 338).

### 182. A retry ladder that succeeds silently leaves no trace in the results, so the steps that needed it must be counted, or the run cannot show that none did
- Evidence: before the counter, `retry_failed_step` returned only the status and the thermal loop kept no count, so the first run's exit code 0 and 800 steps did not show whether any step needed the ladder (README Note 12). The counters were then added to `retry_failed_step`, `run_thermal` and `run_transient`, and `results.txt` reports them: 0 of 800 thermal steps and 0 of 15,000 transient steps needed a retry. The transient count comes from a subclass of opstool's `SmartAnalyze` that records its four retry strategies. A one-DOF probe with a step that does retry was counted correctly and gave the same displacements as plain `SmartAnalyze`, and all three runs have byte-identical record CSVs.
- Rule: when a ported ladder can change the algorithm during a run, record which test and algorithm converged at each step, or count them per pair, and write the count with the results. Before reading a zero count, check the counter on a case that does retry, because a counter that never fires also reports zero.

### 183. A mass labelled [kg] in the source but computed as a load in N changes every period by a factor of 31.6 if misread, so settle the unit before the first run, not after it (extends LESSON 71)
- Evidence: the source's `MASS = np.abs(dl) * LENGTH_BM` (line 153) is labelled [kg] but equals 0.5 x 7000 = 3500, a total load in N. Read as N.s^2/mm, T1 = 4.641 s. Read as kg (3.5 N.s^2/mm), every period is 31.6 times shorter (README Note 3). The first run was made before the unit was settled, and the user then chose the as-written reading in chat.
- Rule: when a source label and its value disagree in a way that changes the periods, ask the user before the first run, and record the answer in the README and in the catalogue Notes. The ELASTIC model divides its kg masses by 1000 (LESSON 71), which is the other convention.
