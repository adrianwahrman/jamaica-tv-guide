"""Builds guide.xml (XMLTV) for TVJ, TVJSN, RETV and JNN.

Sources: 1spotmedia's guide feed (TVJ, TVJSN, RETV) and epgshare01 (JNN).
No login, password or key is used. Only Python's standard library is needed.
"""
import gzip
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

FEED = "https://insight-api-shared.univtec.com/interface/epg"
SHARE = "https://epgshare01.online/epgshare01/epg_ripper_JM1.xml.gz"
CHANNELS = {"TVJ.jm": "TVJ", "TVJSportsNetwork.jm": "TVJSN", "JNN.jm": "JNN", "RETV.jm": "RETV"}
FEED_IDS = {"TVJ": "TVJ.jm", "TVJ Sports Network": "TVJSportsNetwork.jm", "RETV": "RETV.jm"}
SKIP = {"", "No Program", "No Display"}


def get(url, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": "jamaica-tv-guide", **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def from_feed(raw):
    out = []
    for ch in json.loads(raw):
        cid = FEED_IDS.get((ch.get("title") or "").strip())
        if not cid:
            continue
        for e in (ch.get("epgObject") or {}).get("events") or []:
            title = (e.get("title") or "").strip()
            if title in SKIP:
                continue
            start, stop = (datetime.fromisoformat(e[k].replace("Z", "+00:00")) for k in ("start", "end"))
            out.append((cid, start, stop, title))
    return out


def from_share(raw):
    out = []
    for p in ET.fromstring(gzip.decompress(raw)).iter("programme"):
        if p.get("channel") == "Jamaican.News.Network.jm":
            start, stop = (datetime.strptime(p.get(k), "%Y%m%d%H%M%S %z") for k in ("start", "stop"))
            out.append(("JNN.jm", start, stop, p.findtext("title") or "JNN"))
    return out


def build(items):
    tv = ET.Element("tv")
    for cid, name in CHANNELS.items():
        ET.SubElement(ET.SubElement(tv, "channel", id=cid), "display-name").text = name
    fmt = lambda d: d.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S +0000")
    for cid, start, stop, title in sorted(set(items)):
        p = ET.SubElement(tv, "programme", start=fmt(start), stop=fmt(stop), channel=cid)
        ET.SubElement(p, "title").text = title
    ET.indent(tv)
    return ET.tostring(tv, encoding="utf-8", xml_declaration=True)


def main():
    items = from_feed(get(FEED, {"x-tenant-id": "rjr", "platform": "web"}))
    if not items:
        sys.exit("No 1spotmedia listings found, so the last guide was kept.")
    try:
        items += from_share(get(SHARE))
    except Exception as err:  # JNN is optional: keep going without it
        print("JNN skipped:", err)
    with open("guide.xml", "wb") as f:
        f.write(build(items))
    jamaica = timezone(timedelta(hours=-5))
    for cid, name in CHANNELS.items():
        ends = [i[2] for i in items if i[0] == cid]
        print(name, len(ends), "programmes, until", max(ends).astimezone(jamaica).strftime("%a %H:%M") if ends else "-")


if __name__ == "__main__":
    main()
