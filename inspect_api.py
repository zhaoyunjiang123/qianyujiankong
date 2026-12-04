# -*- coding: utf-8 -*-
import json, urllib.request
from collections import defaultdict

d = json.load(urllib.request.urlopen("http://localhost:8000/api/hotlist/latest", timeout=30))
groups = defaultdict(list)
for it in d["hotlist"]:
    groups[it["source_id"]].append(it)

out = {}
for pid, items in sorted(groups.items()):
    out[pid] = {
        "name": items[0].get("source_name"),
        "n": len(items),
        "ranks": [it["rank"] for it in items],
        "counts": [it.get("count") for it in items],
        "titles": [it["title"][:28] for it in items[:6]],
    }
print(json.dumps(out, ensure_ascii=False, indent=1))
print("TOTAL", len(d["hotlist"]))