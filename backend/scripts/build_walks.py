"""One-off builder: routes 30 UK dog walks along real footpaths (OSM foot routing) and writes backend/assets/uk_walks.json.
Run: python scripts/build_walks.py   (the app seeds the JSON on startup; this script is only needed to regenerate it)."""
import json
import math
import time
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parent.parent / "assets" / "uk_walks.json"
OSRM = "https://routing.openstreetmap.de/routed-foot/route/v1/foot/"

# (slug, title, area, terrain, difficulty, waypoints [lat,lng] — loop returns to the first, dog notes, description)
W = [
 ("mam-tor-great-ridge", "Mam Tor & the Great Ridge", "Castleton, Peak District", "Ridge path, flagstones, grassy descent", "moderate",
  [(53.3560, -1.8115), (53.3489, -1.8100), (53.3537, -1.7907), (53.3437, -1.7768)],
  "Sheep graze the ridge all year — leads on. Exposed in wind; no water on top.", "Classic ridge walk over Mam Tor to Hollins Cross with huge views over Edale and the Hope Valley, dropping to Castleton and back past the shivering mountain."),
 ("padley-gorge-longshaw", "Padley Gorge & Longshaw", "Grindleford, Peak District", "Woodland paths, boulders, some steps", "easy",
  [(53.3135, -1.6112), (53.3057, -1.6200), (53.3058, -1.6262), (53.3110, -1.6180)],
  "Lots of stream access for paddling; deer and sheep on the Longshaw estate.", "Ancient oak woodland and a tumbling brook in a mossy gorge, looping back past the Longshaw lodge café."),
 ("kinder-jacobs-ladder", "Kinder Scout via Jacob's Ladder", "Edale, Peak District", "Steep rocky climb, peat plateau, rough paths", "challenging",
  [(53.3660, -1.8165), (53.3720, -1.8640), (53.3820, -1.8690), (53.3780, -1.8250)],
  "Long, tough day for fit dogs only. Ground-nesting birds Mar–Jul (leads on), sheep throughout.", "Up Jacob's Ladder to Kinder Low and along the gritstone edge of the Peak's highest plateau, down Grindsbrook Clough to Edale."),
 ("malham-cove-gordale", "Malham Cove, Gordale Scar & Janet's Foss", "Malham, Yorkshire Dales", "Limestone pavement, field paths, stone steps", "moderate",
  [(54.0605, -2.1520), (54.0720, -2.1580), (54.0670, -2.1340), (54.0640, -2.1390)],
  "Limestone pavement grykes can trap paws — keep dogs close. Livestock in most fields.", "Climb to the top of the famous cove, cross the limestone pavement, visit dramatic Gordale Scar and the fairy waterfall at Janet's Foss."),
 ("aysgarth-falls", "Aysgarth Falls", "Wensleydale, Yorkshire Dales", "Riverside and woodland paths", "easy",
  [(54.2925, -1.9840), (54.2950, -1.9900), (54.2985, -1.9680)],
  "Fast water after rain — keep dogs out of the river near the falls.", "Gentle riverside walk linking the Upper, Middle and Lower Falls on the River Ure through Freeholders' Wood."),
 ("pen-y-ghent", "Pen-y-ghent", "Horton in Ribblesdale, Yorkshire Dales", "Steep scramble, stone steps, moorland track", "challenging",
  [(54.1490, -2.2930), (54.1560, -2.2490), (54.1630, -2.2600)],
  "Short rocky scramble near the top; sheep on the hill.", "The first of the Yorkshire Three Peaks: a steep nose to the summit and a long, easy track back past Hunt Pot."),
 ("buttermere-circuit", "Buttermere Lake Circuit", "Buttermere, Lake District", "Lakeshore paths, a short rock tunnel", "easy",
  [(54.5410, -3.2770), (54.5240, -3.2500), (54.5230, -3.2470), (54.5330, -3.2720)],
  "Plenty of beaches for a swim. Sheep near Gatesgarth farm.", "A flat loop of one of the Lakes' loveliest lakes, ringed by fells, with a fun tunnel cut through the rock."),
 ("catbells", "Catbells", "Keswick, Lake District", "Steep rocky path, short scrambles", "moderate",
  [(54.5880, -3.1720), (54.5680, -3.1700), (54.5620, -3.1640), (54.5800, -3.1590)],
  "Busy at weekends; sheep on the fell. Lakeshore return has water.", "The Lakes' favourite little fell, with a ridge-top view over Derwentwater, returning along the lakeshore."),
 ("tarn-hows", "Tarn Hows", "Coniston, Lake District", "Wide gravel path, gentle gradients", "easy",
  [(54.3870, -3.0360), (54.3920, -3.0400), (54.3880, -3.0440)],
  "Belted Galloway cattle graze here — give them space. Accessible path.", "A short, pushchair-friendly loop around a picture-perfect tarn surrounded by woodland and fells."),
 ("helvellyn-striding-edge", "Helvellyn via Striding Edge", "Glenridding, Lake District", "Exposed grade-1 scramble, rocky paths", "challenging",
  [(54.5440, -2.9500), (54.5300, -2.9870), (54.5270, -3.0160), (54.5300, -3.0050)],
  "Only for confident, agile dogs and experienced owners — sheer drops. Avoid in wind, snow or ice.", "England's most famous ridge scramble along Striding Edge to Helvellyn's summit, down Swirral Edge past Red Tarn."),
 ("cheddar-gorge", "Cheddar Gorge Clifftop", "Cheddar, Somerset", "Rocky clifftop paths, steep steps", "moderate",
  [(51.2800, -2.7700), (51.2850, -2.7550), (51.2900, -2.7450)],
  "Feral goats and Soay sheep on the cliffs; unfenced edges — leads near drops.", "Walk the top of England's biggest gorge with views over the Somerset Levels, returning via Black Rock nature reserve."),
 ("haytor-hound-tor", "Haytor & Hound Tor", "Dartmoor, Devon", "Open moorland, granite tors, grassy tracks", "moderate",
  [(50.5800, -3.7570), (50.5800, -3.7540), (50.5970, -3.7760), (50.5920, -3.7700)],
  "Dartmoor ponies, sheep and cattle roam freely; leads Mar–Jul for ground-nesting birds.", "Tor-hopping across open moor between Haytor Rocks, the medieval village at Hound Tor and Greator Rocks."),
 ("lulworth-durdle-door", "Lulworth Cove & Durdle Door", "Jurassic Coast, Dorset", "Steep chalk coast path, steps", "moderate",
  [(50.6200, -2.2480), (50.6210, -2.2770), (50.6240, -2.2880), (50.6280, -2.2600)],
  "Unfenced cliff edges; beaches can be dog-restricted in summer — check signs.", "Rollercoaster coast path from Lulworth Cove to the famous rock arch of Durdle Door and on to Bat's Head."),
 ("seven-sisters", "Seven Sisters Cliffs", "South Downs, East Sussex", "Grassy chalk cliffs, big ups and downs", "moderate",
  [(50.7420, 0.2010), (50.7620, 0.1550), (50.7730, 0.1520), (50.7580, 0.1850)],
  "Cliff edges crumble — keep well back. Sheep on the downs.", "Up and over the Seven Sisters to Cuckmere Haven's meanders, returning through Friston Forest."),
 ("box-hill", "Box Hill Stepping Stones", "Dorking, Surrey", "Woodland, chalk grassland, steep steps", "moderate",
  [(51.2560, -0.3150), (51.2580, -0.3110), (51.2540, -0.3080), (51.2510, -0.3190)],
  "River Mole crossing via stepping stones — big dogs manage, small ones may need a lift.", "Cross the River Mole on stepping stones and climb to the Salomons Memorial viewpoint over the North Downs."),
 ("ashridge-ivinghoe", "Ashridge & Ivinghoe Beacon", "Chilterns, Hertfordshire", "Beech woods, chalk ridge, bridleways", "moderate",
  [(51.8100, -0.5880), (51.8300, -0.6020), (51.8430, -0.6110), (51.8260, -0.5880)],
  "Deer in the woods; sheep on the Beacon. Cyclists share bridleways.", "From the Bridgewater Monument through ancient beech woods to the chalk summit of Ivinghoe Beacon."),
 ("formby-pinewoods", "Formby Pinewoods & Beach", "Formby, Merseyside", "Sandy paths, dunes, beach", "easy",
  [(53.5620, -3.0900), (53.5600, -3.1000), (53.5520, -3.0950)],
  "Red squirrel reserve — leads in the squirrel walk. Dunes can be hot in summer.", "Pine woods home to red squirrels, then out over the dunes to a huge sandy beach."),
 ("holkham-beach", "Holkham Beach & Pines", "North Norfolk Coast", "Sandy beach, pinewood tracks", "easy",
  [(52.9680, 0.8100), (52.9800, 0.8060), (52.9750, 0.7850)],
  "Seasonal leads-on zones for nesting birds — follow the signs. Vast space to run.", "One of England's finest beaches: miles of sand backed by Corsican pines and dunes."),
 ("snowdon-llanberis-path", "Snowdon (Yr Wyddfa) via the Llanberis Path", "Llanberis, Eryri", "Long steady stony path, steep final section", "challenging",
  [(53.1170, -4.1220), (53.0685, -4.0763)],
  "Sheep on the mountain; leads required. Very busy in summer — start early.", "The longest but gentlest route to the roof of Wales, following the mountain railway up from Llanberis and back the same way."),
 ("llyn-padarn", "Llyn Padarn Lakeside", "Llanberis, Eryri", "Lakeside paths, woodland, quiet lanes", "easy",
  [(53.1220, -4.1300), (53.1350, -4.1500), (53.1300, -4.1600)],
  "Lots of swimming spots; slate quarry edges are fenced.", "An easy loop around a glacial lake with views up to Snowdon and the old Dinorwic slate quarries."),
 ("pen-y-fan", "Pen y Fan & Corn Du", "Bannau Brycheiniog", "Stone path, steep sections, exposed summit", "challenging",
  [(51.8710, -3.4950), (51.8830, -3.4520), (51.8840, -3.4370)],
  "Sheep and ponies; summit is very exposed in wind and cloud.", "From Storey Arms up to Corn Du and Pen y Fan, southern Britain's highest peak."),
 ("rhossili-bay", "Rhossili Bay & Down", "Gower, Swansea", "Clifftop grass, beach, down top", "moderate",
  [(51.5690, -4.2900), (51.5640, -4.3040), (51.5800, -4.2850)],
  "Check tide times for Worm's Head causeway. Sheep and ponies on the Down.", "Clifftops above the three-mile sweep of Rhossili Bay, over Rhossili Down for the best view in Wales."),
 ("ben-aan", "Ben A'an", "Trossachs, Stirling", "Steep woodland path, rocky top", "moderate",
  [(56.2370, -4.4150), (56.2450, -4.4100)],
  "Short but steep; sheep may be on the hill.", "A small mountain with a big view over Loch Katrine and Loch Achray — big rewards for little legs."),
 ("arthurs-seat", "Arthur's Seat", "Holyrood Park, Edinburgh", "Grassy slopes, rocky summit, steps", "moderate",
  [(55.9520, -3.1720), (55.9441, -3.1618), (55.9470, -3.1550)],
  "Busy city park; swans and geese at the lochs.", "An extinct volcano in the heart of Edinburgh with views over the city, the castle and the Firth of Forth."),
 ("loch-an-eilein", "Loch an Eilein", "Rothiemurchus, Cairngorms", "Flat forest tracks", "easy",
  [(57.1510, -3.8240), (57.1430, -3.8300), (57.1450, -3.8180)],
  "Capercaillie and deer in the forest — leads in breeding season. Beaches for paddling.", "A flat loop through Caledonian pine forest around a loch with a ruined island castle."),
 ("steall-falls", "Steall Falls, Glen Nevis", "Fort William, Highlands", "Rocky gorge path, meadow", "moderate",
  [(56.7720, -4.9690), (56.7700, -4.9500)],
  "Rough, narrow gorge path with drops; wire bridge is for people only.", "Through the Nevis Gorge to a hidden meadow and Scotland's second-highest waterfall."),
 ("causeway-coast", "Giant's Causeway Clifftop", "Causeway Coast, Co. Antrim", "Clifftop path, steps", "moderate",
  [(55.2330, -6.5110), (55.2410, -6.4920)],
  "Cattle on clifftop fields; unfenced edges.", "Along the clifftops above the hexagonal basalt columns of the Giant's Causeway towards Dunseverick."),
 ("slieve-donard", "Slieve Donard", "Newcastle, Mourne Mountains", "Forest path, river, steep stony climb", "challenging",
  [(54.2050, -5.8860), (54.1800, -5.9200)],
  "Long steep climb; sheep on the mountain. Glen River for drinks lower down.", "Northern Ireland's highest mountain, climbed through Donard Forest and up the Glen River to the Mourne Wall."),
 ("hadrians-wall-steel-rigg", "Hadrian's Wall: Steel Rigg & Sycamore Gap", "Northumberland", "Undulating wall-side path, steep steps", "moderate",
  [(55.0030, -2.3910), (55.0035, -2.3750), (55.0130, -2.3310)],
  "Sheep and cattle everywhere — leads on. Stay on the path beside the wall.", "Along the most dramatic stretch of Hadrian's Wall past the famous Sycamore Gap towards Housesteads fort."),
 ("roseberry-topping", "Roseberry Topping & Captain Cook's Monument", "North York Moors", "Steep stone path, moorland tracks", "moderate",
  [(54.5130, -1.1270), (54.5050, -1.1060), (54.4950, -1.0950)],
  "Sheep and grouse on the moor; ground-nesting birds in spring.", "The Matterhorn of Yorkshire, then over moorland to the monument to Captain Cook."),
]


def km(a, b):
    r = math.pi / 180
    h = math.sin((b[0] - a[0]) * r / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((b[1] - a[1]) * r / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def route(points):
    pts = list(points) + [points[0]] if len(points) > 2 else list(points) + [points[0]]
    coords = ";".join(f"{lng},{lat}" for lat, lng in pts)
    r = httpx.get(OSRM + coords, params={"overview": "full", "geometries": "geojson"}, timeout=40)
    r.raise_for_status()
    g = r.json()["routes"][0]["geometry"]["coordinates"]
    line = [(round(lat, 5), round(lng, 5)) for lng, lat in g]
    step = max(1, math.ceil(len(line) / 900))
    thin = line[::step] + ([line[-1]] if (len(line) - 1) % step else [])
    return thin


def main():
    out = []
    for slug, title, area, terrain, diff, wps, dogs, desc in W:
        try:
            line = route(wps)
        except Exception as e:  # noqa: BLE001
            print("FAILED", slug, e)
            continue
        dist = sum(km(line[i - 1], line[i]) for i in range(1, len(line)))
        speed = {"easy": 4.0, "moderate": 3.3, "challenging": 2.8}[diff]
        out.append({"seed_key": f"walk:{slug}", "title": title, "area": area, "terrain": terrain, "difficulty": diff,
                    "distance_km": round(dist, 1), "duration_hours": round(dist / speed * 2) / 2 or 0.5,
                    "dog_suitability": dogs, "description": desc,
                    "map_url": f"https://www.google.com/maps/search/?api=1&query={wps[0][0]},{wps[0][1]}",
                    "lat": wps[0][0], "lng": wps[0][1], "route": line})
        print(f"{slug}: {len(line)} pts, {dist:.1f} km")
        time.sleep(1.2)
    OUT.write_text(json.dumps(out, separators=(",", ":")))
    print("wrote", len(out), "walks to", OUT)


if __name__ == "__main__":
    main()
