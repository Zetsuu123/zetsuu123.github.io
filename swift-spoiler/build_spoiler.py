#!/usr/bin/env python3
"""Parametric 3D model of the Suzuki Swift 2005-2010 (mk2) genuine roof spoiler.

Genuine part: 990E0-62J85-000, "REAR UPPER SPOILER", moulded by Polytec Holden
in polyurethane, supplied primed for 3- and 5-door Swifts (model years 05-06 and
07-08 in Suzuki's accessory catalogue).

Suzuki publishes no drawing for this part. Sizes come from the best evidence
found (sources in README.md):
  * length 1070 mm, depth 135 mm at the centre and 165 mm at the ends: a
    Japanese copy of this spoiler for the ZC11S/ZC21S Swift;
  * the plan-view proportions measured from a top-down photo of a genuine part
    agree with those figures to within about 3 %;
  * heights are estimates (no source gives them).
Measure your car or a real part and change PARAMS, then run again:

    pip install numpy trimesh manifold3d
    python3 build_spoiler.py                       # model + pieces for a Creality K1C
    python3 build_spoiler.py --bed 256x256x256      # pieces for another printer
    python3 build_spoiler.py --params my-car.json   # override PARAMS from JSON

Axes (millimetres): X across the car (+X = right side seen from behind),
Y along the car (+Y = towards the rear), Z up. Z = 0 is the mounting surface at
the centre line; the mounting pads under the end pods sit on that surface.
"""

import argparse
import json
import math
import os
import zipfile

import numpy as np
import trimesh
import manifold3d as m3d

PARAMS = {
    # Overall size
    "span": 1070.0,       # tip to tip, across the car
    "chord": 135.0,       # blade depth front-to-back at the centre
    "chord_taper": 0.05,  # blade gets this fraction shallower towards the pods
    "thickness": 0.13,    # blade thickness as a fraction of chord
    "te": 3.0,            # trailing-edge thickness (kept printable)
    # Blade attitude
    "lift": 22.0,         # blade underside above the mounting surface (clears the 3rd brake light)
    "angle": -5.0,        # blade angle in degrees (negative = rear edge lower)
    "kick": 5.0,          # upturn of the rear edge (small duck-tail)
    "bow": 15.0,          # plan-view curve of the front edge: tips this far forward of the centre
    "droop": 35.0,        # tips this far below the centre (follows the roof crown)
    # End pods (the raised ends that carry the mounting pads)
    "pod_start": 0.72,    # where the pod begins, as a fraction of half-span
    "fillet": 0.045,      # width of the concave fillet into the pod (fraction of half-span)
    "pod_forward": 34.0,  # how far the pod reaches forward of the blade's front edge
    "pod_height": 50.0,   # pod crown height above the mounting surface
    "crease": 0.08,       # the pod/blade crease runs outward by this much from front to rear
    "tip": 110.0,         # length of the rounded tip
    "tip_center": 0.45,   # where (front 0 .. rear 1) the rounded tip closes
    # Mounting features under each pod (positions: fraction of half-span, fraction of chord)
    "peg_d": 8.0, "peg_len": 9.0, "peg_at": [0.84, 0.30],         # locating peg
    "hole_d": 6.0, "hole_depth": 14.0, "hole_at": [0.90, 0.40],   # blind hole for an M6 rivnut/stud or self-tapper
    # Printing split
    "dowel_d": 4.2, "dowel_depth": 12.0,
}

STATIONS_XI = 72  # chordwise samples per surface


def smoothstep(e0, e1, x):
    u = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return u * u * (3 - 2 * u)


def naca_half(xi):
    """Half-thickness of a NACA 4-digit section of unit thickness (closed TE)."""
    return 5 * (0.2969 * np.sqrt(xi) - 0.1260 * xi - 0.3516 * xi**2
                + 0.2843 * xi**3 - 0.1036 * xi**4)


class Spoiler:
    def __init__(self, p):
        self.p = p
        self.H = p["span"] / 2
        # Pod forward extension e(t): a concave quarter-ellipse fillet, then a
        # light smoothing so the pod's front corner is rounded, not knife-sharp.
        tf = np.linspace(0, 1, 4001)
        u = np.clip((tf - p["pod_start"]) / p["fillet"], 0, 1)
        e = p["pod_forward"] * (1 - np.sqrt(1 - u**2))
        k = np.exp(-0.5 * (np.arange(-60, 61) / 14.0) ** 2)
        e = np.convolve(np.pad(e, 60, mode="edge"), k / k.sum(), mode="valid")
        self._tf, self._e = tf, e

    def ext(self, t):
        return np.interp(t, self._tf, self._e)

    # ---- the cross-section at span station t (0 = centre, 1 = tip) ----
    def section(self, t, xi):
        """Return (y, z_top, z_bot) arrays at chord fractions xi."""
        p = self.p
        c0 = p["chord"]
        y_le_blade = -p["bow"] * t**2
        e = self.ext(t)
        y_le = y_le_blade - e
        y_te = y_le_blade + c0 * (1 - p["chord_taper"] * t**2)
        c = y_te - y_le
        y = y_le + xi * c
        # Both profiles live on the local chord, so the fillet zone (where the
        # front edge moves forward) stretches them smoothly.

        # Blade: thin cambered section floating above the mounting surface.
        Tb = p["thickness"] * c0
        hb = Tb * naca_half(xi) + 0.5 * p["te"] * xi
        ab = 0.30
        slope = math.tan(math.radians(p["angle"]))
        mb = p["lift"] + (1 - ab) * Tb * 0.5 + xi * c * slope + p["kick"] * xi**4
        top_b, bot_b = mb + (1 + ab) * hb, mb - (1 - ab) * hb

        # Pod: thick rounded section whose underside is flattened into a pad.
        Tp = p["pod_height"] + 6.0
        ap = 0.15
        m_te = p["lift"] + (1 - ab) * Tb * 0.5 + c0 * slope + p["kick"]
        m0 = ((1 - ap) * Tp * 0.5 - 6.0 - 0.3 * m_te) / 0.7
        mp = m0 + (m_te - m0) * xi
        hp = Tp * naca_half(xi) + 0.5 * p["te"] * xi
        top_p = mp + (1 + ap) * hp
        bot_p = np.maximum(mp - (1 - ap) * hp, 0.0)

        # Blend blade -> pod. The crease runs outward from front to rear.
        t0 = p["pod_start"] + 0.45 * p["fillet"] + p["crease"] * xi
        w = smoothstep(t0 - 0.014, t0 + 0.014, t)
        top = top_b + (top_p - top_b) * w
        bot = bot_b + (bot_p - bot_b) * w
        return y, top, bot

    def tip_scale(self, t, y, top, bot):
        """Round the tips: shrink the section towards a point as t -> 1."""
        p = self.p
        t_tip = 1 - p["tip"] / self.H
        if t <= t_tip:
            return y, top, bot
        tau = min((t - t_tip) / (1 - t_tip), 1.0)
        f = math.sqrt(max(1 - tau**2, 0.0))
        yc, tc, bc = self.section(t, np.array([p["tip_center"]]))
        zc = 0.5 * (tc[0] + bc[0])
        g = f**0.55
        return yc[0] + (y - yc[0]) * f, zc + (top - zc) * g, zc + (bot - zc) * g

    def surface(self, t, xi):
        """(y, z_top, z_bot) of the finished shape: tips rounded, droop applied."""
        y, top, bot = self.tip_scale(t, *self.section(t, np.asarray(xi, float)))
        return y, top + self.drop(t), bot + self.drop(t)

    def ring(self, t):
        """Closed cross-section loop (y, z) at station t, with tip rounding."""
        n = STATIONS_XI
        xi = 0.5 * (1 - np.cos(np.linspace(0, math.pi, n)))  # cluster at LE and TE
        y, top, bot = self.tip_scale(t, *self.section(t, xi))
        # loop: top from TE to LE, then bottom from just behind LE to TE
        ys = np.concatenate([y[::-1], y[1:]])
        zs = np.concatenate([top[::-1], bot[1:]])
        return ys, zs

    def center_at(self, t):
        """Apex point the tip closes to."""
        ys, zs = self.ring(1 - 1e-9)
        return ys.mean(), zs.mean()

    def drop(self, t):
        return -self.p["droop"] * t**2

    # ---- mesh ----
    def stations(self):
        p = self.p
        t_tip = 1 - p["tip"] / self.H
        a = p["pod_start"]
        b = a + p["fillet"] + p["crease"] + 0.05
        ts = np.concatenate([
            np.linspace(0, a, 70),
            np.linspace(a, b, 90),
            np.linspace(b, t_tip, 30),
            t_tip + (1 - t_tip) * np.sin(np.linspace(0, math.pi / 2, 46))[:-1],
        ])
        return np.unique(np.round(ts, 6))

    def mesh(self):
        ts = self.stations()
        side_t = np.concatenate([-ts[::-1], ts[1:]])  # signed: -1 left tip .. +1 right tip
        rings = []
        for st in side_t:
            t = abs(st)
            ys, zs = self.ring(t)
            xs = np.full_like(ys, st * self.H)
            rings.append(np.column_stack([xs, ys, zs + self.drop(t)]))
        R = len(rings[0])
        V = np.vstack(rings)
        F = []
        for k in range(len(rings) - 1):
            a0, b0 = k * R, (k + 1) * R
            for i in range(R):
                j = (i + 1) % R
                F.append([a0 + i, b0 + i, b0 + j])
                F.append([a0 + i, b0 + j, a0 + j])
        # tip apexes
        ya, za = self.center_at(1.0)
        left = len(V)
        right = left + 1
        V = np.vstack([V, [[-self.H, ya, za + self.drop(1.0)], [self.H, ya, za + self.drop(1.0)]]])
        last = (len(rings) - 1) * R
        for i in range(R):
            j = (i + 1) % R
            F.append([left, i, j])
            F.append([right, last + j, last + i])
        m = trimesh.Trimesh(V, np.array(F), process=True)
        if m.volume < 0:
            m.invert()
        return m


def to_manifold(tm):
    return m3d.Manifold(m3d.Mesh(vert_properties=np.asarray(tm.vertices, np.float32),
                                 tri_verts=np.asarray(tm.faces, np.uint32)))


def to_trimesh(mf):
    me = mf.to_mesh()
    return trimesh.Trimesh(np.asarray(me.vert_properties)[:, :3], np.asarray(me.tri_verts), process=True)


def cylinder(d, h, axis="z", segments=48):
    c = m3d.Manifold.cylinder(h, d / 2, d / 2, segments)
    if axis == "x":
        c = c.rotate((0, 90, 0))
    return c


def mounting_features(sp, body):
    """Locating peg + blind fixing hole under each pod, sitting on the flat pad."""
    p = sp.p
    info = []
    for sgn in (-1, 1):
        for kind, (t, xi) in (("peg", p["peg_at"]), ("hole", p["hole_at"])):
            y, top, bot = sp.surface(t, [xi])
            x, y, z_pad = sgn * t * sp.H, float(y[0]), float(bot[0])
            if kind == "peg":
                body = body + cylinder(p["peg_d"], p["peg_len"] + 2).translate((x, y, z_pad - p["peg_len"]))
            else:
                body = body - cylinder(p["hole_d"], p["hole_depth"] + 1).translate((x, y, z_pad - 1))
            info.append({"kind": kind, "x": round(x, 1), "y": round(y, 1), "z": round(z_pad, 1)})
    return body, info


def overhang_area(tm, limit=45.0):
    """Area (mm^2) of downward faces steeper than `limit` degrees from vertical, off the bed."""
    n = tm.face_normals
    zc = tm.triangles_center[:, 2]
    bad = (n[:, 2] < -math.cos(math.radians(limit))) & (zc > tm.bounds[0][2] + 0.4)
    return float(tm.area_faces[bad].sum())


def stand_up(tm, low_face_down):
    """Turn a piece so the span (X) is vertical and one cut face sits on the bed."""
    m = tm.copy()
    ang = -math.pi / 2 if low_face_down else math.pi / 2
    m.apply_transform(trimesh.transformations.rotation_matrix(ang, [0, 1, 0]))
    m.apply_translation([0, 0, -m.bounds[0][2]])
    return m


def lay_flat_footprint(tm):
    """Spin about Z to the smallest footprint; centre on the origin with z from 0."""
    pts = tm.vertices[:, :2]
    best = None
    for a in np.radians(np.arange(0.0, 180.0, 1.0)):
        c, s = math.cos(a), math.sin(a)
        q = pts @ np.array([[c, s], [-s, c]])
        w, d = q.max(0) - q.min(0)
        if best is None or w * d < best[0]:
            best = (w * d, a)
    m = tm.copy()
    m.apply_transform(trimesh.transformations.rotation_matrix(best[1], [0, 0, 1]))
    lo, hi = m.bounds
    if hi[1] - lo[1] > hi[0] - lo[0]:  # long side along X
        m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 0, 1]))
        lo, hi = m.bounds
    m.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    return m


def orient_for_print(tm):
    """Stand the piece on whichever cut face leaves the least overhang."""
    options = []
    for low in (True, False):
        m = stand_up(tm, low)
        on_bed = m.area_faces[(m.triangles_center[:, 2] < 0.4) & (m.face_normals[:, 2] < -0.99)].sum()
        options.append((round(overhang_area(m), 0), -on_bed, low, m))
    options.sort(key=lambda o: (o[0], o[1]))
    oh, _, low, m = options[0]
    return lay_flat_footprint(m), oh, low


def piece(body, lo, hi):
    return body.trim_by_plane((1, 0, 0), lo).trim_by_plane((-1, 0, 0), -hi)


def plan_cuts(sp, body, bed, margin):
    """Cut the end pods off at their fullest section, then split the middle evenly.

    Standing on that fullest face, each end piece only narrows as it rises, and
    the neighbouring piece narrows from its pod face into the blade, so both
    print without supports.
    """
    H = sp.H
    max_len = bed[2] - margin
    best = None
    p = sp.p
    keep_clear = [(p["peg_at"][0] * H, p["peg_d"] / 2 + 8),                          # don't cut the peg
                  (p["hole_at"][0] * H, p["hole_d"] / 2 + p["dowel_depth"] + 4)]    # nor near the fixing hole
    for tc in np.arange(0.74, 0.92, 0.01):
        if (1 - tc) * H > max_len or any(abs(tc * H - x) < r for x, r in keep_clear):
            continue
        n_mid = math.ceil(2 * tc * H / max_len)
        step = 2 * tc * H / n_mid
        tip = to_trimesh(piece(body, tc * H, H + 1))
        nxt = to_trimesh(piece(body, tc * H - step, tc * H))
        oh = orient_for_print(tip)[1] + orient_for_print(nxt)[1]
        key = (n_mid, oh)
        if best is None or key < best[0]:
            best = (key, tc, n_mid)
    _, tc, n_mid = best
    step = 2 * tc * H / n_mid
    return [-tc * H + k * step for k in range(n_mid + 1)]


def add_dowel_holes(sp, body, cuts):
    p = sp.p
    L = 2 * p["dowel_depth"]
    for xc in cuts:
        t = abs(xc) / sp.H
        y, top, bot = sp.surface(t, [0.28, 0.58])
        for k in range(2):
            wall = (top[k] - bot[k]) / 2 - p["dowel_d"] / 2
            assert wall >= 3.0, f"dowel at x={xc:.0f} leaves only {wall:.1f} mm of wall"
            zc = 0.5 * (top[k] + bot[k])
            body = body - cylinder(p["dowel_d"], L, axis="x").translate((xc - L / 2, y[k], zc))
    return body


def dowel_pins(count, d=3.9, length=23.5):
    """Pins lying flat with a 0.4 mm flat underneath, in a grid."""
    pin = m3d.Manifold.cylinder(length, d / 2, d / 2, 32).rotate((0, 90, 0))
    pin = pin.trim_by_plane((0, 0, 1), -d / 2 + 0.4).translate((0, 0, d / 2 - 0.4))
    cols = 6
    parts = [pin.translate(((i % cols) * (length + 6), (i // cols) * (d + 6), 0)) for i in range(count)]
    m = to_trimesh(m3d.Manifold.batch_boolean(parts, m3d.OpType.Add))
    lo, hi = m.bounds
    m.apply_translation([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]])
    return m


CONTENT_TYPES = ('<?xml version="1.0" encoding="UTF-8"?>'
                 '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                 '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                 '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
                 '</Types>')
RELS = ('<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
        'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')


def write_3mf(path, items):
    """Minimal 3MF: one object per piece, placed on the plate (millimetres)."""
    objects, build = [], []
    for i, (name, m, (tx, ty)) in enumerate(items, 1):
        v = "".join(f'<vertex x="{x:.4f}" y="{y:.4f}" z="{z:.4f}"/>' for x, y, z in m.vertices)
        t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>' for a, b, c in m.faces)
        objects.append(f'<object id="{i}" name="{name}" type="model"><mesh><vertices>{v}</vertices>'
                       f'<triangles>{t}</triangles></mesh></object>')
        build.append(f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {tx:.3f} {ty:.3f} 0"/>')
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             f'<resources>{"".join(objects)}</resources><build>{"".join(build)}</build></model>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", RELS)
        z.writestr("3D/3dmodel.model", model)


def pack_plates(items, bed, edge=8.0, gap=14.0):
    """Shelf-pack footprints onto plates. items: (name, mesh). Returns [[(name, mesh, (x, y))]]."""
    W, D = bed[0] - 2 * edge, bed[1] - 2 * edge
    order = sorted(items, key=lambda it: -(it[1].bounds[1][0] - it[1].bounds[0][0]))
    plates = []
    for name, m in order:
        w, d = (m.bounds[1] - m.bounds[0])[:2]
        placed = False
        for pl in plates:
            for shelf in pl["shelves"]:
                if shelf["x"] + w <= W and d <= shelf["h"]:
                    pl["items"].append((name, m, (edge + shelf["x"] + w / 2, edge + shelf["y"] + d / 2)))
                    shelf["x"] += w + gap
                    placed = True
                    break
            if not placed and pl["y"] + d <= D:
                pl["shelves"].append({"x": w + gap, "y": pl["y"], "h": d})
                pl["items"].append((name, m, (edge + w / 2, edge + pl["y"] + d / 2)))
                pl["y"] += d + gap
                placed = True
            if placed:
                break
        if not placed:
            plates.append({"y": d + gap, "shelves": [{"x": w + gap, "y": 0.0, "h": d}],
                           "items": [(name, m, (edge + w / 2, edge + d / 2))]})
    return [pl["items"] for pl in plates]


def make_print_set(sp, body, bed, margin, outdir, printer):
    cuts = plan_cuts(sp, body, bed, margin)
    drilled = add_dowel_holes(sp, body, cuts)
    bounds = [-sp.H - 1] + cuts + [sp.H + 1]
    n = len(bounds) - 1
    os.makedirs(outdir, exist_ok=True)
    for f in os.listdir(outdir):
        if f.endswith((".stl", ".3mf")):
            os.remove(os.path.join(outdir, f))
    pieces, info = [], []
    for i in range(n):
        tm = to_trimesh(piece(drilled, bounds[i], bounds[i + 1]))
        assert tm.is_watertight and len(tm.split(only_watertight=False)) == 1
        m, oh, low = orient_for_print(tm)
        ext = m.bounds[1] - m.bounds[0]
        assert ext[0] <= bed[0] - 2 * margin and ext[1] <= bed[1] - 2 * margin and ext[2] <= bed[2] - margin, \
            f"piece {i + 1} ({ext.round(1)}) does not fit {bed}"
        name = f"piece-{i + 1}-of-{n}"
        m.export(os.path.join(outdir, name + ".stl"))
        pieces.append((name, m))
        x0, x1 = max(bounds[i], -sp.H), min(bounds[i + 1], sp.H)
        side = "left" if x1 <= 0 else "right"
        info.append({"file": name + ".stl", "from_x": round(x0, 1), "to_x": round(x1, 1),
                     "print_height_mm": round(ext[2], 1), "footprint_mm": [round(ext[0], 1), round(ext[1], 1)],
                     "stands_on": "the face nearer the centre" if (low == (side == "right")) else "the face nearer the tip",
                     "overhang_mm2": oh, "volume_cm3": round(m.volume / 1000, 1)})
    pins = dowel_pins(2 * len(cuts) + 2)
    pins.export(os.path.join(outdir, f"dowel-pins-x{2 * len(cuts) + 2}.stl"))
    plates = pack_plates(pieces, bed)
    plate_info = []
    for k, items in enumerate(plates, 1):
        fname = f"plate-{k}-of-{len(plates)}.3mf"
        write_3mf(os.path.join(outdir, fname), items)
        plate_info.append({"file": fname, "pieces": [nm for nm, _, _ in items]})
    return {"printer": printer, "bed_mm": list(bed), "margin_mm": margin,
            "cuts_x": [round(c, 1) for c in cuts], "pieces": info, "plates": plate_info,
            "dowels": {"hole_d": sp.p["dowel_d"], "depth_each_side": sp.p["dowel_depth"],
                       "count": 2 * len(cuts), "pin_file": f"dowel-pins-x{2 * len(cuts) + 2}.stl"}}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "models"))
    ap.add_argument("--bed", default="220x220x250", help="printer volume WxDxH in mm (default: Creality K1C)")
    ap.add_argument("--printer", default="Creality K1C", help="printer name for the report")
    ap.add_argument("--margin", type=float, default=5.0, help="clearance kept from the bed edges and top")
    ap.add_argument("--no-print", action="store_true", help="skip the printable pieces")
    ap.add_argument("--params", help="JSON file overriding PARAMS")
    args = ap.parse_args()

    p = dict(PARAMS)
    if args.params:
        with open(args.params) as fh:
            p.update(json.load(fh))
    sp = Spoiler(p)
    shell = sp.mesh()
    assert shell.is_watertight, "body mesh is not watertight"

    body = to_manifold(shell)
    body, mounts = mounting_features(sp, body)
    full = to_trimesh(body)
    assert full.is_watertight

    os.makedirs(args.out, exist_ok=True)
    stem = os.path.join(args.out, "swift-mk2-roof-spoiler-990E0-62J85")
    full.export(stem + ".stl")
    # glTF is Y-up with the front facing +Z: rotate so it opens upright in
    # Blender, web viewers and AR apps (car's front, -Y here, becomes +Z).
    gl = full.copy()
    gl.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
    gl.export(stem + ".glb")

    ext = full.bounds[1] - full.bounds[0]
    _, top_c, bot_c = sp.surface(0.0, [0.3])
    report = {
        "part": "990E0-62J85-000",
        "params": p,
        "size_mm": {"width_x": round(ext[0], 1), "depth_y": round(ext[1], 1), "height_z": round(ext[2], 1)},
        "depth_centre_mm": round(p["chord"], 1),
        "depth_ends_mm": round(p["chord"] * (1 - p["chord_taper"] * 0.8**2) + p["pod_forward"], 1),
        "volume_cm3": round(full.volume / 1000, 1),
        "triangles": int(len(full.faces)),
        "mounts": mounts,
    }
    if not args.no_print:
        bed = tuple(float(v) for v in args.bed.lower().split("x"))
        report["print"] = make_print_set(sp, body, bed, args.margin, os.path.join(args.out, "print"), args.printer)

    with open(os.path.join(args.out, "report.json"), "w") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "params"}, indent=2))


if __name__ == "__main__":
    main()
