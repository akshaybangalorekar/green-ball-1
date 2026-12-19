"""Tennis Australia Competitive Play calendar.

The calendar page is a server-rendered table with the two fields the finder
never gave us: an end date and the ball series. No 40-result cap.
"""
import re
import urllib.request

URL = "https://www.tennis.com.au/competitiveplay/calendar"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"

STATES = {"NSW", "VIC", "QLD", "SA", "WA", "TAS", "ACT", "NT"}
MONTHS = {m: i + 1 for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])}


def fetch(url=URL):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read().decode("utf-8", "replace")


def _iso(text):
    """"12 Dec 2026" -> "2026-12-12"."""
    m = re.search(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+(\d{4})", text or "")
    if not m:
        return ""
    d, mon, y = m.groups()
    return "%s-%02d-%02d" % (y, MONTHS.get(mon.title(), 0), int(d))


def _clean(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def parse(html):
    """Rows -> dicts. Tolerates the table being wrapped in anything."""
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html or "", re.S | re.I):
        cells = [_clean(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
        if len(cells) < 5:
            continue
        start, end = _iso(cells[0]), _iso(cells[1])
        if not start:
            continue
        name = cells[2]
        blob = " ".join(cells[2:])
        venue = ""
        mv = re.search(r"Venue:\s*(.+?)(?:,\s*(?:%s))\b" % "|".join(STATES), name)
        if mv:
            venue = mv.group(1).strip()
        state = ""
        ms = re.search(r",\s*(%s)\b" % "|".join(STATES), name)
        if ms:
            state = ms.group(1)
        series = ""
        mse = re.search(r"Series:\s*([A-Za-z ]+?)\s*\|", blob) or re.search(r"Series:\s*([A-Za-z ]+)$", blob)
        if mse:
            series = mse.group(1).strip()
        ball = ""
        low = blob.lower()
        # Word boundaries, not substring: "coloured ball" contains "red ball",
        # which made every coloured-ball event read as red and get dropped.
        for colour in ("green", "orange", "red", "yellow"):
            if re.search(r"\b%s\s*ball\b" % colour, low):
                ball = colour
                break
        if not ball:
            # TA marks coloured-ball events explicitly: "Type: Coloured Ball Comp |
            # Series: Green Ball". An endorsed event that is not one of those is
            # played with yellow balls — that is how Bulleen reads (Junior, Series:
            # Community, no coloured-ball row), while the green-ball events on the
            # same weekend all carry one.
            ball = "?" if "coloured ball" in low else "yellow"
        out.append({
            "n": name.split(" Venue:")[0].strip(),
            "d": start,
            "end": end,
            "venue": venue,
            "state": state,
            "series": series,
            "ball": ball,
            "type": cells[3] if len(cells) > 3 else "",
        })
    return out


FIXTURE = """
<table><tr><th>Start</th><th>End</th><th>Events</th><th>Category</th></tr>
<tr><td>19 Dec 2026</td><td>19 Dec 2026</td><td>2026 OC JC Bulleen Tennis Club Summer Tournament Venue: Bulleen Tennis Club, VIC</td><td>Junior</td><td>Hard</td><td>M</td><td>Type: Junior | Series: Community | Surface: Hard</td></tr>
<tr><td>18 Dec 2026</td><td>20 Dec 2026</td><td>2026 J125 CBC Playford Tennis Gear Venue: TennisGear - Playford Tennis, SA</td><td>Coloured Ball Comp</td><td>Hard</td><td>M</td><td>Type: Coloured Ball Comp | Series: Green Ball | Surface: Hard</td></tr>
<tr><td>14 Dec 2026</td><td>19 Dec 2026</td><td>2026 J1000 12U &amp; 14U Australian Grasscourt Championships Venue: Shepparton Lawn Tennis Club, VIC</td><td>Junior</td><td>Natural Grass</td><td>R</td><td>Type: Junior | Series: National | Surface: Natural Grass</td></tr>
<tr><td>20 Dec 2026</td><td>21 Dec 2026</td><td>2026 JC Unnamed Coloured Comp Venue: Somewhere, VIC</td><td>Coloured Ball Comp</td><td>Hard</td><td>M</td><td>Type: Coloured Ball Comp | Series: Community | Surface: Hard</td></tr>
</table>
"""


def selftest():
    rows = parse(FIXTURE)
    assert len(rows) == 4, rows
    b = [r for r in rows if "Bulleen" in r["n"]][0]
    assert b["d"] == "2026-12-19" and b["state"] == "VIC", b
    assert b["venue"] == "Bulleen Tennis Club", b["venue"]
    g = [r for r in rows if "Playford" in r["n"]][0]
    assert g["ball"] == "green" and g["end"] == "2026-12-20", g
    assert g["series"] == "Green Ball", g["series"]
    v = [r for r in rows if "Grasscourt" in r["n"]][0]
    assert v["state"] == "VIC" and v["end"] == "2026-12-19", v
    # an event with no coloured-ball row is a yellow-ball event
    assert b["ball"] == "yellow", b["ball"]
    assert v["ball"] == "yellow", v["ball"]
    u = [r for r in rows if "Unnamed Coloured" in r["n"]][0]
    assert u["ball"] == "?", u["ball"]   # a coloured-ball row with no colour named
    print("selftest OK:", len(rows), "rows")


if __name__ == "__main__":
    selftest()
