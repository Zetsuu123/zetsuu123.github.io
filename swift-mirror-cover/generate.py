#!/usr/bin/env python3
"""Parametric model of the door-mirror cover (cap) of a Suzuki Swift 2005-2010.

The shape is reconstructed from photos of an original cap, not from factory
drawings, so check the PARAMETERS below against your own part with a ruler or
calipers before printing, then run this script again:

    pip install numpy scipy shapely triangle manifold3d trimesh
    python3 generate.py

It writes models/swift-mirror-cover-left.stl and -right.stl (plus .3mf files).
The left one is the cap in the photos: the driver's side on a left-hand-drive car.

Coordinate frame of the part (millimetres):
  X  across the cap: 0 at the long straight edge (bottom of the mirror, where
     the notch for the mirror arm is), increasing towards the curved top edge.
  Y  along the cap: 0 at the outer end of the mirror, increasing towards the
     door (inner end).
  Z  depth: from the opening (rim) towards the painted outer surface.
Looking into the opening along +Z you see the cap exactly as in the photo of
its inside (straight edge on the left, notch low on the left).
"""
from pathlib import Path

import numpy as np
import shapely
import triangle
import trimesh
from manifold3d import Manifold, Mesh, OpType
from scipy import ndimage
from scipy.interpolate import RegularGridInterpolator
from shapely.geometry import LineString, Point, Polygon

# --------------------------------------------------------------------------
# PARAMETERS: measure your cap and adjust these
# --------------------------------------------------------------------------
LENGTH = 205.0        # mm, outer end to inner end (Y), straight across the opening
WIDTH = 142.0         # mm, straight edge to the widest point of the curved edge (X)
WALL = 2.4            # mm, shell thickness
DEPTH = 36.0          # mm, height of the dome above the rim where it is deepest
TIP_DEPTH = 0.75      # fraction of DEPTH left at the outer end of the mirror
DOOR_DEPTH = 0.85     # fraction of DEPTH left at the door end
BEND = 16.0           # mm, how far the middle of the rim curves up from its ends
NOTCH_LIFT = 14.0     # mm, how much lower the side wall is cut past the arm notch
BEND_CENTER = 0.55    # where along Y (0..1) the rim curve is highest
EDGE_ROUND = 20.0     # mm, radius of the round-over from the rim into the face
EDGE_SHARE = 0.65     # 0..1, how much of the depth comes from that round-over
LIP_HEIGHT = 1.5      # mm, small overlap lip on the outside of the rim (0 = none)
LIP_WIDTH = 1.1       # mm
BOSS_OD = 8.5         # mm, screw/pin bosses
BOSS_ID = 3.6         # mm, hole in the bosses (3.6 suits a 4.2 mm self-tapping screw)
BOSS_LENGTH = 13.0    # mm, how far the bosses stand out from the inside surface
CLIP_LENGTH = 12.0    # mm, how far the snap clips stand out from the inside surface

# Outline traced from the inside photo (pixels of a 750 x 1000 image),
# clockwise from the top-left corner. Converted to mm below.
OUTLINE_PX = [
    (240, 165), (270, 155), (330, 150), (420, 152), (480, 166), (530, 188),
    (565, 214), (590, 248), (603, 290), (612, 335), (625, 420), (636, 500),
    (643, 560), (644, 615), (638, 670), (624, 712), (602, 742), (565, 764),
    (505, 784), (430, 798), (340, 805), (262, 806), (253, 800), (251, 740),
    (249, 680), (247, 642), (240, 628), (222, 613), (200, 602), (191, 592),
    (192, 540), (197, 480), (203, 410), (208, 340), (212, 280), (216, 215),
    (225, 185),
]
PX_X0, PX_X1, PX_Y0, PX_Y1 = 189.0, 644.0, 150.0, 806.0
SCALE_X = WIDTH / (PX_X1 - PX_X0)
SCALE_Y = LENGTH / (PX_Y1 - PX_Y0)


def px(x, y):
    return ((x - PX_X0) * SCALE_X, (y - PX_Y0) * SCALE_Y)


# Inside features, positions in the same photo pixels.
BOSSES = [(305, 278), (438, 307), (345, 743)]
# snap clips: (x, y, angle of the plate in degrees, 0 = plate runs along Y,
#              side the hook faces: +1 / -1)
CLIPS = [
    (382, 288, 90, +1),   # comb clip between the two upper bosses
    (258, 325, 0, -1),    # upper clip near the straight edge
    (497, 345, 0, +1),    # upper clip near the curved edge
    (222, 535, 0, -1),    # lower clip near the straight edge
    (512, 592, 0, +1),    # lower clip near the curved edge
]
BLADES = [(345, 437, 0), (456, 645, 0)]          # small locating blades
GUSSETS = [(585, 322), (606, 505), (612, 685), (535, 196), (300, 158),
           (220, 300), (213, 445), (480, 788), (300, 803)]  # ribs on the side wall
RIM_TABS = [(392, 799), (196, 520), (355, 152)]               # small tabs past the rim

OUT_DIR = Path(__file__).resolve().parent / "models"
FLOOR = -60.0     # bottom of the helper solids, below everything
TOP = 300.0


# --------------------------------------------------------------------------
# Shape functions
# --------------------------------------------------------------------------
def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def outline_polygon():
    poly = Polygon([px(x, y) for x, y in OUTLINE_PX])
    if not poly.is_valid:
        poly = poly.buffer(0)
    # round every corner a little (radius 4 mm) so offsets stay clean
    poly = poly.buffer(4.0, join_style="round").buffer(-8.0, join_style="round").buffer(4.0, join_style="round")
    poly = poly.simplify(0.05)
    return shapely.geometry.polygon.orient(poly, 1.0)  # counter-clockwise


POLY = outline_polygon()
MINX, MINY, MAXX, MAXY = POLY.bounds


def rim_z(y):
    """Height of the rim: the opening is not flat, it curves along the cap."""
    yc = BEND_CENTER * LENGTH
    half = max(yc, LENGTH - yc)
    return BEND * (1.0 - ((np.asarray(y) - yc) / half) ** 2)


def depth_at(y):
    y = np.asarray(y)
    rise = TIP_DEPTH + (1 - TIP_DEPTH) * smoothstep(0.0, 0.5 * LENGTH, y)
    fall = 1 - (1 - DOOR_DEPTH) * smoothstep(0.65 * LENGTH, LENGTH, y)
    return DEPTH * rise * fall


# The arm notch: between the notch step and the door end, the straight-edge
# wall is cut shorter (the rim sits higher there).
NOTCH_Y = px(0, 620)[1]          # where the outline steps in
NOTCH_X = px(250, 0)[0]          # straight edge of the door-end section


def rim_cut(x, y):
    """Height where the shell is cut off: the rim, raised in the notch corner."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    lift = smoothstep(NOTCH_Y - 4, NOTCH_Y + 6, y) * (1 - smoothstep(NOTCH_X + 4, NOTCH_X + 16, x))
    return rim_z(y) + NOTCH_LIFT * lift


# Smoothed distance fields over a fine grid (used away from the edge).
GRID = 0.25
_gx = np.arange(MINX - 10, MAXX + 10, GRID)
_gy = np.arange(MINY - 10, MAXY + 10, GRID)
_GX, _GY = np.meshgrid(_gx, _gy, indexing="ij")
_inside = shapely.contains_xy(POLY, _GX, _GY)
_sd = (ndimage.distance_transform_edt(_inside) - ndimage.distance_transform_edt(~_inside)) * GRID
_sd_soft = ndimage.gaussian_filter(_sd, 2.5 / GRID)
_interp_soft = RegularGridInterpolator((_gx, _gy), _sd_soft)


def _membrane(step=0.5):
    """Smooth dome over the outline: solve laplace(phi) = -1, phi = 0 on the edge."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    gx = np.arange(MINX - 2, MAXX + 2, step)
    gy = np.arange(MINY - 2, MAXY + 2, step)
    GX, GY = np.meshgrid(gx, gy, indexing="ij")
    inside = shapely.contains_xy(POLY, GX, GY)
    idx = -np.ones(inside.shape, int)
    idx[inside] = np.arange(inside.sum())
    rows, cols, vals = [], [], []
    ii, jj = np.nonzero(inside)
    k = idx[ii, jj]
    rows.append(k); cols.append(k); vals.append(np.full(len(k), 4.0))
    for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        n = idx[ii + di, jj + dj]
        ok = n >= 0
        rows.append(k[ok]); cols.append(n[ok]); vals.append(np.full(ok.sum(), -1.0))
    A = coo_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))),
                   shape=(len(ii), len(ii))).tocsr()
    phi = np.zeros(inside.shape)
    phi[inside] = spsolve(A, np.full(len(ii), step * step))
    phi /= phi.max()
    return RegularGridInterpolator((gx, gy), phi, bounds_error=False, fill_value=0.0)


_interp_crown = _membrane()


def outer_height(x, y):
    """Z of the painted outer surface above point (x, y) of the outline."""
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    pts = np.c_[x, y]
    exact = shapely.distance(POLY.exterior, shapely.points(pts))
    exact = np.where(shapely.contains_xy(POLY, x, y), exact, 0.0)
    soft = _interp_soft(pts)
    w = smoothstep(1.5, 8.0, exact)
    dist = (1 - w) * exact + w * np.maximum(soft, 0)
    u = np.clip(dist / EDGE_ROUND, 0, 1)
    roundover = np.sqrt(np.clip(2 * u - u * u, 0, 1))
    c = np.clip(_interp_crown(pts), 0, 1)
    crown = c * (2 - c) * smoothstep(0.0, 3.0, exact)  # fades to 0 right at the rim
    return rim_z(y) + depth_at(y) * (EDGE_SHARE * roundover + (1 - EDGE_SHARE) * crown)


# --------------------------------------------------------------------------
# Mesh helpers
# --------------------------------------------------------------------------
def resample(ring, step):
    line = LineString(ring.coords)
    n = max(int(np.ceil(line.length / step)), 8)
    pts = [line.interpolate(i / n, normalized=True).coords[0] for i in range(n)]
    return np.array(pts)


def triangulate(loops, holes=(), max_area=2.0, quality=True):
    """Constrained triangulation of nested loops (outer boundary first)."""
    verts, segs = [], []
    for loop in loops:
        start = len(verts)
        verts.extend(loop.tolist())
        n = len(loop)
        segs.extend([[start + i, start + (i + 1) % n] for i in range(n)])
    data = {"vertices": np.array(verts), "segments": np.array(segs)}
    if len(holes):
        data["holes"] = np.array(holes)
    opts = "pY" + ("q20" if quality else "") + f"a{max_area}"
    t = triangle.triangulate(data, opts)
    return t["vertices"], t["triangles"]


def to_manifold(vertices, faces):
    m = trimesh.Trimesh(vertices, faces, process=True)
    if m.volume < 0:
        m.invert()
    mf = Manifold(Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                       tri_verts=np.asarray(m.faces, np.uint32)))
    if mf.status().name != "NoError" or mf.is_empty():
        raise RuntimeError(f"bad solid: {mf.status()}")
    return mf


def boundary_loop_indices(faces):
    """Ordered vertex indices of the single boundary loop of a disc mesh."""
    edges = np.sort(np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    uniq, counts = np.unique(edges, axis=0, return_counts=True)
    bedges = uniq[counts == 1]
    nxt = {}
    for a, b in bedges:
        nxt.setdefault(a, []).append(b)
        nxt.setdefault(b, []).append(a)
    start = bedges[0][0]
    loop, prev, cur = [start], None, start
    while True:
        cands = [v for v in nxt[cur] if v != prev]
        nv = cands[0]
        if nv == start:
            break
        loop.append(nv)
        prev, cur = cur, nv
    return np.array(loop)


def solid_from_surface(top_xyz, faces, floor=FLOOR):
    """Close a height-field surface into a solid with vertical walls down to floor."""
    n = len(top_xyz)
    bottom = top_xyz.copy()
    bottom[:, 2] = floor
    verts = np.vstack([top_xyz, bottom])
    loop = boundary_loop_indices(faces)
    walls = []
    for i in range(len(loop)):
        a, b = loop[i], loop[(i + 1) % len(loop)]
        walls.append([a, b, b + n])
        walls.append([a, b + n, a + n])
    all_faces = np.vstack([faces, faces[:, ::-1] + n, np.array(walls)])
    m = trimesh.Trimesh(verts, all_faces, process=False)
    trimesh.repair.fix_winding(m)
    trimesh.repair.fix_normals(m)
    return to_manifold(m.vertices, m.faces)


def prism(poly, z_bottom, z_top, step=1.0, max_area=4.0):
    """Region `poly` (shapely) extruded between two height functions of (x, y)."""
    loops = [resample(poly.exterior, step)] + [resample(r, step) for r in poly.interiors]
    holes = [r.representative_point().coords[0] for r in
             (Polygon(i) for i in poly.interiors)]
    v2, f = triangulate(loops, holes, max_area=max_area)
    zt = z_top(v2[:, 0], v2[:, 1])
    zb = z_bottom(v2[:, 0], v2[:, 1])
    n = len(v2)
    verts = np.vstack([np.c_[v2, zt], np.c_[v2, zb]])
    faces = [f, f[:, ::-1] + n]
    edges = np.sort(np.vstack([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    uniq, counts = np.unique(edges, axis=0, return_counts=True)
    walls = []
    for a, b in uniq[counts == 1]:
        walls.append([a, b, b + n])
        walls.append([a, b + n, a + n])
    m = trimesh.Trimesh(verts, np.vstack(faces + [np.array(walls)]), process=True)
    trimesh.repair.fix_winding(m)
    trimesh.repair.fix_normals(m)
    return to_manifold(m.vertices, m.faces)


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def build_shell():
    # rings close to the edge give the steep round-over enough resolution
    offsets = [0.0, 0.06, 0.22, 0.5, 0.9, 1.4, 2.0, 2.8, 3.8, 5.0, 6.5, 8.3, 10.5,
               13.0, 16.0, 19.5, 24.0]
    loops = [resample(POLY.exterior, 0.9)]
    for d in offsets[1:]:
        g = POLY.buffer(-d, join_style="round")
        if g.geom_type != "Polygon":
            g = max(g.geoms, key=lambda p: p.area)
        loops.append(resample(g.exterior, 0.9 if d < 6 else 1.4))
    v2, faces = triangulate(loops, max_area=2.5)
    z = outer_height(v2[:, 0], v2[:, 1])
    on_edge = shapely.distance(POLY.exterior, shapely.points(v2)) < 1e-6
    z[on_edge] = rim_z(v2[on_edge, 1])
    top = np.c_[v2, z]
    outer = solid_from_surface(top, faces)

    # inner surface: the outer surface moved inwards by WALL along its normals
    surf = trimesh.Trimesh(top, faces, process=False)
    if surf.face_normals[:, 2].mean() < 0:
        faces = faces[:, ::-1]
        surf = trimesh.Trimesh(top, faces, process=False)
    normals = surf.vertex_normals.copy()
    # exact horizontal normals on the rim itself (the wall is vertical there)
    edge_idx = np.where(on_edge)[0]
    for i in edge_idx:
        p = Point(v2[i])
        q = POLY.exterior.interpolate(POLY.exterior.project(p) + 0.05)
        r = POLY.exterior.interpolate(POLY.exterior.project(p) - 0.05)
        tx, ty = q.x - r.x, q.y - r.y
        nn = np.array([ty, -tx, 0.0])  # outward for a counter-clockwise ring
        normals[i] = nn / np.linalg.norm(nn)
    inner_top = top - WALL * normals
    inner = solid_from_surface(inner_top, faces)

    big = Polygon([(MINX - 30, MINY - 30), (MAXX + 30, MINY - 30),
                   (MAXX + 30, MAXY + 30), (MINX - 30, MAXY + 30)])
    above_rim = prism(big, rim_cut, lambda x, y: np.full_like(x, TOP),
                      step=2.0, max_area=2.0)
    shell = (outer - inner) ^ above_rim

    if LIP_HEIGHT > 0:
        # inset 0.08 mm so its outer face does not lie exactly on the shell's wall
        ring = POLY.buffer(-0.08).difference(POLY.buffer(-LIP_WIDTH))
        # no lip in the notch corner, where the rim is cut higher
        corner = Polygon([(MINX - 5, NOTCH_Y - 6), (NOTCH_X + 20, NOTCH_Y - 6),
                          (NOTCH_X + 20, MAXY + 5), (MINX - 5, MAXY + 5)])
        ring = ring.difference(corner)
        pieces = [g for g in getattr(ring, "geoms", [ring]) if g.area > 1.0]
        for piece in pieces:
            shell = shell + prism(piece, lambda x, y: rim_z(y) - LIP_HEIGHT,
                                  lambda x, y: rim_z(y) + 0.5, step=0.9, max_area=1.0)
    return shell, outer, inner_top, faces


def inner_height_at(inner_mesh, x, y):
    """Z of the inside surface above (x, y) (barycentric lookup in its triangles)."""
    tri = inner_mesh.triangles
    a, b, c = tri[:, 0, :2], tri[:, 1, :2], tri[:, 2, :2]
    v0, v1, v2 = b - a, c - a, np.array([x, y]) - a
    den = v0[:, 0] * v1[:, 1] - v1[:, 0] * v0[:, 1]
    with np.errstate(divide="ignore", invalid="ignore"):
        l1 = (v2[:, 0] * v1[:, 1] - v1[:, 0] * v2[:, 1]) / den
        l2 = (v0[:, 0] * v2[:, 1] - v2[:, 0] * v0[:, 1]) / den
    hit = (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9) & (np.abs(den) > 1e-12)
    if not hit.any():
        return float(rim_z(y))
    i = np.where(hit)[0]
    z = tri[i, 0, 2] + l1[i] * (tri[i, 1, 2] - tri[i, 0, 2]) + l2[i] * (tri[i, 2, 2] - tri[i, 0, 2])
    return float(z.min())


def box(sx, sy, sz, cx, cy, z0, angle=0.0):
    """Box sx * sy * sz, bottom centre at (cx, cy, z0), turned by angle about Z."""
    b = Manifold.cube([sx, sy, sz], center=True).translate([0, 0, sz / 2])
    return b.rotate([0, 0, angle]).translate([cx, cy, z0])


def build_features(outer, inner_mesh):
    parts, holes = [], []
    # bosses
    for bx, by in BOSSES:
        x, y = px(bx, by)
        zi = inner_height_at(inner_mesh, x, y)
        z0 = max(zi - BOSS_LENGTH, rim_z(y) + 2.0)
        tube = Manifold.cylinder(TOP - z0, BOSS_OD / 2, BOSS_OD / 2, 48).translate([x, y, z0])
        rib1 = box(1.4, BOSS_OD + 6, TOP - z0 - 4, x, y, z0 + 4)
        rib2 = box(BOSS_OD + 6, 1.4, TOP - z0 - 4, x, y, z0 + 4)
        parts.append(tube + rib1 + rib2)
        holes.append(Manifold.cylinder(zi - 0.6 - (z0 - 1), BOSS_ID / 2, BOSS_ID / 2, 32)
                     .translate([x, y, z0 - 1]))
    # snap clips: a plate with two slots and a hook on the middle finger
    for cx_, cy_, ang, side in CLIPS:
        x, y = px(cx_, cy_)
        zi = inner_height_at(inner_mesh, x, y)
        z0 = max(zi - CLIP_LENGTH, rim_z(y) + 1.0)
        plate = box(2.0, 14.0, TOP - z0, x, y, z0, ang)
        a = np.radians(ang)
        ux, uy = -np.sin(a), np.cos(a)        # along the plate
        nx, ny = np.cos(a), np.sin(a)         # across the plate
        for s in (-2.6, 2.6):
            plate = plate - box(4.0, 1.2, 7.0, x + ux * s, y + uy * s, z0 - 1, ang)
        hook_x = x + nx * side * 1.6
        hook_y = y + ny * side * 1.6
        hook = box(1.4, 4.0, 2.2, hook_x, hook_y, z0 + 0.4, ang)
        parts.append(plate + hook)
    # small blades
    for bx, by, ang in BLADES:
        x, y = px(bx, by)
        zi = inner_height_at(inner_mesh, x, y)
        parts.append(box(1.5, 9.0, TOP, x, y, max(zi - 7.0, rim_z(y) + 1.0), ang))
    # triangular ribs on the side wall, pointing inwards
    for gx, gy in GUSSETS:
        x, y = px(gx, gy)
        p = Point(x, y)
        s = POLY.exterior.project(p)
        q0 = POLY.exterior.interpolate(s)
        qa = POLY.exterior.interpolate(s + 0.5)
        qb = POLY.exterior.interpolate(s - 0.5)
        tx, ty = qa.x - qb.x, qa.y - qb.y
        inward = np.array([-ty, tx]) / np.hypot(tx, ty)
        along = np.array([tx, ty]) / np.hypot(tx, ty)
        base = np.array([q0.x, q0.y]) + inward * 0.6   # starts inside the wall
        tri = Polygon([base + along * 1.6, base - along * 1.6,
                       base + inward * 9.0 - along * 0.5, base + inward * 9.0 + along * 0.5])
        rib = prism(tri, lambda xx, yy: rim_z(yy) + 1.2, lambda xx, yy: np.full_like(xx, TOP),
                    step=0.5, max_area=0.5)
        parts.append(rib)
    # small tabs that stand past the rim
    for tx_, ty_ in RIM_TABS:
        x, y = px(tx_, ty_)
        p = Point(x, y)
        s = POLY.exterior.project(p)
        q0 = POLY.exterior.interpolate(s)
        qa = POLY.exterior.interpolate(s + 0.5)
        qb = POLY.exterior.interpolate(s - 0.5)
        ang = np.degrees(np.arctan2(qa.y - qb.y, qa.x - qb.x)) - 90
        tx, ty = qa.x - qb.x, qa.y - qb.y
        inward = np.array([-ty, tx]) / np.hypot(tx, ty)
        c = np.array([q0.x, q0.y]) + inward * (WALL + 0.6)
        parts.append(box(1.4, 5.0, 12.0, c[0], c[1], rim_z(y) - 3.0, ang))
    feat = Manifold.batch_boolean(parts, OpType.Add) ^ outer
    return feat, Manifold.batch_boolean(holes, OpType.Add)


def main():
    OUT_DIR.mkdir(exist_ok=True)
    shell, outer, inner_top, faces = build_shell()
    inner_mesh = trimesh.Trimesh(inner_top, faces, process=False)
    feat, holes = build_features(outer, inner_mesh)
    part = (shell + feat) - holes
    # drop zero-volume slivers the booleans can leave behind
    part = Manifold.batch_boolean([b for b in part.decompose() if b.volume() > 1.0], OpType.Add)

    mesh = part.to_mesh()
    left = trimesh.Trimesh(np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts),
                           process=False)
    # stand it on its rim: lowest point at Z = 0, centred on X/Y
    left.apply_translation([-(left.bounds[0][0] + left.bounds[1][0]) / 2,
                            -(left.bounds[0][1] + left.bounds[1][1]) / 2,
                            -left.bounds[0][2]])
    right = left.copy()
    right.apply_transform(np.diag([-1, 1, 1, 1]))  # trimesh fixes the winding of a mirror

    for name, m in (("left", left), ("right", right)):
        assert m.is_watertight, f"{name} is not watertight"
        merged = trimesh.Trimesh(m.vertices, m.faces, process=True)  # as a slicer loads it
        assert merged.is_watertight and merged.body_count == 1, f"{name} breaks when merged"
        assert m.volume > 0, f"{name} is inside out"
        m.export(OUT_DIR / f"swift-mirror-cover-{name}.stl")
        m.export(OUT_DIR / f"swift-mirror-cover-{name}.3mf")
    ext = left.bounds[1] - left.bounds[0]
    print(f"triangles {len(left.faces)}  size {ext[0]:.1f} x {ext[1]:.1f} x {ext[2]:.1f} mm  "
          f"volume {left.volume / 1000:.1f} cm3  watertight {left.is_watertight}")


if __name__ == "__main__":
    main()
