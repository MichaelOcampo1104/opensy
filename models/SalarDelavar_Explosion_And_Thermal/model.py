# ── 0. FILE HEADER ──────────────────────────────────────────────────────────
"""
Model    : 2D reinforced-concrete portal frame, one bay and one storey: two 3 m columns and a 7 m beam, each 500 x 500 mm
           (columns) and 500 x 300 mm (beam), both bases fixed. Each member is a dispBeamColumnThermal element with a
           corotational transformation and five Lobatto integration points; each section is a FiberThermal section with
           Concrete02Thermal concrete and Steel01Thermal rebar. The source's two analyses run in sequence on this model:
           a transient phase under the distributed load on the beams, then a thermal phase in which all twelve elements
           are heated uniformly to 900 deg C in 800 load-controlled steps. The beam load is removed first, and the first
           thermal step returns the frame to its thermal-only equilibrium (README.md, Note 11).
UniqueID : SalarDelavar_Explosion_And_Thermal
Author   : Salar Delavar Ghashghaei (GitHub salardelavar/OPENSEES_SALAR); converted to the standard layout
Date     : 2026-12-09
Purpose  : Explosion (transient) and thermal analysis of the frame. The source's Friedlander explosion pressure is defined
           but not applied, because its load pattern is commented out (README.md, Note 2). The transient phase uses
           SmartAnalyze (HHT with alpha = 1, Rayleigh damping from the first two modes). The thermal phase uses a manual
           LoadControl loop, the AGENT.md §3c and §10 exception (README.md, Note 5), approved by the user in chat on 2026-12-09.
Status   : converted and compile-checked, run three times on 2026-12-10 (exit code 0 each); results not validated (README.md, Note 10).
           Responses are recorded at each step.
Ref      : py_ref/CONCRETE_FRAME_EXPLOSION_IMPACT_LOAD-THERMAL_LOAD.py (source main). py_ref/CONCRETE_THERMAL_SECTION_FUN.py
           (section helper, reproduced in section_fibres), py_ref/ANALYSIS_FUNCTION.py (algorithm ladder, reproduced in
           retry_failed_step), py_ref/PLOT_2D.py (deformed plot, replaced by vis_defo). py_ref/BILINEAR_CURVE.py and
           py_ref/CONCRETE_FIBERTHERMAL_SECTION.py are not imported by the source main. Source:
           https://github.com/salardelavar/OPENSEES_SALAR/tree/main/CONCRETE_FRAME_EXAMPLES/EXPLOSION_%26_THERMAL
Units    : N, mm, MPa  (see standards/units.py)
"""

# ── 1. IMPORTS ───────────────────────────────────────────────────────────────
import sys
from pathlib import Path

import numpy as np
import openseespy.opensees as ops
import opstool as opst
from scipy.optimize import fsolve

# models/<UniqueID>/model.py -> repository root is parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "standards"))
from units import *  # noqa: E402,F403  (N, mm, sec, MPa)
from vis_utils import (  # noqa: E402
    vis_curves,
    vis_defo,
    vis_loads,
    vis_model,
    vis_nodes,
    vis_pre_analysis,
)

# ── 2. TAG REGISTRY ──────────────────────────────────────────────────────────
N_NODES = 13                              # nodes of the source (ops.node 1 to 13)
N_ELEMENTS = 12                           # source elements: 8 columns (1 to 8) and 4 beams (9 to 12)
ODB_TAG_EXPLOSION = 1                     # transient phase (the source's pattern 1, the beam load)
ODB_TAG_THERMAL = 2                       # thermal phase (the source's pattern 2)
NODE_BASE_L, NODE_BASE_R = 1, 2           # fixed bases (source nodes 1 and 2)
NODE_TOP_L, NODE_TOP_R = 3, 4             # top corners (source nodes 3 and 4)
NODE_BEAM_1, NODE_BEAM_2, NODE_BEAM_3 = 5, 6, 7           # beam nodes (source nodes 5 to 7)
NODE_COL_L_1, NODE_COL_L_2, NODE_COL_L_3 = 8, 9, 10       # left column nodes (source nodes 8 to 10)
NODE_COL_R_1, NODE_COL_R_2, NODE_COL_R_3 = 11, 12, 13     # right column nodes (source nodes 11 to 13)
RESP_NODE = NODE_TOP_L                    # node whose displacements are recorded (source node 3)
DOF_X, DOF_Y, DOF_ROT = 1, 2, 3           # OpenSees DOF numbers (1-based): X, Y, rotation about Z
MAT_CONCRETE_CORE, MAT_CONCRETE_COVER, MAT_STEEL = 1, 2, 3   # source coreTag, coverTag, steelTag
SEC_COLUMN, SEC_BEAM = 10, 20             # FiberThermal sections (source secTagC, secTagB)
BI_BEAM, BI_COLUMN = 1, 2                 # Lobatto beam integration (source biTagB, biTagC)
TRANSF_TAG = 1                            # corotational transformation (source transfTag)
TS_BEAM_LOAD, TS_THERMAL = 1, 2           # linear time series (source Time_Tag01, Time_Tag02)
PAT_BEAM_LOAD, PAT_THERMAL = 1, 2         # beam-load pattern (source patternTag01) and thermal pattern (source patternTag02)
# (element tag, node i, node j, beam integration tag), as in the source
ELEMENTS = (
    (1, NODE_BASE_L, NODE_COL_L_1, BI_COLUMN),
    (2, NODE_COL_L_1, NODE_COL_L_2, BI_COLUMN),
    (3, NODE_COL_L_2, NODE_COL_L_3, BI_COLUMN),
    (4, NODE_COL_L_3, NODE_TOP_L, BI_COLUMN),
    (5, NODE_BASE_R, NODE_COL_R_1, BI_COLUMN),
    (6, NODE_COL_R_1, NODE_COL_R_2, BI_COLUMN),
    (7, NODE_COL_R_2, NODE_COL_R_3, BI_COLUMN),
    (8, NODE_COL_R_3, NODE_TOP_R, BI_COLUMN),
    (9, NODE_TOP_L, NODE_BEAM_1, BI_BEAM),
    (10, NODE_BEAM_1, NODE_BEAM_2, BI_BEAM),
    (11, NODE_BEAM_2, NODE_BEAM_3, BI_BEAM),
    (12, NODE_BEAM_3, NODE_TOP_R, BI_BEAM),
)
COLUMN_ELE_TAGS = (1, 2, 3, 4, 5, 6, 7, 8)
BEAM_ELE_TAGS = (9, 10, 11, 12)

# ── 3. PARAMETERS ────────────────────────────────────────────────────────────
# All lengths in mm, forces in N, stresses in MPa = N/mm², mass in N·s²/mm. Time in s, temperature in deg C.
bay_length = 7000.0 * mm                  # originally LENGTH_BM = 7000 mm, beam span between the column axes
story_height = 3000.0 * mm                # originally LENGTH_COL = 3000 mm, column height
col_width = 500.0 * mm                    # originally Bc = 500 mm
col_depth = 500.0 * mm                    # originally Hc = 500 mm
col_cover = 50.0 * mm                     # originally coverC = 50 mm
col_bar_dia = 25.0 * mm                   # originally DIAc = 25 mm (six bars: three on each face)
beam_width = 500.0 * mm                   # originally Bb = 500 mm
beam_depth = 300.0 * mm                   # originally Hb = 300 mm
beam_cover = 50.0 * mm                    # originally coverB = 50 mm
beam_bar_dia = 18.0 * mm                  # originally DIAb = 18 mm (eight bars: three top, two middle, three bottom)
col_bar_area = np.pi * col_bar_dia**2 / 4  # originally AsC = pi DIAc^2 / 4
beam_bar_area = np.pi * beam_bar_dia**2 / 4  # originally AsB = pi DIAb^2 / 4
N_FIBRES_Y = 20                           # originally NUMFIBERS (fibres along the depth of the core)
N_FIBRES_Z = 5                            # originally NTHICK (fibres across the width of the core)
N_INTEGRATION_POINTS = 5                  # originally numIntegrationPoints (Lobatto, both member types)

# Concrete02Thermal (the source's Eurocode 2 temperature-dependent concrete). Core = confined, cover = unconfined.
fc_core = -27.6 * MPa                     # originally fcC = -27.6 N/mm² (compression negative)
ec0_core = -0.0045                        # originally ec0C (strain)
fcu_core = -21.0 * MPa                    # originally fcUC
ecu_core = -0.015                         # originally ecuC (strain)
lambda_core = 0.1                         # originally lamdaC
ft_core = 0.005 * MPa                     # originally ftC
ets_core = ft_core / 0.002                # originally EtsC = ftC / 0.002
fc_cover = -18.0 * MPa                    # originally fcU
ec0_cover = -0.0025                       # originally ec0U (strain)
fcu_cover = -2.0 * MPa                    # originally fcUU
ecu_cover = -0.008                        # originally ecuU (strain)
lambda_cover = 0.1                        # originally lamdaU
ft_cover = 0.005 * MPa                    # originally ftU
ets_cover = ft_cover / 0.002              # originally EtsU = ftU / 0.002

# Steel01Thermal rebar, as written in the source. Bs = Esh / Es, with Esh from fu and esu.
fy = 4000.0 * MPa                         # originally fy = 4000 N/mm² (as written; high for rebar)
Es = 2.0e5 * MPa                          # originally Es = 2e5 N/mm²
ey = fy / Es                              # yield strain
fu = 1.1818 * fy                          # ultimate strength (source)
esu = ey * 75.2                           # ultimate strain (source)
Esh = (fu - fy) / (esu - ey)              # hardening modulus (source)
Bs = Esh / Es                             # hardening ratio, the Steel01Thermal parameter b

max_thermal = 900.0                       # originally Max_Thermal = 900 deg C, uniform over every element (Note 7)
beam_udl = -0.5 * N / mm                  # originally dl = -0.5 N/mm, downward on the four beam elements

# Nodal mass at nodes 3 and 4 (X and Y, none in rotation). The source computes |dl| x LENGTH_BM = 0.5 x 7000 = 3500 and
# labels it [kg]. The source declares its units as mm, N, s, so the value is used as N·s²/mm, as written (README.md, Note 3).
mass_as_written = 3500.0                  # originally MASS = |dl| * LENGTH_BM (source label [kg])
nodal_mass = mass_as_written * N * sec**2 / mm

# Analysis
duration = 15.0 * sec                     # originally duration = 15.0 s
dt = 0.001 * sec                          # originally dt = 0.01, reset to 0.001 s before use (README.md, Note 4)
n_transient_steps = int(round(duration / dt))   # 15,000 steps (README.md, Note 4)
damping_ratio = 0.05                      # originally DR = 0.05, for modes 1 and 2 (Rayleigh)
hht_alpha = 1.0                           # originally alpha = 1 (HHT)
hht_gamma = 1.5 - hht_alpha               # originally gamma = 1.5 - alpha = 0.5
hht_beta = (2.0 - hht_alpha) ** 2 / 4.0   # originally beta = (2 - alpha)^2 / 4 = 0.25 (alpha = 1 is Newmark 0.5, 0.25)
thermal_steps = 800                       # originally Nstep = 800
test_type = "NormDispIncr"                # originally ops.test('NormDispIncr', ...)
test_tol = 1.0e-10                        # originally MAX_TOLERANCE = 1.0e-10
test_iter = 10000                         # originally MAX_ITERATIONS = 10000
transient_algo_types = [10, 41, 40, 20, 50]   # Newton first, as in the source and the impact sibling (AGENT.md §3c)
odb_every_transient = 30                  # store every 30th transient step (about 500 ODB steps, AGENT.md §3d)
odb_every_thermal = 2                     # store every second thermal step (about 400 ODB steps, AGENT.md §3d)
deformed_scale = 10.0                     # originally PLOT_2D_FRAME(deformed_scale=10)
retry_tests = ("NormDispIncr", "RelativeEnergyIncr", "RelativeNormUnbalance", "RelativeNormDispIncr", "NormUnbalance")
# (algorithm, flag) pairs of the source's ANALYSIS_FUNCTION ladder; the flag '-initial' is set for the first two
retry_algorithms = (
    ("KrylovNewton", "-initial"),
    ("SecantNewton", "-initial"),
    ("RaphsonNewton", None),
    ("PeriodicNewton", None),
    ("BFGS", None),
    ("Broyden", None),
    ("NewtonLineSearch", None),
)

# Friedlander explosion pressure (defined in the source, not applied: README.md, Note 2)
friedlander_p0 = 1.0e5 * N                # originally P0 = 1e5 N
friedlander_t0 = 0.1 * sec                # originally t0 = 0.1 s (positive phase duration)
friedlander_decay = 1.3                   # originally A = 1.3 (wave decay coefficient)
impact_duration = 2.0 * sec               # originally impact_duration = 2.0 s


# ── 4. MODEL INITIALISATION ──────────────────────────────────────────────────
def init_model() -> None:
    """Reset OpenSees and create a 2D model with 3 DOFs per node (source ops.model('basic', '-ndm', 2, '-ndf', 3))."""
    ops.wipe()
    ops.model("BasicBuilder", "-ndm", 2, "-ndf", 3)


# ── 5. NODES AND SUPPORTS ────────────────────────────────────────────────────
def define_nodes_and_supports() -> None:
    """The thirteen nodes of the source (corner, beam and column nodes, source ops.node) and the fixed bases (source ops.fix)."""
    ops.node(NODE_BASE_L, 0.0 * mm, 0.0 * mm)
    ops.node(NODE_BASE_R, bay_length, 0.0 * mm)
    ops.node(NODE_TOP_L, 0.0 * mm, story_height)
    ops.node(NODE_TOP_R, bay_length, story_height)
    ops.node(NODE_BEAM_1, 0.25 * bay_length, story_height)
    ops.node(NODE_BEAM_2, 0.50 * bay_length, story_height)
    ops.node(NODE_BEAM_3, 0.75 * bay_length, story_height)
    ops.node(NODE_COL_L_1, 0.0 * mm, 0.25 * story_height)
    ops.node(NODE_COL_L_2, 0.0 * mm, 0.50 * story_height)
    ops.node(NODE_COL_L_3, 0.0 * mm, 0.75 * story_height)
    ops.node(NODE_COL_R_1, bay_length, 0.25 * story_height)
    ops.node(NODE_COL_R_2, bay_length, 0.50 * story_height)
    ops.node(NODE_COL_R_3, bay_length, 0.75 * story_height)
    ops.fix(NODE_BASE_L, 1, 1, 1)
    ops.fix(NODE_BASE_R, 1, 1, 1)


def define_nodal_masses() -> None:
    """Lumped masses at the two top nodes in X and Y, none in rotation (source ops.mass(3, MASS, MASS, 0.0) and node 4).

    The other nodes carry no mass, as in the source (README.md, Note 8).
    """
    ops.mass(NODE_TOP_L, nodal_mass, nodal_mass, 0.0)
    ops.mass(NODE_TOP_R, nodal_mass, nodal_mass, 0.0)


# ── 6. SECTIONS ──────────────────────────────────────────────────────────────
def define_materials() -> None:
    """Concrete02Thermal core and cover and Steel01Thermal rebar (source uniaxialMaterial lines).

    The cover material is defined, but no element or section uses it (README.md, Note 1).
    """
    ops.uniaxialMaterial("Steel01Thermal", MAT_STEEL, fy, Es, Bs)
    ops.uniaxialMaterial("Concrete02Thermal", MAT_CONCRETE_CORE, fc_core, ec0_core, fcu_core, ecu_core,
                         lambda_core, ft_core, ets_core)
    ops.uniaxialMaterial("Concrete02Thermal", MAT_CONCRETE_COVER, fc_cover, ec0_cover, fcu_cover, ecu_cover,
                         lambda_cover, ft_cover, ets_cover)


def section_fibres(sec_tag: int, depth: float, width: float, cover: float, bar_area: float,
                   middle_bars: bool) -> list:
    """FiberThermal section of a rectangular member (source CONFINED_CONCRETE_SECTION_THERMAL, README.md, Note 1).

    The core concrete is an N_FIBRES_Y x N_FIBRES_Z grid of fibres inside the cover. The rebar is three bars on each face
    (y = +/- (depth/2 - cover)), at z = -(width/2 - cover), 0 and +(width/2 - cover). A beam has two more bars at y = 0,
    at z = +/-(width/2 - cover). The source's cover-concrete strips are defined but never called, so no cover fibres are added.

    Args:
        sec_tag: Section tag (SEC_COLUMN or SEC_BEAM).
        depth: Section depth along y, mm (source h).
        width: Section width along z, mm (source b).
        cover: Concrete cover to the bar centres, mm.
        bar_area: Area of one rebar, mm².
        middle_bars: True for a beam (two middle bars at y = 0), False for a column.

    Returns:
        List of (y, z, area, material tag) for every fibre of the section.
    """
    ops.section("FiberThermal", sec_tag)
    y_half, z_half = depth / 2.0, width / 2.0
    fibres = []
    y_lo, y_hi = cover - y_half, y_half - cover
    z_lo, z_hi = cover - z_half, z_half - cover
    dy = (y_hi - y_lo) / N_FIBRES_Y
    dz = (z_hi - z_lo) / N_FIBRES_Z
    core_area = dy * dz
    for i in range(N_FIBRES_Y):
        y = y_lo + (i + 0.5) * dy
        for j in range(N_FIBRES_Z):
            z = z_lo + (j + 0.5) * dz
            ops.fiber(y, z, core_area, MAT_CONCRETE_CORE)
            fibres.append((y, z, core_area, MAT_CONCRETE_CORE))
    z_bar = width / 2.0 - cover
    bars = [(y_half - cover, -z_bar), (y_half - cover, 0.0), (y_half - cover, z_bar),
            (-(y_half - cover), -z_bar), (-(y_half - cover), 0.0), (-(y_half - cover), z_bar)]
    if middle_bars:
        bars += [(0.0, -z_bar), (0.0, z_bar)]
    for y, z in bars:
        ops.fiber(y, z, bar_area, MAT_STEEL)
        fibres.append((y, z, bar_area, MAT_STEEL))
    return fibres


def define_sections() -> tuple:
    """The column and beam fibre sections, after their materials (source CONFINED_CONCRETE_SECTION_THERMAL calls).

    Returns:
        (column fibres, beam fibres), the fibre lists of section_fibres, for the build checks.
    """
    define_materials()
    column_fibres = section_fibres(SEC_COLUMN, col_depth, col_width, col_cover, col_bar_area, middle_bars=False)
    beam_fibres = section_fibres(SEC_BEAM, beam_depth, beam_width, beam_cover, beam_bar_area, middle_bars=True)
    return column_fibres, beam_fibres


# ── 7. ELEMENTS ──────────────────────────────────────────────────────────────
def define_elements() -> None:
    """Corotational transformation, Lobatto beam integration and the twelve dispBeamColumnThermal elements (source)."""
    ops.geomTransf("Corotational", TRANSF_TAG)
    ops.beamIntegration("Lobatto", BI_BEAM, SEC_BEAM, N_INTEGRATION_POINTS)
    ops.beamIntegration("Lobatto", BI_COLUMN, SEC_COLUMN, N_INTEGRATION_POINTS)
    for ele, node_i, node_j, bi in ELEMENTS:
        ops.element("dispBeamColumnThermal", ele, node_i, node_j, TRANSF_TAG, bi)


# ── 8. OUTPUT DATABASE (ODB) ─────────────────────────────────────────────────
def create_odb(odb_tag: int) -> "opst.post.CreateODB":
    """Nodal and frame responses of one load case, one ODB step per stored step. The model data are saved here.

    Args:
        odb_tag: Tag of this load case (ODB_TAG_EXPLOSION or ODB_TAG_THERMAL).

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


# ── 9. LOADING ───────────────────────────────────────────────────────────────
def define_beam_load() -> None:
    """Pattern of the distributed load on the four beam elements (source eleLoad -beamUniform, time series 1)."""
    ops.timeSeries("Linear", TS_BEAM_LOAD)
    ops.pattern("Plain", PAT_BEAM_LOAD, TS_BEAM_LOAD)
    for ele in BEAM_ELE_TAGS:
        ops.eleLoad("-ele", ele, "-type", "-beamUniform", beam_udl)


def define_thermal_load() -> None:
    """Pattern of the uniform temperature rise of all twelve elements (source eleLoad -beamThermal, time series 2).

    Each element gets max_thermal at both edges of its section, so every fibre is at max_thermal when the load factor is 1.
    """
    ops.timeSeries("Linear", TS_THERMAL)
    ops.pattern("Plain", PAT_THERMAL, TS_THERMAL)
    for ele in COLUMN_ELE_TAGS:
        ops.eleLoad("-ele", ele, "-type", "-beamThermal", max_thermal, -col_depth / 2.0, max_thermal, col_depth / 2.0)
    for ele in BEAM_ELE_TAGS:
        ops.eleLoad("-ele", ele, "-type", "-beamThermal", max_thermal, -beam_depth / 2.0, max_thermal, beam_depth / 2.0)


# ── 10. ANALYSIS ─────────────────────────────────────────────────────────────
def set_solver_handlers() -> None:
    """Constraint handler, numberer and system, set before any analysis object is created (AGENT.md §3c, §12w)."""
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")


def define_rayleigh_damping() -> tuple:
    """Eigen solve of the two lowest modes and Rayleigh damping at damping_ratio in both (source lines 341 to 351).

    The mass is singular (two nodes carry mass), so the full generalised LAPACK solver is used (AGENT.md §12al).

    Returns:
        (a0, a1, (T1, T2)): the mass and stiffness coefficients and the first and second periods, s.
    """
    lambdas = ops.eigen("-fullGenLapack", 2)
    omega_hi = np.sqrt(max(lambdas))          # source Omega01: the higher of the two frequencies
    omega_lo = np.sqrt(min(lambdas))          # source Omega02: the lower one
    a0 = 2.0 * omega_hi * omega_lo * damping_ratio / (omega_hi + omega_lo)   # mass-proportional, 1/s
    a1 = 2.0 * damping_ratio / (omega_hi + omega_lo)                         # stiffness-proportional, s
    ops.rayleigh(a0, a1, 0.0, 0.0)
    periods = (2.0 * np.pi / omega_lo, 2.0 * np.pi / omega_hi)   # T1 and T2 (README.md, Note 6: the source's labels are swapped)
    return a0, a1, periods


def node_response() -> dict:
    """Responses at the current step: displacements, velocities and accelerations of node 3, and the base reactions.

    Returns:
        Dict of floats (m for mm, rad, N, N·mm as in the model).
    """
    ops.reactions()
    return {
        "disp_x": ops.nodeDisp(RESP_NODE, DOF_X),
        "disp_y": ops.nodeDisp(RESP_NODE, DOF_Y),
        "rot_z": ops.nodeDisp(RESP_NODE, DOF_ROT),
        "vel_x": ops.nodeVel(RESP_NODE, DOF_X),
        "acc_x": ops.nodeAccel(RESP_NODE, DOF_X),
        "vel_y": ops.nodeVel(RESP_NODE, DOF_Y),
        "acc_y": ops.nodeAccel(RESP_NODE, DOF_Y),
        "base_shear": base_sum(DOF_X),
        "base_axial": base_sum(DOF_Y),
        "base_moment": base_sum(DOF_ROT),
    }


def base_sum(dof: int) -> float:
    """Sum of the support reactions of the two bases in one DOF (the source's base shear, axial force or moment).

    Args:
        dof: DOF number (1 = X, 2 = Y, 3 = rotation).

    Returns:
        The sum of the reactions of nodes 1 and 2 in that DOF (N, or N·mm for the rotation).
    """
    return ops.nodeReaction(NODE_BASE_L, dof) + ops.nodeReaction(NODE_BASE_R, dof)


def record_step(records: dict, **extra: float) -> None:
    """Append the responses of the current step, and the extra values, to the lists in records.

    Args:
        records: Dict of lists, appended to.
        **extra: Further values of the step (time or load factor and temperature).
    """
    response = node_response()
    response.update(extra)
    for key, value in response.items():
        records.setdefault(key, []).append(value)


class CountedSmartAnalyze(opst.anlys.SmartAnalyze):
    """SmartAnalyze that records each retry strategy it tries, so run_transient can count the steps that needed one.

    In opstool 1.0.26, SmartAnalyze._analyze tries its four retry strategies, in order, only after the first ops.analyze
    call of a step has failed, and it stops at the first one that succeeds. Each override calls the opstool method
    unchanged and appends (strategy, status) to step_strategies, so the solver path is the same as in plain SmartAnalyze.
    The overrides name opstool's private methods, so they are tied to opstool 1.0.26 (README.md, Note 12).
    """

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.step_strategies = []   # (strategy, status) for each strategy tried in the current step

    def _try_add_test_times(self, step, verbose):
        ok = super()._try_add_test_times(step, verbose)
        self.step_strategies.append(("add test times", ok))
        return ok

    def _try_alter_algo_types(self, step, verbose):
        ok = super()._try_alter_algo_types(step, verbose)
        self.step_strategies.append(("other algorithm", ok))
        return ok

    def _try_relax_step(self, step, verbose):
        ok = super()._try_relax_step(step, verbose)
        self.step_strategies.append(("relaxed step", ok))
        return ok

    def _try_loose_test_tol(self, step, verbose):
        ok = super()._try_loose_test_tol(step, verbose)
        self.step_strategies.append(("loose test tolerance", ok))
        return ok


def run_transient(odb: "opst.post.CreateODB") -> dict:
    """Transient phase: the beam load ramps with time, as the source's Linear series does (README.md, Note 2).

    SmartAnalyze runs n_transient_steps steps of dt. The integrator is set before SmartAnalyze (AGENT.md §3c).

    Args:
        odb: CreateODB of the transient phase.

    Returns:
        Dict with the ODB, the records of each step, the Rayleigh coefficients, the periods (T1, T2), and retry_steps: the
        (step, strategy) pairs of the steps that SmartAnalyze retried (README.md, Note 12).
    """
    ops.integrator("HHT", hht_alpha, hht_gamma, hht_beta)
    a0, a1, periods = define_rayleigh_damping()
    analysis = CountedSmartAnalyze(
        analysis_type="Transient",
        tryAlterAlgoTypes=True,
        algoTypes=transient_algo_types,
        tryAddTestTimes=True,
        testIterTimesMore=[50, 100],
        relaxation=0.5,
        minStep=1.0e-6,
        testType=test_type,
        testTol=test_tol,
        testIterTimes=test_iter,
        printPer=0,
        testPrintFlag=0,
    )
    records = {}
    retry_steps = []   # (step number, strategy that converged) for each step that SmartAnalyze retried
    for i, _ in enumerate(analysis.transient_split(n_transient_steps)):
        analysis.step_strategies = []
        status = analysis.TransientAnalyze(dt)
        if status < 0:
            raise RuntimeError(f"transient step {i + 1} did not converge")
        if analysis.step_strategies:
            solver = next((name for name, ok in analysis.step_strategies if ok == 0), "none")
            retry_steps.append((i + 1, solver))
        record_step(records, time=ops.getTime())
        if i % odb_every_transient == 0:
            odb.fetch_response_step()
    analysis.close()
    return {"odb": odb, "records": records, "a0": a0, "a1": a1, "periods": periods, "retry_steps": retry_steps}


def damping_equation(x: float, delta: np.ndarray) -> float:
    """The source's EQUATION: x^2 - 1 + (2 pi x / mean(delta))^2, whose root is the damping ratio.

    Args:
        x: Trial damping ratio.
        delta: Logarithmic decrements of the peaks.

    Returns:
        The residual (np.inf where x is zero, as in the source).
    """
    if np.any(x == 0):
        return np.inf
    return x**2 - 1 + ((2 * np.pi * x) / np.mean(delta)) ** 2


def retry_failed_step(status: int) -> tuple:
    """Source ANALYSIS_FUNCTION ladder for one failed thermal step (README.md, Note 5).

    Tries each (test, algorithm) pair in the source's order and stops at the first success. The last settings stay in
    force for the next steps, as in the source.

    Args:
        status: The status of the failed analyze call (non-zero).

    Returns:
        (status, solver): the status after the ladder (0 on success), and the (test, algorithm, flag) that solved the
        step, or None if no pair did. run_thermal counts these steps (README.md, Note 12).
    """
    for test in retry_tests:
        for algorithm, flag in retry_algorithms:
            if flag is None:
                ops.algorithm(algorithm)
            else:
                ops.algorithm(algorithm, flag)
            ops.test(test, test_tol, test_iter)
            status = ops.analyze(1)
            if status == 0:
                return status, (test, algorithm, flag)
    return status, None


def run_thermal(odb: "opst.post.CreateODB") -> dict:
    """Thermal phase: the thermal load is ramped in thermal_steps LoadControl steps, as in the source.

    SmartAnalyze cannot run a load-controlled static analysis (it always uses displacement control), and the displacement
    at full temperature is not known before the run. So this phase is a manual ops.analyze loop with odb.fetch_response_step
    (AGENT.md §3c and §10 exception, README.md, Note 5).

    Args:
        odb: CreateODB of the thermal phase.

    Returns:
        Dict with the ODB, the records of each step (load factor and temperature, responses), and retry_steps: the
        (step, solver) pairs of the steps that the retry ladder solved (README.md, Note 12).
    """
    set_solver_handlers()
    ops.test(test_type, test_tol, test_iter)
    ops.algorithm("Newton")
    ops.integrator("LoadControl", 1.0 / thermal_steps)
    ops.analysis("Static")
    records = {}
    retry_steps = []   # (step number, (test, algorithm, flag)) for each step that the retry ladder solved
    for step in range(thermal_steps):
        status = ops.analyze(1)
        if status != 0:
            status, solver = retry_failed_step(status)
            if status == 0:
                retry_steps.append((step + 1, solver))
        if status != 0:
            raise RuntimeError(f"thermal step {step + 1} did not converge")
        load_factor = ops.getLoadFactor(PAT_THERMAL)
        record_step(records, load_factor=load_factor, temperature=load_factor * max_thermal)
        if step % odb_every_thermal == 0 or step == thermal_steps - 1:
            odb.fetch_response_step()
    return {"odb": odb, "records": records, "retry_steps": retry_steps}


def check_build(column_fibres: list, beam_fibres: list) -> None:
    """Checks of the model as built, before any analysis: counts, nodal masses and fibre areas (no solver call).

    Args:
        column_fibres: Fibre list of the column section (section_fibres).
        beam_fibres: Fibre list of the beam section (section_fibres).

    Raises:
        RuntimeError: If a count, a mass or a fibre area differs from the source's geometry.
    """
    if len(ops.getNodeTags()) != N_NODES or len(ops.getEleTags()) != N_ELEMENTS:
        raise RuntimeError("node or element count differs from the source")
    for dof in (DOF_X, DOF_Y):
        for node in (NODE_TOP_L, NODE_TOP_R):
            if abs(ops.nodeMass(node, dof) - nodal_mass) > 1.0e-9 * nodal_mass:
                raise RuntimeError(f"nodal mass at node {node}, DOF {dof}, differs from the value in use")
    core_col = (col_depth - 2 * col_cover) * (col_width - 2 * col_cover)
    core_beam = (beam_depth - 2 * beam_cover) * (beam_width - 2 * beam_cover)
    for label, fibres, core, bar_area, n_bars in (
        ("column", column_fibres, core_col, col_bar_area, 6),
        ("beam", beam_fibres, core_beam, beam_bar_area, 8),
    ):
        core_sum = sum(a for _, _, a, m in fibres if m == MAT_CONCRETE_CORE)
        steel_sum = sum(a for _, _, a, m in fibres if m == MAT_STEEL)
        cover_count = sum(1 for _, _, _, m in fibres if m == MAT_CONCRETE_COVER)
        if abs(core_sum - core) > 1.0e-6 * core or abs(steel_sum - n_bars * bar_area) > 1.0e-6 * n_bars * bar_area:
            raise RuntimeError(f"{label} fibre areas differ from the source's geometry")
        if cover_count != 0:
            raise RuntimeError(f"{label} section has cover fibres, which the source does not create")
        print(f"[check] {label}: core {core_sum:.1f} mm², rebar {steel_sum:.1f} mm² ({n_bars} bars), cover fibres 0")
    print(f"[check] nodes {N_NODES}, elements {N_ELEMENTS}, nodal mass {nodal_mass:.1f} N·s²/mm at nodes "
          f"{NODE_TOP_L} and {NODE_TOP_R}")


def run_analysis(output_dir: Path) -> dict:
    """Build the frame, create the two ODBs, and run the transient phase and then the thermal phase.

    Args:
        output_dir: Folder for the ODB files, the figures and the reports.

    Returns:
        Dict with the transient phase ("explosion") and the thermal phase ("thermal").
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    opst.post.set_odb_path(str(output_dir))   # direct the ODB files to output/, before any CreateODB
    init_model()
    define_nodes_and_supports()
    vis_nodes(output_dir)                     # V1: nodes and supports
    define_nodal_masses()
    column_fibres, beam_fibres = define_sections()
    define_elements()
    vis_model(output_dir)                     # V2: geometry
    ops.printModel("-JSON", "-file", str(output_dir / "EXPLOSION_AND_THERMAL.json"))
    check_build(column_fibres, beam_fibres)
    odb_explosion = create_odb(ODB_TAG_EXPLOSION)
    odb_thermal = create_odb(ODB_TAG_THERMAL)
    define_beam_load()
    vis_loads(output_dir)                     # V3: beam load
    set_solver_handlers()
    vis_pre_analysis(output_dir)              # V4: all definitions of the transient phase, before the solver
    explosion = run_transient(odb_explosion)
    ops.loadConst("-time", 0.0)               # hold the current loads and reset time to 0 (the source's loadConst)
    ops.remove("loadPattern", PAT_BEAM_LOAD)  # remove the beam load (the source's remove loadPattern)
    ops.wipeAnalysis()
    define_thermal_load()
    thermal = run_thermal(odb_thermal)
    return {"explosion": explosion, "thermal": thermal}


# ── 11. POST-PROCESSING ──────────────────────────────────────────────────────
history_panels = (
    ("disp_x", "Displacement X (mm)", "Node 3 X displacement"),
    ("disp_y", "Displacement Y (mm)", "Node 3 Y displacement"),
    ("rot_z", "Rotation (rad)", "Node 3 rotation"),
    ("base_shear", "Base shear (N)", "Base shear force"),
    ("base_axial", "Base axial force (N)", "Base axial force"),
    ("base_moment", "Base moment (N·mm)", "Base moment"),
)


def plot_histories(results: dict, output_dir: Path) -> None:
    """Six time-history panels of each phase (the source's plots of the two analyses), as interactive HTML files.

    Args:
        results: Output of run_analysis().
        output_dir: Folder where the HTML files are written.
    """
    rec = results["explosion"]["records"]
    panels = [{"x": rec["time"], "y": rec[key], "xlabel": "Time (s)", "ylabel": ylabel, "title": name}
              for key, ylabel, name in history_panels]
    vis_curves(output_dir, panels=panels, filename="vis_07_history_explosion.html",
               title="Explosion (transient) phase")
    rec = results["thermal"]["records"]
    panels = [{"x": rec["temperature"], "y": rec[key], "xlabel": "Temperature (deg C)", "ylabel": ylabel, "title": name}
              for key, ylabel, name in history_panels]
    vis_curves(output_dir, panels=panels, filename="vis_08_history_thermal.html", title="Thermal phase")


def plot_full_record_curves(results: dict, output_dir: Path) -> None:
    """The source's four response curves over the whole record (both phases in sequence), as one HTML file.

    Args:
        results: Output of run_analysis().
        output_dir: Folder where the HTML file is written.
    """
    full = full_record(results)
    curves = (
        ("base_moment", "base_axial", "Bending moment (N·mm)", "Axial force (N)", "P-M interaction"),
        ("disp_x", "base_shear", "Displacement X (mm)", "Shear force (N)", "Shear force-displacement"),
        ("disp_y", "base_axial", "Displacement Y (mm)", "Axial force (N)", "Axial force-displacement"),
        ("rot_z", "base_moment", "Rotation (rad)", "Moment (N·mm)", "Moment-rotation"),
    )
    panels = [{"x": full[xk], "y": full[yk], "xlabel": xl, "ylabel": yl, "title": title}
              for xk, yk, xl, yl, title in curves]
    vis_curves(output_dir, panels=panels, filename="vis_09_curves_full_record.html",
               title="Full record: transient phase then thermal phase")


def full_record(results: dict) -> dict:
    """The records of both phases joined in order (the source's FORCE_S, DISP_X and similar lists).

    Args:
        results: Output of run_analysis().

    Returns:
        Dict of numpy arrays with the keys of node_response().
    """
    keys = ("disp_x", "disp_y", "rot_z", "base_shear", "base_axial", "base_moment")
    return {key: np.concatenate([np.asarray(results["explosion"]["records"][key]),
                                 np.asarray(results["thermal"]["records"][key])]) for key in keys}


def plot_friedlander(output_dir: Path) -> None:
    """The source's Friedlander explosion pressure, for reference only: it is not applied (README.md, Note 2).

    Args:
        output_dir: Folder where the HTML file is written.
    """
    time_s = np.arange(0.0, impact_duration, dt)
    pressure = friedlander_pressure(time_s)
    vis_curves(output_dir, panels=[{"x": time_s, "y": pressure, "xlabel": "Time (s)", "ylabel": "Pressure (N)",
                                    "title": "Friedlander explosion loading (not applied)"}],
               filename="vis_10_friedlander_pressure.html", title="Friedlander explosion loading (source, not applied)")


def friedlander_pressure(time_s: np.ndarray) -> np.ndarray:
    """Friedlander pressure P0 (1 - t/t0) exp(-A t/t0) of the source, zero for t < 0 (source FRIEDLANDER).

    Args:
        time_s: Times, s.

    Returns:
        The pressures, N.
    """
    t = np.asarray(time_s, dtype=float)
    value = friedlander_p0 * (1.0 - t / friedlander_t0) * np.exp(-friedlander_decay * t / friedlander_t0)
    return np.where(t < 0.0, 0.0, value)


def log_decrement_ratio(displacement: np.ndarray) -> float:
    """Damping ratio from the logarithmic decrement of the local maxima of a history (source lines 412 to 416 and 683 to 701).

    Args:
        displacement: The history, mm.

    Returns:
        The damping ratio, or NaN when the history has fewer than two local maxima or a decrement is not finite.
    """
    d = np.asarray(displacement, dtype=float)
    peaks = np.array([d[i] for i in range(1, len(d) - 1) if d[i] > d[i - 1] and d[i] > d[i + 1]])
    if len(peaks) < 2:
        return float("nan")
    delta = np.log(peaks[:-1] / peaks[1:])
    if not np.all(np.isfinite(delta)):
        return float("nan")
    solution = fsolve(damping_equation, 1.0, args=(delta,))
    return float(solution[0])


def write_csv(path: Path, header: tuple, columns: tuple) -> None:
    """Write equal-length columns as a CSV file with a header line.

    Args:
        path: Output file.
        header: Column names.
        columns: One sequence per column.
    """
    lines = [",".join(header)]
    for row in zip(*columns):
        lines.append(",".join(f"{value:.12g}" for value in row))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_csv_files(results: dict, output_dir: Path) -> None:
    """The records of each phase, and the full record in the source's Excel columns, as CSV files.

    Args:
        results: Output of run_analysis().
        output_dir: Folder where the CSV files are written.
    """
    ex = results["explosion"]["records"]
    n_ex = len(ex["time"])
    write_csv(output_dir / "history_explosion.csv",
              ("step", "time_s", "disp_x_mm", "disp_y_mm", "rot_z_rad", "base_shear_N", "base_axial_N",
               "base_moment_Nmm", "vel_x_mm_s", "acc_x_mm_s2", "vel_y_mm_s", "acc_y_mm_s2"),
              (range(1, n_ex + 1), ex["time"], ex["disp_x"], ex["disp_y"], ex["rot_z"], ex["base_shear"],
               ex["base_axial"], ex["base_moment"], ex["vel_x"], ex["acc_x"], ex["vel_y"], ex["acc_y"]))
    th = results["thermal"]["records"]
    write_csv(output_dir / "history_thermal.csv",
              ("step", "temperature_C", "load_factor", "disp_x_mm", "disp_y_mm", "rot_z_rad", "base_shear_N",
               "base_axial_N", "base_moment_Nmm"),
              (range(1, len(th["temperature"]) + 1), th["temperature"], th["load_factor"], th["disp_x"],
               th["disp_y"], th["rot_z"], th["base_shear"], th["base_axial"], th["base_moment"]))
    full = full_record(results)
    with np.errstate(divide="ignore", invalid="ignore"):
        ks = np.abs(full["base_shear"]) / np.abs(full["disp_x"])
        ka = np.abs(full["base_axial"]) / np.abs(full["disp_y"])
        ki = np.abs(full["base_moment"]) / np.abs(full["rot_z"])
    write_csv(output_dir / "results_full_record.csv",
              ("DISP_X_WO", "DISP_Y_WO", "AXIAL_FORCE_WO", "SHEAR_FORCE_WO", "MOMENT_WO", "AXIAL_RIGIDITY_WO",
               "ROTATIONAL_ST_WO", "LATERAL_ST_Y_WO", "LATERAL_ST_X_WO"),
              (full["disp_x"], full["disp_y"], full["base_axial"], full["base_shear"], full["base_moment"],
               np.abs(full["base_axial"]), ki, ka, ks))


def retry_lines(phrase: str, retry_steps: list) -> list:
    """results.txt lines for the steps of one phase that needed a retry (README.md, Note 12).

    Args:
        phrase: What the steps are, e.g. "Thermal steps that needed the retry ladder".
        retry_steps: (step number, solver) pairs; the solver is a strategy name, or a (test, algorithm, flag) tuple.

    Returns:
        A count line with the first and last step, then one line per solver; or a single line with 0.
    """
    if not retry_steps:
        return [f"{phrase}: 0"]
    counts = {}
    for _, solver in retry_steps:
        label = solver if isinstance(solver, str) else " + ".join(str(part) for part in solver if part is not None)
        counts[label] = counts.get(label, 0) + 1
    lines = [f"{phrase}: {len(retry_steps)} (first step {retry_steps[0][0]}, last step {retry_steps[-1][0]})"]
    return lines + [f"  solved by {label}: {n}" for label, n in counts.items()]


def write_results_text(results: dict, output_dir: Path) -> None:
    """Periods, Rayleigh coefficients, damping estimate and peak responses, as results.txt (also printed).

    Args:
        results: Output of run_analysis().
        output_dir: Folder where results.txt is written.
    """
    ex = results["explosion"]
    th = results["thermal"]["records"]
    t1, t2 = ex["periods"]
    ratio = log_decrement_ratio(ex["records"]["disp_x"])
    lines = [
        f"First period T1 (s): {t1:.6f}",
        f"Second period T2 (s): {t2:.6f}",
        f"Rayleigh a0 (1/s): {ex['a0']:.6e}",
        f"Rayleigh a1 (s): {ex['a1']:.6e}",
        f"Damping ratio from the logarithmic decrement of the transient X displacement: {ratio:.6e}",
        f"Transient steps: {len(ex['records']['time'])}",
        f"Thermal steps: {len(th['temperature'])}",
        f"Peak |disp X| transient (mm): {np.max(np.abs(ex['records']['disp_x'])):.6f}",
        f"Peak |base shear| thermal (N): {np.max(np.abs(th['base_shear'])):.6f}",
        f"Final temperature (deg C): {th['temperature'][-1]:.6f}",
    ]
    # retry steps of both phases (README.md, Note 12): the count, the first and last step, and what converged them
    lines += retry_lines("Transient steps that needed a SmartAnalyze retry", results["explosion"]["retry_steps"])
    lines += retry_lines("Thermal steps that needed the retry ladder", results["thermal"]["retry_steps"])
    for line in lines:
        print(line)
    (output_dir / "results.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def post_process(results: dict, output_dir: Path) -> None:
    """Flush the two ODBs, then write the deformed shapes, the figures, the CSV files and the results text.

    Args:
        results: Output of run_analysis().
        output_dir: Folder where the ODB and HTML files are written.
    """
    results["explosion"]["odb"].save_response()     # once per ODB, after its analysis
    results["thermal"]["odb"].save_response()
    vis_defo(output_dir, filename="vis_05_defo_explosion.html", odb_tag=ODB_TAG_EXPLOSION, resp_dof="UX",
             scale=deformed_scale)
    vis_defo(output_dir, filename="vis_06_defo_thermal.html", odb_tag=ODB_TAG_THERMAL, resp_dof="UX",
             scale=deformed_scale)
    plot_histories(results, output_dir)
    plot_full_record_curves(results, output_dir)
    plot_friedlander(output_dir)
    write_csv_files(results, output_dir)
    write_results_text(results, output_dir)


# ── 12. MAIN ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    output_dir = Path(__file__).resolve().parent / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    results = run_analysis(output_dir)
    post_process(results, output_dir)
