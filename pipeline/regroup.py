"""Change the construction map's colour groups without rebuilding it.

    .venv/bin/python pipeline/regroup.py data/build/construction/serve --out DIR
    .venv/bin/python pipeline/regroup.py data/build/construction/serve     # in place

Reads GROUPS in construction.py and rewrites only meta.json and bands.json: no paper
or link moves. That works as long as each group is a run of neighbouring streams on
the built map. If one is not, this stops, and the map needs layout.py and bake.py.
"""
import argparse
import json
from pathlib import Path

import construction


def regroup(meta, bands, groups):
    """`meta` and `bands` with these groups: [{key, name, areas: [area id]}]"""
    gid = {a: i for i, g in enumerate(groups) for a in g["areas"]}
    areas = sorted(bands["areas"], key=lambda a: a["rank"])
    missing = [a["key"] for a in areas if a["id"] not in gid]
    if missing:
        raise ValueError(f"in no group: {', '.join(missing)}")
    runs = [gid[a["id"]] for i, a in enumerate(areas) if i == 0 or gid[a["id"]] != gid[areas[i - 1]["id"]]]
    split = sorted({groups[i]["name"] for i in runs if runs.count(i) > 1})
    if split:
        raise ValueError(f"not side by side on this map: {', '.join(split)}. Rebuild it with layout.py and bake.py")
    slot = {g: i for i, g in enumerate(runs)}
    new = [{"id": g, "key": groups[g]["key"], "name": groups[g]["name"], "slot": slot[g]} for g in runs]
    return ({**meta, "groups": new, "areas": [{**a, "group": gid[a["id"]]} for a in meta["areas"]]},
            {**bands, "groups": new, "areas": [{**a, "group": gid[a["id"]], "slot": slot[gid[a["id"]]]} for a in bands["areas"]]})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("serve", type=Path)
    ap.add_argument("--out", type=Path, help="write the two files here instead")
    args = ap.parse_args()
    out = args.out or args.serve
    files = ("meta.json", "bands.json")
    new = regroup(*(json.loads((args.serve / f).read_text()) for f in files), construction.groups())
    out.mkdir(parents=True, exist_ok=True)
    for f, data in zip(files, new):
        tmp = out / (f + ".tmp")
        tmp.write_text(json.dumps(data, separators=(",", ":")))
        tmp.replace(out / f)
    print(" | ".join(g["name"] for g in new[0]["groups"]))


if __name__ == "__main__":
    main()
