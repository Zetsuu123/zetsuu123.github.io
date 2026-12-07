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
| `models/print/plate-1-of-2.3mf`, `plate-2-of-2.3mf` | Creality K1C plates: open in Creality Print, three pieces each, already standing upright |
| `models/print/piece-N-of-6.stl` | The same six pieces one by one, already oriented for printing |
| `models/print/dowel-pins-x12.stl` | 12 dowel pins, Ø3.9 × 23.5 mm, for the Ø4.2 mm joint holes (10 needed) |
| `models/report.json` | Sizes, mounting points, cut positions and pieces for the current build |
| `build_spoiler.py` | The generator: every size is a parameter |

## Dimensions

Suzuki publishes no drawing of this part.

| | Value | Basis |
|---|---|---|
| Length, tip to tip | 1070 mm | Japanese copy of this spoiler for the ZC11S/ZC21S Swift |
| Depth at the centre | 135 mm | the same copy |
| Depth at the ends | 165 mm | the same copy |
| Proportions | within about 3 % of the copy | measured from a top-down photo of a genuine part |
| Height, pods, roof crown, blade clearance | 70 / 50 / 35 / 22 mm | estimates |

Print one end cap first (piece 1 or 6, about 107 mm tall) and hold it against the roof corner. If anything is off, edit `PARAMS` at the top of the script and rebuild:

```sh
pip install numpy trimesh manifold3d
python3 build_spoiler.py                       # model + pieces for a Creality K1C (220 x 220 x 250 mm)
python3 build_spoiler.py --bed 256x256x256 --printer "Bambu X1"   # pieces for another printer
python3 build_spoiler.py --params my-car.json   # override PARAMS from a JSON file
```

## Printing on a Creality K1C

The script cuts the spoiler into six pieces that stand upright on a cut face. Each end pod is cut at its fullest section, so every piece narrows as it rises and needs no supports. The only overhang is the 9 mm locating peg on each end cap, which prints sideways. Each joint has two Ø4.2 mm dowel holes, 12 mm deep on each side.

| Piece | Height | Base | |
|---|---|---|---|
| 1 and 6 | 107 mm | 163 × 62 mm | end caps with the pad, peg and fixing hole |
| 2 and 5 | 214 mm | 175 × 54 mm | pod and blade |
| 3 and 4 | 214 mm | 137 × 24 mm | centre blade |

Suggested settings:
- ASA (the K1C is enclosed) or PETG; PLA softens on a hot roof
- 0.2 mm layers, 4 walls, 15 % gyroid infill
- 5 mm brim, no supports
- elephant-foot compensation of about 0.15 mm so the joints close flat

Glue the joints with epoxy and the dowel pins, then fill, sand, prime and paint as you would the real part. Check the peg and hole positions against your tailgate before you drill.

## Sources

- [Suzuki Poland, Swift accessories catalogue 2008](https://suzuki.pl/old-pdf/auto/akcesoria/swift-2008.pdf): roof spoiler 990E0-62J85-000
- [Suzuki Italy accessory page](https://auto.suzuki.it/accessori/7928/popup-foto.aspx): photo of it fitted
- [Used genuine part](https://www.autoricambiservice.com/carrozzeria-posteriore/spoiler-alettone/990e0-62j85-spoiler-posteriore-suzuki-swift-1-3-d-51kw-5m-5p-2006-ricambio-usato_530552) and [new genuine part](https://www.drauto.parts/carrozzeria/73840-spoiler-posteriore.html): shape, label and underside photos
- [Glyn Hopkin Suzuki parts](https://www.glynhopkinpartsonline.co.uk/products/suzuki-swift-rear-tailgate-upper-spoiler-primed-2008-2010-9904a-00316-000): 9904A-00316-000 and adhesive 990E0-62J00-GLU
- [Roof spoiler for the ZC11S/ZC21S Swift, Yahoo! Shopping Japan](https://store.shopping.yahoo.co.jp/jiatentusp2/20230607163812-00129.html): 1070 mm long, 165 mm deep at the ends, 135 mm at the centre
- [Creality K1C](https://store.creality.com/eu/products/k1c-3d-printer-for-turkey): 220 × 220 × 250 mm build volume
