# Suzuki Swift mk2 roof spoiler, 3D model

A 3D model of the genuine Suzuki roof spoiler for the 2005–2010 Swift (mk2), reconstructed from photos of the real part.

**Viewer:** [zetsuu123.github.io/swift-spoiler](https://zetsuu123.github.io/swift-spoiler/)

## The genuine part

| | |
|---|---|
| Part number | **990E0-62J85-000** |
| Name moulded on the part | "Rear upper spoiler" |
| Maker | Polytec Holden, polyurethane (their number 00232197) |
| Fits | Swift mk2 hatchback, 3- and 5-door, 2005–2010 (Suzuki catalogue: model years 05–06 and 07–08) |
| Supplied | Primed, to paint in body colour |
| Fixing | Bonded; a UK dealer specifies adhesive 990E0-62J00-GLU. Each end pod has a flat pad with a locating peg and a fixing hole |

A UK dealer also lists a primed rear upper spoiler for the same cars as 9904A-00316-000. It isn't confirmed whether that number replaced 990E0-62J85-000.

## Files

| File | What it is |
|---|---|
| `models/swift-mk2-roof-spoiler-990E0-62J85.stl` | Whole spoiler, for slicers and CAD (Z up, +Y towards the rear of the car, millimetres) |
| `models/swift-mk2-roof-spoiler-990E0-62J85.glb` | Whole spoiler, for Blender, the web and AR (glTF Y up) |
| `models/print/part-N-of-5.stl` | The spoiler cut into 5 pieces that each fit a 256 mm bed, with Ø4.2 mm dowel holes at every joint |
| `models/report.json` | Sizes, mounting points and print pieces for the current build |
| `build_spoiler.py` | The generator: every size is a parameter |

## Sizes are estimates

Suzuki publishes no drawing of this part. The shape follows photos of the genuine part. The sizes were scaled from those photos and from a 118 cm aftermarket copy of this design:

- 1120 mm tip to tip
- 250 mm front to back
- 76 mm tall, including a 38 mm roof crown

Measure your car, edit `PARAMS` at the top of the script, and rebuild:

```sh
pip install numpy trimesh manifold3d
python3 build_spoiler.py              # rebuild everything in models/
python3 build_spoiler.py --pieces 6   # split into 6 print pieces instead
python3 build_spoiler.py --params my-car.json   # override PARAMS from a JSON file
```

To fit it to a car, print in ASA or ABS: PLA softens on a hot roof. Join the pieces with 4 mm dowels and epoxy, then fill, prime and paint. Check the peg and hole positions against your tailgate before you drill.
