# SalarDelavar_Explosion_And_Thermal

**Purpose:** Explosion (transient) and thermal analysis of a reinforced-concrete portal frame, converted from the source's `CONCRETE_FRAME_EXPLOSION_IMPACT_LOAD-THERMAL_LOAD`: a 15 s transient under the beam load, then a uniform 900 deg C rise on all elements in 800 load steps. Converted and compile-checked; not run (see Status).

**Status:** Converted and compile-checked; not run. The thermal phase's manual `LoadControl` loop is the AGENT.md §3c and §10 exception. The user approved it in chat on 2026-12-09 (Note 5, LESSON 176). The model has not been run.

**Validation:** None yet (Note 10). Checks so far: the file compiles; every OpenSeesPy and opstool name the model uses exists in openseespy 3.8.0.0 and opstool 1.0.26; and the model was compared with the source main and helpers, line by line (Notes 1 to 8).

**Building System:** Single-storey, single-bay reinforced-concrete portal frame with both bases fixed. The columns are 3 m high and 500 x 500 mm, with 50 mm cover and six 25 mm bars (three on each face). The beam spans 7 m between the column axes and is 500 x 300 mm (width x depth), with 50 mm cover and eight 18 mm bars (three top, two middle, three bottom). Each column and the beam has four elements: 13 nodes and 12 elements in all, as in the source.

**Model Description:** 2D model (ndm = 2, ndf = 3). Each element is a `dispBeamColumnThermal` with a corotational transformation and five Lobatto integration points. Each section is a `FiberThermal` section: a 20 x 5 grid of core-concrete fibres inside the cover, plus the rebar (Note 1). The materials are `Concrete02Thermal` and `Steel01Thermal`, temperature-dependent as in the source. The nodal masses sit at nodes 3 and 4 (Note 8). The transient phase is a `SmartAnalyze` run with the HHT integrator (alpha = 1) and Rayleigh damping of 5 % in modes 1 and 2, from a full generalised eigen solve (Note 5). Before the thermal phase, the beam load is removed and the analysis is reset, so the thermal phase starts from the state the transient leaves.

| Field | Value |
|-------|-------|
| Dimensions | 2D (ndm = 2, ndf = 3) |
| Material | RC: `Concrete02Thermal` (core f'c 27.6 MPa; cover 18 MPa, defined but unused, Note 1) and `Steel01Thermal` rebar (f_y 4000 MPa, E_s 2 x 10^5 MPa, as written) |
| Lateral System | Portal frame with fixed bases |
| Lateral Loading | Transient: the beam load (-0.5 N/mm on elements 9 to 12) ramps linearly with time, reaching -7.5 N/mm at 15 s. Thermal: a uniform 900 deg C on all 12 elements in 800 load steps. No lateral load. |
| Earthquake Records | None |
| Design Year | NA |
| File Format | .py (source: `py_ref/CONCRETE_FRAME_EXPLOSION_IMPACT_LOAD-THERMAL_LOAD.py`) |
| OpenSees Version | openseespy 3.8.0.0, opstool 1.0.26 (the project's `.venv`) |
| Units | N, mm, MPa (time in s, temperature in deg C) |

**Source:** https://github.com/salardelavar/OPENSEES_SALAR/tree/main/CONCRETE_FRAME_EXAMPLES/EXPLOSION_%26_THERMAL (Salar Delavar Ghashghaei). `py_ref/` holds the source main and its helpers `CONCRETE_THERMAL_SECTION_FUN.py`, `ANALYSIS_FUNCTION.py` and `PLOT_2D.py`, plus `BILINEAR_CURVE.py` and `CONCRETE_FIBERTHERMAL_SECTION.py`, which the source main does not import. The copies are byte for byte, and their git blob SHAs match the GitHub listing.

**Notes:**

1. **Cover concrete has no fibres.** The source's `CONFINED_CONCRETE_SECTION_THERMAL` defines the cover strips (`add_cover_fibers`) but never calls them, so each section holds core concrete and rebar only. `section_fibres` does the same, and `check_build` raises if a cover fibre exists. The cover material is defined, but no element uses it (LESSON 175).
2. **Explosion pattern not applied.** The source's explosion pattern (a `Path` series of the Friedlander pressure, applied as horizontal loads at nodes 3 and 4) is commented out. The pressure is computed and plotted (`vis_10`) but not applied. The transient phase applies the source's beam load on elements 9 to 12 (`dl` = -0.5 N/mm) through a `Linear` time series, so the load ramps: q(t) = -0.5 t N/mm.
3. **Mass as written.** The source sets `MASS = |dl| x LENGTH_BM` = 0.5 N/mm x 7000 mm = 3500. That product is a total load in N, although the source labels it [kg]. The model uses 3500 as N.s^2/mm, as written: 3.5 x 10^6 kg (3500 t). Read as the label says, 3500 kg is 3.5 N.s^2/mm, since 1 N.s^2/mm = 1000 kg (AGENT.md §12j). Periods scale with the square root of the mass, so the reading changes them by a factor of about 31.6. The source declares mm, N, s, so the N.s^2/mm reading is kept for now. The choice is the author's (LESSON 71; the ELASTIC model divides its kg masses by 1000).
4. **Time step.** The source sets `dt = 0.01` and later `dt = 0.001`; the second value is used. The transient phase runs 15,000 steps of 0.001 s over 15 s.
5. **Solvers and the approval.** The transient phase is a `SmartAnalyze` Transient run with the source's HHT integrator (alpha 1, gamma 0.5, beta 0.25). The thermal phase is a manual `LoadControl` loop (800 steps of 1/800) with the source's retry ladder. Tests: NormDispIncr, RelativeEnergyIncr, RelativeNormUnbalance, RelativeNormDispIncr and NormUnbalance. Algorithms: KrylovNewton, SecantNewton, RaphsonNewton, PeriodicNewton, BFGS, Broyden and NewtonLineSearch. AGENT.md §3c allows a manual loop only for load-controlled gravity, with documented approval (§5 item 22). The thermal phase is not gravity, so the loop needs the user's approval, which the user gave in chat on 2026-12-09 (LESSON 176). Unlike the source, the loop stops with an error at the first step that does not converge after the ladder; the source carries on. The source's `Plain` constraints and numberer are replaced by `Transformation` and `RCM` (AGENT.md §3c).
6. **Period labels.** The source's `PERIOD_01` = 2π/Ω₀₁ (the higher frequency, so the shorter period) is labelled "first", and `PERIOD_02` = 2π/Ω₀₂ is labelled "second". The script reports T1 = 2π/Ω₀₂ (the longer period) and T2 = 2π/Ω₀₁, the conventional order. The values are the source's.
7. **Thermal load is uniform.** The source's comment describes a linear gradient from -D to +D across the section. Its `eleLoad -beamThermal` calls give the same temperature, 900 deg C, at both edges of every section, so the applied load is uniform. The model keeps the calls as written: columns at ±250 mm, beams at ±150 mm.
8. **Nodal masses.** The masses sit at nodes 3 and 4, in X and Y only, with none in rotation and none on the other nodes, as in the source. `check_build` checks the values.
9. **Output format.** The source's Excel export becomes `results_full_record.csv` (its column names kept), with `history_explosion.csv` and `history_thermal.csv`. Its matplotlib windows become HTML files (`vis_01` to `vis_10`, AGENT.md §3b). The printed results are also written to `results.txt`, which includes the logarithmic-decrement damping ratio from the source's `EQUATION`. The explosion and thermal records are kept in two ODBs, tags 1 and 2.
10. **Not run.** No analysis has run, so there is no output and no result is validated. The approval in Note 5 permits a run but does not start one.

**Outputs** (in `output/`, git-ignored, written by a run): `vis_01_nodes.html` to `vis_04_pre_analysis.html`, `vis_05_defo_explosion.html`, `vis_06_defo_thermal.html`, `vis_07_history_explosion.html`, `vis_08_history_thermal.html`, `vis_09_curves_full_record.html`, `vis_10_friedlander_pressure.html`, `history_explosion.csv`, `history_thermal.csv`, `results_full_record.csv`, `results.txt`, `EXPLOSION_AND_THERMAL.json` (the OpenSees model), and the ODBs for tags 1 and 2.

**References:** The source header cites two papers, which were not checked here: "Damage evaluation of the steel tubular column subjected to explosion and post-explosion fire condition" (https://www.sciencedirect.com/science/article/abs/pii/S0141029612000351) and "Progressive collapse resistance of steel framed buildings under extreme events" (https://www.ascjournal.com/down/vol17no3/Vol17no3_10.pdf).

**Suggested Citation:** NA (source repository).

**Run:**
```bash
cd models/SalarDelavar_Explosion_And_Thermal
PYTHONUTF8=1 python model.py
```
