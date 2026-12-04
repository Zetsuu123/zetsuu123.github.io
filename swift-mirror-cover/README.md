# Suzuki Swift 2005–2010 door-mirror cover

A 3D model of the painted cap on the door mirror of the 2005–2010 Suzuki Swift. It is meant for 3D printing.

![Preview](preview.png)

- `models/swift-mirror-cover-left.stl` / `.3mf`: the cap in the reference photos. That is the driver's side on a left-hand-drive car.
- `models/swift-mirror-cover-right.stl` / `.3mf`: the mirror image, for the other side.
- `index.html`: a 3D viewer for the model.
- `generate.py`: the parametric script that builds both files.

## How accurate it is

The model was rebuilt from photos of an original cap, not from factory drawings:

- The outline comes from a straight-on photo of the inside.
- The overall size comes from the screw bosses, which are about 8.5 mm across.
- The depth and the curve of the rim were judged from the side views.

Lying opening-down on a table, the model is 55 mm tall. Expect the size and the curves to be off by a few millimetres. The snap clips and bosses are placed where the photos show them, but their exact shape is a best guess.

Before printing a final part, measure your mirror and change the values at the top of `generate.py`:

| Parameter | What to measure | Current value |
| --- | --- | --- |
| `LENGTH` | Outer end to door end, straight across the opening | 205 mm |
| `WIDTH` | Straight (bottom) edge to the widest point of the curved edge | 142 mm |
| `DEPTH` | Height of the shell above the rim where it is deepest | 36 mm |
| `BEND` | How far the middle of the rim lifts off a flat table when the cap lies opening-down | 16 mm |
| `NOTCH_LIFT` | How much shorter the straight-edge wall is past the arm notch, towards the door | 14 mm |
| `WALL` | Shell thickness | 2.4 mm |
| `BOSS_OD`, `BOSS_ID` | Outside diameter and hole size of the round bosses | 8.5 mm, 3.6 mm |

Then rebuild both files:

```sh
pip install numpy scipy shapely triangle manifold3d trimesh
python3 generate.py
```

## Printing

- Use PETG or ASA. PLA softens in a car parked in the sun.
- Print it opening-down with tree supports. The rim curves upwards in the middle, so it needs support under it.
- Use 0.12–0.16 mm layers, 3–4 perimeters and 20 % infill.
- Print a quick test first, at low infill or as a thin slice, to check the fit on the mirror before you print the final part.
- Sand the outside, then prime and paint it. Use clear-coat to match the car.
