"""Generate the demo dataset: a fictional 20 kV distribution network near
Yogyakarta, Indonesia (UTM zone 49S, EPSG:32749), with known errors planted.

All assets are synthetic. The file expected_issues.json lists every planted
error so the test-suite can prove the toolbox finds all of them and nothing else.

    python examples/make_demo_data.py
"""
import json
import os
import random

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "yogyakarta_grid")
WKID = 32749
X0, Y0 = 430000.0, 9137000.0  # roughly Kota Yogyakarta
SPACING = 40.0
rng = random.Random(7)

poles, transformers, lines, expected = [], [], [], []


def pole(x, y, **attrs):
    oid = len(poles) + 1
    base = {"asset_id": f"TG-{oid:05d}", "status": "In Service",
            "material": rng.choice(["Beton", "Beton", "Besi"]),
            "height_m": rng.choice([9, 11, 12, 13]),
            "install_year": rng.randint(1995, 2024)}
    base.update(attrs)
    poles.append({"id": oid, "xy": None if x is None else (round(x, 3), round(y, 3)), "props": base})
    return oid


def line(coords, **attrs):
    oid = len(lines) + 1
    base = {"asset_id": f"SUTM-{oid:03d}", "voltage_kv": 20, "status": "In Service",
            "conductor": rng.choice(["AAAC 150", "AAAC 240", "AAAC 70"])}
    base.update(attrs)
    lines.append({"id": oid, "coords": [(round(x, 3), round(y, 3)) for x, y in coords], "props": base})
    return oid


def trafo(x, y, **attrs):
    oid = len(transformers) + 1
    base = {"asset_id": f"TRF-{oid:04d}", "capacity_kva": rng.choice([50, 100, 160, 200]),
            "status": "In Service", "install_year": rng.randint(2000, 2024)}
    base.update(attrs)
    transformers.append({"id": oid, "xy": (round(x, 3), round(y, 3)), "props": base})
    return oid


def expect(layer, oid, rule):
    expected.append({"layer": layer, "oid": oid, "rule": rule})


# ---- clean backbone: two feeders, poles every 40 m, one line per span run
feeder_pole_xy = []
for row in range(4):                     # 4 east-west streets
    y = Y0 + row * 220.0
    pts = []
    for i in range(16):
        x = X0 + i * SPACING + rng.uniform(-1.5, 1.5)
        yy = y + rng.uniform(-1.5, 1.5)
        pole(x, yy)
        pts.append((x, yy))
    feeder_pole_xy.append(pts)
    for s in range(0, 15, 5):            # lines of 5 spans each
        line(pts[s:s + 6])

for col in (0, 8, 15):                    # north-south tie lines between streets
    for row in range(3):
        a = feeder_pole_xy[row][col]
        b = feeder_pole_xy[row + 1][col]
        mids = []
        for k in range(1, 5):
            t = k / 5.0
            x = a[0] + t * (b[0] - a[0]) + rng.uniform(-1, 1)
            y = a[1] + t * (b[1] - a[1])
            pole(x, y)
            mids.append((x, y))
        line([a] + mids + [b])

# transformers on every 4th pole of each street, 0.6 m off the pole
for pts in feeder_pole_xy:
    for x, y in pts[2::4]:
        trafo(x + 0.6, y + 0.4)

# ---- planted errors --------------------------------------------------------
# poles
p = poles[3];  p["props"]["status"] = None;       expect("poles", p["id"], "required")
p = poles[20]; p["props"]["status"] = "  ";       expect("poles", p["id"], "required")
p = poles[30]; p["props"]["asset_id"] = poles[31]["props"]["asset_id"]
expect("poles", poles[30]["id"], "unique"); expect("poles", poles[31]["id"], "unique")
p = poles[40]; p["props"]["material"] = "Bambu";  expect("poles", p["id"], "domain")
p = poles[45]; p["props"]["height_m"] = 45;       expect("poles", p["id"], "range")
p = poles[50]; p["props"]["asset_id"] = "TG-12";  expect("poles", p["id"], "pattern")
bx, by = poles[60]["xy"]                                  # pole digitised twice
dup = pole(bx + 0.2, by - 0.1)
expect("poles", poles[60]["id"], "duplicate_geometry"); expect("poles", dup, "duplicate_geometry")
nul = pole(None, None);                            expect("poles", nul, "empty_geometry")
far = pole(X0 + 90000 + 300, Y0 + 150)             # easting typo: extra '9'
expect("poles", far, "outside_extent")

# transformers
t = transformers[1]; t["xy"] = (t["xy"][0] + 5.0, t["xy"][1] + 3.0)
expect("transformers", t["id"], "connectivity")
t = transformers[5]; t["props"]["capacity_kva"] = 75; expect("transformers", t["id"], "domain")
t = transformers[9]; t["props"]["install_year"] = 2031; expect("transformers", t["id"], "range")

# lines
a = feeder_pole_xy[3][15]                          # dangling: free end about 60 m from any pole
dang = line([a, (a[0] + 25.0, a[1] + 30.0), (a[0] + 40.0, a[1] + 45.0)])
expect("mv_lines", dang, "connectivity")
a, b = feeder_pole_xy[1][3], feeder_pole_xy[1][6]  # loops over itself
loop = line([a, (a[0] + 90, a[1] + 15), (a[0] + 60, a[1] + 40), (a[0] + 55, a[1] - 10), b])
expect("mv_lines", loop, "self_intersection")
a = feeder_pole_xy[2][7]
stub = line([a, (a[0] + 0.3, a[1])]);              expect("mv_lines", stub, "short_line")
orig = lines[0]
twin = line(list(reversed(orig["coords"])), asset_id="SUTM-900")
expect("mv_lines", orig["id"], "duplicate_geometry"); expect("mv_lines", twin, "duplicate_geometry")
lines[4]["props"]["voltage_kv"] = 2;               expect("mv_lines", lines[4]["id"], "range")


# ---- write -----------------------------------------------------------------
def fc(features, gtype):
    return {
        "type": "FeatureCollection",
        "name": None,
        "crs": {"type": "name", "properties": {"name": f"urn:ogc:def:crs:EPSG::{WKID}"}},
        "features": features,
    }


def write(name, features):
    data = fc(features, None)
    data["name"] = name
    with open(os.path.join(OUT, f"{name}.geojson"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)


os.makedirs(OUT, exist_ok=True)
write("poles", [{"type": "Feature", "id": p["id"], "properties": p["props"],
                 "geometry": None if p["xy"] is None else {"type": "Point", "coordinates": list(p["xy"])}}
                for p in poles])
write("transformers", [{"type": "Feature", "id": t["id"], "properties": t["props"],
                        "geometry": {"type": "Point", "coordinates": list(t["xy"])}} for t in transformers])
write("mv_lines", [{"type": "Feature", "id": l["id"], "properties": l["props"],
                    "geometry": {"type": "LineString", "coordinates": [list(c) for c in l["coords"]]}}
                   for l in lines])
with open(os.path.join(OUT, "expected_issues.json"), "w", encoding="utf-8") as fh:
    json.dump(sorted(expected, key=lambda e: (e["layer"], e["oid"], e["rule"])), fh, indent=1)

print(f"poles={len(poles)} transformers={len(transformers)} mv_lines={len(lines)} planted={len(expected)}")
