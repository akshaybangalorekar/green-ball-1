"""Unit tests for the pinned-link handling. Run: python tests/pinned_suite.py

The Bulleen tournament arrived in events.json three times — harvested, a pinned
tournament link, and a pinned draws link — and the pinned copy carried a 2011
date scraped off the page footer. These are the helpers that stop that.
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

src = (ROOT / "events.py").read_text()
ns = {}
exec(compile(src[:src.index("raw_utr = utr_events()")], "events.py", "exec"), ns)

tournament_id = ns["tournament_id"]
clean_pinned_title = ns["clean_pinned_title"]
sane_date = ns["sane_date"]
dedupe_by_tournament = ns["dedupe_by_tournament"]

fails = 0


def check(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(f"{'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        print(f"      got  {got!r}\n      want {want!r}")


TOURNAMENT = "https://tournaments.tennis.com.au/sport/tournament?id=C5416E2D-0024-4CA7-ACD5-0C0E95E8A3D3"
DRAWS = "https://tournaments.tennis.com.au/sport/draws.aspx?id=c5416e2d-0024-4ca7-acd5-0c0e95e8a3d3"

check("the tournament page and the draws page are one tournament",
      tournament_id(TOURNAMENT) == tournament_id(DRAWS) == "c5416e2d-0024-4ca7-acd5-0c0e95e8a3d3", True)
check("a URL with no id yields no id", tournament_id("https://tennis.com.au/calendar"), "")

check("a page-title suffix is stripped",
      clean_pinned_title("2026 OC JC Bulleen Tennis Club Summer Tournament | All Tournaments \u2013 Tennis Australia"),
      "2026 OC JC Bulleen Tennis Club Summer Tournament")
check("a draws title is reduced to the event",
      clean_pinned_title("All Tournaments \u2013 Tennis Australia - 2026 OC JC Bulleen Tennis Club Summer Tournament - Draws"),
      "2026 OC JC Bulleen Tennis Club Summer Tournament")
check("a plain title is left alone",
      clean_pinned_title("2026 J125 Dingley Tournament"), "2026 J125 Dingley Tournament")

check("a footer year is rejected", sane_date("2011-10-31"), None)
check("a date near today is kept", sane_date("2026-12-19"), "2026-12-19")
check("junk is rejected", sane_date("not a date"), None)

# The three records that sat in events.json, exactly as they were.
bulleen = [
    {"name": "2026 OC JC Bulleen Tennis Club Summer Tournament | All Tournaments \u2013 Tennis Australia",
     "date": "2011-10-31", "url": TOURNAMENT, "pinned": True},
    {"name": "All Tournaments \u2013 Tennis Australia - 2026 OC JC Bulleen Tennis Club Summer Tournament - Draws",
     "date": "2026-12-15", "url": DRAWS, "pinned": True},
    {"name": "2026 OC JC Bulleen Tennis Club Summer Tournament", "date": "2026-12-19",
     "url": TOURNAMENT, "ball": "?", "divisionCount": 3, "saw_divisions": True},
]

kept = dedupe_by_tournament(bulleen)
check("they collapse to one", len(kept), 1)
check("the harvested record wins over the pinned ones", bool(kept and not kept[0].get("pinned")), True)
check("and it keeps its ball field", "ball" in (kept[0] if kept else {}), True)

# And the live file is clean now.
live = [e for e in json.loads((ROOT / "events.json").read_text())["events"]
        if "bulleen tennis club summer" in e["name"].lower()]
check("the shipped events.json lists Bulleen once", len(live), 1)
check("with the colour the calendar states", (live[0].get("ball") if live else None), "yellow")

# A tournament with no id in its URL is never merged away.
plain = [{"name": "A", "url": ""}, {"name": "B", "url": ""}]
check("events without a tournament id are all kept", len(dedupe_by_tournament(plain)), 2)

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
