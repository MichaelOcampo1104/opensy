# ── 0. FILE HEADER ──────────────────────────────────────────────────────────
"""
Model    : Variant of RC_Pad_Foundation_Crane_Shoe. The centre strip is carried by a D-wall with no ground under it; every
           other slab node keeps its ground spring, and the two edge D-walls are the base model's sensitivity lines. The
           counterweight block is run two ways: with its ground springs (as in model.py) and without them.
UniqueID : RC_Pad_Foundation_Crane_Shoe (same folder; model.py is imported and not changed)
Author   : opensy (rebuilt from the design report, AI-assisted)
Date     : 2026-12-04
Purpose  : Test whether a D-wall under the centre strip, with ground everywhere else, gives the soil-pressure contours of the
           report's SAFE plots (PDF 54-57, printed 47-50). Those plots show about zero soil pressure along x -1.2 to 0 m over
           the full slab length, and no soil pressure on the counterweight block. The report's text says the slab is supported
           by the D-wall on two sides and the underlying soil (Section 1, PDF 6), and its scope includes the connection to the
           D-wall.
Assumed  : Not in the report. The centre D-wall has axial stiffness E/h per unit plan area with h = 14 m (the report's
           excavation depth). The edge D-walls use the stiffness K_WALL of model.py, tested at 1e4, 1e5 and 1e6 kN/m per m.
           "No ground" under the block keeps a 1e-6 share of its ground stiffness, so the stiffness matrix stays regular.
Ref      : Design report DOC-P103-DES-CF-0290-RD: Section 1 (PDF 6), Table 1.2 (Wall1, 250 mm), Appendix 4 (PDF 261).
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
from matplotlib.patches import Rectangle  # noqa: E402

# Add standards/ to path if running standalone
sys.path.insert(0, str(Path(__file__).parents[2] / "standards"))
from units import *  # noqa: E402,F403

sys.path.insert(0, str(Path(__file__).parent))
import model as M  # noqa: E402  the base model: its functions are used unchanged

# ── 2. PARAMETERS ────────────────────────────────────────────────────────────
H_DW = 14 * m                                # assumed D-wall depth under the slab (report: 14 m deep excavation)
KS_DW = M.EC / H_DW                          # D-wall axial stiffness per unit plan area, E/h (N/mm3), about 225 times KS
DW_X0, DW_X1 = -1.2 * m, 0.0 * m             # centre strip: SAFE's zero-soil zone, over the full slab length
K_WALL_CASES = (1.0e4 * kN / m**2, 1.0e5 * kN / m**2, 1.0e6 * kN / m**2)   # edge D-wall line stiffness (kN/m per m)
EDGES = ("E", "W")                           # the report: D-wall on two sides (East and West labels)
CASES = ("SLS-3", "SLS-4", "SLS-7", "SLS-8")
BLOCK_GROUND_SHARE = 1.0e-6                  # share of the ground stiffness kept under the block when it has no ground
OUT_NAME = "output_dwall_centre"             # block with its ground springs, as in model.py (git-ignored: output_*/)
OUT_NAME_NOBLOCK = "output_dwall_centre_noblock"   # block without ground springs (git-ignored: output_*/)
DUP_OFFSET = 50000                           # tag offset of the block's copies of the junction nodes (disconnected case only)
OUT_NAME_DISCONNECTED = "output_dwall_centre_disconnected"   # block disconnected from the slab (git-ignored: output_*/)
OUT_NAME_LIVE7_MIRROR = "output_dwall_centre_disconnected_live7_mirror"   # SLS-7, Live-7 on PA mirrored (git-ignored: output_*/)
OUT_NAME_WALL_SIDES = "output_dwall_wall_sides_disconnected"   # edge D-walls on N and S instead of E and W (git-ignored: output_*/)
SIDE_X_MIN = 6.5 * m                         # outer 3 m of the slab: a candidate side-slab zone
K_N_ASYM = 1.0e6 * kN / m**2                 # north edge D-wall line stiffness of the asymmetric test (kN/m per m)
K_S_ASYM = 1.0e5 * kN / m**2                 # south edge D-wall line stiffness of the asymmetric test (kN/m per m)
OUT_NAME_ASYM = "output_dwall_n1e6_s1e5_disconnected"   # north 1e6, south 1e5, block disconnected (git-ignored: output_*/)
EDGE_X = 9.0 * m                             # east and west edge bands (|x| >= 9 m) for the edge maxima


# ── 3. GROUND, STRIP AND BLOCK ───────────────────────────────────────────────
def slab_nodes(mesh: dict) -> tuple:
    """Active slab nodes (the counterweight block excluded) and the node grids of x and y (mm)."""
    xn, yn = np.meshgrid(mesh["xs"], mesh["ys"], indexing="ij")
    return mesh["node_active"] & (yn >= M.Y_MIN - 1.0), xn, yn


def block_nodes(mesh: dict) -> np.ndarray:
    """Active counterweight block nodes, south of the slab."""
    slab, _, _ = slab_nodes(mesh)
    return mesh["node_active"] & ~slab


def centre_strip(mesh: dict) -> np.ndarray:
    """Slab nodes in the centre strip. They carry a D-wall spring and no ground spring."""
    slab, xn, _ = slab_nodes(mesh)
    return slab & (xn >= DW_X0 - 1.0e-6) & (xn <= DW_X1 + 1.0e-6)


# ── 4. ANALYSIS ──────────────────────────────────────────────────────────────
def solve(name: str, k_wall: float, block_ground: bool) -> dict:
    """Linear SLS solve at the base mesh. Every slab node keeps its ground spring except the centre strip, which carries its
    load on the D-wall. The edge D-walls have line stiffness k_wall. The counterweight block keeps its ground springs if
    block_ground is True, and otherwise only BLOCK_GROUND_SHARE of them. Returns model.extract_results with the strip support
    force (strip_N, N), the soil force of the block (block_soil_N, N) and zero soil pressure on the strip."""
    factors = M.COMBOS[name]
    saved = M.K_WALL
    M.K_WALL = k_wall                        # model.wall_stiffness reads K_WALL when it is called
    try:
        mesh = M.build_mesh(M.MESH_BASE)
        area0 = mesh["node_area"].copy()
        strip = centre_strip(mesh)
        block = block_nodes(mesh)
        wall_k = M.wall_stiffness(mesh, EDGES)
        wall_k[strip] += KS_DW * area0[strip]
        area = np.where(strip, 0.0, area0)                    # no ground springs under the strip
        if not block_ground:
            area[block] = BLOCK_GROUND_SHARE * area0[block]   # no ground springs under the block
        mesh["node_area"] = area
        M.init_model()
        M.define_materials(mesh, wall_k)
        M.define_sections()
        M.define_nodes(mesh)
        M.define_boundary_conditions(mesh)
        M.define_elements(mesh)
        M.define_gravity_loads(mesh, factors)
        M.run_gravity(None)
        res = M.extract_results(mesh, name, factors, wall_k, EDGES)
    finally:
        M.K_WALL = saved
    res["strip_N"] = float(np.sum(KS_DW * area0[strip] * np.nan_to_num(res["settle"][strip])))
    res["block_soil_N"] = float(np.sum(M.KS * area[block] * np.nan_to_num(res["settle"][block])))
    res["soil_kpa"] = np.where(strip, 0.0, res["soil_kpa"])
    res["strip"] = strip
    res["k_wall"] = k_wall
    return res


def assemble(name: str, k_wall: float, block_ground: bool, disconnect: bool, edges=EDGES) -> dict:
    """Linear SLS solve of the model in solve(), built node by node so that the block can be disconnected from the slab.
    With disconnect=False every node is shared across the junction, as in model.py, and the result equals solve().
    With disconnect=True the block gets its own copy of each junction node (tag DUP_OFFSET + tag). The block's cells,
    loads and ground springs attach to the copies; the slab's junction nodes keep only the slab's cells, loads and
    springs, so no force passes between them. Two in-plane pins at the block's south corners stop its rigid in-plane
    motion (the slab keeps the pins of model.py); in linear shell theory they do not change the vertical response.
    edges: the slab edges that carry a D-wall. A tuple puts every listed edge at line stiffness k_wall (EDGES by default);
    a dict {edge: line stiffness} gives each edge its own stiffness, and then k_wall is not used."""
    factors = M.COMBOS[name]
    saved = M.K_WALL
    M.K_WALL = k_wall                        # model.wall_stiffness reads K_WALL when it is called
    try:
        mesh = M.build_mesh(M.MESH_BASE)
        nxn, nxc = mesh["nxn"], mesh["nxc"]
        act_n, act_c, slab_c = mesh["node_active"], mesh["active"], mesh["slab"]
        xs, ys = mesh["xs"], mesh["ys"]
        xn = np.meshgrid(xs, ys, indexing="ij")[0]
        # Ground area at each node from the slab cells and from the block cells (a quarter of each cell's area)
        a_slab = np.zeros(act_n.shape)
        a_block = np.zeros(act_n.shape)
        for i, j in np.argwhere(act_c):
            share = a_slab if slab_c[i, j] else a_block
            for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                share[a, b] += 0.25 * mesh["cell_area"][i, j]
        split = (act_n & (a_slab > 0) & (a_block > 0)) if disconnect else np.zeros(act_n.shape, dtype=bool)
        per_edge = edges if isinstance(edges, dict) else {e: k_wall for e in edges}
        wall = np.zeros((mesh["nxn"], mesh["nyn"]))
        for edge, k_edge in per_edge.items():
            M.K_WALL = k_edge                    # model.wall_stiffness reads K_WALL when it is called
            wall += M.wall_stiffness(mesh, (edge,))
        M.K_WALL = k_wall

        def tag_of(a: int, b: int, owner: str) -> int:
            """Tag of grid node (a, b) as seen by a cell of the given owner ('slab' or 'block')."""
            t = M.node_tag(a, b, nxn)
            return DUP_OFFSET + t if (split[a, b] and owner == "block") else t

        # One instance per grid node; a split junction node has a slab instance and a block instance
        insts = []
        for i, j in np.argwhere(act_n):
            t = M.node_tag(i, j, nxn)
            if split[i, j]:
                parts = [("slab", t, a_slab[i, j]), ("block", DUP_OFFSET + t, a_block[i, j])]
            else:
                parts = [("slab" if a_slab[i, j] > 0 else "block", t, a_slab[i, j] + a_block[i, j])]
            for owner, tag, area in parts:
                strip = owner == "slab" and DW_X0 - 1.0e-6 <= xn[i, j] <= DW_X1 + 1.0e-6
                nominal = area                       # the ground area this node would carry without the strip
                k_w = wall[i, j] if owner == "slab" else 0.0
                if strip:
                    k_w += KS_DW * nominal           # D-wall spring of the centre strip, as in solve()
                    area = 0.0                       # no ground spring under the strip
                if owner == "block" and not block_ground:
                    area *= BLOCK_GROUND_SHARE
                insts.append({"tag": tag, "i": i, "j": j, "x": xs[i], "y": ys[j], "owner": owner, "area": area,
                              "wall": k_w, "strip": strip, "nominal": nominal})

        M.init_model()
        M.define_sections()
        for d in insts:
            ops.uniaxialMaterial("Elastic", M.OFFSET_SPRING_MAT + d["tag"], float(M.KS * d["area"] + d["wall"]))
        for d in insts:
            ground = M.OFFSET_GROUND + d["tag"]
            ops.node(d["tag"], float(d["x"]), float(d["y"]), 0.0)
            ops.node(ground, float(d["x"]), float(d["y"]), 0.0)
            ops.fix(ground, 1, 1, 1, 1, 1, 1)
            ops.element("zeroLength", M.OFFSET_SPRING + d["tag"], d["tag"], ground, "-mat",
                        M.OFFSET_SPRING_MAT + d["tag"], "-dir", 3)
        i_w, i_e, j_s, _ = M.slab_edge_indices(mesh)
        ops.fix(M.node_tag(i_w, j_s, nxn), 1, 1, 0, 0, 0, 0)     # the two in-plane pins of model.py
        ops.fix(M.node_tag(i_e, j_s, nxn), 0, 1, 0, 0, 0, 0)
        if disconnect:
            i_b0 = int(np.argmin(np.abs(xs - M.CWT_X0)))
            i_b1 = int(np.argmin(np.abs(xs - M.CWT_X1)))
            j_b0 = int(np.argmin(np.abs(ys - M.CWT_Y0)))
            ops.fix(M.node_tag(i_b0, j_b0, nxn), 1, 1, 0, 0, 0, 0)   # the block's own in-plane pins
            ops.fix(M.node_tag(i_b1, j_b0, nxn), 0, 1, 0, 0, 0, 0)
        for i, j in np.argwhere(act_c):
            owner = "slab" if slab_c[i, j] else "block"
            corners = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
            ops.element("ASDShellQ4", M.element_tag(i, j, nxc), *[tag_of(a, b, owner) for a, b in corners], M.SEC_PAD)
        load = {}
        for pattern, fac in factors.items():
            cf = mesh["cell_force"][pattern] * fac
            for i, j in np.argwhere(act_c):
                owner = "slab" if slab_c[i, j] else "block"
                for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)):
                    t = tag_of(a, b, owner)
                    load[t] = load.get(t, 0.0) + 0.25 * cf[i, j]
        ops.timeSeries("Linear", M.TS_LOAD)
        ops.pattern("Plain", M.PAT_LOAD, M.TS_LOAD)
        for t, f in load.items():
            ops.load(t, 0.0, 0.0, float(f), 0.0, 0.0, 0.0)
        M.run_gravity(None)

        settle = np.full(act_n.shape, np.nan)
        soil_kpa = np.full(act_n.shape, np.nan)
        strip_mask = np.zeros(act_n.shape, dtype=bool)
        soil_N = wall_N = strip_N = block_soil_N = block_peak = reaction = 0.0
        ops.reactions()
        for d in insts:
            s = -ops.nodeDisp(d["tag"], 3)
            reaction += ops.nodeReaction(M.OFFSET_GROUND + d["tag"], 3)
            soil_N += M.KS * d["area"] * s
            if d["owner"] == "slab":
                settle[d["i"], d["j"]] = s
                soil_kpa[d["i"], d["j"]] = M.KS * s / kPa
                strip_mask[d["i"], d["j"]] = d["strip"]
                wall_N += d["wall"] * s
                if d["strip"]:
                    strip_N += KS_DW * d["nominal"] * s
            else:
                block_soil_N += M.KS * d["area"] * s
                block_peak = max(block_peak, M.KS * s / kPa)
        applied = -float(sum(fac * np.sum(mesh["cell_force"][p]) for p, fac in factors.items()))
        return {"name": name, "k_wall": k_wall, "mesh": mesh, "settle": settle,
                "soil_kpa": np.where(strip_mask, 0.0, soil_kpa), "strip": strip_mask,
                "soil_N": float(soil_N), "wall_N": float(wall_N), "strip_N": float(strip_N),
                "block_soil_N": float(block_soil_N), "block_peak_kPa": float(block_peak), "applied_N": applied,
                "reaction_N": float(reaction), "block_ground": block_ground, "disconnect": disconnect}
    finally:
        M.K_WALL = saved


# ── 5. POST-PROCESSING ───────────────────────────────────────────────────────
def soil_peak(res: dict) -> tuple:
    """Largest slab soil pressure (kPa) and its x and y (m)."""
    slab, xn, yn = slab_nodes(res["mesh"])
    soil = np.where(slab, res["soil_kpa"], np.nan)
    i, j = np.unravel_index(np.nanargmax(soil), soil.shape)
    return float(soil[i, j]), float(xn[i, j] / m), float(yn[i, j] / m)


def band_max(res: dict, band: str) -> float:
    """Largest slab soil pressure (kPa) in a band: 'E' (x >= 9 m), 'W' (x <= -9 m), 'N' and 'S' (the slab's north and south
    edge rows; the south row is where the counterweight block meets the slab), 'PA_W' and 'PA_E' (the PA patch's west and
    east end lines, x = PA_X0 and PA_X1, over the patch's y range) or 'OUTER' (|x| >= 6.5 m, the outer 3 m)."""
    slab, xn, yn = slab_nodes(res["mesh"])
    if band == "E":
        keep = xn >= EDGE_X - 1.0e-6
    elif band == "W":
        keep = xn <= -EDGE_X + 1.0e-6
    elif band == "N":
        keep = yn >= M.Y_MAX - 1.0
    elif band == "S":
        keep = yn <= M.Y_MIN + 1.0
    elif band in ("PA_W", "PA_E"):
        x_end = M.PA_X0 if band == "PA_W" else M.PA_X1
        keep = (np.abs(xn - x_end) <= 1.0) & (yn >= M.PA_Y0 - 1.0) & (yn <= M.PA_Y1 + 1.0)
    else:
        keep = np.abs(xn) >= SIDE_X_MIN - 1.0e-6
    return float(np.nanmax(np.where(slab & keep, res["soil_kpa"], np.nan)))


def equilibrium(res: dict) -> float:
    """Relative difference between the applied load and the soil plus D-wall forces (all supports)."""
    return abs(res["soil_N"] + res["wall_N"] - res["applied_N"]) / abs(res["applied_N"])


def wall_label(k_wall: float) -> str:
    """Edge D-wall stiffness as a power of ten, in kN/m per m, for labels."""
    return f"1e{int(round(np.log10(k_wall / (kN / m**2))))}"


def plot_maps(path: Path, results: dict, edges: tuple = EDGES) -> None:
    """Soil pressure (kPa, compression positive) of each case for each edge D-wall stiffness, with the centre strip, the edge
    D-walls (heavy lines on the chosen edges), the track patches, the counterweight block and the slab outlined. Rows: edge
    stiffness. Columns: cases."""
    fig, axes = plt.subplots(len(K_WALL_CASES), len(CASES), figsize=(17.0, 11.0), squeeze=False)
    levels = np.arange(0.0, 35.01, 2.5)
    mappable = None
    for r, k_wall in enumerate(K_WALL_CASES):
        for c, name in enumerate(CASES):
            ax = axes[r, c]
            res = results[(k_wall, name)]
            slab, xn, yn = slab_nodes(res["mesh"])
            z = np.ma.masked_invalid(np.where(slab, res["soil_kpa"], np.nan))
            mappable = ax.contourf(xn / m, yn / m, z, levels=levels, cmap="jet", extend="max")
            ax.add_patch(Rectangle((M.X_MIN / m, M.Y_MIN / m), M.LX / m, M.LY / m, fill=False, ec="black", lw=1.0))
            ax.add_patch(Rectangle((M.CWT_X0 / m, M.CWT_Y0 / m), (M.CWT_X1 - M.CWT_X0) / m, (M.CWT_Y1 - M.CWT_Y0) / m,
                                   fill=False, ec="black", lw=1.0))
            ax.add_patch(Rectangle((M.PA_X0 / m, M.PA_Y0 / m), (M.PA_X1 - M.PA_X0) / m, (M.PA_Y1 - M.PA_Y0) / m,
                                   fill=False, ec="red", lw=1.0))
            ax.add_patch(Rectangle((M.PB_X0 / m, M.PB_Y0 / m), (M.PB_X1 - M.PB_X0) / m, (M.PB_Y1 - M.PB_Y0) / m,
                                   fill=False, ec="orange", lw=1.0))
            for x in (DW_X0, DW_X1):
                ax.plot([x / m, x / m], [M.Y_MIN / m, M.Y_MAX / m], color="white", ls="--", lw=1.0)
            for edge in edges:
                if edge in ("E", "W"):
                    x = M.X_MAX if edge == "E" else M.X_MIN
                    ax.plot([x / m, x / m], [M.Y_MIN / m, M.Y_MAX / m], color="black", lw=3.0)
                else:
                    y = M.Y_MAX if edge == "N" else M.Y_MIN
                    ax.plot([M.X_MIN / m, M.X_MAX / m], [y / m, y / m], color="black", lw=3.0)
            peak, px, py = soil_peak(res)
            ax.set_title(f"{name}, walls {'+'.join(edges)} {wall_label(k_wall)} kN/m per m\n"
                         f"peak {peak:.1f} kPa at ({px:+.1f}, {py:+.1f}) m", fontsize=9)
            ax.set_xlim(M.X_MIN / m - 1.0, M.X_MAX / m + 1.0)
            ax.set_ylim(M.CWT_Y0 / m - 0.5, M.Y_MAX / m + 0.5)
            ax.set_xlabel("x (m)")
            ax.set_ylabel("y (m)")
            ax.set_aspect("equal")
    fig.colorbar(mappable, ax=axes.ravel().tolist(), label="soil pressure, compression (kPa)", shrink=0.8)
    fig.savefig(path, dpi=110)
    plt.close(fig)


# ── 6. MAIN ──────────────────────────────────────────────────────────────────
def run_suite(block_ground: bool, out_name: str) -> None:
    """Every edge stiffness and case, with the counterweight block treated one way. Writes the summary CSV, the node table
    and the contour figure to output_<name>/."""
    output_dir = Path(__file__).parent / out_name
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"counterweight block with ground springs: {block_ground}  ->  {out_name}", flush=True)
    results = {}
    head = ("edge_wall_kN_per_m_per_m,case,peak_kPa,peak_x_m,peak_y_m,east_edge_max_kPa,west_edge_max_kPa,"
            "south_edge_max_kPa,outer3m_max_kPa,SAFE_kPa,peak_over_SAFE,outer3m_over_SAFE,strip_support_kN,"
            "edge_wall_kN,block_soil_kN,soil_kN,applied_kN,equilibrium_rel")
    rows = [head]
    print(head, flush=True)
    for k_wall in K_WALL_CASES:
        for name in CASES:
            res = solve(name, k_wall, block_ground)
            results[(k_wall, name)] = res
            peak, px, py = soil_peak(res)
            outer = band_max(res, "OUTER")
            safe = M.SAFE_PEAK_SOIL[name]
            edge_N = res["wall_N"] - res["strip_N"]
            row = (f"{k_wall / (kN / m**2):.0f},{name},{peak:.2f},{px:+.2f},{py:+.2f},"
                   f"{band_max(res, 'E'):.2f},{band_max(res, 'W'):.2f},{band_max(res, 'S'):.2f},{outer:.2f},"
                   f"{safe:.1f},{peak / safe:.2f},{outer / safe:.2f},"
                   f"{res['strip_N'] / 1e3:.1f},{edge_N / 1e3:.1f},{res['block_soil_N'] / 1e3:.1f},"
                   f"{res['soil_N'] / 1e3:.1f},{res['applied_N'] / 1e3:.1f},{equilibrium(res):.1e}")
            rows.append(row)
            print(row, flush=True)
    (output_dir / "variant_summary.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    plot_maps(output_dir / "variant_soil_maps.png", results)
    # Soil pressure at every slab node, one column per edge stiffness and case (kPa, compression positive)
    mesh = results[(K_WALL_CASES[0], CASES[0])]["mesh"]
    slab, xn, yn = slab_nodes(mesh)
    cols = [f"soil_{wall_label(k)}_{name}_kPa" for k in K_WALL_CASES for name in CASES]
    lines = ["x_m,y_m," + ",".join(cols)]
    for i, j in np.argwhere(slab):
        vals = [f"{results[(k, name)]['soil_kpa'][i, j]:.3f}" for k in K_WALL_CASES for name in CASES]
        lines.append(f"{xn[i, j] / m:.3f},{yn[i, j] / m:.3f}," + ",".join(vals))
    (output_dir / "variant_soil_nodes.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"written to {output_dir}", flush=True)


def run_disconnected(out_name: str) -> None:
    """Every edge stiffness and case, with the counterweight block disconnected from the slab (its own ground springs).
    Writes the summary CSV and the contour figure to output_<name>/."""
    output_dir = Path(__file__).parent / out_name
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"counterweight block disconnected from the slab, with ground springs  ->  {out_name}", flush=True)
    head = ("edge_wall_kN_per_m_per_m,case,peak_kPa,peak_x_m,peak_y_m,east_edge_max_kPa,west_edge_max_kPa,"
            "south_edge_max_kPa,outer3m_max_kPa,SAFE_kPa,peak_over_SAFE,outer3m_over_SAFE,strip_support_kN,"
            "edge_wall_kN,block_soil_kN,block_peak_kPa,soil_kN,applied_kN,equilibrium_rel")
    rows = [head]
    print(head, flush=True)
    results = {}
    for k_wall in K_WALL_CASES:
        for name in CASES:
            res = assemble(name, k_wall, True, True)
            results[(k_wall, name)] = res
            peak, px, py = soil_peak(res)
            outer = band_max(res, "OUTER")
            safe = M.SAFE_PEAK_SOIL[name]
            edge_N = res["wall_N"] - res["strip_N"]
            row = (f"{k_wall / (kN / m**2):.0f},{name},{peak:.2f},{px:+.2f},{py:+.2f},"
                   f"{band_max(res, 'E'):.2f},{band_max(res, 'W'):.2f},{band_max(res, 'S'):.2f},{outer:.2f},"
                   f"{safe:.1f},{peak / safe:.2f},{outer / safe:.2f},"
                   f"{res['strip_N'] / 1e3:.1f},{edge_N / 1e3:.1f},{res['block_soil_N'] / 1e3:.1f},"
                   f"{res['block_peak_kPa']:.2f},{res['soil_N'] / 1e3:.1f},{res['applied_N'] / 1e3:.1f},"
                   f"{equilibrium(res):.1e}")
            rows.append(row)
            print(row, flush=True)
    (output_dir / "variant_summary.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    plot_maps(output_dir / "variant_soil_maps.png", results)
    print(f"written to {output_dir}", flush=True)


def run_wall_sides(out_name: str) -> None:
    """Edge D-walls on the East and West sides (the baseline of run_disconnected, rerun as a regression check) and on the
    North and South sides, at the three line stiffnesses and four cases, with the counterweight block disconnected from the
    slab. Writes one summary CSV (every edge, the PA end lines and the side-slab peak) and the contour figure of the North
    and South run to output_<name>/."""
    output_dir = Path(__file__).parent / out_name
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"edge D-walls on E+W and on N+S, counterweight block disconnected from the slab  ->  {out_name}", flush=True)
    head = ("walls,edge_wall_kN_per_m_per_m,case,peak_kPa,peak_x_m,peak_y_m,north_edge_max_kPa,south_edge_max_kPa,"
            "east_edge_max_kPa,west_edge_max_kPa,PA_west_end_max_kPa,PA_east_end_max_kPa,outer3m_max_kPa,SAFE_kPa,"
            "peak_over_SAFE,outer3m_over_SAFE,strip_support_kN,edge_wall_kN,block_soil_kN,block_peak_kPa,soil_kN,"
            "applied_kN,equilibrium_rel")
    rows = [head]
    print(head, flush=True)
    results = {}
    for edges in (("E", "W"), ("N", "S")):
        for k_wall in K_WALL_CASES:
            for name in CASES:
                res = assemble(name, k_wall, True, True, edges)
                results[(edges, k_wall, name)] = res
                peak, px, py = soil_peak(res)
                outer = band_max(res, "OUTER")
                safe = M.SAFE_PEAK_SOIL[name]
                edge_N = res["wall_N"] - res["strip_N"]
                row = (f"{'+'.join(edges)},{k_wall / (kN / m**2):.0f},{name},{peak:.2f},{px:+.2f},{py:+.2f},"
                       f"{band_max(res, 'N'):.2f},{band_max(res, 'S'):.2f},{band_max(res, 'E'):.2f},"
                       f"{band_max(res, 'W'):.2f},{band_max(res, 'PA_W'):.2f},{band_max(res, 'PA_E'):.2f},"
                       f"{outer:.2f},{safe:.1f},{peak / safe:.2f},{outer / safe:.2f},"
                       f"{res['strip_N'] / 1e3:.1f},{edge_N / 1e3:.1f},{res['block_soil_N'] / 1e3:.1f},"
                       f"{res['block_peak_kPa']:.2f},{res['soil_N'] / 1e3:.1f},{res['applied_N'] / 1e3:.1f},"
                       f"{equilibrium(res):.1e}")
                rows.append(row)
                print(row, flush=True)
    (output_dir / "variant_summary.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    north_south = {(k_wall, name): results[(("N", "S"), k_wall, name)] for k_wall in K_WALL_CASES for name in CASES}
    plot_maps(output_dir / "variant_soil_maps.png", north_south, edges=("N", "S"))
    print(f"written to {output_dir}", flush=True)


def draw_map(ax, res: dict, walls: dict, title: str):
    """One soil-pressure panel (kPa, compression positive) with the outlines of plot_maps. The D-walls are heavy black lines on
    the edges listed in walls ({edge: line stiffness}). Returns the filled contours, for the colour bar."""
    levels = np.arange(0.0, 35.01, 2.5)
    slab, xn, yn = slab_nodes(res["mesh"])
    z = np.ma.masked_invalid(np.where(slab, res["soil_kpa"], np.nan))
    mappable = ax.contourf(xn / m, yn / m, z, levels=levels, cmap="jet", extend="max")
    ax.add_patch(Rectangle((M.X_MIN / m, M.Y_MIN / m), M.LX / m, M.LY / m, fill=False, ec="black", lw=1.0))
    ax.add_patch(Rectangle((M.CWT_X0 / m, M.CWT_Y0 / m), (M.CWT_X1 - M.CWT_X0) / m, (M.CWT_Y1 - M.CWT_Y0) / m,
                           fill=False, ec="black", lw=1.0))
    ax.add_patch(Rectangle((M.PA_X0 / m, M.PA_Y0 / m), (M.PA_X1 - M.PA_X0) / m, (M.PA_Y1 - M.PA_Y0) / m,
                           fill=False, ec="red", lw=1.0))
    ax.add_patch(Rectangle((M.PB_X0 / m, M.PB_Y0 / m), (M.PB_X1 - M.PB_X0) / m, (M.PB_Y1 - M.PB_Y0) / m,
                           fill=False, ec="orange", lw=1.0))
    for x in (DW_X0, DW_X1):
        ax.plot([x / m, x / m], [M.Y_MIN / m, M.Y_MAX / m], color="white", ls="--", lw=1.0)
    for edge in walls:
        if edge in ("E", "W"):
            x = M.X_MAX if edge == "E" else M.X_MIN
            ax.plot([x / m, x / m], [M.Y_MIN / m, M.Y_MAX / m], color="black", lw=3.0)
        else:
            y = M.Y_MAX if edge == "N" else M.Y_MIN
            ax.plot([M.X_MIN / m, M.X_MAX / m], [y / m, y / m], color="black", lw=3.0)
    ax.set_title(title, fontsize=9)
    ax.set_xlim(M.X_MIN / m - 1.0, M.X_MAX / m + 1.0)
    ax.set_ylim(M.CWT_Y0 / m - 0.5, M.Y_MAX / m + 0.5)
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.set_aspect("equal")
    return mappable


def run_wall_asym(out_name: str) -> None:
    """Edge D-walls with their own line stiffness on each side, the counterweight block disconnected from the slab: north 1e6
    and south 1e5 kN/m per m (the test), next to three uniform baselines (E+W at 1e4, N+S at 1e5 and N+S at 1e6) that are
    rerun as a check. Writes one summary CSV and the contour figure (one row per wall set) to output_<name>/."""
    output_dir = Path(__file__).parent / out_name
    output_dir.mkdir(parents=True, exist_ok=True)
    print(f"edge D-walls with their own stiffness per side, block disconnected from the slab  ->  {out_name}", flush=True)
    kn = kN / m**2
    configs = (
        ("E+W 1e4", {"E": 1.0e4 * kn, "W": 1.0e4 * kn}),
        ("N+S 1e5", {"N": 1.0e5 * kn, "S": 1.0e5 * kn}),
        ("N+S 1e6", {"N": 1.0e6 * kn, "S": 1.0e6 * kn}),
        ("N1e6 S1e5", {"N": K_N_ASYM, "S": K_S_ASYM}),
    )
    head = ("walls,case,peak_kPa,peak_x_m,peak_y_m,north_edge_max_kPa,south_edge_max_kPa,east_edge_max_kPa,"
            "west_edge_max_kPa,PA_west_end_max_kPa,PA_east_end_max_kPa,outer3m_max_kPa,SAFE_kPa,peak_over_SAFE,"
            "outer3m_over_SAFE,strip_support_kN,edge_wall_kN,block_soil_kN,block_peak_kPa,soil_kN,applied_kN,"
            "equilibrium_rel")
    rows = [head]
    print(head, flush=True)
    results = {}
    for label, walls in configs:
        for name in CASES:
            res = assemble(name, 0.0, True, True, walls)      # the dict gives each edge its stiffness; k_wall is not used
            results[(label, name)] = res
            peak, px, py = soil_peak(res)
            outer = band_max(res, "OUTER")
            safe = M.SAFE_PEAK_SOIL[name]
            edge_N = res["wall_N"] - res["strip_N"]
            row = (f"{label},{name},{peak:.2f},{px:+.2f},{py:+.2f},"
                   f"{band_max(res, 'N'):.2f},{band_max(res, 'S'):.2f},{band_max(res, 'E'):.2f},"
                   f"{band_max(res, 'W'):.2f},{band_max(res, 'PA_W'):.2f},{band_max(res, 'PA_E'):.2f},"
                   f"{outer:.2f},{safe:.1f},{peak / safe:.2f},{outer / safe:.2f},"
                   f"{res['strip_N'] / 1e3:.1f},{edge_N / 1e3:.1f},{res['block_soil_N'] / 1e3:.1f},"
                   f"{res['block_peak_kPa']:.2f},{res['soil_N'] / 1e3:.1f},{res['applied_N'] / 1e3:.1f},"
                   f"{equilibrium(res):.1e}")
            rows.append(row)
            print(row, flush=True)
    (output_dir / "variant_summary.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    fig, axes = plt.subplots(len(configs), len(CASES), figsize=(17.0, 4.0 * len(configs)), squeeze=False)
    mappable = None
    for r, (label, walls) in enumerate(configs):
        for c, name in enumerate(CASES):
            res = results[(label, name)]
            peak, px, py = soil_peak(res)
            mappable = draw_map(axes[r, c], res, walls, f"{name}, walls {label} kN/m per m\n"
                                f"peak {peak:.1f} kPa at ({px:+.1f}, {py:+.1f}) m")
    fig.colorbar(mappable, ax=axes.ravel().tolist(), label="soil pressure, compression (kPa)", shrink=0.8)
    fig.savefig(output_dir / "variant_soil_maps.png", dpi=110)
    plt.close(fig)
    print(f"written to {output_dir}", flush=True)


def mirrored_live7() -> tuple:
    """Live-7 linear load on PA, p = a - b x (model.LIVE7_PA), mirrored about the PA centre x_c, so the heavy end moves from
    the west end to the east end: p'(x) = p(2 x_c - x) = (a - 2 b x_c) + b x. PA is symmetric about x_c, so the total load
    on PA is unchanged."""
    a, b = M.LIVE7_PA
    x_c = 0.5 * (M.PA_X0 + M.PA_X1)
    return (a - 2.0 * b * x_c, -b)


def run_live7_mirror(out_name: str) -> None:
    """SLS-7 with the Live-7 load on PA as modelled and mirrored about the PA centre, with the counterweight block
    disconnected from the slab (its own ground springs), at the three edge stiffnesses. The block's own load does not
    change. Writes the summary CSV and a contour figure to output_<name>/."""
    output_dir = Path(__file__).parent / out_name
    output_dir.mkdir(parents=True, exist_ok=True)
    as_modelled = M.LIVE7_PA
    mirror = mirrored_live7()
    head = ("live7_on_PA,edge_wall_kN_per_m_per_m,peak_kPa,peak_x_m,peak_y_m,east_edge_max_kPa,west_edge_max_kPa,"
            "south_edge_max_kPa,outer3m_max_kPa,SAFE_SLS7_max_kPa,east_over_SAFE,block_soil_kN,applied_kN,equilibrium_rel")
    rows = [head]
    print(head, flush=True)
    results = {}
    try:
        for label, live7 in (("as modelled", as_modelled), ("mirrored", mirror)):
            M.LIVE7_PA = live7
            for k_wall in K_WALL_CASES:
                res = assemble("SLS-7", k_wall, True, True)
                results[(label, k_wall)] = res
                peak, px, py = soil_peak(res)
                safe = M.SAFE_PEAK_SOIL["SLS-7"]
                east = band_max(res, "E")
                row = (f"{label},{k_wall / (kN / m**2):.0f},{peak:.2f},{px:+.2f},{py:+.2f},{east:.2f},"
                       f"{band_max(res, 'W'):.2f},{band_max(res, 'S'):.2f},{band_max(res, 'OUTER'):.2f},"
                       f"{safe:.1f},{east / safe:.2f},{res['block_soil_N'] / 1e3:.1f},{res['applied_N'] / 1e3:.1f},"
                       f"{equilibrium(res):.1e}")
                rows.append(row)
                print(row, flush=True)
    finally:
        M.LIVE7_PA = as_modelled                      # restore the model's own Live-7 load
    (output_dir / "variant_summary.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    fig, axes = plt.subplots(2, len(K_WALL_CASES), figsize=(16.0, 8.0), squeeze=False)
    levels = np.arange(0.0, 35.01, 2.5)
    mappable = None
    for r, label in enumerate(("as modelled", "mirrored")):
        for c, k_wall in enumerate(K_WALL_CASES):
            ax = axes[r, c]
            res = results[(label, k_wall)]
            slab, xn, yn = slab_nodes(res["mesh"])
            z = np.ma.masked_invalid(np.where(slab, res["soil_kpa"], np.nan))
            mappable = ax.contourf(xn / m, yn / m, z, levels=levels, cmap="jet", extend="max")
            ax.add_patch(Rectangle((M.X_MIN / m, M.Y_MIN / m), M.LX / m, M.LY / m, fill=False, ec="black", lw=1.0))
            ax.add_patch(Rectangle((M.CWT_X0 / m, M.CWT_Y0 / m), (M.CWT_X1 - M.CWT_X0) / m, (M.CWT_Y1 - M.CWT_Y0) / m,
                                   fill=False, ec="black", lw=1.0))
            ax.add_patch(Rectangle((M.PA_X0 / m, M.PA_Y0 / m), (M.PA_X1 - M.PA_X0) / m, (M.PA_Y1 - M.PA_Y0) / m,
                                   fill=False, ec="red", lw=1.0))
            ax.add_patch(Rectangle((M.PB_X0 / m, M.PB_Y0 / m), (M.PB_X1 - M.PB_X0) / m, (M.PB_Y1 - M.PB_Y0) / m,
                                   fill=False, ec="orange", lw=1.0))
            for x in (DW_X0, DW_X1):
                ax.plot([x / m, x / m], [M.Y_MIN / m, M.Y_MAX / m], color="white", ls="--", lw=1.0)
            for x in (M.X_MIN, M.X_MAX):
                ax.plot([x / m, x / m], [M.Y_MIN / m, M.Y_MAX / m], color="black", lw=3.0)
            peak, px, py = soil_peak(res)
            ax.set_title(f"SLS-7, Live-7 {label}, edge walls {wall_label(k_wall)} kN/m per m\n"
                         f"peak {peak:.1f} kPa at ({px:+.1f}, {py:+.1f}) m; east {band_max(res, 'E'):.1f}, "
                         f"west {band_max(res, 'W'):.1f}", fontsize=9)
            ax.set_xlim(M.X_MIN / m - 1.0, M.X_MAX / m + 1.0)
            ax.set_ylim(M.CWT_Y0 / m - 0.5, M.Y_MAX / m + 0.5)
            ax.set_xlabel("x (m)")
            ax.set_ylabel("y (m)")
            ax.set_aspect("equal")
    fig.colorbar(mappable, ax=axes.ravel().tolist(), label="soil pressure, compression (kPa)", shrink=0.8)
    fig.savefig(output_dir / "variant_soil_maps.png", dpi=110)
    plt.close(fig)
    print(f"written to {output_dir}", flush=True)


if __name__ == "__main__":
    run_live7_mirror(OUT_NAME_LIVE7_MIRROR)  # SLS-7 with the Live-7 load on PA mirrored (block disconnected)
    run_disconnected(OUT_NAME_DISCONNECTED)  # block disconnected from the slab, with its ground springs
    run_wall_sides(OUT_NAME_WALL_SIDES)      # edge D-walls on N and S (E and W rerun as a check), block disconnected
    run_wall_asym(OUT_NAME_ASYM)             # north D-wall 1e6 and south 1e5 (baselines rerun), block disconnected
    run_suite(True, OUT_NAME)                # block with its ground springs, as before (regression check)
    run_suite(False, OUT_NAME_NOBLOCK)       # block without ground springs
