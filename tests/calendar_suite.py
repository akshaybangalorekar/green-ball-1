"""Calendar merge tests. Run: python tests/calendar_suite.py

The rows below are copied from the live Tennis Australia competitive-play
calendar for the weekend of 19 December 2026 — the weekend Bulleen ran. Bulleen
is listed as Junior / Series: Community with no coloured-ball row, while the
green-ball events that weekend all carry "Type: Coloured Ball Comp | Series:
Green Ball". That is how the app can state a colour instead of showing "?".
"""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ta_calendar  # noqa: E402

src = (ROOT / "events.py").read_text()
ns = {}
exec(compile(src[:src.index("raw_utr = utr_events()")], "events.py", "exec"), ns)
merge_calendar = ns["merge_calendar"]

fails = 0


def check(label, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    print(f"{'PASS' if ok else 'FAIL'}  {label}")
    if not ok:
        print(f"      got  {got!r}\n      want {want!r}")


# Live rows, trimmed to the cells the parser reads.
LIVE = """<table>
<tr><td>19 Dec 2026</td><td>19 Dec 2026</td><td>2026 OC JC Bulleen Tennis Club Summer Tournament Venue: Bulleen Tennis Club, VIC</td><td>Open</td><td>Hard</td><td>M</td><td>Type: Open | Series: Community | Surface: Hard</td></tr>
<tr><td>19 Dec 2026</td><td>19 Dec 2026</td><td>2026 OC JC Bulleen Tennis Club Summer Tournament Venue: Bulleen Tennis Club, VIC</td><td>Junior</td><td>Hard</td><td>M</td><td>Type: Junior | Series: Community | Surface: Hard</td></tr>
<tr><td>19 Dec 2026</td><td>20 Dec 2026</td><td>2026 J125 GBS125 Tassie Christmas Classic Venue: Geilston Bay Tennis Club, TAS</td><td>Junior</td><td>Synthetic Grass</td><td>R</td><td>Type: Junior | Series: Junior | Surface: Synthetic Grass</td></tr>
<tr><td>19 Dec 2026</td><td>20 Dec 2026</td><td>2026 J125 GBS125 Tassie Christmas Classic Venue: Geilston Bay Tennis Club, TAS</td><td>Coloured Ball Comp</td><td>Synthetic Grass</td><td>R</td><td>Type: Coloured Ball Comp | Series: Green Ball | Surface: Synthetic Grass</td></tr>
<tr><td>17 Dec 2026</td><td>20 Dec 2026</td><td>2026 J125 CBC UQ Sport Junior Championships Venue: UQ Tennis Centre, QLD</td><td>Coloured Ball Comp</td><td>Various Surfaces</td><td>M</td><td>Type: Coloured Ball Comp | Series: Green Ball | Surface: Various Surfaces</td></tr>
<tr><td>19 Dec 2026</td><td>19 Dec 2026</td><td>2026 JC Vida Altona Yellow Ball Tournament #4 Venue: Altona Tennis Club, VIC</td><td>Junior</td><td>Clay</td><td>M</td><td>Type: Junior | Series: Community | Surface: Clay</td></tr>
</table>"""

rows = ta_calendar.parse(LIVE)
bulleen = [r for r in rows if "Bulleen" in r["n"]]
check("Bulleen parses from the live table", len(bulleen), 2)
check("Bulleen is a yellow-ball event, not a coloured-ball one",
      {r["ball"] for r in bulleen}, {"yellow"})
check("Bulleen's end date is read", {r["end"] for r in bulleen}, {"2026-12-19"})

green = [r for r in rows if "Tassie" in r["n"]]
check("a green-ball row is green, not red", [r["ball"] for r in green if r["type"] == "Coloured Ball Comp"], ["green"])
check("'coloured ball' is not read as 'red ball'",
      any(r["ball"] == "red" for r in rows), False)

# --- the merge itself -------------------------------------------------------
events = [
    {"name": "2026 OC JC Bulleen Tennis Club Summer Tournament", "date": "2026-12-19",
     "src": "ta", "ball": "?", "url": "https://tournaments.tennis.com.au/sport/tournament?id=x"},
    {"name": "2026 J125 GBS125 Tassie Christmas Classic", "date": "2026-12-19",
     "src": "ta", "ball": "green"},
    {"name": "2026 JC Vida Altona Yellow Ball Tournament #4", "date": "2026-12-19",
     "src": "ta", "ball": "?"},
]
before = len(events)
added, merged = merge_calendar(events, rows)
check("the colour the calendar states replaces the '?'", events[0]["ball"], "yellow")
check("its end date is filled in", events[0]["end"], "2026-12-19")
check("a colour the page already stated is not overwritten", events[1]["ball"], "green")
check("no duplicate row is added for an event already listed", len(events), before)
check("the merge reports what it did", (added, merged), (0, 2))

# An event the finder missed is added, with the keys the rest of the file reads.
missed = [{"n": "2026 JC New Event", "d": "2027-01-10", "end": "2027-01-11",
           "venue": "Somewhere", "state": "VIC", "series": "Community", "ball": "yellow", "type": "Junior"}]
ev2 = []
a2, m2 = merge_calendar(ev2, missed)
check("a missed event is added", (a2, len(ev2)), (1, 1))
check("it uses the same keys as every other event",
      (ev2[0]["date"], ev2[0]["where"]), ("2027-01-10", "Somewhere"))
check("and the sort can read its date", ev2[0]["date"] > "2026-01-01", True)

# Other states are not the Melbourne journey; orange and red are not his level.
other = [{"n": "NSW Thing", "d": "2027-01-01", "state": "NSW", "ball": "green"},
         {"n": "Orange Thing", "d": "2027-01-01", "state": "VIC", "ball": "orange"},
         {"n": "Red Thing", "d": "2027-01-01", "state": "VIC", "ball": "red"}]
ev3 = []
check("other states and younger balls are skipped", merge_calendar(ev3, other), (0, 0))

print(f"\n{fails} failure(s)")
sys.exit(1 if fails else 0)
