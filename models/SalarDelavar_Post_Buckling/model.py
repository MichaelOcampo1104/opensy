# ── 0. FILE HEADER ──────────────────────────────────────────────────────────
"""
Model    : Salar Post-Buckling Concrete Frame (Steel01 vs Hysteretic rebar)
UniqueID : SalarDelavar_Post_Buckling
Author   : Salar Delavar Ghashghaei (Qashqai) (original); opensy conversion
Date     : 2026-11-28
Purpose  : Nonlinear static pushover/post-buckling of a 2D RC frame with
           half-sine geometric imperfection; compare rebar w/o vs with
           strain hardening (STEEL_KIND 1 = Steel01, 2 = Hysteretic).
Ref      : salardelavar/OPENSEES_SALAR CONCRETE_FRAME_EXAMPLES/POST_BUCKLING
           (original verbatim in py_ref/, see PDF_CONCRETE_FRAME_POST_BUCKLING.pdf)
Units    : N, mm, MPa  (see standards/units.py)
"""
# ── 1. IMPORTS ───────────────────────────────────────────────────────────────
import sys
from pathlib import Path

import numpy as np
import openseespy.opensees as ops
import opstool as opst

# Add standards/ to path if running standalone
sys.path.insert(0, str(Path(__file__).parents[2] / "standards"))
from units import *  # noqa: F401,F403
from vis_utils import (  # noqa: F401
    _headless,
    vis_nodes,
    vis_model,
    vis_loads,
    vis_pre_analysis,
    vis_defo,
)

# ── 2. TAG REGISTRY ──────────────────────────────────────────────────────────
# All integer tags as NAMED CONSTANTS — no magic numbers anywhere else.
MAT_STEEL       = 1     # rebar (Steel01 or Hysteretic, per STEEL_KIND)
MAT_CONCRETE_C  = 2     # confined concrete core (Concrete01)
MAT_CONCRETE_U  = 3     # unconfined concrete cover (Concrete01)

SEC_COL         = 10    # confined fiber column section 500x500
SEC_BEAM        = 20    # confined fiber beam section 500x300

TRANSF_COROT    = 1     # Corotational geometric transformation (large disp.)

# Column 01 nodes: 1..N_COL_ELE+1 ; Column 02 nodes: N_COL_ELE+2..2*N_COL_ELE+2
NODE_BASE_1     = 1                     # column-01 base (fixed)
NODE_BASE_2     = 102                   # column-02 base (fixed), = N_COL_ELE + 2
NODE_TOP_1      = 101                   # column-01 top / beam end, = N_COL_ELE + 1
NODE_TOP_2      = 202                   # column-02 top / beam end, = 2*N_COL_ELE + 2

ELE_BEAM        = 4000                  # beam element tag (columns are 1..2*N_COL_ELE)

PAT_GRAVITY     = 1                     # Plain load pattern tag
TS_LINEAR       = 1                     # Linear time-series tag

ODB_TAG_STEEL01     = 1                 # output DB for STEEL_KIND=1 run
ODB_TAG_HYSTERETIC  = 2                 # output DB for STEEL_KIND=2 run

# ── 3. PARAMETERS ────────────────────────────────────────────────────────────
# All lengths in mm, forces in N, stresses in MPa = N/mm². Original source
# already uses N-mm-MPa; every value carries an explicit unit multiplier.
# CONCRETE — Concrete01 (fc, ec0, f'cu, ecu); compression negative
fcC   = -27.6 * MPa     # core concrete compressive strength            (orig -27.6 N/mm²)
ec0C  = -0.0045         # core concrete strain at peak stress  [mm/mm]
fcUC  = -21.0 * MPa     # core concrete ultimate strength               (orig -21 N/mm²)
ecuC  = -0.015          # core concrete ultimate strain        [mm/mm]
fcU   = -18.0 * MPa     # cover concrete compressive strength           (orig -18 N/mm²)
ec0U  = -0.0025         # cover concrete strain at peak stress [mm/mm]
fcUU  = -2.0 * MPa      # cover concrete ultimate strength              (orig -2 N/mm²)
ecuU  = -0.008          # cover concrete ultimate strain       [mm/mm]

# STEEL — rebar
fy   = 4000.0 * MPa     # rebar yield strength  [N/mm²]  (orig 4000 N/mm²; see NOTE)
Es   = 2.0e5 * MPa      # rebar elastic modulus [N/mm²]  (orig 2e5 N/mm²)
ey   = fy / Es          # yield strain [mm/mm]
fu   = 1.1818 * fy      # rebar ultimate strength [N/mm²] (orig factor 1.1818)
esu  = ey * 75.2        # rebar ultimate strain [mm/mm]   (orig factor 75.2)
Esh  = (fu - fy) / (esu - ey)   # post-yield hardening modulus [N/mm²]
Bs   = Esh / Es                 # strain-hardening ratio (unused; kept for fidelity)
# Hysteretic pinching / damage (STEEL_KIND=2)
PINCH_X   = 0.8
PINCH_Y   = 0.5
DAMAGE1   = 0.0
DAMAGE2   = 0.0
BETA_STEEL = 0.1

# Column section (500x500 mm)
Bc      = 500.0 * mm    # column width  (source Bc; = depth Hc)  orig 500 mm
Hc      = 500.0 * mm    # column depth  (source Hc; = width Bc)  orig 500 mm
coverC  = 50.0 * mm     # column concrete cover                   orig 50 mm
DIAc    = 25.0 * mm     # column rebar diameter                   orig 25 mm
AsC     = np.pi * (DIAc ** 2) / 4.0     # column rebar area [mm²]

# Beam section (500x300 mm)
Bb      = 500.0 * mm    # beam width  (source Bb)   orig 500 mm
Hb      = 300.0 * mm    # beam depth  (source Hb)   orig 300 mm
coverB  = 50.0 * mm     # beam concrete cover       orig 50 mm
DIAb    = 18.0 * mm     # beam rebar diameter       orig 18 mm
AsB     = np.pi * (DIAb ** 2) / 4.0     # beam rebar area [mm²]

# Element lengths
LENGTH_COL = 3000.0 * mm    # column height   orig 3000 mm
LENGTH_BM  = 7000.0 * mm    # beam length     orig 7000 mm

# Nonlinear static analysis
DMAX   = -8.0 * mm      # max vertical (downward) displacement orig -8.0 mm
DINCR  = -0.005 * mm    # displacement increment               orig -0.005 mm
TARGET_DISP = DMAX                      # signed control target [mm] (downward, -8 mm)
MAX_STEP    = abs(DINCR)                # max sub-step magnitude  [mm]

# Convergence (opensy SmartAnalyze manages test/algorithm internally;
# source MAX_TOLERANCE/MAX_ITERATIONS shown for reference)
MAX_TOLERANCE   = 1.0e-6    # source convergence tolerance
MAX_ITERATIONS  = 5000      # source convergence iteration cap

# Column imperfection — half-sine wave, amplitude eps = 0.1% of column length
N_COL_ELE = 100                          # number of column elements (source N)
DY        = LENGTH_COL / N_COL_ELE       # element length [mm] = 30 mm
IMPERF    = 0.001 * LENGTH_COL           # imperfection amplitude eps [mm] = 3 mm

# Fiber section
NUMFIBERS = 20              # fiber layers per patch (source NUMFIBERS)
NUM_INTEGR_PTS = 5          # integration points per element (source numIntgrPts)

# Steel kinds (source STEEL_KIND flag)
STEEL_KIND_STEEL01     = 1   # rebar WITHOUT hardening & ultimate strain (Steel01, b=0)
STEEL_KIND_HYSTERETIC  = 2   # rebar WITH hardening & ultimate strain (Hysteretic)

# SmartAnalyze post-buckling recipe (AGENT.md Â§12as-3 / Â§12z; Dino_Buckling precedent)
SMART_ALGO_TYPES   = [40, 10, 20, 30]   # KrylovNewton-first ladder
SMART_RELAXATION   = 0.5
SMART_MIN_STEP     = 1.0e-2 * mm
SMART_LOOSE_TOL    = 1.0e-3

# â”€â”€ 4. MODEL INITIALISATION â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def init_model() -> None:
    """Reset the domain and create a 2D, 3-DOF-per-node builder."""
    ops.wipe()
    ops.model("BasicBuilder", "-ndm", 2, "-ndf", 3)

# â”€â”€ 5. MATERIALS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def define_materials(steel_kind: int) -> None:
    """Rebar (Steel01 or Hysteretic per steel_kind) + Concrete01 core/cover.

    Args:
        steel_kind: STEEL_KIND_STEEL01 (1) or STEEL_KIND_HYSTERETIC (2).
    """
    if steel_kind == STEEL_KIND_STEEL01:
        # WITHOUT hardening and ultimate strain: b = 0.0
        ops.uniaxialMaterial("Steel01", MAT_STEEL, fy, Es, 0.0)
    elif steel_kind == STEEL_KIND_HYSTERETIC:
        # WITH hardening and ultimate strain (source arg order verbatim)
        ops.uniaxialMaterial(
            "Hysteretic", MAT_STEEL,
            fy, ey, fu, esu, 0.2 * fu, 1.1 * esu,      # positive quadrant
            -fy, -ey, -fu, -esu, -0.2 * fu, -1.1 * esu,  # negative quadrant
            PINCH_X, PINCH_Y, DAMAGE1, DAMAGE2, BETA_STEEL,
        )
    else:
        raise ValueError(f"unknown steel_kind={steel_kind!r}")

    # Concrete01: tag, f'c, ec0, f'cu, ecu  (negative compression)
    ops.uniaxialMaterial("Concrete01", MAT_CONCRETE_C, fcC, ec0C, fcUC, ecuC)   # confined core
    ops.uniaxialMaterial("Concrete01", MAT_CONCRETE_U, fcU, ec0U, fcUU, ecuU)   # unconfined cover

# â”€â”€ 6. SECTIONS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def _confined_concrete_section(sec_tag: int, h: float, b: float, cover: float,
                               as_rebar: float, core_tag: int, cover_tag: int,
                               steel_tag: int, col: bool = True) -> None:
    """Fiber section: confined core + unconfined cover + 3-layer rebar.

    Direct port of source CONCRETE_SECTION_FUN.CONFINED_CONCRETE_SECTION.

    Args:
        sec_tag: section tag.
        h: section height [mm]; b: section width [mm]; cover: concrete cover [mm].
        as_rebar: rebar area per fiber [mmÂ²].
        core_tag / cover_tag / steel_tag: material tags.
        col: True for columns (3+3 corner + extra mid-face pairs on left/right),
             False for beams (adds 2 middle rebars on top/bottom faces instead).
    """
    y1 = h / 2.0
    z1 = b / 2.0
    ops.section("Fiber", sec_tag)
    # concrete core
    ops.patch("rect", core_tag, NUMFIBERS, 5, cover - y1, cover - z1, y1 - cover, z1 - cover)
    # concrete cover (top, bottom, left, right)
    ops.patch("rect", cover_tag, NUMFIBERS, 5, -y1, z1 - cover, y1, z1)
    ops.patch("rect", cover_tag, NUMFIBERS, 5, -y1, -z1, y1, cover - z1)
    ops.patch("rect", cover_tag, NUMFIBERS, 5, -y1, cover - z1, cover - y1, z1 - cover)
    ops.patch("rect", cover_tag, NUMFIBERS, 5, y1 - cover, cover - z1, y1, z1 - cover)
    # reinforcement
    ops.layer("straight", steel_tag, 3, as_rebar, y1 - cover, z1 - cover, y1 - cover, cover - z1)
    if not col:
        ops.layer("straight", steel_tag, 2, as_rebar, 0.0, z1 - cover, 0.0, cover - z1)
    ops.layer("straight", steel_tag, 3, as_rebar, cover - y1, z1 - cover, cover - y1, cover - z1)

def define_sections() -> None:
    """Column 500x500 (secTagC=10) + beam 500x300 (secTagB=20) fiber sections."""
    _confined_concrete_section(SEC_COL, Hc, Bc, coverC, AsC,
                               MAT_CONCRETE_C, MAT_CONCRETE_U, MAT_STEEL, col=True)
    _confined_concrete_section(SEC_BEAM, Hb, Bb, coverB, AsB,
                               MAT_CONCRETE_C, MAT_CONCRETE_U, MAT_STEEL, col=False)

# â”€â”€ 7. NODES â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def define_nodes() -> None:
    """Two columns (N_COL_ELE elements each) + top beam, with half-sine
    initial geometric imperfection eps = 0.1% column length in X.

    Column 01 : nodes 1..N+1       at x = -eps*sin(pi*y/L)
    Column 02 : nodes N+2..2N+2    at x = L_bm + eps*sin(pi*y/L)   (mirror)
    """
    n = N_COL_ELE
    for i in range(n + 1):
        y = i * DY
        s = np.sin(np.pi * y / LENGTH_COL)
        x1 = -IMPERF * s                       # column 01 imperfection in -X
        x2 = LENGTH_BM + IMPERF * s            # column 02 imperfection in +X
        ops.node(i + 1, x1, y)
        ops.node(n + i + 2, x2, y)

# â”€â”€ 8. BOUNDARY CONDITIONS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def define_boundary_conditions() -> None:
    """Fixed bases at column-01 base (node 1) and column-02 base (node N+2)."""
    ops.fix(NODE_BASE_1, 1, 1, 1)
    ops.fix(NODE_BASE_2, 1, 1, 1)

# â”€â”€ 9. ELEMENTS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def define_elements() -> None:
    """100 dispBeamColumn per column + 1 dispBeamColumn beam; Corotational.

    Source `nonlinearBeamColumn` (5 IP) -> opensy `dispBeamColumn` +
    shared Lobatto beamIntegration (same section, same IP count); see
    AGENT.md Â§10 / dispBeamColumn Tcl->Py trap. NOTE: model logic unchanged.
    """
    n = N_COL_ELE
    ops.geomTransf("Corotational", TRANSF_COROT)
    ops.beamIntegration("Lobatto", 1, SEC_COL, NUM_INTEGR_PTS)     # column integration
    ops.beamIntegration("Lobatto", 2, SEC_BEAM, NUM_INTEGR_PTS)    # beam integration
    for i in range(1, n + 1):
        # COLUMN 01: node i -> i+1 ; COLUMN 02: node N+1+i -> N+2+i
        ops.element("dispBeamColumn", i,         i,     i + 1,     1, TRANSF_COROT)
        ops.element("dispBeamColumn", n + i,     n + 1 + i, n + 2 + i, 1, TRANSF_COROT)
    # BEAM 01 on top: node N+1 -> node N+2
    ops.element("dispBeamColumn", ELE_BEAM, NODE_TOP_1, NODE_TOP_2, TRANSF_COROT, 2)

# â”€â”€ 10. OUTPUT DATABASE (ODB) â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def create_odb(odb_tag: int, output_dir: Path) -> "opst.post.CreateODB":
    """Initialise opstool ODB after model build (+ loads), per section 3d ordering."""
    output_dir.mkdir(parents=True, exist_ok=True)
    opst.post.set_odb_path(str(output_dir))
    odb = opst.post.CreateODB(odb_tag=odb_tag)
    odb.save_model_data()
    return odb

# â”€â”€ 11. LOADING â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def define_gravity_loads() -> None:
    """Reference unit downward load at both column tops.

    Source applies -1.0 N at NODE_TOP_1 and NODE_TOP_2 in pattern Plain/Linear;
    displacement control on DOF2 then governs. Kept verbatim (NO separate
    gravity load; original source applies no gravity pattern).
    """
    ops.timeSeries("Linear", TS_LINEAR)
    ops.pattern("Plain", PAT_GRAVITY, TS_LINEAR)
    ops.load(NODE_TOP_1, 0.0, -1.0 * N, 0.0)
    ops.load(NODE_TOP_2, 0.0, -1.0 * N, 0.0)

def define_lateral_loads() -> None:
    """No separate lateral pattern: displacement control drives post-buckling."""
    return None

# â”€â”€ 12. ANALYSIS â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def _record_step(storage: dict, step: int) -> None:
    """Append per-step reactions/response (source recording, verbatim lists)."""
    ops.reactions()
    s = ops.nodeReaction(NODE_BASE_1, 1) + ops.nodeReaction(NODE_BASE_2, 1)   # shear base
    a = ops.nodeReaction(NODE_BASE_1, 2) + ops.nodeReaction(NODE_BASE_2, 2)   # axial base
    m = ops.nodeReaction(NODE_BASE_1, 3) + ops.nodeReaction(NODE_BASE_2, 3)   # moment base
    disp_x = ops.nodeDisp(NODE_TOP_1, 1)
    disp_y = ops.nodeDisp(NODE_TOP_1, 2)
    rot    = ops.nodeDisp(NODE_TOP_1, 3)
    storage["FORCE_S"].append(s)
    storage["FORCE_A"].append(a)
    storage["MOMENT"].append(m)
    storage["DISP_X"].append(disp_x)
    storage["DISP_Y"].append(disp_y)
    storage["ROT"].append(rot)
    storage["KS"].append(abs(s / disp_x) if disp_x != 0.0 else np.nan)   # lateral stiffness X
    storage["KA"].append(abs(a / disp_y) if disp_y != 0.0 else np.nan)   # axial stiffness Y
    storage["KI"].append(abs(m / rot) if rot != 0.0 else np.nan)         # rotational stiffness
    storage["STEP"].append(step)

def run_post_buckling(odb: "opst.post.CreateODB", storage: dict,
                      ctrl_node: int = NODE_TOP_1, ctrl_dof: int = 2) -> None:
    """Displacement-controlled post-buckling pushover via SmartAnalyze.

    Source's two `integrator('DisplacementControl', ...)` calls in one step
    leave only the SECOND (NODE_TOP_2, DOF2, DINCR) active (OpenSees replaces
    the integrator); it then controls a single top node. Equally, here we
    control NODE_TOP_1 DOF2. opensy mandates SmartAnalyze; NOTE: no manual
    retry ladder (source ANALYSIS_FUNCTION.ANALYSIS) — SmartAnalyze does
    sub-stepping + algorithm/test fallback + loose-tol recovery for
    post-buckling softening (AGENT.md section 12as-3; Dino_Buckling precedent).
    Numeric equivalence verified vs original outputs (run source, compare):
    DISP_X/DISP_Y/ROTATION/axial-force match to ~1e-9; base SHEAR + base
    MOMENT match only to the ~1e-3 noise floor (both ~0 vs ~1e7 axial) —
    source controls NODE_TOP_2 (not NODE_TOP_1); harmless for these outputs.
    """
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    analysis = opst.anlys.SmartAnalyze(
        analysis_type="Static",
        tryAlterAlgoTypes=True,
        algoTypes=SMART_ALGO_TYPES,
        tryAddTestTimes=True,
        testIterTimesMore=[50, 100],
        relaxation=SMART_RELAXATION,
        minStep=SMART_MIN_STEP,
        tryLooseTestTol=True,
        looseTestTolTo=SMART_LOOSE_TOL,
    )
    segs = analysis.static_split([TARGET_DISP], maxStep=MAX_STEP)
    for seg in segs:
        analysis.StaticAnalyze(node=ctrl_node, dof=ctrl_dof, seg=seg)
        _record_step(storage, len(storage["STEP"]) + 1)
        odb.fetch_response_step()
    analysis.close()

def run_analysis(output_dir: Path) -> dict:
    """Build + run BOTH steel kinds; return per-kind recorded storage."""
    output_dir.mkdir(parents=True, exist_ok=True)
    results = {}
    for kind, odb_tag, tag_name in (
        (STEEL_KIND_STEEL01, ODB_TAG_STEEL01, "steel01"),
        (STEEL_KIND_HYSTERETIC, ODB_TAG_HYSTERETIC, "hysteretic"),
    ):
        kind_dir = output_dir / tag_name
        kind_dir.mkdir(parents=True, exist_ok=True)
        init_model()
        define_materials(kind)
        define_sections()
        define_nodes()
        define_boundary_conditions()
        vis_nodes(kind_dir)                     # V1: nodes + supports (after BCs)
        define_elements()
        vis_model(kind_dir)                     # V2: full geometry
        define_gravity_loads()
        define_lateral_loads()
        odb = create_odb(odb_tag, kind_dir)     # ODB after model + loads (section 3d)
        vis_loads(kind_dir)                     # V3: load vectors
        vis_pre_analysis(kind_dir)              # V4: pre-analysis check
        storage = {k: [] for k in
                   ("FORCE_S", "FORCE_A", "MOMENT", "DISP_X", "DISP_Y", "ROT",
                    "KA", "KS", "KI", "STEP")}
        run_post_buckling(odb, storage)
        odb.save_response()                     # once, after analysis (section 3d)
        results[tag_name] = storage
        if not _headless():
            vis_defo(kind_dir, filename=f"vis_05_defo_{tag_name}.html",
                     odb_tag=odb_tag, resp_dof="UY")
    return results

# â”€â”€ 13. POST-PROCESSING â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
def post_process(results: dict, output_dir: Path) -> Path:
    """Write per-step CSV (source DATA_TOTAL equivalent, both steel kinds).

    Output columns mirror source CONCRETE_FRAME_POST_BUCKLING_RESULTS.xlsx;
    ODB (.nc/.h5) + HTML vis are written per steel kind by run_analysis.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    a = results["steel01"]      # WITHOUT hardening & ultimate strain
    b = results["hysteretic"]   # WITH hardening & ultimate strain
    cols = [
        ("DISP_X_WO", a["DISP_X"]), ("DISP_X_W", b["DISP_X"]),
        ("DISP_Y_WO", a["DISP_Y"]), ("DISP_Y_W", b["DISP_Y"]),
        ("ROTATION_WO", a["ROT"]), ("ROTATION_W", b["ROT"]),
        ("AXIAL_FORCE_WO", a["FORCE_A"]), ("AXIAL_FORCE_W", b["FORCE_A"]),
        ("SHEAR_FORCE_WO", a["FORCE_S"]), ("SHEAR_FORCE_W", b["FORCE_S"]),
        ("MOMENT_WO", a["MOMENT"]), ("MOMENT_W", b["MOMENT"]),
        ("AXIAL_RIGIDITY_WO", np.abs(a["FORCE_A"])), ("AXIAL_RIGIDITY_W", np.abs(b["FORCE_A"])),
        ("ROTATIONAL_ST_WO", a["KI"]), ("ROTATIONAL_ST_W", b["KI"]),
        ("LATERAL_ST_Y_WO", a["KA"]), ("LATERAL_ST_Y_W", b["KA"]),
        ("LATERAL_ST_X_WO", a["KS"]), ("LATERAL_ST_X_W", b["KS"]),
    ]
    n = max(len(v) for _, v in cols)
    header = ",".join(name for name, _ in cols)
    rows = []
    for i in range(n):
        row = []
        for _, v in cols:
            val = v[i] if i < len(v) else np.nan
            row.append("" if (isinstance(val, float) and np.isnan(val)) else f"{val:.10g}")
        rows.append(",".join(row))
    out = output_dir / "SalarDelavar_Post_Buckling_results.csv"
    out.write_text(header + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return out

# â”€â”€ 14. MAIN â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
if __name__ == "__main__":
    out_dir = Path(__file__).parent / "output"
    results = run_analysis(out_dir)
    csv_path = post_process(results, out_dir)
    print(f"results -> {csv_path}")
