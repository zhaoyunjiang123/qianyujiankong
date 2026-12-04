# -*- coding: utf-8 -*-
import urllib.request, json
def get(u):
    return json.load(urllib.request.urlopen(u, timeout=20))
t = get("http://localhost:8000/api/alerts/topics?min_level=medium&limit=100")
print("topics(medium+):", t.get("total"))
for d in (t.get("data") or [])[:8]:
    print(" -", d["alert_level"], "|", d["topic_title"][:30], "|", (d.get("alert_reason") or "")[:60])
s = get("http://localhost:8000/api/alerts/statistics")
print("stats:", json.dumps(s.get("data"), ensure_ascii=False))
tr = get("http://localhost:8000/api/alerts/trend?hours=24")
nz = [x for x in tr.get("data", []) if x["count"] > 0]
print("trend nonzero hours:", nz[-6:])
h = get("http://localhost:8000/api/alerts/history?hours=24&min_level=medium")
print("history:", h.get("total"))
