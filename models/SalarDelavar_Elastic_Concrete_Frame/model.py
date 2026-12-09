# ── 0. FILE HEADER ──────────────────────────────────────────────────────────
"""
Model    : 2D elastic concrete portal frame, one bay and one storey: two 3 m columns (500 x 500 mm) and a 7 m beam
           (500 x 300 mm), both bases fixed, elastic members with Ec = 4700 sqrt(fc), fc = 18 MPa. Gravity loads (two
           point loads with their end moments, and a uniform load on the beam) are applied first. A cyclic lateral load
           is then applied at the two top nodes.
UniqueID : SalarDelavar_Elastic_Concrete_Frame
Author   : Salar Delavar Ghashghaei (GitHub salardelavar/OPENSEES_SALAR); converted to the standard layout
Date     : 2026-12-08
Purpose  : Gravity and cyclic static analysis of the frame. The source steps the load (LoadControl); here each phase is a
           displacement-controlled SmartAnalyze run (README.md, Note 1). The gravity loads take 100 steps; the lateral load
           takes five half-cycles of 100 steps each (load factor 0 to +1, back to 0, to -1, back to 0, to +1). The load factor, the
           node 3 displacements and the base reactions are recorded at each step.
Ref      : py_ref/ELASTIC_CONCRETE_FRAME.py (source), py_ref/ANALYSIS_FUNCTION.py and py_ref/PLOT_2D.py (imported by the
           source; not imported here, replaced by SmartAnalyze and vis_utils). Source:
           https://github.com/salardelavar/OPENSEES_SALAR/tree/main/CONCRETE_FRAME_EXAMPLES/ELASTIC_CONCRETE_FRAME
Units    : N, mm, MPa  (see standards/units.py)
"""

# ── 1. IMPORTS ───────────────────────────────────────────────────────────────
import os
import sys
from pathlib import Path

import numpy as np
import openseespy.opensees as ops
import opstool as opst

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
ODB_TAG_GRAVITY = 1                       # gravity phase, 100 steps
ODB_TAG_CYCLIC = 2                        # cyclic lateral phase, 500 steps
NODE_BASE_L, NODE_BASE_R = 1, 2           # fixed bases (source nodes 1 and 2)
NODE_TOP_L, NODE_TOP_R = 3, 4             # top corners (source nodes 3 and 4)
CTRL_NODE = NODE_TOP_L                    # node whose displacement drives the steps of both phases (source node 3)
DOF_X, DOF_Y, DOF_ROT = 1, 2, 3           # OpenSees DOF numbers (1-based): X, Y, rotation about Z
ELE_COL_L, ELE_COL_R, ELE_BEAM = 1, 2, 3  # elastic beam-columns (source elements 1, 2 and 3)
TRANSF_TAG = 1                            # corotational transformation (source geomTransf 'Corotational')
TS_LINEAR = 1                             # linear time series, shared by the gravity and the lateral pattern (source)
PAT_GRAVITY, PAT_LATERAL = 1, 2           # gravity pattern (source 1) and cyclic lateral pattern (source 2)

# ── 3. PARAMETERS ────────────────────────────────────────────────────────────
# All lengths in mm, forces in N, stresses in MPa = N/mm², mass in N·s²/mm. The load factor is dimensionless.
bay_length = 7000.0 * mm                  # originally 7000 mm, beam span between the column axes (source LENGTH_BM)
story_height = 3000.0 * mm                # originally 3000 mm, column height (source LENGTH_COL)
col_width = 500.0 * mm                    # originally 500 mm, column width (source Bc)
col_depth = 500.0 * mm                    # originally 500 mm, column depth (source Hc)
beam_width = 500.0 * mm                   # originally 500 mm, beam width (source Bb)
beam_depth = 300.0 * mm                   # originally 300 mm, beam depth (source Hb)

fc = 18.0 * MPa                           # originally fcU = -18 N/mm² (source sign convention: compression negative)
ec = 4700.0 * np.sqrt(fc / MPa) * MPa     # Ec = 4700 sqrt(fc), fc in MPa (source formula)

# Nodal mass at nodes 3 and 4 (X and Y, none in rotation). The source writes 57500 with the label [kg]. In the N-mm-s
# system 1 N·s²/mm = 1000 kg (AGENT.md §12j), so 57500 kg = 57.5 N·s²/mm. Both analyses are static, so the mass does not
# change any result here.
mass_node = (57500.0 / 1000.0) * N * sec**2 / mm   # originally 57500 kg

gravity_point_load = 200.0 * N            # originally 200.0 N, vertical at each top node, downward (source PY)
gravity_moment = 160.0 * N * mm           # originally 160.0 N·mm (source MZ): node 3 gets -MZ, node 4 gets +MZ
beam_udl = -0.3 * N / mm                  # originally -0.3 N/mm, uniform load on the beam, downward (source DIS_LOAD)
lateral_load = 10.0 * N                   # originally 10 N (source px), in +X at each top node

gravity_steps = 100                       # source GRAVITY_ANALYSIS numSteps
steps_per_cycle = 100                     # source CYCLIC_ANALYSIS numSteps (per half-cycle)
cycle_directions = (1, -1, -1, 1, 1)      # source cycles: push, pull, pull, push, push (+1 = towards +X)
deformed_scale = 100.0                    # source PLOT_2D_FRAME deformed_scale

algo_types = [40, 10, 20, 30]             # SmartAnalyze: KrylovNewton, Newton, ModifiedNewton, NewtonLineSearch (§12w)
test_type = "NormDispIncr"                # source ops.test('NormDispIncr', ...)
test_tol = 1.0e-10                        # originally MAX_TOLERANCE = 1.0e-10 (source)
test_iter = 100                           # iteration limit per step; the source's 1e6 is a cap a linear solve never reaches

# ── 4. MODEL INITIALISATION ──────────────────────────────────────────────────
def init_model() -> None:
    """Reset OpenSees and create a 2D model with 3 DOFs per node (source ops.model('Basic', '-ndm', 2, '-ndf', 3))."""
    ops.wipe()
    ops.model("BasicBuilder", "-ndm", 2, "-ndf", 3)


# ── 5. NODES AND SUPPORTS ────────────────────────────────────────────────────
def define_nodes_and_supports() -> None:
    """Corner nodes of the frame (source ops.node) and the fixed bases (source ops.fix)."""
    ops.node(NODE_BASE_L, 0.0 * mm, 0.0 * mm)
    ops.node(NODE_BASE_R, bay_length, 0.0 * mm)
    ops.node(NODE_TOP_L, 0.0 * mm, story_height)
    ops.node(NODE_TOP_R, bay_length, story_height)
    ops.fix(NODE_BASE_L, 1, 1, 1)
    ops.fix(NODE_BASE_R, 1, 1, 1)


def define_nodal_masses(mass: float) -> None:
    """Lumped masses at the two top nodes in X and Y, none in rotation (source ops.mass(3, ...) and ops.mass(4, ...)).

    Args:
        mass: Nodal mass in N·s²/mm (1 N·s²/mm = 1000 kg).
    """
    ops.mass(NODE_TOP_L, mass, mass, 0.0)
    ops.mass(NODE_TOP_R, mass, mass, 0.0)


# ── 6. SECTIONS ──────────────────────────────────────────────────────────────
def section_properties() -> tuple:
    """Gross area and second moment of area of the column and of the beam (mm², mm⁴), as the source computes them.

    The source uses elasticBeamColumn with these values directly, so no section object is defined.

    Returns:
        (area_col, inertia_col, area_beam, inertia_beam).
    """
    area_col = col_width * col_depth
    inertia_col = col_width * col_depth**3 / 12
    area_beam = beam_width * beam_depth
    inertia_beam = beam_width * beam_depth**3 / 12
    return area_col, inertia_col, area_beam, inertia_beam


# ── 7. ELEMENTS ──────────────────────────────────────────────────────────────
def define_elements() -> None:
    """Corotational transformation and the two columns and the beam as elastic beam-columns (source elasticBeamColumn)."""
    area_col, inertia_col, area_beam, inertia_beam = section_properties()
    ops.geomTransf("Corotational", TRANSF_TAG)
    ops.element("elasticBeamColumn", ELE_COL_L, NODE_BASE_L, NODE_TOP_L, area_col, ec, inertia_col, TRANSF_TAG)
    ops.element("elasticBeamColumn", ELE_COL_R, NODE_BASE_R, NODE_TOP_R, area_col, ec, inertia_col, TRANSF_TAG)
    ops.element("elasticBeamColumn", ELE_BEAM, NODE_TOP_L, NODE_TOP_R, area_beam, ec, inertia_beam, TRANSF_TAG)


# ── 8. OUTPUT DATABASE (ODB) ─────────────────────────────────────────────────
def create_odb(odb_tag: int) -> "opst.post.CreateODB":
    """Nodal and frame responses of one load case, one ODB step per converged step. The model data are saved here.

    Args:
        odb_tag: Tag of this load case (ODB_TAG_GRAVITY or ODB_TAG_CYCLIC).

    Returns:
        The CreateODB instance.
    """
    odb = opst.post.CreateODB(
        odb_tag=odb_tag,
        model_update=False,
        save_nodal_resp=True,
        save_frame_resp=True,
    )
    odb.save_model_data()
    return odb


# ── 9. LOADING ───────────────────────────────────────────────────────────────
def define_gravity_loads() -> None:
    """Gravity pattern: the point loads and end moments at the top nodes and the uniform load on the beam (source)."""
    ops.timeSeries("Linear", TS_LINEAR)
    ops.pattern("Plain", PAT_GRAVITY, TS_LINEAR)
    ops.load(NODE_TOP_L, 0.0 * N, -gravity_point_load, -gravity_moment)
    ops.load(NODE_TOP_R, 0.0 * N, -gravity_point_load, gravity_moment)
    ops.eleLoad("-ele", ELE_BEAM, "-type", "-beamUniform", beam_udl)


def define_lateral_loads() -> None:
    """Cyclic lateral pattern at the top nodes (source pattern 2). Defined after the gravity loads are frozen by loadConst,
    so that the gravity state is not scaled by the lateral load factor."""
    ops.pattern("Plain", PAT_LATERAL, TS_LINEAR)
    ops.load(NODE_TOP_L, lateral_load, 0.0 * N, 0.0 * N)
    ops.load(NODE_TOP_R, lateral_load, 0.0 * N, 0.0 * N)


# ── 10. ANALYSIS ─────────────────────────────────────────────────────────────
def set_solver_handlers() -> None:
    """Constraint handler, numberer and system of both phases. Set once, before the first analysis object exists
    (AGENT.md §12w); SmartAnalyze sets the integrator, the test and the algorithm itself."""
    ops.constraints("Transformation")
    ops.numberer("RCM")
    ops.system("BandGeneral")


def make_analysis() -> "opst.anlys.SmartAnalyze":
    """A SmartAnalyze static analysis for one phase (displacement control is set by StaticAnalyze).

    Returns:
        The SmartAnalyze instance; close() it after its last step.
    """
    return opst.anlys.SmartAnalyze(
        analysis_type="Static",
        tryAlterAlgoTypes=True,
        algoTypes=algo_types,
        testType=test_type,
        testTol=test_tol,
        testIterTimes=test_iter,
    )


record_keys = ("load_factor", "disp_x", "disp_y", "rot_z", "base_shear", "base_axial", "base_moment")


def new_records() -> dict:
    """Empty lists for the responses recorded at each step.

    Returns:
        Dict of empty lists, one per recorded quantity.
    """
    return {key: [] for key in record_keys}


def base_sum(dof: int) -> float:
    """Sum of the support reactions of the two bases in one DOF (the source's base shear, axial force or moment).

    Args:
        dof: DOF number (1 = X, 2 = Y, 3 = rotation).

    Returns:
        The sum of the reactions of nodes 1 and 2 in that DOF (N, or N·mm for the rotation).
    """
    return ops.nodeReaction(NODE_BASE_L, dof) + ops.nodeReaction(NODE_BASE_R, dof)


def record_step(records: dict) -> None:
    """Responses at the current step: the load factor (pseudo-time), the node 3 displacements and rotation, and the base
    reactions.

    Args:
        records: Dict of lists (new_records()), appended to.
    """
    ops.reactions()
    records["load_factor"].append(ops.getTime())
    records["disp_x"].append(ops.nodeDisp(CTRL_NODE, DOF_X))
    records["disp_y"].append(ops.nodeDisp(CTRL_NODE, DOF_Y))
    records["rot_z"].append(ops.nodeDisp(CTRL_NODE, DOF_ROT))
    records["base_shear"].append(base_sum(DOF_X))
    records["base_axial"].append(base_sum(DOF_Y))
    records["base_moment"].append(base_sum(DOF_ROT))


def run_gravity(odb: "opst.post.CreateODB", disp_y_total: float) -> dict:
    """Gravity loads as displacement steps of node 3 in Y. The displacement under the full gravity load (disp_y_total) is
    reached in gravity_steps equal steps, so the load factor ends at 1 (AGENT.md §3c, displacement-controlled pattern).

    Args:
        odb: CreateODB of the gravity phase.
        disp_y_total: Displacement of node 3 in Y under the full gravity load, mm (from the linear calibration).

    Returns:
        Dict with the ODB ("odb") and the records of each step ("records").
    """
    analysis = make_analysis()
    step = disp_y_total / gravity_steps
    records = new_records()
    for _ in range(gravity_steps):
        status = analysis.StaticAnalyze(node=CTRL_NODE, dof=DOF_Y, seg=step)
        if status < 0:
            raise RuntimeError("gravity step did not converge")
        odb.fetch_response_step()
        record_step(records)
    analysis.close()
    ops.loadConst("-time", 0.0)               # freeze the gravity loads (AGENT.md §3c)
    return {"odb": odb, "records": records}


def run_cyclic(odb: "opst.post.CreateODB", disp_x_per_unit: float) -> dict:
    """Cyclic lateral load as displacement steps of node 3 in X. Each step adds 1/steps_per_cycle of the displacement per
    unit load factor (from the linear calibration), in the direction of the cycle (the source's five half-cycles).

    Args:
        odb: CreateODB of the cyclic phase.
        disp_x_per_unit: Displacement of node 3 in X per unit load factor of the lateral pattern, mm.

    Returns:
        Dict with the ODB ("odb") and the records of each step ("records").
    """
    define_lateral_loads()
    analysis = make_analysis()
    step = disp_x_per_unit / steps_per_cycle
    records = new_records()
    for direction in cycle_directions:
        for _ in range(steps_per_cycle):
            status = analysis.StaticAnalyze(node=CTRL_NODE, dof=DOF_X, seg=direction * step)
            if status < 0:
                raise RuntimeError("cyclic step did not converge")
            odb.fetch_response_step()
            record_step(records)
    analysis.close()
    return {"odb": odb, "records": records}


def run_analysis(output_dir: Path) -> dict:
    """Build the frame, create the two ODBs, and run the gravity phase and then the cyclic lateral phase.

    Args:
        output_dir: Folder for the ODB files, the figures and the reports.

    Returns:
        Dict with the gravity phase ("gravity"), the cyclic phase ("cyclic") and the linear calibration ("protocol").
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    opst.post.set_odb_path(str(output_dir))   # direct the ODB files to output/, before any CreateODB
    protocol = linear_protocol()              # displacement steps of both phases (numpy, §12 validation)
    init_model()
    define_nodes_and_supports()
    vis_nodes(output_dir)                     # V1: nodes and supports
    define_nodal_masses(mass_node)
    define_elements()
    vis_model(output_dir)                     # V2: geometry
    ops.printModel("-JSON", "-file", str(output_dir / "ELASTIC_CONCRETE_FRAME.json"))
    odb_gravity = create_odb(ODB_TAG_GRAVITY)
    odb_cyclic = create_odb(ODB_TAG_CYCLIC)
    define_gravity_loads()
    vis_loads(output_dir)                     # V3: gravity loads
    set_solver_handlers()
    vis_pre_analysis(output_dir)              # V4: all definitions complete, before the first solver step
    gravity = run_gravity(odb_gravity, protocol["disp_y_gravity"])
    cyclic = run_cyclic(odb_cyclic, protocol["disp_x_unit"])
    return {"gravity": gravity, "cyclic": cyclic, "protocol": protocol}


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
    """The source's six time-history plots of each phase (source plt.subplot and plt.show), as interactive HTML files.

    Args:
        results: Output of run_analysis().
        output_dir: Folder where the HTML files are written.
    """
    for phase, title in (("gravity", "Gravity phase"), ("cyclic", "Cyclic lateral phase")):
        rec = results[phase]["records"]
        panels = [
            {"x": rec["load_factor"], "y": rec[key], "xlabel": "Load factor", "ylabel": ylabel, "title": name}
            for key, ylabel, name in history_panels
        ]
        vis_curves(output_dir, panels=panels, filename=f"vis_07_history_{phase}.html",
                   title=f"{title} (source plots)")


def write_history_csv(results: dict, output_dir: Path) -> None:
    """The recorded histories of both phases as one CSV file, the numbers behind the plots.

    Args:
        results: Output of run_analysis().
        output_dir: Folder where history.csv is written.
    """
    lines = ["phase,step,load_factor,disp_x_mm,disp_y_mm,rot_z_rad,base_shear_N,base_axial_N,base_moment_Nmm"]
    for phase in ("gravity", "cyclic"):
        rec = results[phase]["records"]
        for i in range(len(rec["load_factor"])):
            lines.append(
                f"{phase},{i + 1},{rec['load_factor'][i]:.12g},{rec['disp_x'][i]:.12g},{rec['disp_y'][i]:.12g},"
                f"{rec['rot_z'][i]:.12g},{rec['base_shear'][i]:.12g},{rec['base_axial'][i]:.12g},"
                f"{rec['base_moment'][i]:.12g}"
            )
    (output_dir / "history.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def post_process(results: dict, output_dir: Path) -> None:
    """Flush the two ODBs to disk, then write the deformed shapes, the history plots and the history CSV file.

    Args:
        results: Output of run_analysis().
        output_dir: Folder where the ODB and HTML files are written.
    """
    for phase in ("gravity", "cyclic"):
        results[phase]["odb"].save_response()  # once per ODB, after its analysis
    vis_defo(output_dir, filename="vis_05_defo_gravity.html", odb_tag=ODB_TAG_GRAVITY, resp_dof="UY",
             scale=deformed_scale)
    vis_defo(output_dir, filename="vis_06_defo_lateral.html", odb_tag=ODB_TAG_CYCLIC, resp_dof="UX",
             scale=deformed_scale)
    plot_histories(results, output_dir)
    write_history_csv(results, output_dir)


# ── 12. VALIDATION (independent numpy calculations) ─────────────────────────
n_fixed_dofs = 6                          # the two bases (nodes 1 and 2): their 3 DOFs each come first in the vectors
# Relative tolerance of the checks against the linear reference. The corotational transformation adds the geometric
# (P-Δ) stiffness of the gravity axial forces, which the linear reference does not contain. A first-order numpy estimate
# (member geometric stiffness; gravity forces of 1250 N in each column and 577 N in the beam, both compression) gives
# 3.6e-5 relative for the unit lateral response and 8.3e-6 for the gravity rotation. 1e-3 keeps a wide margin over
# that and still flags errors of 0.1 %.
check_tol = 1.0e-3


def dof_index(node: int, dof: int) -> int:
    """Position of a node DOF in the 12-entry vectors of nodes 1 to 4.

    Args:
        node: Node tag (1 to 4).
        dof: DOF number (1 = X, 2 = Y, 3 = rotation about Z).

    Returns:
        The index (0 to 11).
    """
    return 3 * (node - 1) + (dof - 1)


def element_global_stiffness(node_i: tuple, node_j: tuple, ea: float, ei: float) -> np.ndarray:
    """Global 6 x 6 stiffness of an elastic 2D beam-column (Euler-Bernoulli, exact for these elastic members).

    Args:
        node_i: (x, y) of the first node, mm.
        node_j: (x, y) of the second node, mm.
        ea: Axial stiffness E A, N.
        ei: Flexural stiffness E I, N·mm².

    Returns:
        The global stiffness matrix (N/mm, N, N·mm units).
    """
    dx = node_j[0] - node_i[0]
    dy = node_j[1] - node_i[1]
    length = float(np.hypot(dx, dy))
    c, s = dx / length, dy / length
    a = ea / length
    b = 12.0 * ei / length**3
    d = 6.0 * ei / length**2
    e = 4.0 * ei / length
    f = 2.0 * ei / length
    k_local = np.array([
        [a, 0.0, 0.0, -a, 0.0, 0.0],
        [0.0, b, d, 0.0, -b, d],
        [0.0, d, e, 0.0, -d, f],
        [-a, 0.0, 0.0, a, 0.0, 0.0],
        [0.0, -b, -d, 0.0, b, -d],
        [0.0, d, f, 0.0, -d, e],
    ])
    t = np.array([
        [c, s, 0.0, 0.0, 0.0, 0.0],
        [-s, c, 0.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, c, s, 0.0],
        [0.0, 0.0, 0.0, -s, c, 0.0],
        [0.0, 0.0, 0.0, 0.0, 0.0, 1.0],
    ])
    return t.T @ k_local @ t


def assemble_frame_stiffness() -> np.ndarray:
    """Global 12 x 12 stiffness of the frame (the DOFs of nodes 1 to 4) from the three elastic members.

    Returns:
        The assembled stiffness matrix.
    """
    coords = {NODE_BASE_L: (0.0, 0.0), NODE_BASE_R: (bay_length, 0.0),
              NODE_TOP_L: (0.0, story_height), NODE_TOP_R: (bay_length, story_height)}
    area_col, inertia_col, area_beam, inertia_beam = section_properties()
    members = ((NODE_BASE_L, NODE_TOP_L, area_col, inertia_col),
               (NODE_BASE_R, NODE_TOP_R, area_col, inertia_col),
               (NODE_TOP_L, NODE_TOP_R, area_beam, inertia_beam))
    k = np.zeros((12, 12))
    for node_i, node_j, area, inertia in members:
        k_e = element_global_stiffness(coords[node_i], coords[node_j], ec * area, ec * inertia)
        dofs = ([dof_index(node_i, d) for d in (DOF_X, DOF_Y, DOF_ROT)]
                + [dof_index(node_j, d) for d in (DOF_X, DOF_Y, DOF_ROT)])
        k[np.ix_(dofs, dofs)] += k_e
    return k


def gravity_load_vector() -> np.ndarray:
    """Equivalent nodal loads of the gravity pattern: the point loads and end moments at the top nodes, and the consistent
    nodal loads of the uniform beam load (the beam is horizontal, so its local and global axes agree).

    Returns:
        The 12-entry load vector (N, N·mm).
    """
    f = np.zeros(12)
    f[dof_index(NODE_TOP_L, DOF_Y)] += -gravity_point_load
    f[dof_index(NODE_TOP_L, DOF_ROT)] += -gravity_moment
    f[dof_index(NODE_TOP_R, DOF_Y)] += -gravity_point_load
    f[dof_index(NODE_TOP_R, DOF_ROT)] += gravity_moment
    w, length = beam_udl, bay_length
    beam_nodal = np.array([0.0, w * length / 2, w * length**2 / 12, 0.0, w * length / 2, -w * length**2 / 12])
    beam_dofs = [dof_index(n, d) for n in (NODE_TOP_L, NODE_TOP_R) for d in (DOF_X, DOF_Y, DOF_ROT)]
    f[beam_dofs] += beam_nodal
    return f


def lateral_load_vector() -> np.ndarray:
    """Nodal loads of the lateral pattern at load factor 1: the lateral load at each top node, in X.

    Returns:
        The 12-entry load vector (N).
    """
    f = np.zeros(12)
    f[dof_index(NODE_TOP_L, DOF_X)] += lateral_load
    f[dof_index(NODE_TOP_R, DOF_X)] += lateral_load
    return f


def linear_solution(f: np.ndarray) -> tuple:
    """Linear displacements and support reactions of the frame under a load vector, with the bases fixed.

    Args:
        f: The 12-entry load vector.

    Returns:
        (displacements, reactions): the 12 displacements (zero at the bases) and the 6 reactions of nodes 1 and 2, in the
        order X, Y, rotation of node 1 then of node 2 (the forces the bases apply to the frame).
    """
    k = assemble_frame_stiffness()
    u = np.zeros(12)
    u[n_fixed_dofs:] = np.linalg.solve(k[n_fixed_dofs:, n_fixed_dofs:], f[n_fixed_dofs:])
    reactions = k[:n_fixed_dofs, :] @ u
    return u, reactions


def base_totals(reactions: np.ndarray) -> tuple:
    """Base shear, axial force and moment: the sums over the two bases of the reactions in X, Y and rotation.

    Args:
        reactions: The 6 reactions of nodes 1 and 2 (see linear_solution).

    Returns:
        (shear, axial, moment).
    """
    return reactions[0] + reactions[3], reactions[1] + reactions[4], reactions[2] + reactions[5]


def linear_protocol() -> dict:
    """Linear response that sets the displacement steps of the two phases: the node 3 displacement in Y under the full
    gravity load, and the node 3 displacement in X per unit load factor of the lateral pattern. The stiffness and the loads
    are the same as the model's.

    Returns:
        Dict with "disp_y_gravity" and "disp_x_unit" (mm).
    """
    u_gravity, _ = linear_solution(gravity_load_vector())
    u_lateral, _ = linear_solution(lateral_load_vector())
    return {"disp_y_gravity": float(u_gravity[dof_index(CTRL_NODE, DOF_Y)]),
            "disp_x_unit": float(u_lateral[dof_index(CTRL_NODE, DOF_X)])}


def expected_load_factors() -> np.ndarray:
    """Load factor after each cyclic step of the source: steps of 1/steps_per_cycle in the direction of each cycle.

    Returns:
        Array of the load factor at each of the cyclic steps.
    """
    increments = np.repeat(np.array(cycle_directions, dtype=float), steps_per_cycle) / steps_per_cycle
    return np.cumsum(increments)


def check_rel(report: list, name: str, value: float, reference: float, tol: float) -> bool:
    """Relative difference of a model value and a reference value, recorded as one line of the report.

    Args:
        report: Report lines (appended to).
        name: Label of the check.
        value: Value from the model.
        reference: Independent (numpy) reference value, not zero.
        tol: Relative tolerance.

    Returns:
        True when the check passes.
    """
    error = abs(value - reference) / abs(reference)
    ok = error <= tol
    report.append(f"{'PASS' if ok else 'FAIL'}  {name}: model {value:.10g}, reference {reference:.10g}, "
                  f"relative difference {error:.2e} (tol {tol:.0e})")
    return ok


def check_abs(report: list, name: str, error: float, tol: float) -> bool:
    """Absolute difference (the largest over a series), recorded as one line of the report.

    Args:
        report: Report lines (appended to).
        name: Label of the check.
        error: The absolute difference, in the units of the quantity.
        tol: Absolute tolerance, in the same units.

    Returns:
        True when the check passes.
    """
    ok = error <= tol
    report.append(f"{'PASS' if ok else 'FAIL'}  {name}: difference {error:.2e} (tol {tol:.3g})")
    return ok


def validate(results: dict, output_dir: Path) -> None:
    """Independent checks: the load factors reached, the gravity displacements and reactions against the linear solution and
    their equilibrium, the cyclic load factors, and the cyclic responses against linear superposition of the gravity state
    and the unit lateral response. Writes output/validation.txt and prints it.

    Args:
        results: Output of run_analysis().
        output_dir: Folder where validation.txt is written.
    """
    grav = results["gravity"]["records"]
    cyc = results["cyclic"]["records"]
    u_g, r_g = linear_solution(gravity_load_vector())
    u_l, r_l = linear_solution(lateral_load_vector())
    shear_g, axial_g, moment_g = base_totals(r_g)
    shear_l, axial_l, moment_l = base_totals(r_l)
    lam = np.array(cyc["load_factor"])
    lam_expected = expected_load_factors()
    total_vertical = 2 * gravity_point_load + abs(beam_udl) * bay_length
    # Displacement control reaches the gravity target at the achieved load factor lam_g, which is 1 only to the accuracy
    # of the corotational response. The gravity state of the run is the baseline of the cyclic checks, so those checks
    # test the equilibrium of the run and the linearity of the lateral response, not the value of lam_g.
    lam_g = float(grav["load_factor"][-1])
    report, oks = ["CHECKS", "gravity phase"], []

    oks.append(check_abs(report, "load factor at the last gravity step (1 = full gravity)",
                         abs(grav["load_factor"][-1] - 1.0), check_tol))
    oks.append(check_rel(report, "node 3 Y displacement under full gravity vs linear solution (mm)",
                         grav["disp_y"][-1], float(u_g[dof_index(CTRL_NODE, DOF_Y)]), check_tol))
    oks.append(check_rel(report, "node 3 X displacement under full gravity vs linear solution (mm)",
                         grav["disp_x"][-1], float(u_g[dof_index(CTRL_NODE, DOF_X)]), check_tol))
    oks.append(check_rel(report, "node 3 rotation under full gravity vs linear solution (rad)",
                         grav["rot_z"][-1], float(u_g[dof_index(CTRL_NODE, DOF_ROT)]), check_tol))
    oks.append(check_rel(report, "base axial force under full gravity = total downward load x achieved load factor (N)",
                         grav["base_axial"][-1], total_vertical * lam_g, 1.0e-9))
    oks.append(check_rel(report, "base axial force under full gravity vs linear solution (N)",
                         grav["base_axial"][-1], axial_g, check_tol))
    oks.append(check_abs(report, "base moment under full gravity vs linear solution (N·mm)",
                         abs(grav["base_moment"][-1] - moment_g), 1.0e-3))
    oks.append(check_abs(report, "base shear under full gravity vs linear solution (N)",
                         abs(grav["base_shear"][-1] - shear_g), 1.0e-6))

    report.append("cyclic lateral phase")
    oks.append(check_abs(report, "load factor after each cyclic step vs the source's path (max over steps)",
                         float(np.max(np.abs(lam - lam_expected))), check_tol))
    oks.append(check_abs(report, "number of steps recorded: gravity and cyclic (count difference)",
                         float(abs(len(grav["load_factor"]) - gravity_steps) + abs(len(lam) - len(lam_expected))), 0.0))
    ux_expected = grav["disp_x"][-1] + lam * u_l[dof_index(CTRL_NODE, DOF_X)]
    uy_expected = grav["disp_y"][-1] + lam * u_l[dof_index(CTRL_NODE, DOF_Y)]
    rz_expected = grav["rot_z"][-1] + lam * u_l[dof_index(CTRL_NODE, DOF_ROT)]
    oks.append(check_abs(report, "node 3 X displacement vs gravity state + lateral response (mm, max over steps)",
                         float(np.max(np.abs(np.array(cyc["disp_x"]) - ux_expected))),
                         check_tol * float(np.max(np.abs(ux_expected)))))
    oks.append(check_abs(report, "node 3 Y displacement vs gravity state + lateral response (mm, max over steps)",
                         float(np.max(np.abs(np.array(cyc["disp_y"]) - uy_expected))),
                         check_tol * float(np.max(np.abs(uy_expected)))))
    oks.append(check_abs(report, "node 3 rotation vs gravity state + lateral response (rad, max over steps)",
                         float(np.max(np.abs(np.array(cyc["rot_z"]) - rz_expected))),
                         check_tol * float(np.max(np.abs(rz_expected)))))
    oks.append(check_abs(report, "base shear vs gravity state + lateral response (N, max over steps)",
                         float(np.max(np.abs(np.array(cyc["base_shear"]) - (grav["base_shear"][-1] + lam * shear_l)))), 1.0e-6))
    oks.append(check_abs(report, "base axial force vs gravity state + lateral response (N, max over steps; relative 1e-9 of the total load)",
                         float(np.max(np.abs(np.array(cyc["base_axial"]) - (grav["base_axial"][-1] + lam * axial_l)))), 1.0e-9 * total_vertical * lam_g))
    oks.append(check_abs(report, "base moment vs gravity state + lateral response (N·mm, max over steps)",
                         float(np.max(np.abs(np.array(cyc["base_moment"]) - (grav["base_moment"][-1] + lam * moment_l)))),
                         check_tol * float(np.max(np.abs(moment_l)))))

    report.append("RESULT: " + ("ALL CHECKS PASS" if all(oks) else "SOME CHECKS FAILED"))
    (output_dir / "validation.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    for line in report:
        print(line)


# ── 13. MAIN ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    output_dir = Path(__file__).resolve().parent / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    os.chdir(output_dir)                      # opstool's working files go to output/
    results = run_analysis(output_dir)
    post_process(results, output_dir)
    validate(results, output_dir)
