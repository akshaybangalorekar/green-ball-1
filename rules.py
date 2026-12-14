"""Pure rules for the harvest. Imported by events.py and by the test suite,
so the tests exercise the real logic rather than a copy of it."""
import re

MAJOR = [
    ("Australian Championships",      r"australian (grasscourt )?championship", "J1000", [12, 14]),
    ("Australian 16U Championships",  r"16/u australian|australian 16",         "J1000", [16]),
    ("Rafa Nadal Tour Masters",       r"rafa nadal|nadal tour masters",         "Masters", [12, 14]),
    ("Victorian State Finals",        r"victorian state final",                 "State", [12, 14, 16]),
    ("Victorian Junior Grasscourt",   r"grasscourt champ",                      "J500",  [12, 14, 16]),
    ("De Minaur Junior Tour",         r"de minaur",                             "J125",  [12, 14]),
]
HANDICAP = re.compile(r"wheelchair|walking tennis|blind|deaf|all abilit|para |para-|special olymp|"
                      r"intellectual|police|fire games|veteran|masters 35|adaptive", re.I)

def age_on(dob_year, today):
    """His age today, given the year he was born and today's date."""
    return today.year - dob_year - ((today.month, today.day) < (6, 9))

def eligible(ages, my_age):
    """12U means 12 and under. No ages stated means we cannot rule it out."""
    if not ages:
        return True, "age not stated"
    if any(my_age <= a for a in ages):
        return True, "fits %dU" % max(ages)
    return False, "only %dU" % max(ages)

def is_major(name):
    for label, pat, tier, ages in MAJOR:
        if re.search(pat, name or "", re.I):
            return {"label": label, "tier": tier, "ages": ages}
    return None

def is_handicap(name, blob=""):
    return bool(HANDICAP.search((name or "") + " " + (blob or "")))

def tier_of(name, src="ta"):
    n = name or ""
    if re.search(r"\bj?1000\b|national", n, re.I): return "J1000"
    if re.search(r"\bj?500\b", n, re.I): return "J500"
    if re.search(r"\bj?250\b", n, re.I): return "J250"
    if re.search(r"\bj?125\b", n, re.I): return "J125"
    if re.search(r"\bjds\b", n, re.I): return "JDS"
    if re.search(r"\bjc\b", n, re.I): return "JC"
    if re.search(r"\butr\b", n, re.I): return "UTR"
    return "OPEN"

def ball_of(name, page=""):
    n = (name or "").lower()
    if "yellow ball" in n: return "yellow"
    if "green ball" in n: return "green"
    p = page or ""
    g = re.search(r"green ball", p, re.I); y = re.search(r"yellow ball", p, re.I)
    if g and y: return "?"
    if g: return "green"
    if y: return "yellow"
    return "?"

def region_of(km_from_mel, km_from_mumbai=None, km_from_bangalore=None):
    if km_from_mumbai is not None and km_from_mumbai <= 60: return "mumbai"
    if km_from_bangalore is not None and km_from_bangalore <= 60: return "bangalore"
    if km_from_mel is not None: return "victoria"
    return "other"

def keep(ev, my_age):
    """The single decision: does this event belong in the list?"""
    if is_handicap(ev.get("name"), ev.get("blob")):
        return False, "handicap category"
    ok, why = eligible(ev.get("ages") or [], my_age)
    if not ok:
        return False, why
    if ev.get("region") == "other":
        return False, "outside every region"
    return True, why


STOP = {"the","and","of","a","an","tournament","tournaments","open","event","events",
        "series","2026","2027","2028","2025","junior","juniors","tennis","club","inc"}
NOTABLE = re.compile(r"championship|final|masters|invitational|national|state|grasscourt|"
                     r"australian|champ\b", re.I)

def tokens(name):
    return {w for w in re.split(r"[^a-z0-9]+", (name or "").lower()) if w and w not in STOP and len(w) > 2}

def series_key(name):
    """Same words in any order means the same series — no hard pattern."""
    return " ".join(sorted(tokens(name)))

def categorised(name, categories):
    """A category applies if every meaningful word of its series is in this name."""
    mine = tokens(name)
    for key, cat in (categories or {}).items():
        want = set(key.split())
        if want and want <= mine:
            return cat
    return None

def is_uncertain(ev, categories):
    """No tier we can read, but a name that suggests it matters."""
    if categorised(ev.get("name"), categories):
        return False
    if rules_tier_known(ev.get("name")):
        return False
    return bool(NOTABLE.search(ev.get("name") or ""))

def rules_tier_known(name):
    n = name or ""
    return bool(re.search(r"\bj?\d{3,4}\b|\bjds\b|\bjc\b", n, re.I))


# Circles that together cover Victoria, instead of one radius around Melbourne.
CIRCLES = [(-37.81, 144.96, 80),   # Melbourne
           (-38.15, 144.36, 80),   # Geelong
           (-37.56, 143.86, 80),   # Ballarat
           (-36.76, 144.28, 80),   # Bendigo
           (-36.38, 145.40, 100),  # Shepparton
           (-38.19, 146.54, 100),  # Traralgon
           (-36.36, 146.31, 100),  # Wangaratta
           (-36.72, 142.20, 100),  # Horsham
           (-38.38, 142.48, 100),  # Warrnambool
           (-37.05, 147.00, 100)]  # Omeo / east Gippsland

VIC = (-39.20, -33.98, 140.96, 150.05)   # lat min, lat max, lng min, lng max

def in_victoria(lat, lng):
    """A box around the state. Coarse, but it keeps NSW and SA out."""
    if lat is None or lng is None:
        return None                      # unknown, not excluded
    a, b, c, d = VIC
    return a <= lat <= b and c <= lng <= d

OTHER_STATE = re.compile(r"\bNSW\b|new south wales|\bSA\b|south australia|\bTAS\b|tasmania|"
                         r"\bQLD\b|queensland|\bWA\b|western australia|northern territory", re.I)

def victoria_reason(lat, lng, place=""):
    """Why an event is kept or dropped, for the log.

    The place text is trusted first: border towns like Albury (NSW) and Wodonga
    (VIC) sit 4 km apart and no bounding box can separate them.
    """
    if OTHER_STATE.search(place or ""):
        return False, "another state — " + place[:40]
    v = in_victoria(lat, lng)
    if v is True:
        return True, "in Victoria"
    if v is None:
        return True, "location unknown — kept"
    if re.search(r"\bVIC\b|victoria", place or "", re.I):
        return True, "named Victoria"
    return False, "outside Victoria"


# ---------- adaptive date windows: never trust a full page ----------
def split(start, end):
    """Halve a date range, sharing the boundary day so nothing falls between."""
    if start >= end:
        return []
    mid = start + (end - start) // 2
    return [(start, mid), (mid, end)]

def plan(start, end, count_fn, cap=40, depth=0):
    """Return the windows that are known complete (fewer than cap results).

    count_fn(a, b) says how many events a window returns. A window at the cap is
    assumed truncated and split; overlapping by a day means an event on the
    boundary appears in both and is de-duplicated later, never lost.
    """
    n = count_fn(start, end)
    if n < cap or start >= end or depth > 12:
        return [(start, end)]
    out = []
    for a, b in split(start, end):
        out.extend(plan(a, b, count_fn, cap, depth + 1))
    return out

def covered(windows, day):
    return any(a <= day <= b for a, b in windows)
