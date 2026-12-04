# ── 0. FILE HEADER ──────────────────────────────────────────────────────────
"""
Model    : RC crawler crane foundation, 650 mm slab 19.04 m x 13.33 m with a 5.75 m x 1.5 m counterweight block, under the
           650T crawler crane track and counterweight loads of the design report (cases SLS-3/4/7/8 and ULS-3/4/7/8)
UniqueID : RC_Pad_Foundation_Crane_Shoe
Author   : opensy (rebuilt from the design report, AI-assisted)
Date     : 2026-12-04
Purpose  : Settlement, soil pressure, strip moments and one-way shear of the crane pad for the eight load cases of the
           design report, set beside the report's SAFE results (flexural and shear design tables; Appendix 4: peak
           soil pressures). The model carries the whole load on the Winkler springs; see README for the wall question.
Ref      : Design report DOC-P103-DES-CF-0290-RD (650T crawler crane foundation): Tables 1.2, 1.3, 2-1 to 2-4, 2.2 to
           2.5; Section 4 (ks = 40 SF qa); Appendix 2 (qa); Appendices 3 and 4.
           Eurocode 2 (SS EN 1992-1-1:2008): mean tensile strength and shear resistance without shear reinforcement.
Units    : N, mm, MPa  (see standards/units.py)
"""

# ── 1. IMPORTS ───────────────────────────────────────────────────────────────
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")                                        # figures are written to files; no display needed
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import openseespy.opensees as ops  # noqa: E402
import opstool as opst  # noqa: E402  visualisation and ODB: opst.vis.plotly.* and opst.post.*
from matplotlib.patches import Rectangle  # noqa: E402

# Add standards/ to path if running standalone
sys.path.insert(0, str(Path(__file__).parents[2] / "standards"))
from units import *  # noqa: E402,F403
from vis_utils import (  # noqa: E402
    _headless,
    vis_defo,
    vis_loads,
    vis_model,
    vis_nodes,
    vis_pre_analysis,
)

# ── 2. TAG REGISTRY ──────────────────────────────────────────────────────────
SEC_PAD = 1                  # ElasticMembranePlateSection of the 650 mm slab and counterweight block
TS_LOAD = 1                  # linear time series of each load case
PAT_LOAD = 1                 # load pattern of each load case
ODB_TAG = 1                  # CreateODB tag of the base case (SLS-8)
OFFSET_GROUND = 100000       # ground node tag = OFFSET_GROUND + slab node tag
OFFSET_SPRING = 200000       # soil zeroLength element tag = OFFSET_SPRING + slab node tag
OFFSET_SPRING_MAT = 300000   # soil spring material tag = OFFSET_SPRING_MAT + slab node tag

# ── 3. PARAMETERS ────────────────────────────────────────────────────────────
# Slab (report Figure 4-1, Table 1.2). Plan origin at the slab centre, x east, y north (SAFE convention).
LX = 19.04 * m               # slab length along x
LY = 13.33 * m               # slab width along y
H_PAD = 650 * mm             # slab thickness (Table 1.2)
X_MIN, X_MAX = -LX / 2, LX / 2
Y_MIN, Y_MAX = -LY / 2, LY / 2

# Counterweight block (Figures 4-1 and 4-6): attached to the south edge of the slab, from x = 0 to 5.75 m
CWT_X0, CWT_X1 = 0.0 * m, 5.75 * m
CWT_Y0, CWT_Y1 = Y_MIN - 1.50 * m, Y_MIN

# Track load patches (Tables 2.2 and 2.3, Figures 4-3 to 4-6). PA is 11.7 m x 2.0 m and PB is 13.5 m x 6.0 m. The edges
# reproduce the linear coefficients: 224.94 - 27.57 x over PA gives 372.4 and 49.8 kPa at its ends (Table 2-4: 372.5 and
# 49.9 kPa), and PA and PB each carry the 494.2 t non-uniform total of Table 2-4.
PA_X0, PA_X1 = -5.35 * m, 6.35 * m       # 2 m width distribution: Live-3 (uniform), Live-7 (linear)
PA_Y0, PA_Y1 = 0.25 * m, 2.25 * m
PB_X0, PB_X1 = -6.00 * m, 7.50 * m       # 6 m width distribution: Live-4 (uniform), Live-8 (linear)
PB_Y0, PB_Y1 = -1.60 * m, 4.40 * m
# Steel mats under the crawler track (Table 2-4: six 2.3 x 6 m mats; GBP calculation: 6.00 t and 13.8 m2 each, 36 t in all).
# The layout is assumed: six mats side by side along x under the 6.0 m track band PB (6 x 2.3 = 13.8 m against PB's 13.5 m),
# so the mat self-weight acts on that footprint only. Table 2.2 applies the SDL pattern to two area objects, not given here.
MAT_N, MAT_W = 6, 2.3 * m
MAT_WEIGHT = 6.0 * 10 * kN               # weight of one mat, 6.00 t (GBP calculation; 1 t = 10 kN)
MAT_X0, MAT_X1 = PB_X0, PB_X0 + MAT_N * MAT_W
MAT_Y0, MAT_Y1 = PB_Y0, PB_Y1

# Loads (report Table 2-3 dead loads, Tables 2.2 and 2.3 live and counterweight loads). Linear patterns are p = a - b x,
# with x in metres from the slab centre.
GAMMA_C = 25 * kN / m**3                 # reinforced concrete unit weight
SDL = 4.3 * kPa                          # steel mat self-weight, 0.43 t/m2 (Table 2-3); applied on the mat footprint only
LIVE3_PA = 233.2 * kPa                   # Live-3: uniform on PA, 545.7 t (Table 2-4)
LIVE4_PB = 67.4 * kPa                    # Live-4: uniform on PB, 545.7 t (Table 2-4)
LIVE7_PA = (224.94 * kPa, 27.57 * kPa / m)   # Live-7: linear on PA, 494.2 t (Table 2.3)
LIVE8_PB = (66.31 * kPa, 7.07 * kPa / m)     # Live-8: linear on PB, 494.2 t (Table 2.3)
CWT_UNI = 115.6 * kPa                    # counterweight block with Live-3 and Live-4 (Table 2.2)
CWT_LIN = (174.8 * kPa, 22.42 * kPa / m)     # counterweight block with Live-7 and Live-8 (Table 2.3)

# Concrete (Table 2-1; Eurocode 2)
FCK = 32 * MPa                           # characteristic cylinder strength, C32/40 (Table 2-1)
EC = 31467 * MPa                         # secant modulus (Table 2-1)
NU_C = 0.2                               # Poisson's ratio (Table 2-1)
FCTM = 0.30 * (FCK / MPa) ** (2.0 / 3.0) * MPa   # EC2 Table 3.1 mean axial tensile strength (3.02 MPa)
C_RDC = 0.12                             # CRd,c used in the report's shear design (EC2 6.2.2)
COVER = 40 * mm                          # cover to the main bars (report flexural design table)
BAR_D = 32 * mm                          # main bars H32 (report flexural design table)
D_EFF = H_PAD - COVER - BAR_D / 2        # effective depth, 594 mm (report flexural design table)
AS_BOT = 4021 * mm**2 / (1000 * mm)      # bottom bars H32 @ 200, area per metre of width (report flexural design table)

# Soil (Section 4 and Appendix 2; Table 1.3 gives the same spring, Soil3 = 10000 kN/m3)
SF_BEARING = 2.5                         # factor of safety on the bearing capacity (Section 4)
QA = 100 * kPa                           # allowable bearing pressure (Appendix 2 requires more than 100 kN/m2)
KS = 40.0 * SF_BEARING * (QA / kPa) * kN / m**3   # subgrade modulus ks = 40 SF qa (Section 4): 10 MN/m3

# D-wall line stiffness per metre of slab edge (sensitivity only; the report gives no wall stiffness)
K_WALL = 1.0e6 * kN / m**2               # 1e6 kN/m per m of edge

# Mesh: cell sizes; the break points at every patch and counterweight edge keep each cell inside or outside each patch
MESH_BASE = 500 * mm                     # base mesh
MESH_FINE = 250 * mm                     # refined mesh for the convergence check
# Critical-section values. The counterweight meets the slab at two re-entrant corners where the one-way shear resultant is
# singular (it grows as the mesh is refined). The report comparison and the convergence check use cells at least CRIT_R
# from both corners; SECTION_RADII gives the sensitivity to that distance.
SECTION_RADII = (0.6 * m, 1.0 * m, 2.0 * m)
CRIT_R = 1.0 * m

# Linear static solve: load steps (one step is exact for a linear model)
N_STEPS = 1

# Load combinations (Table 2.5 of the report). Keys are the load patterns of the functions below.
COMBOS = {
    "SLS-3": {"dead": 1.00, "sdl": 1.00, "live3": 1.00},
    "SLS-4": {"dead": 1.00, "sdl": 1.00, "live4": 1.00},
    "SLS-7": {"dead": 1.00, "sdl": 1.00, "live7": 1.00},
    "SLS-8": {"dead": 1.00, "sdl": 1.00, "live8": 1.00},
    "ULS-3": {"dead": 1.35, "sdl": 1.35, "live3": 1.50},
    "ULS-4": {"dead": 1.35, "sdl": 1.35, "live4": 1.50},
    "ULS-7": {"dead": 1.35, "sdl": 1.35, "live7": 1.50},
    "ULS-8": {"dead": 1.35, "sdl": 1.35, "live8": 1.50},
}
SELF_WEIGHT = {"dead": 1.00}             # patch test only
PATTERNS = ("dead", "sdl", "live3", "live4", "live7", "live8")

# Report results used for comparison only (not inputs to the model)
SAFE_PEAK_SOIL = {"SLS-3": 33.0, "SLS-4": 38.0, "SLS-7": 22.4, "SLS-8": 29.0}    # kPa, Appendix 4 (PDF page 261, printed page 254)
SAFE_MOMENT = {"ULS-3": 838.0, "ULS-4": 540.0, "ULS-7": 408.0, "ULS-8": 391.0}  # kN.m/m, ultimate M_ED (PDF page 74, printed page 67)
SAFE_SHEAR = {"ULS-3": 525.0, "ULS-4": 472.0, "ULS-7": 410.0, "ULS-8": 410.0}   # kN/m, V_Ed (PDF page 75, printed page 68)

# Check tolerances (validation.txt)
TOL_EQ = 1.0e-6              # equilibrium, relative
TOL_PATCH = 1.0e-6           # patch test, relative
TOL_MESH_W = 0.05            # settlement: change from the base mesh to the refined mesh
TOL_MESH_S = 0.15            # moments and shear: change from the base mesh to the refined mesh


# ── 4. MODEL INITIALISATION ──────────────────────────────────────────────────
def init_model() -> None:
    """Empty 3D model with six DOFs per node (plate bending and in-plane action)."""
    ops.wipe()
    ops.model("basic", "-ndm", 3, "-ndf", 6)


# ── 5. MATERIALS ─────────────────────────────────────────────────────────────
def define_materials(mesh: dict, wall_k: np.ndarray) -> None:
    """Spring materials: one Elastic uniaxial material per slab node, stiffness ks times the node's tributary area plus any
    D-wall line stiffness at that node (N/mm). The springs are linear, so tension is possible (see validation)."""
    for i, j in np.argwhere(mesh["node_active"]):
        k = KS * mesh["node_area"][i, j] + wall_k[i, j]
        ops.uniaxialMaterial("Elastic", OFFSET_SPRING_MAT + node_tag(i, j, mesh["nxn"]), float(k))


# ── 6. SECTIONS ──────────────────────────────────────────────────────────────
def define_sections() -> None:
    """Uncracked elastic membrane-plate section of the 650 mm slab. Self-weight is applied as a load (density 0)."""
    ops.section("ElasticMembranePlateSection", SEC_PAD, EC, NU_C, H_PAD, 0.0)


# ── 7. NODES ─────────────────────────────────────────────────────────────────
def node_tag(i: int, j: int, nxn: int) -> int:
    """Tag of the node at grid index i along x and j along y (nxn nodes along x in the full grid)."""
    return int(1 + i + j * nxn)


def define_nodes(mesh: dict) -> None:
    """Nodes of the slab and counterweight block in the mid-plane z = 0."""
    xs, ys = mesh["xs"], mesh["ys"]
    for i, j in np.argwhere(mesh["node_active"]):
        ops.node(node_tag(i, j, mesh["nxn"]), float(xs[i]), float(ys[j]), 0.0)


# ── 8. BOUNDARY CONDITIONS ───────────────────────────────────────────────────
def slab_edge_indices(mesh: dict) -> tuple:
    """Grid indices (west, east, south, north) of the slab edges. The grid starts at the counterweight block, so index 0
    is not the slab corner."""
    xs, ys = mesh["xs"], mesh["ys"]
    return (int(np.argmin(np.abs(xs - X_MIN))), int(np.argmin(np.abs(xs - X_MAX))),
            int(np.argmin(np.abs(ys - Y_MIN))), int(np.argmin(np.abs(ys - Y_MAX))))


def define_boundary_conditions(mesh: dict) -> None:
    """Two edge restraints stop in-plane rigid motion (ux and uy at the south-west corner; uy at the south-east corner).
    Every node is joined to a fixed ground node by a zeroLength spring acting in z (the soil)."""
    nxn = mesh["nxn"]
    i_w, i_e, j_s, _ = slab_edge_indices(mesh)
    ops.fix(node_tag(i_w, j_s, nxn), 1, 1, 0, 0, 0, 0)
    ops.fix(node_tag(i_e, j_s, nxn), 0, 1, 0, 0, 0, 0)
    xs, ys = mesh["xs"], mesh["ys"]
    for i, j in np.argwhere(mesh["node_active"]):
        tag = node_tag(i, j, nxn)
        ground = OFFSET_GROUND + tag
        ops.node(ground, float(xs[i]), float(ys[j]), 0.0)
        ops.fix(ground, 1, 1, 1, 1, 1, 1)
        ops.element("zeroLength", OFFSET_SPRING + tag, tag, ground, "-mat", OFFSET_SPRING_MAT + tag, "-dir", 3)


# ── 9. ELEMENTS ──────────────────────────────────────────────────────────────
def element_tag(i: int, j: int, nxc: int) -> int:
    """Tag of the plate element in cell (i, j) of the full cell grid (nxc cells along x)."""
    return int(1 + i + j * nxc)


def define_elements(mesh: dict) -> None:
    """ASDShellQ4 plate elements on the active cells. ASDShellQ4 is the element whose eleResponse 'stresses' gives the
    stress resultants read by extract_results."""
    nxn, nxc = mesh["nxn"], mesh["nxc"]
    for i, j in np.argwhere(mesh["active"]):
        ops.element("ASDShellQ4", element_tag(i, j, nxc), node_tag(i, j, nxn), node_tag(i + 1, j, nxn),
                    node_tag(i + 1, j + 1, nxn), node_tag(i, j + 1, nxn), SEC_PAD)


# ── 10. OUTPUT DATABASE (ODB) ────────────────────────────────────────────────
def create_odb(output_dir: Path) -> "opst.post.CreateODB":
    """ODB for the base case (AGENT.md 3d). Called after the model is built and before the solve."""
    odb = opst.post.CreateODB(odb_tag=ODB_TAG, model_update=False, save_nodal_resp=True, save_shell_resp=True)
    odb.save_model_data()
    return odb


# ── 11. LOADING ──────────────────────────────────────────────────────────────
def pattern_pressure(pattern: str, x: float, y: float, region: str) -> float:
    """Downward pressure (N/mm2, negative) of one load pattern at a point of the slab ('slab') or of the counterweight block
    ('cwt'). Linear patterns are a - b x with b in kPa per metre (the report's coefficients) and x measured in metres from
    the slab centre; x is held in mm here. b is a unit-tagged constant (kPa per metre), so b times x gives the pressure."""
    if pattern == "dead":
        return -GAMMA_C * H_PAD
    if pattern == "sdl":
        return -SDL if region == "slab" and MAT_X0 <= x <= MAT_X1 and MAT_Y0 <= y <= MAT_Y1 else 0.0
    if pattern in ("live3", "live4", "live7", "live8"):
        if region == "cwt":
            if pattern in ("live3", "live4"):
                return -CWT_UNI
            return -(CWT_LIN[0] - CWT_LIN[1] * x)
        if pattern == "live3" and PA_X0 <= x <= PA_X1 and PA_Y0 <= y <= PA_Y1:
            return -LIVE3_PA
        if pattern == "live4" and PB_X0 <= x <= PB_X1 and PB_Y0 <= y <= PB_Y1:
            return -LIVE4_PB
        if pattern == "live7" and PA_X0 <= x <= PA_X1 and PA_Y0 <= y <= PA_Y1:
            return -(LIVE7_PA[0] - LIVE7_PA[1] * x)
        if pattern == "live8" and PB_X0 <= x <= PB_X1 and PB_Y0 <= y <= PB_Y1:
            return -(LIVE8_PB[0] - LIVE8_PB[1] * x)
        return 0.0
    raise ValueError(f"unknown load pattern {pattern!r}")


def nodal_loads(mesh: dict, factors: dict) -> np.ndarray:
    """Vertical nodal forces (N, negative = downward) of a load combination. Each cell's load is shared equally by its four
    corner nodes (tributary lumping, the same rule as the tributary areas)."""
    fz = np.zeros(mesh["node_active"].shape)
    for pattern, fac in factors.items():
        cf = mesh["cell_force"][pattern] * fac
        for i, j in np.argwhere(mesh["active"]):
            q = 0.25 * cf[i, j]
            fz[i, j] += q
            fz[i + 1, j] += q
            fz[i + 1, j + 1] += q
            fz[i, j + 1] += q
    return fz


def define_gravity_loads(mesh: dict, factors: dict) -> None:
    """Self-weight, steel mat and track loads as nodal loads in one load pattern."""
    fz = nodal_loads(mesh, factors)
    ops.timeSeries("Linear", TS_LOAD)
    ops.pattern("Plain", PAT_LOAD, TS_LOAD)
    for i, j in np.argwhere(mesh["node_active"]):
        ops.load(node_tag(i, j, mesh["nxn"]), 0.0, 0.0, float(fz[i, j]), 0.0, 0.0, 0.0)


# ── 12. ANALYSIS ─────────────────────────────────────────────────────────────
def run_gravity(odb, n_steps: int = N_STEPS) -> None:
    """Linear elastic static solve, LoadControl with the Linear algorithm. This is the permitted exception to the
    SmartAnalyze mandate (AGENT.md 3c and 10): SmartAnalyze would force displacement control. odb is None for the
    comparison and sensitivity runs, which keep no ODB."""
    ops.constraints("Plain")
    ops.numberer("RCM")
    ops.system("BandGeneral")
    ops.integrator("LoadControl", 1.0 / n_steps)
    ops.algorithm("Linear")
    ops.analysis("Static")
    for _ in range(n_steps):
        status = ops.analyze(1)
        if status != 0:
            raise RuntimeError(f"linear static step failed (return code {status})")
        if odb is not None:
            odb.fetch_response_step()
    ops.loadConst("-time", 0.0)


def subdivide(breaks: list, target: float) -> np.ndarray:
    """Node coordinates (mm) between sorted break points, no two neighbours more than target apart."""
    pts = [breaks[0]]
    for a, b in zip(breaks[:-1], breaks[1:]):
        n = max(1, int(np.ceil((b - a) / target - 1e-9)))
        pts += [a + (b - a) * k / n for k in range(1, n + 1)]
    return np.array(pts)


def build_mesh(target: float) -> dict:
    """Structured cells between break points at every patch and counterweight edge. Cells are kept where their centre lies
    in the slab or in the counterweight block. Returns the grid, the masks, the cell and node areas and the cell loads."""
    xs = subdivide(sorted({X_MIN, X_MAX, CWT_X0, CWT_X1, PA_X0, PA_X1, PB_X0, PB_X1, MAT_X1}), target)
    ys = subdivide(sorted({CWT_Y0, Y_MIN, Y_MAX, PA_Y0, PA_Y1, PB_Y0, PB_Y1}), target)
    nxn, nyn, nxc, nyc = len(xs), len(ys), len(xs) - 1, len(ys) - 1
    xc = 0.5 * (xs[:-1] + xs[1:])
    yc = 0.5 * (ys[:-1] + ys[1:])
    X, Y = np.meshgrid(xc, yc, indexing="ij")
    slab = (X > X_MIN) & (X < X_MAX) & (Y > Y_MIN) & (Y < Y_MAX)
    cwt = (X > CWT_X0) & (X < CWT_X1) & (Y > CWT_Y0) & (Y < CWT_Y1)
    active = slab | cwt
    cell_area = np.outer(np.diff(xs), np.diff(ys))
    node_area = np.zeros((nxn, nyn))
    node_active = np.zeros((nxn, nyn), dtype=bool)
    for i, j in np.argwhere(active):
        for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
            node_area[a, b] += 0.25 * cell_area[i, j]
            node_active[a, b] = True
    mesh = {"target": target, "xs": xs, "ys": ys, "nxn": nxn, "nyn": nyn, "nxc": nxc, "nyc": nyc,
            "X": X, "Y": Y, "slab": slab, "cwt": cwt, "active": active, "cell_area": cell_area,
            "node_area": node_area, "node_active": node_active}
    mesh["cell_force"] = {}
    for pattern in PATTERNS:
        f = np.zeros((nxc, nyc))
        for i, j in np.argwhere(active):
            region = "slab" if slab[i, j] else "cwt"
            f[i, j] = pattern_pressure(pattern, X[i, j], Y[i, j], region) * cell_area[i, j]
        mesh["cell_force"][pattern] = f
    return mesh


def wall_stiffness(mesh: dict, edges: tuple) -> np.ndarray:
    """D-wall line stiffness (N/mm) at each slab-edge node of the chosen edges ('N', 'S', 'E', 'W'): K_WALL times the edge
    length each node carries (half the distance to each neighbour). Sensitivity only; zeros when no edge is chosen."""
    k = np.zeros((mesh["nxn"], mesh["nyn"]))
    i_w, i_e, j_s, j_n = slab_edge_indices(mesh)
    for edge in edges:
        if edge in ("N", "S"):
            j = j_n if edge == "N" else j_s
            ids = [(i, j) for i in range(i_w, i_e + 1)]
            s = mesh["xs"][i_w:i_e + 1]
        else:
            i = i_e if edge == "E" else i_w
            ids = [(i, j) for j in range(j_s, j_n + 1)]
            s = mesh["ys"][j_s:j_n + 1]
        n = len(ids)
        for q, (a, b) in enumerate(ids):
            if q == 0:
                length = 0.5 * (s[1] - s[0])
            elif q == n - 1:
                length = 0.5 * (s[-1] - s[-2])
            else:
                length = 0.5 * (s[q + 1] - s[q - 1])
            k[a, b] += K_WALL * length
    return k


def run_analysis(output_dir: Path) -> "opst.post.CreateODB":
    """Base case SLS-8 (dead, steel mat and Live-8 with the counterweight block): Winkler springs with ks = 10 MN/m3 and the
    report's 650 mm slab. Writes the V1-V4 checkpoints and the ODB and returns the ODB. The solved model stays in memory
    for the base-case results (extract_results) until the next case rebuilds it."""
    output_dir.mkdir(parents=True, exist_ok=True)     # creates output/ if absent
    opst.post.set_odb_path(str(output_dir))           # direct all ODB files to output/
    mesh = build_mesh(MESH_BASE)
    wall_k = np.zeros((mesh["nxn"], mesh["nyn"]))
    init_model()
    define_materials(mesh, wall_k)
    define_sections()
    define_nodes(mesh)
    define_boundary_conditions(mesh)
    vis_nodes(output_dir)                             # V1: nodes and supports
    define_elements(mesh)
    vis_model(output_dir)                             # V2: full geometry
    odb = create_odb(output_dir)
    define_gravity_loads(mesh, COMBOS["SLS-8"])
    vis_loads(output_dir)                             # V3: load vectors
    vis_pre_analysis(output_dir)                      # V4: final check before the solver
    run_gravity(odb)
    return odb


def run_case(name: str, target: float, walls: tuple = ()) -> dict:
    """One linear solve of a load combination (COMBOS key, or 'SELF_WEIGHT') at a mesh size, optionally with D-wall edges.
    No ODB and no visual output."""
    factors = SELF_WEIGHT if name == "SELF_WEIGHT" else COMBOS[name]
    mesh = build_mesh(target)
    wall_k = wall_stiffness(mesh, walls)
    init_model()
    define_materials(mesh, wall_k)
    define_sections()
    define_nodes(mesh)
    define_boundary_conditions(mesh)
    define_elements(mesh)
    define_gravity_loads(mesh, factors)
    run_gravity(None)
    return extract_results(mesh, name, factors, wall_k, walls)


# ── 13. POST-PROCESSING ──────────────────────────────────────────────────────
def element_moments(res: np.ndarray) -> dict:
    """Element-average moments (kN.m/m), largest Gauss-point moment (kN.m/m) and largest shear (kN/m) per element.
    res[element, Gauss point, component] with components [N11, N22, N12, M11, M22, M12, Q13, Q23] in N.mm/mm and N/mm;
    1 N.mm/mm = 0.001 kN.m/m, and 1 N/mm = 1 kN/m."""
    return {
        "m11": res[:, :, 3].mean(axis=1) / 1000.0,
        "m22": res[:, :, 4].mean(axis=1) / 1000.0,
        "m_gp": np.abs(res[:, :, 3:6]).max(axis=(1, 2)) / 1000.0,
        "q": np.abs(res[:, :, 6:8]).max(axis=(1, 2)),
    }


def v_rd_c() -> float:
    """EC2 6.2.2 shear resistance of the slab without shear reinforcement (kN/m), with the report's bottom bars."""
    k = min(1.0 + np.sqrt(200.0 * mm / D_EFF), 2.0)
    rho = min(AS_BOT / D_EFF, 0.02)
    fck = FCK / MPa
    v = max(C_RDC * k * (100.0 * rho * fck) ** (1.0 / 3.0), 0.035 * k**1.5 * fck**0.5)
    return v * D_EFF / mm


def extract_results(mesh: dict, name: str, factors: dict, wall_k: np.ndarray, walls: tuple) -> dict:
    """Read the solved model in memory (call before the next wipe). Settlement is positive downward (mm), soil pressure
    positive in compression (kPa), forces in N, element moments in kN.m/m. Grids are indexed [i along x, j along y]."""
    act_n = mesh["node_active"]
    act_c = mesh["active"]
    nxn, nxc = mesh["nxn"], mesh["nxc"]
    settle = np.full(act_n.shape, np.nan)
    reaction = 0.0
    ops.reactions()
    for i, j in np.argwhere(act_n):
        settle[i, j] = -ops.nodeDisp(node_tag(i, j, nxn), 3)
        reaction += ops.nodeReaction(OFFSET_GROUND + node_tag(i, j, nxn), 3)
    soil_kpa = np.where(act_n, KS * settle / kPa, np.nan)
    soil_N = np.where(act_n, KS * mesh["node_area"] * np.nan_to_num(settle), 0.0)
    wall_N = np.where(act_n, wall_k * np.nan_to_num(settle), 0.0)
    cells = np.argwhere(act_c)
    res = np.array([np.array(ops.eleResponse(element_tag(i, j, nxc), "stresses"), dtype=float).reshape(4, 8)
                    for i, j in cells])
    em = element_moments(res)
    grids = {key: np.full(act_c.shape, np.nan) for key in ("m11", "m22", "m_gp", "q")}
    for k, (i, j) in enumerate(cells):
        for key in grids:
            grids[key][i, j] = em[key][k]
    applied = -float(np.sum(nodal_loads(mesh, factors)))
    flex_mpa = float(np.nanmax(6.0 * grids["m_gp"] * 1000.0 / H_PAD**2))
    shear_mpa = float(np.nanmax(grids["q"] / D_EFF))
    dist = np.minimum(np.hypot(mesh["X"] - CWT_X0, mesh["Y"] - Y_MIN), np.hypot(mesh["X"] - CWT_X1, mesh["Y"] - Y_MIN))
    m_avg = np.maximum(np.abs(grids["m11"]), np.abs(grids["m22"]))
    flex_gp = 6.0 * grids["m_gp"] * 1000.0 / H_PAD**2
    crit = {}
    for radius in SECTION_RADII:
        keep = act_c & (dist >= radius)
        crit[radius] = {"m": float(np.nanmax(np.where(keep, m_avg, np.nan))),
                        "q": float(np.nanmax(np.where(keep, grids["q"], np.nan))),
                        "flex": float(np.nanmax(np.where(keep, flex_gp, np.nan)))}
    return {"name": name, "target": mesh["target"], "walls": walls, "mesh": mesh, "settle": settle,
            "soil_kpa": soil_kpa, "soil_N": float(np.nansum(soil_N)), "wall_N": float(np.nansum(wall_N)),
            "applied_N": applied, "reaction_N": reaction, "m11": grids["m11"], "m22": grids["m22"],
            "m_gp": grids["m_gp"], "q": grids["q"], "flex_mpa": flex_mpa, "shear_mpa": shear_mpa,
            "crit": crit, "tension_nodes": int(np.nansum(soil_kpa < 0.0))}


def summary_row(r: dict) -> dict:
    """Headline numbers of one case."""
    s = r["settle"]
    return {
        "case": r["name"], "mesh_mm": f"{r['target']:.0f}", "walls": "+".join(r["walls"]) or "none",
        "w_max_mm": float(np.nanmax(s)), "w_min_mm": float(np.nanmin(s)),
        "soil_max_kPa": float(np.nanmax(r["soil_kpa"])), "soil_total_kN": r["soil_N"] / 1e3,
        "wall_total_kN": r["wall_N"] / 1e3, "applied_kN": r["applied_N"] / 1e3,
        "reaction_kN": r["reaction_N"] / 1e3,
        "m11_max": float(np.nanmax(r["m11"])), "m11_min": float(np.nanmin(r["m11"])),
        "m22_max": float(np.nanmax(r["m22"])), "m22_min": float(np.nanmin(r["m22"])),
        "m_abs_max": float(np.nanmax(np.maximum(np.abs(r["m11"]), np.abs(r["m22"])))),
        "flex_mpa": r["flex_mpa"], "q_max": float(np.nanmax(r["q"])), "shear_mpa": r["shear_mpa"],
        "tension_nodes": r["tension_nodes"],
        "m_crit": r["crit"][CRIT_R]["m"], "q_crit": r["crit"][CRIT_R]["q"],
        "flex_crit": r["crit"][CRIT_R]["flex"], "shear_crit": r["crit"][CRIT_R]["q"] / D_EFF,
    }


def write_summary(output_dir: Path, rows: list) -> None:
    """All cases as CSV (results_summary.csv) and printed."""
    head = ("case,mesh_mm,walls,settlement_max_mm,settlement_min_mm,soil_max_kPa,soil_total_kN,wall_total_kN,"
            "applied_kN,reaction_kN,M11_max_kNm_per_m,M11_min_kNm_per_m,M22_max_kNm_per_m,M22_min_kNm_per_m,"
            "M_abs_max_kNm_per_m,flexural_max_MPa,shear_force_max_kN_per_m,one_way_shear_max_MPa,tension_nodes,"
            "M_crit_kNm_per_m,shear_force_crit_kN_per_m,flexural_crit_MPa,one_way_shear_crit_MPa")
    lines = [head]
    for s in rows:
        lines.append(
            f"{s['case']},{s['mesh_mm']},{s['walls']},{s['w_max_mm']:.3f},{s['w_min_mm']:.3f},{s['soil_max_kPa']:.2f},"
            f"{s['soil_total_kN']:.1f},{s['wall_total_kN']:.1f},{s['applied_kN']:.1f},{s['reaction_kN']:.1f},"
            f"{s['m11_max']:.2f},{s['m11_min']:.2f},{s['m22_max']:.2f},{s['m22_min']:.2f},{s['m_abs_max']:.2f},"
            f"{s['flex_mpa']:.3f},{s['q_max']:.2f},{s['shear_mpa']:.3f},{s['tension_nodes']},"
            f"{s['m_crit']:.2f},{s['q_crit']:.2f},{s['flex_crit']:.3f},{s['shear_crit']:.3f}")
    (output_dir / "results_summary.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)


def write_comparison(output_dir: Path, cases: dict, sensitivity: dict) -> None:
    """Model against the report's SAFE values (safe_comparison.csv). Moments are the largest element-average |M11| or |M22|
    and shear the largest transverse shear of each ULS case, both at cells at least CRIT_R from the CWT corners."""
    lines = ["quantity,case,model,SAFE_report,model_over_SAFE,note"]
    note = f"model: cells at least {CRIT_R / m:.1f} m from the CWT corners"
    for case, safe in SAFE_PEAK_SOIL.items():
        mod = float(np.nanmax(cases[case]["soil_kpa"]))
        lines.append(f"peak soil pressure (kPa),{case},{mod:.1f},{safe:.1f},{mod / safe:.2f},report Appendix 4")
    for label, r in sensitivity.items():
        mod = float(np.nanmax(r["soil_kpa"]))
        lines.append(f"peak soil pressure (kPa),{label},{mod:.1f},{SAFE_PEAK_SOIL['SLS-8']:.1f},"
                     f"{mod / SAFE_PEAK_SOIL['SLS-8']:.2f},wall sensitivity (not in the report)")
    for case, safe in SAFE_MOMENT.items():
        mod = cases[case]["crit"][CRIT_R]["m"]
        lines.append(f"strip moment (kN.m/m),{case},{mod:.1f},{safe:.1f},{mod / safe:.2f},report flexural design table; {note}")
    for case, safe in SAFE_SHEAR.items():
        mod = cases[case]["crit"][CRIT_R]["q"]
        lines.append(f"one-way shear force (kN/m),{case},{mod:.1f},{safe:.1f},{mod / safe:.2f},report shear design table; {note}")
    vr = v_rd_c()
    lines.append(f"EC2 shear resistance without links (kN/m),model,{vr:.1f},314.0,{vr / 314.0:.2f},"
                 f"report VRd,c (shear design table)")
    (output_dir / "safe_comparison.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)


def write_shear_sensitivity(output_dir: Path, cases: dict) -> None:
    """One-way shear of the ULS cases: global maximum (at the CWT corners) and the maximum beyond each section radius."""
    head = "case,mesh_mm,global_max_kN_per_m," + ",".join(f"max_beyond_{R / m:.1f}m_kN_per_m" for R in SECTION_RADII)
    lines = [head]
    for name in COMBOS:
        if not name.startswith("ULS"):
            continue
        r = cases[name]
        vals = [f"{float(np.nanmax(r['q'])):.1f}"] + [f"{r['crit'][R]['q']:.1f}" for R in SECTION_RADII]
        lines.append(f"{name},{r['target']:.0f}," + ",".join(vals))
    (output_dir / "shear_sensitivity.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)


def write_tables(output_dir: Path, cases: dict) -> None:
    """Node settlement and soil pressure, and element moments and shear, for every combination (CSV)."""
    names = list(cases)
    mesh = cases[names[0]]["mesh"]
    head = ["x_m", "y_m"] + [f"settle_{n}_mm" for n in names] + [f"soil_{n}_kPa" for n in names]
    lines = [",".join(head)]
    for i, j in np.argwhere(mesh["node_active"]):
        row = [f"{mesh['xs'][i] / m:.3f}", f"{mesh['ys'][j] / m:.3f}"]
        row += [f"{cases[n]['settle'][i, j]:.5f}" for n in names]
        row += [f"{cases[n]['soil_kpa'][i, j]:.3f}" for n in names]
        lines.append(",".join(row))
    (output_dir / "nodes_results.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    head = ["element", "x_c_m", "y_c_m"] + [f"M11_{n}_kNm_per_m" for n in names] + [f"M22_{n}_kNm_per_m" for n in names] \
        + [f"Q_{n}_kN_per_m" for n in names]
    lines = [",".join(head)]
    for i, j in np.argwhere(mesh["active"]):
        row = [str(element_tag(i, j, mesh["nxc"])), f"{mesh['X'][i, j] / m:.3f}", f"{mesh['Y'][i, j] / m:.3f}"]
        row += [f"{cases[n]['m11'][i, j]:.3f}" for n in names]
        row += [f"{cases[n]['m22'][i, j]:.3f}" for n in names]
        row += [f"{cases[n]['q'][i, j]:.4f}" for n in names]
        lines.append(",".join(row))
    (output_dir / "elements_results.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_maps(output_dir: Path, base: dict, uls3: dict) -> None:
    """Settlement and soil pressure (SLS-8) and the element-average M22 (ULS-3), with the slab, counterweight block and track
    patches outlined."""
    mesh = base["mesh"]
    fig, axes = plt.subplots(1, 3, figsize=(16.0, 5.0))
    xs, ys = mesh["xs"] / m, mesh["ys"] / m
    panels = (
        (axes[0], np.where(mesh["node_active"], base["settle"], np.nan), "settlement SLS-8 (mm)", "node"),
        (axes[1], np.where(mesh["node_active"], base["soil_kpa"], np.nan), "soil pressure SLS-8 (kPa)", "node"),
        (axes[2], np.where(mesh["active"], uls3["m22"], np.nan), "M22 ULS-3, element average (kN.m/m)", "cell"),
    )
    for ax, field, label, kind in panels:
        if kind == "node":
            mappable = ax.pcolormesh(xs, ys, np.ma.masked_invalid(field).T, shading="gouraud", cmap="viridis")
        else:
            mappable = ax.pcolormesh(xs, ys, np.ma.masked_invalid(field).T, shading="flat", cmap="RdBu_r")
        fig.colorbar(mappable, ax=ax, label=label)
        ax.add_patch(Rectangle((X_MIN / m, Y_MIN / m), LX / m, LY / m, fill=False, edgecolor="black", lw=1.0))
        ax.add_patch(Rectangle((CWT_X0 / m, CWT_Y0 / m), (CWT_X1 - CWT_X0) / m, (CWT_Y1 - CWT_Y0) / m, fill=False,
                               edgecolor="black", lw=1.0))
        ax.add_patch(Rectangle((PA_X0 / m, PA_Y0 / m), (PA_X1 - PA_X0) / m, (PA_Y1 - PA_Y0) / m, fill=False,
                               edgecolor="red", lw=1.0))
        ax.add_patch(Rectangle((PB_X0 / m, PB_Y0 / m), (PB_X1 - PB_X0) / m, (PB_Y1 - PB_Y0) / m, fill=False,
                               edgecolor="orange", lw=1.0))
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.set_aspect("equal")
    fig.tight_layout()
    fig.savefig(output_dir / "pad_maps.png", dpi=130)
    plt.close(fig)


def post_process(odb: "opst.post.CreateODB", output_dir: Path) -> None:
    """Flush the base-case ODB to disk and render the deformed shape. Call before the model is rebuilt for another case."""
    odb.save_response()
    if not _headless():
        vis_defo(output_dir, filename="vis_05_defo_gravity.html", odb_tag=ODB_TAG, resp_dof="UZ")


def validate(output_dir: Path, cases: dict, selfw: dict, fine: dict, fine_uls3: dict) -> bool:
    """Writes validation.txt. Pass/fail checks: equilibrium of every case (reactions and spring forces), patch test (self-weight
    alone), and mesh convergence (0.5 m vs 0.25 m cells). INFO lines give the comparison with the report and the open points."""
    lines = []
    passed = []

    def check(name: str, ok: bool, detail: str) -> None:
        passed.append(bool(ok))
        lines.append(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

    for name, r in cases.items():
        applied = abs(r["applied_N"])
        rel = abs(abs(r["reaction_N"]) - applied) / applied
        rel_s = abs(r["soil_N"] + r["wall_N"] - applied) / applied
        check(f"equilibrium {name}, reactions = applied load", rel < TOL_EQ and rel_s < TOL_EQ,
              f"applied {applied:.6e} N, reactions {abs(r['reaction_N']):.6e} N (rel {rel:.1e}), "
              f"soil + wall forces {r['soil_N'] + r['wall_N']:.6e} N (rel {rel_s:.1e})")
    mesh0 = cases["SLS-8"]["mesh"]
    in_pa = (mesh0["X"] >= PA_X0) & (mesh0["X"] <= PA_X1) & (mesh0["Y"] >= PA_Y0) & (mesh0["Y"] <= PA_Y1)
    in_pb = (mesh0["X"] >= PB_X0) & (mesh0["X"] <= PB_X1) & (mesh0["Y"] >= PB_Y0) & (mesh0["Y"] <= PB_Y1)
    for pattern, region, report_t in (("live3", in_pa, 545.7), ("live7", in_pa, 494.2),
                                      ("live4", in_pb, 545.7), ("live8", in_pb, 494.2)):
        total_t = -float(np.sum(mesh0["cell_force"][pattern][region])) / 1e4   # report convention: 1 t = 10 kN
        rel = abs(total_t - report_t) / report_t
        check(f"patch load total {pattern}, against report Table 2-4", rel < 0.005,
              f"{total_t:.1f} t vs report {report_t} t (relative difference {rel:.2%})")
    mat_N = -float(np.sum(mesh0["cell_force"]["sdl"]))
    rel = abs(mat_N - MAT_N * MAT_WEIGHT) / (MAT_N * MAT_WEIGHT)
    check("steel mat load, six 2.3 x 6 m mats (GBP calculation: 6 x 6.00 t)", rel < 0.02,
          f"{mat_N / kN:.1f} kN vs {MAT_N * MAT_WEIGHT / kN:.1f} kN (relative difference {rel:.2%})")
    uniform = GAMMA_C * H_PAD / KS
    act = np.argwhere(selfw["mesh"]["node_active"])
    s_self = selfw["settle"][act[:, 0], act[:, 1]]
    dev = float(np.max(np.abs(s_self - uniform)) / uniform)
    check("patch test, self-weight alone", dev < TOL_PATCH,
          f"uniform settlement gamma*H/ks = {uniform:.6f} mm, maximum relative deviation {dev:.1e}")
    base = cases["SLS-8"]
    for label, a, b, tol in (
            ("settlement SLS-8, maximum", np.nanmax(fine["settle"]), np.nanmax(base["settle"]), TOL_MESH_W),
            ("soil pressure SLS-8, maximum", np.nanmax(fine["soil_kpa"]), np.nanmax(base["soil_kpa"]), TOL_MESH_S),
            ("flexural stress ULS-3, critical section", fine_uls3["crit"][CRIT_R]["flex"],
             cases["ULS-3"]["crit"][CRIT_R]["flex"], TOL_MESH_S),
            ("one-way shear ULS-3, critical section", fine_uls3["crit"][CRIT_R]["q"] / D_EFF,
             cases["ULS-3"]["crit"][CRIT_R]["q"] / D_EFF, TOL_MESH_S)):
        rel = abs(a - b) / abs(a)
        check(f"mesh convergence, {label}, 0.5 m vs 0.25 m cells", rel <= tol,
              f"{b:.4f} vs {a:.4f}, relative change {rel:.1%} (tolerance {tol:.0%})")
    vr = v_rd_c()
    lines.append(f"INFO  EC2 shear resistance without links, report bottom bars (d = {D_EFF:.0f} mm): {vr:.1f} kN/m "
                 f"(report VRd,c 314.0 kN/m)")
    lines.append(f"INFO  EC2 mean tensile strength f_ctm = {FCTM:.2f} MPa (fck 32 MPa)")
    lines.append(f"INFO  one-way shear ULS-3 global maximum {float(np.nanmax(cases['ULS-3']['q'])):.0f} kN/m (0.5 m mesh) and "
                 f"{float(np.nanmax(fine_uls3['q'])):.0f} kN/m (0.25 m mesh) sits at the CWT re-entrant corners, where the "
                 f"shear resultant is singular; it is not a converged design value (see shear_sensitivity.csv)")
    radii_m = ", ".join(f"{R / m:.1f}" for R in SECTION_RADII)
    for label, res in (("0.5 m", cases["ULS-3"]), ("0.25 m", fine_uls3)):
        vals = ", ".join(f"{res['crit'][R]['q']:.0f}" for R in SECTION_RADII)
        lines.append(f"INFO  ULS-3 one-way shear beyond {radii_m} m of the CWT corners, {label} mesh: {vals} kN/m")
    lines.append(f"INFO  Winkler springs carry all the load: SLS-8 soil total {base['soil_N'] / 1e3:.0f} kN of "
                 f"{base['applied_N'] / 1e3:.0f} kN applied")
    peak = SAFE_PEAK_SOIL["SLS-8"]
    area = float(np.sum(base["mesh"]["cell_area"][base["mesh"]["active"]])) / 1e6
    lines.append(f"INFO  report bound (valid if the report's peak is the slab maximum): SLS-8 soil <= {peak:.1f} kPa x "
                 f"{area:.1f} m2 = {peak * area:.0f} kN, so at least {(base['applied_N'] / 1e3 - peak * area):.0f} kN of the "
                 f"{base['applied_N'] / 1e3:.0f} kN must be carried by something other than the soil springs")
    lines.append(f"INFO  model SLS-8 peak soil {np.nanmax(base['soil_kpa']):.1f} kPa vs report {peak:.1f} kPa; "
                 f"settlement max {np.nanmax(base['settle']):.2f} mm")
    lines.append("INFO  tension (negative soil) nodes: " + ", ".join(
        f"{n} {cases[n]['tension_nodes']}" for n in cases) + "; linear springs allow tension, SAFE 'Compression Only' does not")
    lines.append(f"RESULT: {'ALL CHECKS PASS' if all(passed) else 'SOME CHECKS FAILED'}")
    (output_dir / "validation.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)
    return all(passed)


# ── 14. MAIN ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    output_dir = Path(__file__).parent / "output"
    odb = run_analysis(output_dir)                           # base case SLS-8: solve, V1-V4, ODB
    base_mesh = build_mesh(MESH_BASE)                        # same grid as run_analysis; the solved model is still in memory
    base = extract_results(base_mesh, "SLS-8", COMBOS["SLS-8"], np.zeros((base_mesh["nxn"], base_mesh["nyn"])), ())
    post_process(odb, output_dir)                            # ODB flush and deformed shape, before the model is rebuilt
    cases = {name: (base if name == "SLS-8" else run_case(name, MESH_BASE)) for name in COMBOS}
    selfw = run_case("SELF_WEIGHT", MESH_BASE)               # patch test
    fine = run_case("SLS-8", MESH_FINE)                      # mesh convergence, SLS-8
    fine_uls3 = run_case("ULS-3", MESH_FINE)                 # mesh convergence, ULS-3
    sensitivity = {
        "SLS-8 walls N+S": run_case("SLS-8", MESH_BASE, ("N", "S")),
        "SLS-8 walls E+W": run_case("SLS-8", MESH_BASE, ("E", "W")),
    }
    write_summary(output_dir, [summary_row(r) for r in list(cases.values()) + list(sensitivity.values())])
    write_comparison(output_dir, cases, sensitivity)
    write_shear_sensitivity(output_dir, cases)
    write_tables(output_dir, cases)
    plot_maps(output_dir, cases["SLS-8"], cases["ULS-3"])
    validate(output_dir, cases, selfw, fine, fine_uls3)
