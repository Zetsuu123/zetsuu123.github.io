#!/usr/bin/env python3
"""Parametric 3D model of the Suzuki Swift 2005-2010 (mk2) genuine roof spoiler.

Genuine part: 990E0-62J85-000, "REAR UPPER SPOILER", moulded by Polytec Holden
in polyurethane, supplied primed for 3- and 5-door Swifts (model years 05-06 and
07-08 in Suzuki's accessory catalogue).

Suzuki publishes no drawing for this part, so the shape is reconstructed from
photographs of the genuine part and the sizes are estimates (see PARAMS).
Measure your car or a real part and change PARAMS, then run again:

    pip install numpy trimesh manifold3d
    python3 build_spoiler.py            # writes models/ next to this file
    python3 build_spoiler.py --pieces 6 # split into 6 printable parts instead

Axes (millimetres): X across the car (+X = right side seen from behind),
Y along the car (+Y = towards the rear), Z up. Z = 0 is the mounting surface at
the centre line; the mounting pads under the end pods sit on that surface.
"""

import argparse
import json
import math
import os

import numpy as np
import trimesh
import manifold3d as m3d

PARAMS = {
    # Overall size
    "span": 1120.0,       # tip to tip, across the car
    "chord": 170.0,       # blade depth front-to-back at the centre
    "thickness": 0.13,    # blade thickness as a fraction of chord
    "te": 3.0,            # trailing-edge thickness (kept printable)
    # Blade attitude
    "lift": 24.0,         # blade underside above the mounting surface (clears the 3rd brake light)
    "angle": -5.0,        # blade angle in degrees (negative = rear edge lower)
    "kick": 6.0,          # upturn of the rear edge (small duck-tail)
    "bow": 36.0,          # plan-view curve: tips this far forward of the centre
    "droop": 38.0,        # tips this far below the centre (follows the roof crown)
    # End pods (the raised ends that carry the mounting pads)
    "pod_start": 0.70,    # where the pod begins, as a fraction of half-span
    "fillet": 0.07,       # width of the concave fillet into the pod (fraction of half-span)
    "pod_forward": 55.0,  # how far the pod reaches forward of the blade's front edge
    "pod_height": 56.0,   # pod crown height above the mounting surface
    "crease": 0.09,       # the pod/blade crease runs outward by this much from front to rear
    "tip": 105.0,         # length of the rounded tip
    # Mounting features under each pod
    "peg_d": 8.0, "peg_len": 9.0,    # locating peg
    "hole_d": 6.0, "hole_depth": 14.0,  # blind hole for an M6 stud/rivnut or self-tapper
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
        y_te = y_le_blade + c0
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

    def ring(self, t):
        """Closed cross-section loop (y, z) at station t, with tip rounding."""
        n = STATIONS_XI
        xi = 0.5 * (1 - np.cos(np.linspace(0, math.pi, n)))  # cluster at LE and TE
        y, top, bot = self.section(t, xi)
        # loop: top from TE to LE, then bottom from just behind LE to TE
        ys = np.concatenate([y[::-1], y[1:]])
        zs = np.concatenate([top[::-1], bot[1:]])

        p = self.p
        t_tip = 1 - p["tip"] / self.H
        if t > t_tip:
            tau = min((t - t_tip) / (1 - t_tip), 1.0)
            f = math.sqrt(max(1 - tau**2, 0.0))
            xi_c = 0.18
            yc = np.interp(xi_c, xi, y)
            zc = 0.5 * (np.interp(xi_c, xi, top) + np.interp(xi_c, xi, bot))
            ys = yc + (ys - yc) * f
            zs = zc + (zs - zc) * f**0.55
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
        for kind, t, xi in (("peg", 0.80, 0.30), ("hole", 0.87, 0.36)):
            y, top, bot = sp.section(t, np.array([xi]))
            x = sgn * t * sp.H
            z_pad = bot[0] + sp.drop(t)
            if kind == "peg":
                cyl = cylinder(p["peg_d"], p["peg_len"] + 2).translate((x, y[0], z_pad - p["peg_len"]))
                body = body + cyl
            else:
                cyl = cylinder(p["hole_d"], p["hole_depth"] + 1).translate((x, y[0], z_pad - 1))
                body = body - cyl
            info.append({"kind": kind, "x": round(x, 1), "y": round(float(y[0]), 1), "z": round(float(z_pad), 1)})
    return body, info


def split_for_print(sp, body, pieces):
    """Cut along X into equal pieces, with two dowel holes across each joint."""
    p = sp.p
    cuts = [-sp.H + sp.p["span"] * k / pieces for k in range(1, pieces)]
    for xc in cuts:
        t = abs(xc) / sp.H
        for xi in (0.28, 0.58):
            y, top, bot = sp.section(t, np.array([xi]))
            zc = 0.5 * (top[0] + bot[0]) + sp.drop(t)
            L = 2 * p["dowel_depth"]
            d = cylinder(p["dowel_d"], L, axis="x").translate((xc - L / 2, y[0], zc))
            body = body - d
    parts = []
    lo = -sp.H - 1
    for xc in cuts + [sp.H + 1]:
        piece = body.trim_by_plane((1, 0, 0), lo).trim_by_plane((-1, 0, 0), -xc)
        parts.append(piece)
        lo = xc
    return parts, cuts


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "models"))
    ap.add_argument("--pieces", type=int, default=5, help="number of printable parts (0 = no split)")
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
    report = {
        "part": "990E0-62J85-000",
        "params": p,
        "size_mm": {"width_x": round(ext[0], 1), "depth_y": round(ext[1], 1), "height_z": round(ext[2], 1)},
        "volume_cm3": round(full.volume / 1000, 1),
        "triangles": int(len(full.faces)),
        "mounts": mounts,
    }

    if args.pieces and args.pieces > 1:
        pdir = os.path.join(args.out, "print")
        os.makedirs(pdir, exist_ok=True)
        for f in os.listdir(pdir):
            if f.endswith(".stl"):
                os.remove(os.path.join(pdir, f))
        parts, cuts = split_for_print(sp, body, args.pieces)
        report["print"] = {"cuts_x": [round(c, 1) for c in cuts], "parts": []}
        for i, part in enumerate(parts, 1):
            tm = to_trimesh(part)
            assert tm.is_watertight
            name = f"part-{i}-of-{len(parts)}.stl"
            tm.export(os.path.join(pdir, name))
            e = tm.bounds[1] - tm.bounds[0]
            report["print"]["parts"].append({"file": name, "size_mm": [round(v, 1) for v in e],
                                             "volume_cm3": round(tm.volume / 1000, 1)})

    with open(os.path.join(args.out, "report.json"), "w") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps({k: v for k, v in report.items() if k != "params"}, indent=2))


if __name__ == "__main__":
    main()
