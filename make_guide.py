"""Builds guide.xml (XMLTV) for TVJ, TVJSN, RETV, JNN, Caribbean Gospel TV, MTM TV and The Islamic Network.

Sources: 1spotmedia's guide feed (TVJ, TVJSN, RETV), epgshare01 (JNN, Caribbean
Gospel TV), the schedule on mercyandtruth.tv (MTM TV) and FreeEPG (The Islamic Network).
No login, password or key is used. Only Python's standard library is needed.
"""
import gzip
import html
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

FEED = "https://insight-api-shared.univtec.com/interface/epg"
SHARE = "https://epgshare01.online/epgshare01/epg_ripper_JM1.xml.gz"
CHANNELS = {"TVJ.jm": "TVJ", "TVJSportsNetwork.jm": "TVJSN", "JNN.jm": "JNN", "RETV.jm": "RETV",
            "CaribbeanGospelTV.jm": "Caribbean Gospel TV", "MercyandTruthMinistriesTelevision.jm": "MTM TV",
            "TheIslamicNetwork.tt": "The Islamic Network"}
SHARE_IDS = {"Jamaican.News.Network.jm": "JNN.jm", "CGTV.jm": "CaribbeanGospelTV.jm"}
FREEEPG_TT = "https://free-epg.de/api/epg/tt.xml.gz"
FREEEPG_IDS = {"TIN.tt": "TheIslamicNetwork.tt"}
MTM = "https://www.mercyandtruth.tv/wp-admin/admin-ajax.php"
JAMAICA = timezone(timedelta(hours=-5))
FEED_IDS = {"TVJ": "TVJ.jm", "TVJ Sports Network": "TVJSportsNetwork.jm", "RETV": "RETV.jm"}
SKIP = {"", "No Program", "No Display"}


def get(url, headers=None, data=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": "jamaica-tv-guide", **(headers or {})})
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


def from_xmltv(raw, ids):
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    out = []
    for p in ET.fromstring(raw).iter("programme"):
        cid = ids.get(p.get("channel"))
        if cid:
            start, stop = (datetime.strptime(p.get(k), "%Y%m%d%H%M%S %z") for k in ("start", "stop"))
            title = (p.findtext("title") or "").strip()
            if title not in SKIP | {"No Data"}:
                out.append((cid, start, stop, title))
    return out


def mtm_day(page, day):
    """Start times and titles from one day of MTM's schedule page."""
    out = {}
    for row in re.findall(r"<tr.*?</tr>", page, re.S):
        t = re.search(r"(\d{1,2}:\d\d\s*[ap]m)", row, re.I)
        n = re.search(r"<h3[^>]*>(.*?)</h3>", row, re.S)
        if t and n:
            clock = datetime.strptime(re.sub(r"\s+", " ", t[1]).lower(), "%I:%M %p")
            title = html.unescape(re.sub(r"<[^>]+>", "", n[1])).strip()
            out[datetime(day.year, day.month, day.day, clock.hour, clock.minute, tzinfo=JAMAICA)] = title
    return out


def from_mtm(days=4):
    starts = {}
    options = json.dumps({"style": "2", "channel": "MTMTV", "before_today": "3", "after_today": "7", "ID": "ex-7134"})
    for i in range(days):
        day = (datetime.now(JAMAICA) + timedelta(days=i)).date()
        stamp = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())
        raw = get(MTM, data={"action": "extvs_get_schedule_simple", "param_shortcode": options,
                             "date": stamp, "chanel": "MTMTV"})
        starts.update(mtm_day(json.loads(raw)["html"], day))
    times = sorted(starts)
    # Each programme runs until the next one starts, up to 4 hours.
    return [("MercyandTruthMinistriesTelevision.jm", a, min(b, a + timedelta(hours=4)), starts[a])
            for a, b in zip(times, times[1:])]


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
    # These sources are optional: keep going without them.
    for name, load in (("JNN and Caribbean Gospel TV", lambda: from_xmltv(get(SHARE), SHARE_IDS)), ("MTM TV", from_mtm),
                       ("The Islamic Network", lambda: from_xmltv(get(FREEEPG_TT), FREEEPG_IDS))):
        try:
            items += load()
        except Exception as err:
            print(name, "skipped:", err)
    with open("guide.xml", "wb") as f:
        f.write(build(items))
    for cid, name in CHANNELS.items():
        ends = [i[2] for i in items if i[0] == cid]
        print(name, len(ends), "programmes, until", max(ends).astimezone(JAMAICA).strftime("%a %H:%M") if ends else "-")


if __name__ == "__main__":
    main()
