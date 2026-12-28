# Neutral copper snapshot v1

An agent or editor can export a UTF-8 `.json` file and run
`haslam-review snapshot.json --loads loads.json`. The reviewer reads it
in memory, hashes the original bytes and uses the same copper analysis as
for a saved board. No editor or intermediate file is needed.

```json
{
  "schema": "haslam.review.board/1",
  "units": "mm",
  "layers": [{"name": "F.Cu", "copper_mm": 0.035}, {"name": "B.Cu", "copper_mm": 0.035}],
  "dielectrics": [{"gap_mm": 1.53, "er": 4.2}],
  "pads": [
    {"ref":"J1","pin":"1","net":"V","layer":"F.Cu","at":[0,0],"size":[1,1],"shape":"rect"},
    {"ref":"J2","pin":"1","net":"V","layer":"F.Cu","at":[11,0],"size":[1,1],"shape":"rect"}
  ],
  "tracks": [{"net":"V","layer":"F.Cu","start":[0,0],"end":[11,0],"width":0.5}],
  "vias": []
}
```

With `{"V":{"J1.1":1,"J2.1":-1}}` as loads, 10 mm of exposed trace
gives about 9.83 mV of drop at 20 °C. All arrays in the example are
required. Unknown and duplicate fields are errors.

* Supply layers from top to bottom using F.Cu, In1.Cu, In2.Cu and so on
  through B.Cu, with one dielectric per gap. Distances and diameters are
  millimetres. Coordinates are absolute [x,y] with y increasing downwards.
* Use unique ref.pin strings and rect, oval or circle pads. Optional
  angle_deg rotates counterclockwise from the board x axis. Use layer
  `*.Cu` with a round drill diameter for plated through pads.
* A track can include a mid point on the intended arc. Each via specifies
  net, at, size, drill and layers (two endpoint names, top first).
  Both tracks and vias accept a boolean locked flag.
* Optional fills contain one object per saved copper island with net,
  layer, ring and optional holes. A ring is an array of polygon points.
  Holes is an array of rings. Export only actual filled copper. Keep
  clearances, slots, reliefs and islands intact. The reviewer cannot refill
  these polygons or establish that they are fresh.

This schema covers copper only. It has no mechanical outline, footprint
bodies, nonplated drill definitions, design rules, custom pad stacks or
net ties. Use the native board when those matter. Do not silently flatten
unsupported geometry or supply a guessed stackup.
