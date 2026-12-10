# ── 0. FILE HEADER ──────────────────────────────────────────────────────────
"""
Model    : 2D reinforced-concrete frame of the source's FREE-VIBRATION_U0_V0_A0 example: the same frame, sections, materials
           and elements as the U0 sub-model (SalarDelavar_Free_Vibration_U0): two 3 m columns (500 x 500 mm, six 25 mm bars)
           and a 7 m beam (500 x 300 mm, eight 18 mm bars), both bases fixed. Corotational nonlinearBeamColumn elements with
           5 integration points. Nodal masses of 12000 at the two top nodes, as written in the source (Note 3).
UniqueID : SalarDelavar_Free_Vibration_U0_V0_A0
Author   : Salar Delavar Ghashghaei (GitHub salardelavar/OPENSEES_SALAR); converted to the standard layout
Date     : 2026-12-10
Purpose  : Free vibration of the frame after an initial displacement, velocity and acceleration of node 3 in X, imposed
           directly (3.1 mm, 0.015 mm/s and 0.0065 mm/s^2), with the source's two steel models: Steel01 and Hysteretic.
           Rayleigh damping of modes 1 and 2 (5 % and 3 %, as in the source's call), the source's logarithmic-decrement
           estimate, and the responses over 150 s. The source's unit load pattern stays active during the run (Note 2).
Ref      : py_ref/CONCRETE_FRAME_FREE-VIBRATION_U0_V0_A0.py (source main), py_ref/CONCRETE_SECTION_FUN.py (section; replaced
           by define_fiber_section()), py_ref/ANALYSIS_FUNCTION.py (its fallback ladder is replaced by SmartAnalyze),
           py_ref/DAMPING_RATIO_FUN.py (replaced by damping_ratio_logdec()), py_ref/RAYLEIGH_DAMPING_FUN.py (replaced by
           source_rayleigh()), py_ref/PLOT_2D.py (not run). Source: see the README (commit-pinned).
Units    : N, mm, MPa  (see standards/units.py); time in s
"""

# ── 1. IMPORTS ───────────────────────────────────────────────────────────────
import sys
from pathlib import Path

import numpy as np
import openseespy.opensees as ops
import opstool as opst

# models/<UniqueID>/model.py -> repository root is parents[2]
sys.path.insert(0, str(Path(__file__).parents[2] / "standards"))
from units import *  # noqa: E402,F403  (N, mm, sec, MPa)
from vis_utils import (  # noqa: E402
    vis_curves,
    vis_loads,
    vis_model,
    vis_nodes,
    vis_pre_analysis,
)
from plot_utils import COLORS, _style_ax  # noqa: E402

# ── 2. TAG REGISTRY ──────────────────────────────────────────────────────────
ODB_STEEL01 = "free_vibration_u0_v0_a0_steel01"
ODB_HYSTERETIC = "free_vibration_u0_v0_a0_hysteretic"
NODE_BASE_L, NODE_BASE_R = 1, 2
NODE_TOP_L, NODE_TOP_R = 3, 4                  # node 3 carries the source's initial state in X
SEC_COL, SEC_BEAM = 10, 20                     # fibre sections (source secTagC, secTagB)
MAT_CORE, MAT_COVER, MAT_STEEL = 1, 2, 3       # shared materials (source coreTag, coverTag, steelTag)
ELE_COL_L, ELE_COL_R, ELE_BEAM = 1, 2, 3       # source element tags 1 (column 1), 2 (column 2) and 3 (beam)
TRANSF = 1                                     # corotational transformation (source)
TS_FREE, PAT_FREE = 1, 1                       # the source's load pattern (timeSeries 1, pattern 1), kept active (Note 2)
NUM_INT_POINTS = 5                             # integration points per element (source numIntgrPts)
NUM_FIBERS = 20                                # fibres along the depth of each patch (source NUMFIBERS)
NUM_FIBERS_Z = 5                               # fibres across the width of each patch (source value 5)

# ── 3. PARAMETERS ────────────────────────────────────────────────────────────
# Concrete (source CONCRETE_SECTION_FUN values): core confined, cover unconfined
FC_CORE = -27.6 * MPa           # core compressive strength (source fcC)
EC0_CORE = -0.0045              # core strain at the peak (source ec0C)
FCU_CORE = -21.0 * MPa          # core ultimate strength (source fcUC)
ECU_CORE = -0.015               # core ultimate strain (source ecuC)
FC_COVER = -18.0 * MPa          # cover compressive strength (source fcU)
EC0_COVER = -0.0025             # cover strain at the peak (source ec0U)
FCU_COVER = -2.0 * MPa          # cover ultimate strength (source fcUU)
ECU_COVER = -0.008              # cover ultimate strain (source ecuU)
# Reinforcing steel (source), used as written (fy = 4000 MPa, see the README)
FY_STEEL = 4000.0 * MPa         # yield strength (source fy)
ES_STEEL = 2.0e5 * MPa          # modulus (source Es)
EY_STEEL = FY_STEEL / ES_STEEL  # yield strain (source ey)
FU_STEEL = 1.1818 * FY_STEEL    # ultimate strength (source fu)
ESU_STEEL = EY_STEEL * 75.2     # ultimate strain (source esu)
PINCH_X, PINCH_Y = 0.8, 0.5     # Hysteretic pinching factors (source)
DAMAGE_1, DAMAGE_2 = 0.0, 0.0   # Hysteretic damage factors (source)
BETA_HYS = 0.1                  # Hysteretic stiffness degradation (source beta)

# Column section (source Bc, Hc, coverC, DIAc): 500 x 500 mm, six 25 mm bars (three on each face)
B_COL = 500.0 * mm
H_COL = 500.0 * mm
DIA_COL = 25.0 * mm
A_BAR_COL = np.pi * DIA_COL**2 / 4.0
# Beam section (source Bb, Hb, coverB, DIAb): width 500 mm, depth 300 mm, eight 18 mm bars
B_BEAM = 500.0 * mm
H_BEAM = 300.0 * mm
DIA_BEAM = 18.0 * mm
A_BAR_BEAM = np.pi * DIA_BEAM**2 / 4.0
COVER = 50.0 * mm               # source coverC and coverB
LENGTH_COL = 3000.0 * mm        # source LENGTH_COL
LENGTH_BEAM = 7000.0 * mm       # source LENGTH_BM

# Free vibration (source): the initial state of node 3 in X
U0 = 3.1 * mm                   # initial displacement (source u0)
V0 = 0.015 * mm / sec           # initial velocity (source v0)
A0 = 0.0065 * mm / sec**2       # initial acceleration (source a0)
DR = 0.05                       # damping ratio of mode 1 (source DR)
ZETA_MODE_2 = 0.6 * DR          # damping ratio of mode 2 (source 0.6*DR)
DURATION = 150.0 * sec          # total simulation duration (source duration)
DT = 0.005 * sec                # time step (source dt)
HHT_ALPHA = 1.0                 # the source's HHT parameters: alpha = 1 gives gamma = 0.5 and beta = 0.25 (Newmark)
HHT_GAMMA = 1.5 - HHT_ALPHA
HHT_BETA = (2.0 - HHT_ALPHA) ** 2 / 4.0
# Nodal mass of the source (MASS = 12000, labelled [kg]), used as written in N.s^2/mm (Note 3, LESSON 71)
MASS_NODE = 12000.0

MAX_ITERATIONS = 5000           # convergence iterations (source MAX_ITERATIONS)
MAX_TOLERANCE = 1.0e-6          # convergence tolerance (source MAX_TOLERANCE)
ODB_EVERY_DYNAMIC = 60          # ODB fetch every 60 transient steps: 500 fetches over the 30,000 steps (AGENT.md §3d)


# ── 4. MODEL INITIALISATION ──────────────────────────────────────────────────
def init_model() -> None:
    """Start a fresh 2D model with three DOFs per node (ux, uy, rotation)."""
    ops.wipe()
    ops.model("basic", "-ndm", 2, "-ndf", 3)


# ── 5. NODES, SUPPORTS AND MASSES ────────────────────────────────────────────
def node_positions() -> dict:
    """Source node coordinates (mm): the four corners of the frame."""
    return {
        NODE_BASE_L: (0.0, 0.0),
        NODE_BASE_R: (LENGTH_BEAM, 0.0),
        NODE_TOP_L: (0.0, LENGTH_COL),
        NODE_TOP_R: (LENGTH_BEAM, LENGTH_COL),
    }


def define_nodes_and_supports() -> None:
    """Four nodes and the fixed bases (source ops.fix(1, 1, 1, 1) and ops.fix(2, 1, 1, 1))."""
    for tag, (x, y) in node_positions().items():
        ops.node(tag, x, y)
    ops.fix(NODE_BASE_L, 1, 1, 1)
    ops.fix(NODE_BASE_R, 1, 1, 1)


def define_nodal_masses() -> None:
    """Nodal masses at the top nodes in X and Y (source ops.mass(3, MASS, MASS, 0.0) and ops.mass(4, ...)). The source
    has no element masses, so the frame carries these two masses only."""
    ops.mass(NODE_TOP_L, MASS_NODE, MASS_NODE, 0.0)
    ops.mass(NODE_TOP_R, MASS_NODE, MASS_NODE, 0.0)


# ── 6. MATERIALS AND SECTIONS (MATERIALS AND FIBRES) ─────────────────────────
def define_materials(steel_kind: int) -> None:
    """Materials of the source: Concrete01 for the core and the cover, and the reinforcing steel of STEEL_KIND 1 (Steel01:
    no hardening and no ultimate strain) or 2 (Hysteretic: with hardening, pinching, degradation and ultimate strain)."""
    if steel_kind == 1:
        ops.uniaxialMaterial("Steel01", MAT_STEEL, FY_STEEL, ES_STEEL, 0.0)
    elif steel_kind == 2:
        ops.uniaxialMaterial("Hysteretic", MAT_STEEL, FY_STEEL, EY_STEEL, FU_STEEL, ESU_STEEL,
                             0.2 * FU_STEEL, 1.1 * ESU_STEEL, -FY_STEEL, -EY_STEEL, -FU_STEEL, -ESU_STEEL,
                             -0.2 * FU_STEEL, -1.1 * ESU_STEEL, PINCH_X, PINCH_Y, DAMAGE_1, DAMAGE_2, BETA_HYS)
    else:
        raise ValueError("STEEL_KIND must be 1 (Steel01) or 2 (Hysteretic)")
    ops.uniaxialMaterial("Concrete01", MAT_CORE, FC_CORE, EC0_CORE, FCU_CORE, ECU_CORE)
    ops.uniaxialMaterial("Concrete01", MAT_COVER, FC_COVER, EC0_COVER, FCU_COVER, ECU_COVER)


def define_fiber_section(sec_tag: int, h: float, b: float, area_bar: float, col: bool) -> None:
    """Fibre section of the source (CONFINED_CONCRETE_SECTION): core and cover patches, and the reinforcing layers. Column
    (col = True): three bars on each face. Beam: three bars on the top and bottom faces and two in the middle layer."""
    y1 = h / 2.0
    z1 = b / 2.0
    ops.section("Fiber", sec_tag)
    ops.patch("rect", MAT_CORE, NUM_FIBERS, NUM_FIBERS_Z, COVER - y1, COVER - z1, y1 - COVER, z1 - COVER)
    ops.patch("rect", MAT_COVER, NUM_FIBERS, NUM_FIBERS_Z, -y1, z1 - COVER, y1, z1)
    ops.patch("rect", MAT_COVER, NUM_FIBERS, NUM_FIBERS_Z, -y1, -z1, y1, COVER - z1)
    ops.patch("rect", MAT_COVER, NUM_FIBERS, NUM_FIBERS_Z, -y1, COVER - z1, COVER - y1, z1 - COVER)
    ops.patch("rect", MAT_COVER, NUM_FIBERS, NUM_FIBERS_Z, y1 - COVER, COVER - z1, y1, z1 - COVER)
    ops.layer("straight", MAT_STEEL, 3, area_bar, y1 - COVER, z1 - COVER, y1 - COVER, COVER - z1)
    if not col:
        ops.layer("straight", MAT_STEEL, 2, area_bar, 0.0, z1 - COVER, 0.0, COVER - z1)
    ops.layer("straight", MAT_STEEL, 3, area_bar, COVER - y1, z1 - COVER, COVER - y1, COVER - z1)


def define_sections() -> None:
    """The column and beam fibre sections of the source."""
    define_fiber_section(SEC_COL, H_COL, B_COL, A_BAR_COL, col=True)
    define_fiber_section(SEC_BEAM, H_BEAM, B_BEAM, A_BAR_BEAM, col=False)


# ── 7. ELEMENTS ──────────────────────────────────────────────────────────────
# (tag, start node, end node, section), as in the source's element list
ELEMENTS = (
    (ELE_COL_L, NODE_BASE_L, NODE_TOP_L, SEC_COL),
    (ELE_COL_R, NODE_BASE_R, NODE_TOP_R, SEC_COL),
    (ELE_BEAM, NODE_TOP_L, NODE_TOP_R, SEC_BEAM),
)


def define_elements() -> None:
    """Three corotational nonlinearBeamColumn elements with 5 integration points (source ops.element(...))."""
    ops.geomTransf("Corotational", TRANSF)
    for tag, ni, nj, sec in ELEMENTS:
        ops.element("nonlinearBeamColumn", tag, ni, nj, NUM_INT_POINTS, sec, TRANSF)


# ── 8. OUTPUT DATABASE (ODB) ─────────────────────────────────────────────────
def create_odb(odb_tag) -> "opst.post.CreateODB":
    """Nodal responses for one analysis. The model data are saved here, after the elements are defined.

    Args:
        odb_tag: Tag of this analysis (one ODB per analysis, because each analysis rebuilds the model).

    Returns:
        The CreateODB instance.
    """
    odb = opst.post.CreateODB(
        odb_tag=odb_tag,
        model_update=False,
        save_nodal_resp=True,
        save_frame_resp=False,
        save_truss_resp=False,
    )
    odb.save_model_data()
    return odb


def build_plain_model(steel_kind: int) -> None:
    """The frame of one analysis without any output: nodes, masses, materials, sections and elements."""
    init_model()
    define_nodes_and_supports()
    define_nodal_masses()
    define_materials(steel_kind)
    define_sections()
    define_elements()


def build_model(steel_kind: int, odb_tag, output_dir: Path = None):
    """Build the frame for one analysis. The V1 and V2 stages are written when output_dir is given.

    Returns:
        The CreateODB instance.
    """
    init_model()
    define_nodes_and_supports()
    define_nodal_masses()
    define_materials(steel_kind)
    define_sections()
    if output_dir is not None:
        vis_nodes(output_dir)                      # V1: nodes and supports
    define_elements()
    if output_dir is not None:
        vis_model(output_dir)                      # V2: geometry
    return create_odb(odb_tag)


# ── 9. LOADING AND INITIAL STATE ─────────────────────────────────────────────
def define_free_vibration_pattern() -> None:
    """The source's unit pattern: 1 N in X at nodes 3 and 4 on a Linear time series, so the force is t N at each node
    (source ops.timeSeries('Linear', 1), ops.pattern('Plain', 1, 1), ops.load(3, 1.0, 0.0, 0.0) and ops.load(4, ...)).
    The source never removes this pattern, so it acts during the whole run (Note 2)."""
    ops.timeSeries("Linear", TS_FREE)
    ops.pattern("Plain", PAT_FREE, TS_FREE)
    ops.load(NODE_TOP_L, 1.0 * N, 0.0, 0.0)
    ops.load(NODE_TOP_R, 1.0 * N, 0.0, 0.0)


def set_initial_state() -> dict:
    """Initial displacement, velocity and acceleration of node 3 in X, committed (source setNodeDisp, setNodeVel and
    setNodeAccel with '-commit'; the source's flags IU, IV and IA are all True). Returns the values read back from OpenSees
    straight after the call, and the largest element basic deformation at that point (Note 1)."""
    ops.setNodeDisp(NODE_TOP_L, 1, U0, "-commit")
    ops.setNodeVel(NODE_TOP_L, 1, V0, "-commit")
    ops.setNodeAccel(NODE_TOP_L, 1, A0, "-commit")
    return {
        "disp": float(ops.nodeDisp(NODE_TOP_L, 1)),
        "vel": float(ops.nodeVel(NODE_TOP_L, 1)),
        "acc": float(ops.nodeAccel(NODE_TOP_L, 1)),
        "basic_max": max(abs(float(v)) for tag, _, _, _ in ELEMENTS for v in ops.basicDeformation(tag)),
    }


# ── 10. ANALYSIS ─────────────────────────────────────────────────────────────
def source_rayleigh(n_modes: int, zeta_i: float, zeta_j: float, mode_i: int, mode_j: int) -> tuple:
    """Rayleigh damping of the source (RAYLEIGH_DAMPING_FUN): alpha_M and beta_K from two modes of the current state and
    their damping ratios. The source passes beta_K as the fourth argument of ops.rayleigh, which is the committed-stiffness
    coefficient, not the current-stiffness one (Note 4). This is kept as written.

    Returns:
        (alpha_m, beta_k, period_i, period_j), the periods of the two modes in s.
    """
    lam = ops.eigen("-fullGenLapack", n_modes)
    omega_i = np.sqrt(lam[mode_i])
    omega_j = np.sqrt(lam[mode_j])
    coef = np.array([[1.0 / omega_i, omega_i], [1.0 / omega_j, omega_j]])
    alpha_m, beta_k = np.linalg.solve(coef, np.array([2.0 * zeta_i, 2.0 * zeta_j]))
    ops.rayleigh(alpha_m, 0.0, 0.0, beta_k)
    return float(alpha_m), float(beta_k), float(2.0 * np.pi / omega_i), float(2.0 * np.pi / omega_j)


def run_free_vibration(steel_kind: int, odb_tag: str, output_dir: Path = None) -> dict:
    """Free vibration from the initial state through SmartAnalyze (source FV_ANALYSIS, STEEL_KIND given). The source's
    order is kept: load pattern, initial state, constraints, HHT, Rayleigh damping from the eigenvalues, then the transient.

    Returns:
        dict with the ODB, the initial state read back from OpenSees, the Rayleigh coefficients and periods, and the history
        (the source's sign conventions: base reactions summed over both bases).
    """
    odb = build_model(steel_kind, odb_tag, output_dir)
    define_free_vibration_pattern()
    if output_dir is not None:
        vis_loads(output_dir)                      # V3: load vectors
        vis_pre_analysis(output_dir)               # V4: last check before the solver
    init = set_initial_state()
    ops.constraints("Plain")
    ops.numberer("Plain")
    ops.system("BandGeneral")
    ops.integrator("HHT", HHT_ALPHA, HHT_GAMMA, HHT_BETA)   # set before SmartAnalyze (AGENT.md §3c)
    rayleigh = source_rayleigh(2, DR, ZETA_MODE_2, 0, 1)
    analysis = opst.anlys.SmartAnalyze(
        analysis_type="Transient",
        testType="NormDispIncr",
        testTol=MAX_TOLERANCE,
        testIterTimes=MAX_ITERATIONS,
        tryAlterAlgoTypes=True,
        algoTypes=[10, 41, 40, 20, 50],            # Newton first, as in the source
        tryAddTestTimes=True,
        testIterTimesMore=[50, 100],
        relaxation=0.5,
        minStep=1.0e-6 * sec,
        printPer=0,
        testPrintFlag=0,
    )
    keys = ("time", "disp_x", "disp_y", "rot", "vel_x", "vel_y", "acc_x", "acc_y", "shear", "axial", "moment",
            "ks", "ka", "ki", "drift_x", "drift_y")
    history = {key: [] for key in keys}
    n_steps = int(round(DURATION / DT))
    for k in analysis.transient_split(n_steps):
        ok = analysis.TransientAnalyze(DT)
        if ok < 0:
            print(f"the transient stopped at t = {ops.getTime():.4f} s (SmartAnalyze status {ok}); the histories end there")
            break
        if k % ODB_EVERY_DYNAMIC == 0:
            odb.fetch_response_step()
        ops.reactions()
        shear = ops.nodeReaction(NODE_BASE_L, 1) + ops.nodeReaction(NODE_BASE_R, 1)
        axial = ops.nodeReaction(NODE_BASE_L, 2) + ops.nodeReaction(NODE_BASE_R, 2)
        moment = ops.nodeReaction(NODE_BASE_L, 3) + ops.nodeReaction(NODE_BASE_R, 3)
        dx = ops.nodeDisp(NODE_TOP_L, 1)
        dy = ops.nodeDisp(NODE_TOP_L, 2)
        rot = ops.nodeDisp(NODE_TOP_L, 3)
        with np.errstate(divide="ignore", invalid="ignore"):
            history["ks"].append(float(np.abs(np.float64(shear) / np.float64(dx))))
            history["ka"].append(float(np.abs(np.float64(axial) / np.float64(dy))))
            history["ki"].append(float(np.abs(np.float64(moment) / np.float64(rot))))
        history["time"].append(ops.getTime())
        history["disp_x"].append(dx)
        history["disp_y"].append(dy)
        history["rot"].append(rot)
        history["vel_x"].append(ops.nodeVel(NODE_TOP_L, 1))
        history["vel_y"].append(ops.nodeVel(NODE_TOP_L, 2))
        history["acc_x"].append(ops.nodeAccel(NODE_TOP_L, 1))
        history["acc_y"].append(ops.nodeAccel(NODE_TOP_L, 2))
        history["shear"].append(shear)
        history["axial"].append(axial)
        history["moment"].append(moment)
        history["drift_x"].append(100.0 * dx / LENGTH_COL)
        history["drift_y"].append(100.0 * dy / LENGTH_BEAM)   # the source divides by LENGTH_BM (Note 5)
    analysis.close()
    return {
        "odb": odb,
        "init": init,
        "ray": rayleigh,
        "hist": {key: np.array(value, dtype=float) for key, value in history.items()},
    }


# ── 11. POST-PROCESSING ──────────────────────────────────────────────────────
def damping_ratio_logdec(signal) -> float:
    """Damping ratio in percent from the logarithmic decrement of the local maxima of a signal, as the source's
    DAMPING_RATIO computes it: no sign filter on the peaks; delta_i = ln(peak_i / peak_(i+1)); the root of x^2 - 1 +
    (2 pi x / mean(delta))^2 = 0 that fsolve reaches from its start x0 = 1, which is |dbar| / sqrt(dbar^2 + 4 pi^2)
    (positive for a growing record too). With fewer than two local maxima, or a decrement that is not finite, the source
    returns 0.0 (Note 6). It is one record's estimate; the modal ratios are reported next to it (LESSON 62)."""
    x = np.asarray(signal, dtype=float)
    peaks = np.array([x[i] for i in range(1, len(x) - 1) if x[i] > x[i - 1] and x[i] > x[i + 1]])
    with np.errstate(divide="ignore", invalid="ignore"):
        delta = np.log(peaks[:-1] / peaks[1:])
    if delta.size == 0:
        return 0.0
    dbar = float(np.mean(delta))
    if not np.isfinite(dbar):
        return 0.0
    return 100.0 * abs(dbar) / np.sqrt(dbar**2 + 4.0 * np.pi**2)


def save_csv(output_dir: Path, name: str, columns: dict) -> None:
    """Write named columns to CSV (N, mm, s, rad)."""
    table = np.column_stack([columns[key] for key in columns])
    np.savetxt(output_dir / name, table, delimiter=",", header=",".join(columns), comments="")


def history_columns(hist: dict) -> dict:
    """Columns named after the source's DATA_TOTAL quantities (its _WO and _W suffixes are dropped: one CSV per steel model)."""
    return {"TIME": hist["time"], "DISP_X": hist["disp_x"], "DISP_Y": hist["disp_y"], "ROTATION": hist["rot"],
            "VELO_X": hist["vel_x"], "VELO_Y": hist["vel_y"], "ACCEL_X": hist["acc_x"], "ACCEL_Y": hist["acc_y"],
            "AXIAL_FORCE": hist["axial"], "SHEAR_FORCE": hist["shear"], "MOMENT": hist["moment"],
            "AXIAL_RIGIDITY": np.abs(hist["axial"]), "ROTATIONAL_ST": hist["ki"], "LATERAL_ST_Y": hist["ka"],
            "LATERAL_ST_X": hist["ks"], "DRIFT_X": hist["drift_x"], "DRIFT_Y": hist["drift_y"]}


def write_results(output_dir: Path, runs: dict) -> None:
    """Text summary of each steel model: the initial state, the Rayleigh coefficients and periods, and the peaks."""
    lines = []
    for label, run in runs.items():
        alpha_m, beta_k, t_1, t_2 = run["ray"]
        init = run["init"]
        hist = run["hist"]
        lines.append(f"{label}: initial state of node 3 in X, read back from OpenSees: displacement {init['disp']:.6f} mm, "
                     f"velocity {init['vel']:.6e} mm/s, acceleration {init['acc']:.6e} mm/s^2 (source U0, V0, A0)")
        lines.append(f"{label}: Rayleigh alpha_M = {alpha_m:.6e} 1/s, beta_K = {beta_k:.6e} s (committed stiffness, Note 4); "
                     f"PERIOD_01 (mode 1, longest) {t_1:.6f} s and PERIOD_02 (mode 2) {t_2:.6f} s")
        lines.append(f"{label}: peak node-3 displacement X {np.max(np.abs(hist['disp_x'])):.6f} mm, Y "
                     f"{np.max(np.abs(hist['disp_y'])):.6f} mm; peak base shear {np.max(np.abs(hist['shear'])):.6e} N; "
                     f"peak base moment {np.max(np.abs(hist['moment'])):.6e} N.mm")
        lines.append(f"{label}: damping ratio from the logarithmic decrement of X: "
                     f"{damping_ratio_logdec(hist['disp_x']):.6f} % (the source's estimate, not a modal ratio; LESSON 62)")
    (output_dir / "free_vibration_results.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_figures(output_dir: Path, hist_s1: dict, hist_s2: dict) -> None:
    """One PNG figure: node-3 displacement, velocity and acceleration in X, and base shear, against time, for the two steel
    models (sum of both bases, source sign)."""
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(4, 1, figsize=(10, 14), dpi=150, sharex=True)
    panels = (
        (axes[0], "disp_x", mm, "Displacement X (mm)", "Node 3, X"),
        (axes[1], "vel_x", mm / sec, "Velocity X (mm/s)", "Node 3, X"),
        (axes[2], "acc_x", mm / sec**2, "Acceleration X (mm/s^2)", "Node 3, X"),
        (axes[3], "shear", N, "Base shear (N)", "Base shear, sum of both bases (source sign)"),
    )
    for ax, key, scale, ylabel, title in panels:
        ax.plot(hist_s1["time"] / sec, hist_s1[key] / scale, color=COLORS["primary"], lw=1.0, label="Steel01")
        ax.plot(hist_s2["time"] / sec, hist_s2[key] / scale, color=COLORS["secondary"], lw=1.0, label="Hysteretic")
        _style_ax(ax, "Time (s)", ylabel, title)
        ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "free_vibration_response.png")
    plt.close(fig)


def post_process(output_dir: Path, odbs: dict, runs: dict) -> None:
    """Write the CSV files, the summary, the figure and an interactive view; flush the ODBs."""
    for odb in odbs.values():
        odb.save_response()
    for label, run in runs.items():
        save_csv(output_dir, f"free_vibration_{label}.csv", history_columns(run["hist"]))
    write_results(output_dir, runs)
    hist_s1 = runs["steel01"]["hist"]
    hist_s2 = runs["hysteretic"]["hist"]
    plot_figures(output_dir, hist_s1, hist_s2)
    vis_curves(output_dir, [
        {"x": hist_s1["time"] / sec, "y": hist_s1["disp_x"] / mm, "xlabel": "Time (s)",
         "ylabel": "Displacement X (mm)", "title": "Steel01"},
        {"x": hist_s2["time"] / sec, "y": hist_s2["disp_x"] / mm, "xlabel": "Time (s)",
         "ylabel": "Displacement X (mm)", "title": "Hysteretic"},
    ], filename="vis_08_free_vibration.html",
        title="Node 3 displacement from the initial state (free vibration, source load pattern active)")


# ── 12. VALIDATION (independent numpy calculations) ─────────────────────────
NDOF = 3 * len(node_positions())               # four nodes, three DOFs each


def frame_dof(node: int, k: int) -> int:
    """Global DOF index of DOF k (0 ux, 1 uy, 2 rotation) of a node."""
    return 3 * (node - 1) + k


def section_properties(sec_tag: int) -> tuple:
    """Gross axial and bending stiffness (EA, EI) of a source section, from its geometry and the initial tangents of the
    materials: Concrete01 has E0 = 2 f'c / eps0 in the core and in the cover, and the steel has E_s. The core is the
    rectangle inside the cover; the bars are on the faces (and the middle layer of the beam). Independent of OpenSees."""
    if sec_tag == SEC_COL:
        h, b, bar_area = H_COL, B_COL, A_BAR_COL
        bars = [(h / 2.0 - COVER, 3), (-(h / 2.0 - COVER), 3)]
    else:
        h, b, bar_area = H_BEAM, B_BEAM, A_BAR_BEAM
        bars = [(h / 2.0 - COVER, 3), (0.0, 2), (-(h / 2.0 - COVER), 3)]
    E_core = 2.0 * FC_CORE / EC0_CORE
    E_cover = 2.0 * FC_COVER / EC0_COVER
    E_steel = FY_STEEL / EY_STEEL
    b_core, h_core = b - 2.0 * COVER, h - 2.0 * COVER
    A_core, I_core = b_core * h_core, b_core * h_core**3 / 12.0
    A_gross, I_gross = b * h, b * h**3 / 12.0
    EA = E_core * A_core + E_cover * (A_gross - A_core) + E_steel * sum(n * bar_area for _, n in bars)
    EI = (E_core * I_core + E_cover * (I_gross - I_core)
          + E_steel * sum(n * bar_area * y**2 for y, n in bars))
    return float(EA), float(EI)


def classic_element(EA: float, EI: float, L: float) -> np.ndarray:
    """Textbook 6 x 6 Euler-Bernoulli frame element in local coordinates."""
    a, b1, b2, c1, c2 = EA / L, 12 * EI / L**3, 6 * EI / L**2, 4 * EI / L, 2 * EI / L
    return np.array([[a, 0, 0, -a, 0, 0],
                     [0, b1, b2, 0, -b1, b2],
                     [0, b2, c1, 0, -b2, c2],
                     [-a, 0, 0, a, 0, 0],
                     [0, -b1, -b2, 0, b1, -b2],
                     [0, b2, c2, 0, -b2, c1]])


def transform(c: float, s: float) -> np.ndarray:
    """6 x 6 rotation from global to local end displacements (ux, uy, rotation at each end)."""
    R = np.array([[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]])
    Tg = np.zeros((6, 6))
    Tg[:3, :3] = R
    Tg[3:, 3:] = R
    return Tg


def assemble_gross() -> tuple:
    """Gross linear stiffness K and the lumped mass M of the frame, all DOFs. The mass is the nodal mass only (the source
    has no element masses); the rotations carry no mass."""
    pos = node_positions()
    K = np.zeros((NDOF, NDOF))
    M = np.zeros((NDOF, NDOF))
    for tag, ni, nj, sec in ELEMENTS:
        EA, EI = section_properties(sec)
        (xi, yi), (xj, yj) = pos[ni], pos[nj]
        L = float(np.hypot(xj - xi, yj - yi))
        Tg = transform((xj - xi) / L, (yj - yi) / L)
        dofs = [frame_dof(ni, k) for k in range(3)] + [frame_dof(nj, k) for k in range(3)]
        K[np.ix_(dofs, dofs)] += Tg.T @ classic_element(EA, EI, L) @ Tg
    for n in (NODE_TOP_L, NODE_TOP_R):
        M[frame_dof(n, 0), frame_dof(n, 0)] += MASS_NODE
        M[frame_dof(n, 1), frame_dof(n, 1)] += MASS_NODE
    return K, M


def free_dofs() -> list:
    """Free DOFs of the frame (all but the two fixed bases)."""
    fixed = {frame_dof(n, k) for n in (NODE_BASE_L, NODE_BASE_R) for k in range(3)}
    return [d for d in range(NDOF) if d not in fixed]


def lowest_eigenvalues(K: np.ndarray, M: np.ndarray, count: int) -> np.ndarray:
    """Lowest `count` finite eigenvalues (rad^2/s^2) of K phi = lambda M phi on the free DOFs. The massless rotational DOFs
    are condensed out, which gives the finite eigenvalues that OpenSees returns with -fullGenLapack."""
    free = free_dofs()
    Kf = K[np.ix_(free, free)]
    d = np.diag(M)[free]
    t = np.where(d > 0.0)[0]
    r = np.where(d == 0.0)[0]
    K_cond = Kf[np.ix_(t, t)] - Kf[np.ix_(t, r)] @ np.linalg.solve(Kf[np.ix_(r, r)], Kf[np.ix_(r, t)])
    lam = np.sort(np.linalg.eigvals(np.linalg.solve(np.diag(d[t]), K_cond)).real)
    return lam[:count]


def opensees_initial_periods(steel_kind: int) -> tuple:
    """Shortest and longest of the four lowest periods of the frame at zero displacement (OpenSees, no analysis run)."""
    build_plain_model(steel_kind)
    ops.constraints("Plain")
    ops.numberer("Plain")
    ops.system("BandGeneral")
    lam = np.asarray(ops.eigen("-fullGenLapack", 4), dtype=float)
    periods = 2.0 * np.pi / np.sqrt(lam)
    return float(np.min(periods)), float(np.max(periods))


def validate(output_dir: Path, runs: dict) -> None:
    """Independent numpy checks, written to validation.txt.

    Checks: (1) the gross section stiffnesses (EA, EI) of the column and the beam from the source geometry; (2) the four
    lowest periods of the gross frame with the nodal masses as written, against OpenSees at zero displacement; (3) the same
    periods with the mass read as kg (Note 3), and the source's stated fundamental period; (4) the initial state read back
    from OpenSees against the source's U0, V0 and A0, and the element basic deformations straight after the call (Note 1);
    (5) the unit load pattern kept active (Note 2): its quasi-static
    displacement at the end of the run, from the gross linear frame; (6) the Rayleigh coefficients: the damping ratio that
    each mode receives at the state after the initial state (5 % and 3 % by construction); (7) the logarithmic-decrement
    estimate of each history (Note 6). The free-vibration responses are reported, not replicated.
    """
    report = []
    for label, sec_tag in (("column", SEC_COL), ("beam", SEC_BEAM)):
        EA, EI = section_properties(sec_tag)
        report.append(f"section {label} (tag {sec_tag}): EA = {EA:.6e} N, EI = {EI:.6e} N.mm^2 (numpy, gross, initial tangents)")

    K0, M0 = assemble_gross()
    periods_np = 2.0 * np.pi / np.sqrt(lowest_eigenvalues(K0, M0, 4))
    report.append(f"periods of the four lowest modes, gross frame with the nodal masses as written (numpy): "
                  f"{periods_np[0]:.6f} s, {periods_np[1]:.6f} s, {periods_np[2]:.6f} s, {periods_np[3]:.6f} s")
    t_np_min, t_np_max = float(np.min(periods_np)), float(np.max(periods_np))
    for steel_kind, name in ((1, "Steel01"), (2, "Hysteretic")):
        t_min, t_max = opensees_initial_periods(steel_kind)
        report.append(f"periods at zero displacement, four lowest modes ({name}, OpenSees): shortest {t_min:.6f} s, "
                      f"longest {t_max:.6f} s; numpy gross frame: shortest {t_np_min:.6f} s, longest {t_np_max:.6f} s")
    M_kg = M0 / 1000.0                              # the mass read as kg: 12000 kg = 12 N.s^2/mm (AGENT.md §12j)
    periods_kg = 2.0 * np.pi / np.sqrt(lowest_eigenvalues(K0, M_kg, 4))
    report.append(f"periods of the four lowest modes with the mass read as kg (numpy, nodal mass 12 N.s^2/mm): "
                  f"{periods_kg[0]:.6f} s, {periods_kg[1]:.6f} s, {periods_kg[2]:.6f} s, {periods_kg[3]:.6f} s; the "
                  f"source's header states a fundamental period of about 0.28 s (Note 3)")
    for label, run in runs.items():
        init = run["init"]
        report.append(f"initial state, {label}: node 3 in X read back from OpenSees: displacement {init['disp']:.6f} mm "
                      f"(U0 {U0:.6f}), velocity {init['vel']:.6e} mm/s (V0 {V0:.6e}), acceleration {init['acc']:.6e} "
                      f"mm/s^2 (A0 {A0:.6e})")
        report.append(f"initial state, {label}: largest element basic deformation straight after the call "
                      f"{init['basic_max']:.6e} (the elements have not taken the imposed displacement; Note 1)")

    free = free_dofs()
    force = np.zeros(NDOF)
    force[frame_dof(NODE_TOP_L, 0)] = 1.0 * N
    force[frame_dof(NODE_TOP_R, 0)] = 1.0 * N
    u_unit = np.zeros(NDOF)
    u_unit[free] = np.linalg.solve(K0[np.ix_(free, free)], force[free])
    u_per_load_factor = float(u_unit[frame_dof(NODE_TOP_L, 0)])
    t_end = float(DURATION / sec)
    report.append(f"unit load pattern kept active (Note 2): node-3 X displacement of the gross linear frame under t N at "
                  f"each of nodes 3 and 4 is {u_per_load_factor:.6e} mm per s of t, so {t_end * u_per_load_factor:.6f} mm "
                  f"at t = {t_end:.0f} s (quasi-static), against U0 = {U0:.6f} mm")

    for label, run in runs.items():
        alpha_m, beta_k, t_1, t_2 = run["ray"]
        ratios = []
        for period in (t_1, t_2):
            w = 2.0 * np.pi / period
            ratios.append(100.0 * (alpha_m / (2.0 * w) + beta_k * w / 2.0))
        report.append(f"periods of the eigen analysis run right after the initial state is set ({label}): mode 1 "
                      f"{t_1:.6f} s, mode 2 {t_2:.6f} s (the elements have not yet taken the imposed state, so these are "
                      f"the zero-displacement periods; Note 4)")
        report.append(f"modal damping ratios from the coefficients of that analysis ({label}): mode 1 "
                      f"{ratios[0]:.4f} %, mode 2 {ratios[1]:.4f} % (design {100 * DR:.0f} % and {100 * ZETA_MODE_2:.0f} %)")
    for label, run in runs.items():
        hist = run["hist"]
        report.append(f"first transient step, {label}: node-3 X displacement {hist['disp_x'][0]:.6f} mm, velocity "
                      f"{hist['vel_x'][0]:.6e} mm/s, acceleration {hist['acc_x'][0]:.6e} mm/s^2 (after one step of dt; "
                      f"the initial state was {run['init']['vel']:.6e} mm/s and {run['init']['acc']:.6e} mm/s^2)")
        report.append(f"logarithmic decrement of X, {label} (the source's estimate, not a modal ratio): "
                      f"{damping_ratio_logdec(run['hist']['disp_x']):.6f} %")
    (output_dir / "validation.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    for line in report:
        print(line)


# ── 13. MAIN ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    output_dir = Path(__file__).parent / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    opst.post.set_odb_path(str(output_dir))        # before any CreateODB (AGENT.md §12ac)
    run_1 = run_free_vibration(1, ODB_STEEL01, output_dir)
    run_2 = run_free_vibration(2, ODB_HYSTERETIC)
    ops.printModel("-JSON", "-file", str(output_dir / "model_info.json"))   # model of the last analysis
    runs = {"steel01": run_1, "hysteretic": run_2}
    post_process(output_dir, {ODB_STEEL01: run_1["odb"], ODB_HYSTERETIC: run_2["odb"]}, runs)
    validate(output_dir, runs)
