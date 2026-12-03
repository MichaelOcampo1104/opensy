# ── 0. FILE HEADER ──────────────────────────────────────────────────────────
"""
Model    : RC pad foundation 18.9 m x 13.1 m x 0.6 m under a crawler crane shoe (11.7 m x 1.3 m, 150 kPa)
UniqueID : RC_Pad_Foundation_Crane_Shoe
Author   : opensy (built from the user's brief, AI-assisted)
Date     : 2026-12-03
Purpose  : Concrete stresses in the pad and the soil pressure and settlement under the crane shoe, checked against the
           100 kPa allowable soil bearing pressure.
Ref      : ACI 318 (E_c = 4700 sqrt(f'c); modulus of rupture 0.62 sqrt(f'c); one-way shear 0.17 sqrt(f'c)).
           Bowles, Foundation Analysis and Design (subgrade modulus from the flexible-pad centre settlement).
           Timoshenko and Goodier, Theory of Elasticity (settlement of a uniformly loaded rectangle).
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
SEC_PAD = 1                  # ElasticMembranePlateSection of the concrete pad
TS_LOAD = 1                  # linear time series (self-weight and crane shoe)
PAT_LOAD = 1                 # load pattern (self-weight and crane shoe)
ODB_TAG = 1                  # CreateODB tag of the base case
OFFSET_GROUND = 100000       # soil ground node tag = OFFSET_GROUND + pad node tag
OFFSET_SPRING = 200000       # zeroLength soil spring tag = OFFSET_SPRING + pad node tag
OFFSET_SPRING_MAT = 300000   # soil spring material tag = OFFSET_SPRING_MAT + pad node tag

# ── 3. PARAMETERS ────────────────────────────────────────────────────────────
# Pad (brief)
LX = 18.9 * m                # pad length, along x
LY = 13.1 * m                # pad width, along y
H_PAD = 600 * mm             # pad thickness

# Crane shoe (brief): 11.7 m x 1.3 m, centred on the pad, 150 kPa.
# Base case: the 11.7 m side runs along x (the pad's 18.9 m side). The other orientation is a sensitivity case.
SHOE_L = 11.7 * m
SHOE_B = 1.3 * m
Q_SHOE = 150 * kPa

# Allowable soil bearing pressure (brief)
Q_CAP = 100 * kPa

# Soil (assumed: the brief gives only the bearing capacity)
ES_BASE = 20 * MPa           # elastic modulus of the soil, base case (assumed)
ES_LOW = 10 * MPa            # sensitivity case
ES_HIGH = 40 * MPa           # sensitivity case
NU_S = 0.3                   # Poisson's ratio of the soil (assumed)

# Concrete (grade assumed: the brief gives none)
FC = 30 * MPa                                # characteristic cylinder strength (assumed)
NU_C = 0.2                                   # Poisson's ratio of concrete
EC = 4700 * np.sqrt(FC / MPa) * MPa          # ACI 318 secant modulus, 4700 sqrt(f'c)
FR = 0.62 * np.sqrt(FC / MPa) * MPa          # ACI 318 modulus of rupture (cracking stress, uncracked section)
VC = 0.17 * np.sqrt(FC / MPa) * MPa          # simplified one-way shear strength of concrete
GAMMA_C = 24 * kN / m**3                     # unit weight of reinforced concrete
COVER = 75 * mm                              # bottom cover, cast against soil (assumed)
BAR_D = 20 * mm                              # bottom bar diameter (assumed)
D_EFF = H_PAD - COVER - BAR_D / 2            # effective depth to the bottom reinforcement
D_PLATE = EC * H_PAD**3 / (12 * (1 - NU_C**2))              # plate flexural rigidity per unit width (N.mm)

# Mesh: base case about 0.5 m cells; refined mesh (about 0.25 m) for the convergence check
NX_BASE, NY_BASE = 38, 27
NX_FINE, NY_FINE = 76, 54

# Linear static solve: load steps (one step is exact for a linear model)
N_STEPS = 1

# Check tolerances (validation.txt)
TOL_EQ = 1.0e-6              # equilibrium, relative
TOL_PATCH = 1.0e-6           # patch test, relative
TOL_SYM = 1.0e-8             # symmetry, relative to the maximum settlement
TOL_MESH_W = 0.05            # settlement: change from the base mesh to the refined mesh
TOL_MESH_S = 0.15            # stresses: change from the base mesh to the refined mesh


# ── 4. MODEL INITIALISATION ──────────────────────────────────────────────────
def init_model() -> None:
    """Empty 3D model with six DOFs per node (plate bending and in-plane action)."""
    ops.wipe()
    ops.model("basic", "-ndm", 3, "-ndf", 6)


# ── 5. MATERIALS ─────────────────────────────────────────────────────────────
def define_materials(nx: int, ny: int, ks: float) -> None:
    """Soil spring materials: one Elastic uniaxial material per pad node, stiffness ks times the node's tributary area."""
    area = tributary_areas(nx, ny)
    for j in range(ny + 1):
        for i in range(nx + 1):
            ops.uniaxialMaterial("Elastic", OFFSET_SPRING_MAT + node_tag(i, j, nx), float(ks * area[i, j]))


# ── 6. SECTIONS ──────────────────────────────────────────────────────────────
def define_sections() -> None:
    """Uncracked elastic membrane-plate section of the concrete pad. Self-weight is applied as a load (density 0)."""
    ops.section("ElasticMembranePlateSection", SEC_PAD, EC, NU_C, H_PAD, 0.0)


# ── 7. NODES ─────────────────────────────────────────────────────────────────
def node_tag(i: int, j: int, nx: int) -> int:
    """Tag of the pad node at grid index i along x and j along y (nx cells along x)."""
    return 1 + i + j * (nx + 1)


def grid(nx: int, ny: int) -> tuple:
    """Node coordinates along x and y (mm), uniform mesh."""
    return np.linspace(0.0, LX, nx + 1), np.linspace(0.0, LY, ny + 1)


def define_nodes(nx: int, ny: int) -> None:
    """Pad nodes in the mid-plane z = 0, numbered along x within each row of constant y."""
    xs, ys = grid(nx, ny)
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            ops.node(node_tag(i, j, nx), float(x), float(y), 0.0)


# ── 8. BOUNDARY CONDITIONS ───────────────────────────────────────────────────
def define_boundary_conditions(nx: int, ny: int) -> None:
    """Two edge restraints stop in-plane rigid motion (ux and uy at corner (0, 0); uy at corner (LX, 0)). Every pad node
    is joined to a fixed ground node by a zeroLength spring acting in z (the soil)."""
    ops.fix(node_tag(0, 0, nx), 1, 1, 0, 0, 0, 0)
    ops.fix(node_tag(nx, 0, nx), 0, 1, 0, 0, 0, 0)
    xs, ys = grid(nx, ny)
    for j in range(ny + 1):
        for i in range(nx + 1):
            tag = node_tag(i, j, nx)
            ground = OFFSET_GROUND + tag
            ops.node(ground, float(xs[i]), float(ys[j]), 0.0)
            ops.fix(ground, 1, 1, 1, 1, 1, 1)
            ops.element("zeroLength", OFFSET_SPRING + tag, tag, ground,
                        "-mat", OFFSET_SPRING_MAT + tag, "-dir", 3)


# ── 9. ELEMENTS ──────────────────────────────────────────────────────────────
def element_tag(i: int, j: int, nx: int) -> int:
    """Tag of the plate element in cell (i, j)."""
    return 1 + i + j * nx


def define_elements(nx: int, ny: int) -> None:
    """ASDShellQ4 plate elements. In this OpenSeesPy build, ShellMITC4, ShellDKGQ and ShellNLDKGQ return zero stress
    resultants and bbarBrick returns none; ASDShellQ4 returns the membrane, moment and shear resultants."""
    for j in range(ny):
        for i in range(nx):
            ops.element("ASDShellQ4", element_tag(i, j, nx), node_tag(i, j, nx), node_tag(i + 1, j, nx),
                        node_tag(i + 1, j + 1, nx), node_tag(i, j + 1, nx), SEC_PAD)


# ── 10. OUTPUT DATABASE (ODB) ────────────────────────────────────────────────
def create_odb(output_dir: Path) -> "opst.post.CreateODB":
    """ODB for the base case (AGENT.md 3d). Called after the model is built and before the solve."""
    odb = opst.post.CreateODB(odb_tag=ODB_TAG, model_update=False, save_nodal_resp=True, save_shell_resp=True)
    odb.save_model_data()
    return odb


# ── 11. LOADING ──────────────────────────────────────────────────────────────
def shoe_extent(orient: str) -> tuple:
    """Plan dimensions (lx, ly) of the crane shoe in mm. 'long_x' puts the 11.7 m side along x (base case)."""
    return (SHOE_L, SHOE_B) if orient == "long_x" else (SHOE_B, SHOE_L)


def shoe_box(orient: str) -> tuple:
    """Shoe footprint limits (x0, x1, y0, y1) in mm, centred on the pad."""
    lx, ly = shoe_extent(orient)
    return LX / 2 - lx / 2, LX / 2 + lx / 2, LY / 2 - ly / 2, LY / 2 + ly / 2


def tributary_intervals(nx: int, ny: int) -> tuple:
    """Interval of each node's tributary zone along x and y (mm): one cell inside, half a cell at the pad edges."""
    xs, ys = grid(nx, ny)
    dx, dy = LX / nx, LY / ny
    x_lo, x_hi = np.maximum(xs - dx / 2, 0.0), np.minimum(xs + dx / 2, LX)
    y_lo, y_hi = np.maximum(ys - dy / 2, 0.0), np.minimum(ys + dy / 2, LY)
    return x_lo, x_hi, y_lo, y_hi


def tributary_areas(nx: int, ny: int) -> np.ndarray:
    """Tributary area of each pad node (mm2), shape (nx + 1, ny + 1). The areas sum to LX * LY."""
    x_lo, x_hi, y_lo, y_hi = tributary_intervals(nx, ny)
    return np.outer(x_hi - x_lo, y_hi - y_lo)


def shoe_overlaps(nx: int, ny: int, orient: str) -> np.ndarray:
    """Part of the crane-shoe footprint (mm2) inside each node's tributary zone, shape (nx + 1, ny + 1)."""
    x_lo, x_hi, y_lo, y_hi = tributary_intervals(nx, ny)
    x0, x1, y0, y1 = shoe_box(orient)
    ox = np.maximum(0.0, np.minimum(x_hi, x1) - np.maximum(x_lo, x0))
    oy = np.maximum(0.0, np.minimum(y_hi, y1) - np.maximum(y_lo, y0))
    return np.outer(ox, oy)


def nodal_loads(nx: int, ny: int, shoe_mode: str, orient: str) -> np.ndarray:
    """Vertical nodal forces (N, negative = downward): pad self-weight plus surcharge, lumped by tributary area.
    shoe_mode 'shoe': 150 kPa on the shoe footprint only (base case); 'uniform': 150 kPa on the whole pad (alternative
    reading of the brief); 'self_weight': pad self-weight only (patch test)."""
    area = tributary_areas(nx, ny)
    if shoe_mode == "shoe":
        surcharge = Q_SHOE * shoe_overlaps(nx, ny, orient)
    elif shoe_mode == "uniform":
        surcharge = Q_SHOE * area
    elif shoe_mode == "self_weight":
        surcharge = np.zeros_like(area)
    else:
        raise ValueError(f"unknown shoe_mode {shoe_mode!r}")
    return -(GAMMA_C * H_PAD * area + surcharge)


def define_gravity_loads(nx: int, ny: int, shoe_mode: str, orient: str) -> None:
    """Self-weight and surcharge as nodal loads in one load pattern."""
    fz = nodal_loads(nx, ny, shoe_mode, orient)
    ops.timeSeries("Linear", TS_LOAD)
    ops.pattern("Plain", PAT_LOAD, TS_LOAD)
    for j in range(ny + 1):
        for i in range(nx + 1):
            ops.load(node_tag(i, j, nx), 0.0, 0.0, float(fz[i, j]), 0.0, 0.0, 0.0)


# ── 12. ANALYSIS ─────────────────────────────────────────────────────────────
def centre_settlement(q: float, es: float, nu: float, length: float, width: float) -> float:
    """Elastic half-space settlement (mm) at the centre of a uniformly loaded flexible rectangle (Timoshenko and Goodier).
    Corner of an a x b rectangle: q (1 - nu^2) / (pi E) [a asinh(b/a) + b asinh(a/b)]. The centre is the common corner
    of four rectangles with sides length/2 and width/2. q and es in N/mm2, lengths in mm."""
    a, b = length / 2, width / 2
    corner = q * (1.0 - nu**2) / (np.pi * es) * (a * np.arcsinh(b / a) + b * np.arcsinh(a / b))
    return float(4.0 * corner)


def subgrade_modulus(es: float) -> float:
    """Winkler subgrade modulus ks (N/mm3) = 1 / s_c, where s_c (mm per N/mm2) is the centre settlement of the flexible
    pad under a unit pressure. Calibrated on the whole pad, so the springs give the same settlement per unit pressure
    everywhere (Bowles)."""
    return 1.0 / centre_settlement(1.0 * MPa, es, NU_S, LX, LY)


def run_gravity(odb, n_steps: int = N_STEPS) -> None:
    """Linear elastic static solve, LoadControl with the Linear algorithm. This is the permitted exception to the
    SmartAnalyze mandate (AGENT.md 3c and 10): SmartAnalyze would force displacement control. odb is None for the
    sensitivity runs, which keep no ODB."""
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


def run_analysis(output_dir: Path) -> "opst.post.CreateODB":
    """Base case: pad on Winkler springs, shoe 11.7 m x 1.3 m (long side along x) at 150 kPa, E_s = 20 MPa.
    Writes the V1-V4 checkpoints and the ODB. Returns the populated ODB; the model stays in memory for extract_results."""
    output_dir.mkdir(parents=True, exist_ok=True)     # creates output/ if absent
    opst.post.set_odb_path(str(output_dir))           # direct all ODB files to output/
    ks = subgrade_modulus(ES_BASE)
    init_model()
    define_materials(NX_BASE, NY_BASE, ks)
    define_sections()
    define_nodes(NX_BASE, NY_BASE)
    define_boundary_conditions(NX_BASE, NY_BASE)
    vis_nodes(output_dir)                             # V1: nodes and supports
    define_elements(NX_BASE, NY_BASE)
    vis_model(output_dir)                             # V2: full geometry
    odb = create_odb(output_dir)
    define_gravity_loads(NX_BASE, NY_BASE, "shoe", "long_x")
    vis_loads(output_dir)                             # V3: load vectors
    vis_pre_analysis(output_dir)                      # V4: final check before the solver
    run_gravity(odb)
    return odb


def run_case(nx: int, ny: int, es: float, orient: str, shoe_mode: str) -> dict:
    """One linear solve for a sensitivity or convergence case. No ODB and no visual output."""
    ks = subgrade_modulus(es)
    init_model()
    define_materials(nx, ny, ks)
    define_sections()
    define_nodes(nx, ny)
    define_boundary_conditions(nx, ny)
    define_elements(nx, ny)
    define_gravity_loads(nx, ny, shoe_mode, orient)
    run_gravity(None)
    return extract_results(nx, ny, es, orient, shoe_mode)


# ── 13. POST-PROCESSING ──────────────────────────────────────────────────────
def concrete_stresses(res: np.ndarray) -> dict:
    """Stress resultants per element, res[element, Gauss point, component] with components
    [N11, N22, N12, M11, M22, M12, Q13, Q23] (N.mm/mm, N/mm). Returns the largest |M| and |Q| per element, the extreme-fibre
    flexural stress 6 |M| / h^2 (MPa) and the one-way shear Q / d (MPa)."""
    mom = np.abs(res[:, :, 3:6]).max(axis=(1, 2))
    shr = np.abs(res[:, :, 6:8]).max(axis=(1, 2))
    return {"m": mom, "q": shr, "flex": 6.0 * mom / H_PAD**2, "shear": shr / D_EFF}


def extract_results(nx: int, ny: int, es: float, orient: str, shoe_mode: str) -> dict:
    """Read the solved model in memory (call before the next wipe). Settlement is positive downward (mm), soil pressure in
    N/mm2 (compression) and reactions in N as OpenSees reports them. Grids are indexed [i along x, j along y]."""
    ks = subgrade_modulus(es)
    area = tributary_areas(nx, ny)
    overlap = shoe_overlaps(nx, ny, orient)
    xs, ys = grid(nx, ny)
    uz = np.array([[ops.nodeDisp(node_tag(i, j, nx), 3) for j in range(ny + 1)] for i in range(nx + 1)])
    settlement = -uz
    soil = ks * settlement
    applied = -nodal_loads(nx, ny, shoe_mode, orient)
    ops.reactions()
    reaction = np.array([[ops.nodeReaction(OFFSET_GROUND + node_tag(i, j, nx), 3) for j in range(ny + 1)]
                         for i in range(nx + 1)])
    res = np.array([np.array(ops.eleResponse(element_tag(i, j, nx), "stresses"), dtype=float).reshape(4, 8)
                    for j in range(ny) for i in range(nx)])
    cs = concrete_stresses(res)
    xc = 0.5 * (xs[:-1] + xs[1:])
    yc = 0.5 * (ys[:-1] + ys[1:])
    Xc, Yc = np.meshgrid(xc, yc, indexing="ij")
    x0, x1, y0, y1 = shoe_box(orient)
    in_shoe_el = (Xc >= x0) & (Xc <= x1) & (Yc >= y0) & (Yc <= y1)
    return {"nx": nx, "ny": ny, "es": es, "orient": orient, "shoe_mode": shoe_mode, "ks": ks,
            "xs": xs, "ys": ys, "xc": Xc, "yc": Yc, "area": area, "overlap": overlap,
            "settlement": settlement, "soil": soil, "applied": applied, "reaction": reaction,
            "mom_grid": cs["m"].reshape(ny, nx).T, "q_grid": cs["q"].reshape(ny, nx).T,
            "flex_grid": cs["flex"].reshape(ny, nx).T, "shear_grid": cs["shear"].reshape(ny, nx).T,
            "in_shoe_el": in_shoe_el}


def summary_row(name: str, r: dict) -> dict:
    """Headline numbers of one case: settlement, soil pressure, and concrete stresses, overall and under the shoe."""
    fp = r["overlap"] > 0.0
    w = r["settlement"]
    p = r["soil"] / kPa                                     # kPa
    flex_fp = float(r["flex_grid"][r["in_shoe_el"]].max())
    return {
        "name": name, "mesh": f"{r['nx']}x{r['ny']}", "es": r["es"] / MPa, "shoe": r["shoe_mode"],
        "orient": r["orient"], "ks": r["ks"] * 1000.0,      # MN/m3
        "w_max": float(w.max()), "w_shoe": float(w[fp].max()),
        "p_max": float(p.max()), "p_shoe_max": float(p[fp].max()),
        "p_shoe_avg": float(np.sum(p * r["overlap"]) / np.sum(r["overlap"])),
        "flex_max": float(r["flex_grid"].max()), "flex_shoe": flex_fp,
        "shear_max": float(r["shear_grid"].max()),
    }


def write_summary(output_dir: Path, rows: list) -> None:
    """Results of all cases as CSV (results_summary.csv) with flags against the 100 kPa bearing limit, the concrete
    cracking stress and the one-way shear strength."""
    head = ("case,mesh,E_s_MPa,shoe_load,shoe_orientation,ks_MN_per_m3,settlement_max_mm,settlement_under_shoe_mm,"
            "soil_max_kPa,soil_under_shoe_avg_kPa,soil_under_shoe_max_kPa,flexural_max_MPa,flexural_under_shoe_MPa,"
            "one_way_shear_max_MPa,soil_vs_100kPa,flexure_vs_fr,shear_vs_vc")
    lines = [head]
    for s in rows:
        lines.append(
            f"{s['name']},{s['mesh']},{s['es']:.0f},{s['shoe']},{s['orient']},{s['ks']:.4f},{s['w_max']:.2f},"
            f"{s['w_shoe']:.2f},{s['p_max']:.1f},{s['p_shoe_avg']:.1f},{s['p_shoe_max']:.1f},{s['flex_max']:.3f},"
            f"{s['flex_shoe']:.3f},{s['shear_max']:.3f},"
            f"{'within' if s['p_max'] <= Q_CAP / kPa else 'exceeds'},"
            f"{'exceeds' if s['flex_max'] > FR else 'below'},"
            f"{'exceeds' if s['shear_max'] > VC else 'below'}")
    (output_dir / "results_summary.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)


def write_tables(output_dir: Path, r: dict) -> None:
    """Base-case node and element tables (CSV)."""
    lines = ["x_m,y_m,settlement_mm,soil_pressure_kPa,tributary_area_mm2,shoe_overlap_mm2"]
    for i in range(r["nx"] + 1):
        for j in range(r["ny"] + 1):
            lines.append(f"{r['xs'][i] / m:.3f},{r['ys'][j] / m:.3f},{r['settlement'][i, j]:.5f},"
                         f"{r['soil'][i, j] / kPa:.3f},{r['area'][i, j]:.1f},{r['overlap'][i, j]:.1f}")
    (output_dir / "nodes_base.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    lines = ["element,x_c_m,y_c_m,max_abs_M_Nmm_per_mm,max_abs_Q_N_per_mm,flexural_stress_MPa,one_way_shear_MPa,"
             "under_shoe"]
    for i in range(r["nx"]):
        for j in range(r["ny"]):
            lines.append(f"{element_tag(i, j, r['nx'])},{r['xc'][i, j] / m:.3f},{r['yc'][i, j] / m:.3f},"
                         f"{r['mom_grid'][i, j]:.4f},{r['q_grid'][i, j]:.5f},{r['flex_grid'][i, j]:.5f},"
                         f"{r['shear_grid'][i, j]:.5f},{bool(r['in_shoe_el'][i, j])}")
    (output_dir / "elements_base.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_maps(output_dir: Path, r: dict) -> None:
    """Settlement (mm) and soil pressure (kPa) over the pad plan, with the crane-shoe outline (base case)."""
    X, Y = np.meshgrid(r["xs"], r["ys"], indexing="ij")
    x0, x1, y0, y1 = shoe_box(r["orient"])
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.8))
    for ax, field, label in ((axes[0], r["settlement"], "settlement (mm)"),
                             (axes[1], r["soil"] / kPa, "soil pressure (kPa)")):
        cf = ax.contourf(X / m, Y / m, field, levels=20, cmap="viridis")
        fig.colorbar(cf, ax=ax, label=label)
        ax.add_patch(Rectangle((x0 / m, y0 / m), (x1 - x0) / m, (y1 - y0) / m, fill=False, edgecolor="red", lw=1.2))
        ax.set_xlabel("x (m)")
        ax.set_ylabel("y (m)")
        ax.set_aspect("equal")
    fig.tight_layout()
    fig.savefig(output_dir / "pad_maps.png", dpi=130)
    plt.close(fig)


def post_process(odb: "opst.post.CreateODB", output_dir: Path, base: dict) -> None:
    """Flush the ODB to disk, render the deformed shape, and write the base-case tables and maps."""
    odb.save_response()
    if not _headless():
        vis_defo(output_dir, filename="vis_05_defo_gravity.html", odb_tag=ODB_TAG, resp_dof="UZ")
    write_tables(output_dir, base)
    plot_maps(output_dir, base)


def validate(output_dir: Path, cases: dict, selfw: dict) -> bool:
    """Writes validation.txt. Pass/fail checks: equilibrium (support reactions and spring forces), patch test (self-weight
    alone), symmetry, and mesh convergence (0.5 m vs 0.25 m cells). Half-space estimates are reported but not pass/fail."""
    base = cases["base"]
    fine = cases["fine_mesh"]
    lines = []
    passed = []

    def check(name: str, ok: bool, detail: str) -> None:
        passed.append(bool(ok))
        lines.append(f"{'PASS' if ok else 'FAIL'}  {name}: {detail}")

    applied = float(np.sum(base["applied"]))
    reac = float(np.sum(base["reaction"]))
    spring = float(np.sum(base["soil"] * base["area"]))
    rel = abs(abs(reac) - applied) / applied
    check("equilibrium, support reactions = applied load", rel < TOL_EQ,
          f"reaction sum {reac:.6e} N (signed as OpenSees reports it), applied {applied:.6e} N, relative difference {rel:.1e}")
    rel = abs(spring - applied) / applied
    check("equilibrium, spring forces = applied load", rel < TOL_EQ,
          f"spring force sum {spring:.6e} N, applied {applied:.6e} N, relative difference {rel:.1e}")
    uniform = GAMMA_C * H_PAD / base["ks"]
    dev = float(np.max(np.abs(selfw["settlement"] - uniform)) / uniform)
    check("patch test, self-weight alone", dev < TOL_PATCH,
          f"uniform settlement gamma*H/ks = {uniform:.6f} mm, maximum relative deviation {dev:.1e}")
    wmax = float(np.max(base["settlement"]))
    sym = max(float(np.max(np.abs(base["settlement"] - base["settlement"][::-1, :]))),
              float(np.max(np.abs(base["settlement"] - base["settlement"][:, ::-1])))) / wmax
    check("symmetry about x = LX/2 and y = LY/2", sym < TOL_SYM, f"maximum relative asymmetry {sym:.1e}")
    rb, rf = summary_row("base", base), summary_row("fine", fine)
    for key, label, tol in (("w_max", "maximum settlement", TOL_MESH_W),
                            ("flex_max", "maximum flexural stress", TOL_MESH_S),
                            ("shear_max", "maximum one-way shear", TOL_MESH_S)):
        rel = abs(rf[key] - rb[key]) / abs(rf[key])
        check(f"mesh convergence, {label}, 0.5 m vs 0.25 m cells", rel <= tol,
              f"{rb[key]:.4f} vs {rf[key]:.4f}, relative change {rel:.1%} (tolerance {tol:.0%})")
    shoe_flex = centre_settlement(Q_SHOE, ES_BASE, NU_S, *shoe_extent("long_x"))
    pad_flex = centre_settlement(GAMMA_C * H_PAD, ES_BASE, NU_S, LX, LY)
    lines.append(f"INFO  half-space, flexible, no pad stiffness (E_s = 20 MPa): shoe alone {shoe_flex:.2f} mm, "
                 f"self-weight {pad_flex:.2f} mm, superposed {shoe_flex + pad_flex:.2f} mm at the shoe centre")
    beta = (base["ks"] / (4.0 * D_PLATE)) ** 0.25                    # 1/mm, beam-on-foundation parameter
    m_strip = Q_SHOE / (2.0 * beta**2) * np.exp(-beta * SHOE_B / 2) * np.sin(beta * SHOE_B / 2)   # N.mm per mm
    sig_strip = 6.0 * m_strip / H_PAD**2
    lines.append(f"INFO  1D cross-check, infinite strip {SHOE_B / m:.1f} m wide on the same springs: moment "
                 f"{m_strip / 1.0e3:.1f} kN.m/m, flexural stress {sig_strip:.2f} MPa (2D model {rb['flex_max']:.2f} MPa)")
    m_base = rb["flex_max"] * H_PAD**2 / 6.0
    m_cr = FR * H_PAD**2 / 6.0
    lines.append(f"INFO  2D model moment under the shoe {m_base / 1.0e3:.1f} kN.m/m; cracking moment "
                 f"{m_cr / 1.0e3:.1f} kN.m/m (f_r = {FR:.2f} MPa)")
    lines.append(f"INFO  Winkler, no pad spreading (q / ks, shoe plus self-weight): "
                 f"{(Q_SHOE + GAMMA_C * H_PAD) / base['ks']:.2f} mm under the shoe")
    lines.append(f"INFO  model, base case: settlement max {rb['w_max']:.2f} mm, under the shoe {rb['w_shoe']:.2f} mm; "
                 f"soil pressure max {rb['p_max']:.1f} kPa, under the shoe average {rb['p_shoe_avg']:.1f} kPa")
    lines.append(f"RESULT: {'ALL CHECKS PASS' if all(passed) else 'SOME CHECKS FAILED'}")
    (output_dir / "validation.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for line in lines:
        print(line)
    return all(passed)


# ── 14. MAIN ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    output_dir = Path(__file__).parent / "output"
    odb = run_analysis(output_dir)                                         # base case: solve, V1-V4, ODB
    base = extract_results(NX_BASE, NY_BASE, ES_BASE, "long_x", "shoe")     # read the live model before the next wipe
    post_process(odb, output_dir, base)
    cases = {
        "base": base,
        "E10_shoe_long_x": run_case(NX_BASE, NY_BASE, ES_LOW, "long_x", "shoe"),
        "E40_shoe_long_x": run_case(NX_BASE, NY_BASE, ES_HIGH, "long_x", "shoe"),
        "E20_shoe_long_y": run_case(NX_BASE, NY_BASE, ES_BASE, "long_y", "shoe"),
        "E20_uniform_150kPa": run_case(NX_BASE, NY_BASE, ES_BASE, "long_x", "uniform"),
        "fine_mesh": run_case(NX_FINE, NY_FINE, ES_BASE, "long_x", "shoe"),
    }
    selfw = run_case(NX_BASE, NY_BASE, ES_BASE, "long_x", "self_weight")
    write_summary(output_dir, [summary_row(name, r) for name, r in cases.items()])
    validate(output_dir, cases, selfw)
