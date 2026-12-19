"""Harvest junior tournaments near Carnegie 3163 from UTR and Tennis Australia."""
import json
import pathlib, re, math, datetime, zoneinfo
import rules, urllib.request, urllib.parse, time

DEFAULT_HOME = (-37.8447, 145.0694)   # Carnegie 3163
HOME = DEFAULT_HOME
HOME_CLUBS = []
UTR_CLUBS = {}
REJECTED = []   # what never reaches the app, and why
try:
    _cats = json.loads(pathlib.Path("state.json").read_text()).get("categories") or {}
except Exception:
    _cats = {}

today_iso = datetime.datetime.now(zoneinfo.ZoneInfo("Australia/Melbourne")).date().isoformat()   # chosen in the app; their events always show, whatever the registration state


def load_home():
    """The suburb set in the app wins; the hardcoded default is only a fallback."""
    global HOME
    try:
        state = json.loads(pathlib.Path("state.json").read_text())
        place = (state.get("home") or "").strip()
    except Exception:
        place = ""
    if place:
        coords = geocode(place)
        if coords:
            HOME = coords
            print(f"Home set to {place} {coords}")
            return
        print(f"Could not locate {place!r} — using the default")
    HOME = DEFAULT_HOME
    print(f"Home default Carnegie {HOME}")
MY_UTR = float(__import__("os").environ.get("MY_UTR", "1.6"))
UTR_MIN = max(0.0, round(MY_UTR - 1.0, 1))
UTR_MAX = round(MY_UTR + 2.0, 1)
RADIUS_KM = 60
UA = {"User-Agent": "Mozilla/5.0 (compatible; AdvantageApp/1.0)", "Accept": "application/json"}

def km(a, b):
    R = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    h = math.sin((la2-la1)/2)**2 + math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 2*R*math.asin(math.sqrt(h))

def jget(url):
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        print("GET failed:", type(e).__name__, str(e)[:80])
        return None

# ---------- UTR (public JSON API) ----------

def fetch_html(url):
    """Plain page text, for event and draws pages."""
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml"})
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as exc:
        print("page fetch failed:", type(exc).__name__, str(exc)[:60])
        return ""

def mel_date(utc):
    """UTR gives eventStartUtc; the date a family cares about is the Melbourne one.
    2026-12-11T23:00:00Z is 12 December in Melbourne, not the 11th."""
    if not utc:
        return None
    try:
        t = datetime.datetime.fromisoformat(utc.replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=datetime.timezone.utc)
        return t.astimezone(zoneinfo.ZoneInfo("Australia/Melbourne")).date().isoformat()
    except Exception:
        return (utc or "")[:10] or None


def find_band(obj):
    """Any numeric utrMin/utrMax anywhere in the event, including inside divisions."""
    lo = hi = None
    stack = [obj]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            for k, v in o.items():
                kl = k.lower()
                if isinstance(v, (int, float)) and "utr" in kl:
                    if "min" in kl:
                        lo = v if lo is None else min(lo, v)
                    elif "max" in kl:
                        hi = v if hi is None else max(hi, v)
                elif isinstance(v, (dict, list)):
                    stack.append(v)
        elif isinstance(o, list):
            stack.extend(o)
    return lo, hi


def load_clubs():
    """The clubs picked in the app — objects of {id, name}, never hardcoded."""
    global HOME_CLUBS
    try:
        state = json.loads(pathlib.Path("state.json").read_text())
        raw = state.get("clubs") or []
        HOME_CLUBS = []
        for c in raw:
            if isinstance(c, dict) and (c.get("name") or "").strip():
                HOME_CLUBS.append({"id": c.get("id"), "name": c["name"].strip()})
            elif isinstance(c, str) and c.strip():
                HOME_CLUBS.append({"id": None, "name": c.strip()})
    except Exception:
        HOME_CLUBS = []
    print(f"Home clubs: {[(c['id'], c['name'][:30]) for c in HOME_CLUBS]}")


def utr_club_events(clubs):
    """Events for the clubs chosen in the app.

    UTR has no public club lookup — /v2/clubs needs a token and /v2/search/clubs
    returns nothing — so each club is used as a text search over events. That is
    the only route that finds events like "East Malvern Tennis Club - Club
    Championships 2026", which are members-only and never appear in the
    open-registration search.
    """
    out, seen = [], set()
    for c in clubs or []:
        term = (c.get("name") if isinstance(c, dict) else str(c)) or ""
        term = term.strip()
        if len(term) < 3:
            continue
        # UTR's search is phrase based, so "Malvern East" returns nothing even though
        # "East Malvern Tennis Club" exists. Query on the most distinctive word and do
        # the word matching ourselves, so word order never matters.
        words = [w for w in re.split(r"[^A-Za-z0-9]+", term.lower()) if len(w) > 2]
        if not words:
            continue
        search_term = sorted(words, key=len, reverse=True)[0]
        q = urllib.parse.urlencode({"top": 20, "searchOrigin": "searchPage",
                                    "showTennisContent": "true", "showPickleballContent": "false",
                                    "query": search_term})
        data = jget(f"https://api.utrsports.net/v2/search/events?{q}")
        if not data:
            print(f"club '{term}': no response")
            continue
        hits = data.get("hits", [])
        kept = 0
        for h in hits:
            src = h.get("source") or {}
            name = (src.get("name") or "").strip()
            loc = (src.get("eventLocations") or [{}])[0]
            blob = " ".join([name, str(loc.get("name") or ""),
                             str((src.get("club") or {}).get("name") or "")]).lower()
            if words and not all(w in blob for w in words):
                continue
            sch = src.get("eventSchedule") or {}
            start_d = mel_date(sch.get("eventStartUtc"))
            if not start_d or not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            lat, lng = loc.get("lat"), loc.get("lng")
            d = km(HOME, (lat, lng)) if lat is not None and lng is not None else None
            name_hit = bool(words) and all(w in name.lower() for w in words)
            if d is None or d > RADIUS_KM:
                # the stored coordinate is often the club's billing address; measure
                # from the suburb in the club name instead of dropping the distance
                guess = geocode(term + ", Victoria, Australia")
                if guess:
                    d = km(HOME, guess)
                # UTR sometimes carries the club's billing address, not the courts
                # (East Malvern's championships read 178 km). Only trust a far-away
                # distance against an event that does NOT name the club in its title.
                if not name_hit:
                    continue
                if d is not None and d > RADIUS_KM:
                    d = None                   # still implausible, claim no distance
            out.append({
                "name": name, "date": start_d, "src": "utr", "t": "CLUB", "club": True,
                "clubId": (src.get("club") or {}).get("id"),
                "clubName": (src.get("club") or {}).get("name"),
                "km": round(d, 1) if d is not None else None,
                "id": src.get("id"),

            })
            kept += 1
        print(f"club '{term}' (searched '{search_term}'): {len(hits)} hits, {kept} kept")

    # any event whose own coordinate was unusable borrows the club's other distances
    by_club = {}
    for e in out:
        if e.get("km") is not None and e.get("clubId") is not None:
            by_club.setdefault(e["clubId"], []).append(e["km"])
    for e in out:
        if e.get("km") is None and e.get("clubId") in by_club:
            known = sorted(by_club[e["clubId"]])
            e["km"] = known[len(known) // 2]
            e["kmNote"] = "from your other events at this club"
    return out


def utr_events():
    out = []
    base = ("https://api.utrsports.net/v2/search/events?top=100&searchOrigin=searchPage"
            "&showTennisContent=true&showPickleballContent=false&eventState=open_registration"
            f"&utrMin={UTR_MIN}&utrMax={UTR_MAX}&utrType=verified&utrTeamType=singles"
            f"&latitude={HOME[0]}&longitude={HOME[1]}&distance=50")
    data = jget(base)
    # Victoria is wider than one circle: ask around each major centre.
    _extra = []
    for _lat, _lng, _km in rules.CIRCLES:
        _u = ("https://api.utrsports.net/v2/search/events?top=100&searchOrigin=searchPage"
              "&showTennisContent=true&showPickleballContent=false&eventState=open_registration"
              f"&utrMin={UTR_MIN}&utrMax={UTR_MAX}&utrType=verified&utrTeamType=singles"
              f"&latitude={_lat}&longitude={_lng}&distance={_km}")
        _d = jget(_u)
        if _d and _d.get("hits"):
            _extra.extend(_d["hits"])
    _seen_ids = set()
    _merged = []
    for _h in (data.get("hits") or []) + _extra:
        _i = ((_h.get("source") or {}).get("id"))
        if _i in _seen_ids:
            continue
        _seen_ids.add(_i)
        _merged.append(_h)
    data["hits"] = _merged
    data = jget(base)
    # The radius search does not rank by distance and the UTR band filter drops
    # events with no band at all, so green-ball and Hot Shots events fall out.
    # Ask for them by name as well.
    for term in ("Hot Shots", "Green Ball"):
        q = urllib.parse.urlencode({"top": 40, "searchOrigin": "searchPage",
                                    "showTennisContent": "true", "showPickleballContent": "false",
                                    "query": term, "latitude": HOME[0], "longitude": HOME[1],
                                    "distance": 50})
        extra = jget(f"https://api.utrsports.net/v2/search/events?{q}") or {}
        if data and extra.get("hits"):
            seen = {((h.get("source") or {}).get("id")) for h in data.get("hits", [])}
            for h in extra["hits"]:
                if ((h.get("source") or {}).get("id")) not in seen:
                    data["hits"].append(h)
    # UTR marks many junior and Hot Shots match-play events as unverified, so a
    # verified-only search never returns them. Ask again without that filter.
    loose = base.replace("&utrType=verified", "")
    extra = jget(loose) or {}
    if data and extra.get("hits"):
        seen = {((h.get("source") or {}).get("id")) for h in data.get("hits", [])}
        for h in extra["hits"]:
            if ((h.get("source") or {}).get("id")) not in seen:
                data["hits"].append(h)
    if not data:
        return out
    for h in data.get("hits", []):
        src = h.get("source") or {}
        _c = src.get("club") or {}
        if _c.get("id") and _c.get("name"):
            UTR_CLUBS[_c["id"]] = _c["name"]
        loc = (src.get("eventLocations") or [{}])[0]
        lat, lng = loc.get("lat"), loc.get("lng")
        if lat is None or lng is None:
            continue
        d = km(HOME, (lat, lng))
        _ok, _why = rules.victoria_reason(lat, lng, str(loc.get("display") or ""))
        if not _ok:
            REJECTED.append({"name": (src.get("name") or "").strip(), "reason": _why})
            continue
        if d > 500:
            REJECTED.append({"name": (src.get("name") or "").strip(),
                             "reason": f"{round(d)} km away — outside {RADIUS_KM} km"})
            continue
        _b = find_band(src)
        sch = src.get("eventSchedule") or {}
        start = mel_date(sch.get("eventStartUtc"))
        details = src.get("details") or ""
        info = {}
        m = re.search(r"number of matches\s*:?\s*([^\n]{3,60})", details, re.I)
        if m: info["matches"] = m.group(1).strip()[:60]
        m = re.search(r"\bformat\s*:?\s*([^\n]{3,120})", details, re.I)
        if m: info["format"] = m.group(1).strip()[:120]
        m = re.search(r"\bage\s*:?\s*([^\n]{2,40})", details, re.I)
        if m: info["age"] = m.group(1).strip()[:40]
        m = re.search(r"\btime\s*:?\s*([^\n]{3,40})", details, re.I)
        if m: info["time"] = m.group(1).strip()[:40]
        m = re.search(r"\bstandard\s*:?\s*([^\n]{3,160})", details, re.I)
        if m: info["standard"] = m.group(1).strip()[:160]
        if re.search(r"verified", details, re.I): info["verified"] = True
        # a stated minimum age rules him out; "under" means a maximum, not a minimum
        min_age = min_age_from(info.get("age", ""))
        # ages and ball colour for UTR events, taken from the description text
        blob = (details or "") + " " + (src.get("name") or "")
        _ages = sorted({int(a) for a in re.findall(r"\b(?:U|Under\s?)(\d{2})\b", blob)})
        if not _ages:
            _m = re.search(r"\b(\d{1,2})\s*(?:and|&)\s*under\b", blob, re.I)
            if _m:
                _ages = [int(_m.group(1))]
        _ball = ("green" if re.search(r"green ball", blob, re.I)
                 else "yellow" if re.search(r"yellow ball", blob, re.I) else "?")
        out.append({
            "ages": _ages,
            "ball": _ball,
            "name": (src.get("name") or "Event")[:110],
            **({"info": info} if info else {}),
            **({"dropped": f"minimum age {min_age} — he is {AGE}"} if (min_age and min_age > AGE) else {}),
            "date": start,
            "url": f"https://app.utrsports.net/events/{src.get('id')}",
            "src": "utr",
            "km": round(d),
            "where": loc.get("cityName") or loc.get("display") or "",
            "utrMin": _b[0], "utrMax": _b[1],
            "regEnd": (sch.get("registrationEndUtc") or "")[:10] or None,
        })
    return out

# ---------- Tennis Australia (needs a browser) ----------
_GEO = {}

def geocode(place):
    """Suburb -> lat/lng via OpenStreetMap, cached for the run."""
    if not place or place in _GEO:
        return _GEO.get(place)
    q = urllib.parse.urlencode({"q": f"{place}, Australia", "format": "json", "limit": 1,
                                "addressdetails": 1})
    try:
        req = urllib.request.Request(f"https://nominatim.openstreetmap.org/search?{q}",
                                     headers={"User-Agent": "AdvantageApp/1.0 (tennis team app)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            hits = json.loads(r.read().decode())
        if hits and "Victoria" in (hits[0].get("display_name") or ""):
            _GEO[place] = (float(hits[0]["lat"]), float(hits[0]["lon"]))
        else:
            _GEO[place] = None
    except Exception:
        _GEO[place] = None
    return _GEO[place]


def ta_events():
    """Read the tournament cards: name, venue and DD/MM/YYYY dates are all in the card text."""
    from playwright.sync_api import sync_playwright
    # one month at a time, so a month's results always fit on the first page
    WINDOWS = []
    cur = datetime.date.today()
    for _ in range(9):
        first = cur.replace(day=1)
        nxt = (first + datetime.timedelta(days=32)).replace(day=1)
        WINDOWS.append((max(first, datetime.date.today()).isoformat(),
                        (nxt - datetime.timedelta(days=1)).isoformat()))
        cur = nxt
    found = {}
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--no-sandbox"])
        pg = b.new_page(viewport={"width": 1280, "height": 1600})
        for start_d, end_d in WINDOWS:
            url = ("https://tournaments.tennis.com.au/find/tournament"
                   f"?DateFilterType=0&StartDate={start_d}&EndDate={end_d}&Distance=500")
            cards = []
            for attempt in range(2):          # retry a month once if it comes back empty
                try:
                    pg.goto(url, wait_until="domcontentloaded", timeout=90000)
                    pg.wait_for_timeout(7000 + attempt * 6000)
                    cards = pg.eval_on_selector_all("a[href*='tournament?id=']", """els => els.map(e => ({
                        href: e.href,
                        card: (e.closest('li,div,article')?.innerText || '').trim()
                    }))""")
                except Exception as e:
                    print("TA list failed:", type(e).__name__)
                    cards = []
                if cards:
                    break
            print(f"  month {start_d[:7]}: {len(cards)} cards")
            # 40 is the page cap — a full page means the month is truncated, so split it into weeks
            if len(cards) >= 40:
                d0 = datetime.date.fromisoformat(start_d)
                d1 = datetime.date.fromisoformat(end_d)
                weeks = []
                cur = d0
                while cur <= d1:
                    wk_end = min(cur + datetime.timedelta(days=6), d1)
                    weeks.append((cur.isoformat(), wk_end.isoformat()))
                    cur = wk_end + datetime.timedelta(days=1)
                extra = []
                # measure every window: a window that comes back full is truncated,
                # and a single day that is full means halving cannot help
                for ws, we in weeks:
                    wurl = ("https://tournaments.tennis.com.au/find/tournament"
                            f"?DateFilterType=0&StartDate={ws}&EndDate={we}&Distance=500")
                    try:
                        pg.goto(wurl, wait_until="domcontentloaded", timeout=90000)
                        pg.wait_for_timeout(6000)
                        wk = pg.eval_on_selector_all("a[href*='tournament?id=']", """els => els.map(e => ({
                            href: e.href,
                            card: (e.closest('li,div,article')?.innerText || '').trim()
                        }))""")
                    except Exception:
                        wk = []
                    extra.extend(wk)
                seen = {c["href"] for c in cards}
                added = [c for c in extra if c["href"] not in seen]
                if added:
                    print(f"    week {ws}..{we}: {len(cards)} cards, recovered {len(added)}")
                    if len(cards) >= 40:
                        print(f"    ! week {ws}..{we} hit the cap — still truncated")
                    cards.extend(added)
            for c in cards:
                gid = re.search(r"id=([0-9A-Fa-f-]{36})", c["href"])
                if not gid or gid.group(1) in found:
                    continue
                lines = [l.strip() for l in c["card"].split("\n") if l.strip()]
                if not lines:
                    continue
                name = lines[0][:110]
                venue = ""
                for l in lines[1:3]:
                    if "|" in l:
                        venue = l.split("|")[-1].strip()
                        break
                dm = re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", c["card"])
                date = None
                if dm:
                    try:
                        date = datetime.date(int(dm.group(3)), int(dm.group(2)), int(dm.group(1))).isoformat()
                    except ValueError:
                        date = None
                if not date:
                    continue
                found[gid.group(1)] = {"name": name, "date": date, "url": c["href"],
                                       "src": "ta", "km": None, "where": venue or "Melbourne"}
        b.close()
    kept = []
    for e in found.values():
        time.sleep(1.1)
        pt = geocode(e["where"])
        if not pt:
            continue
        d = km(HOME, pt)
        if d > RADIUS_KM:
            continue
        e["km"] = round(d)
        kept.append(e)
    print("TA within radius:", len(kept), "of", len(found))
    return kept

today = datetime.date.today().isoformat()

# --- eligibility: junior, enterable by an 11-year-old ---
BAD = re.compile(r"wheelchair|police|fire games|veteran|senior|invitational|walking tennis|"
                 r"blind|deaf|special olympics|masters|\b1[68]u\b|\bopen age\b", re.I)
GOOD = re.compile(r"\bjds\b|\bjc\b|j\d{3}|junior|juniors|\b1[024]u\b|\b\d{2}u\b|boys|girls|"
                  r"matchplay|match play|green ball|coloured ball|hot shots|development", re.I)
GREEN = re.compile(r"green ball|green-ball|coloured ball|red ball|orange ball|hot shots", re.I)

AGE = 11          # his age now
# anything from here down is other tournaments, not this one
CUT = re.compile(r"\n\s*(other events|other tournaments|related events|you may also like|"
                 r"nearby events|more events|other competitions|similar events)\s*\n", re.I)

def min_age_from(text):
    """Smallest age the event accepts, or None when it states a maximum instead."""
    if not text or re.search(r"under|\bu\s?\d", text, re.I):
        return None
    m = (re.search(r"(\d{1,2})\s*(?:yo|y/o|yrs?|years?)?\s*(?:minimum|min\b)", text, re.I)
         or re.search(r"(\d{1,2})\s*\+", text)
         or re.search(r"(?:minimum age|aged?)\s*(\d{1,2})", text, re.I)
         or re.search(r"(\d{1,2})\s*(?:and over|or over|\+)", text, re.I))
    return int(next(g for g in m.groups() if g)) if m else None


def this_event_only(text):
    return CUT.split(text)[0]
ADAPTIVE_NAME = re.compile(r"wheelchair|walking tennis|blind|deaf|all abilities|para[- ]|"
                           r"special olympics|intellectual|police|fire games|veterans|masters", re.I)
ADAPTIVE_PAGE = re.compile(r"wheelchair tennis|walking tennis|all abilities|special olympics|"
                           r"blind tennis|deaf tennis|intellectual disability", re.I)
BAD_PAGE = re.compile(r"members only|invitation only|invitational|1 point slam", re.I)

def verify_on_page(pg, e):
    """Read the event's own block. Include only if a junior division he can enter is listed."""
    try:
        pg.goto(e["url"], wait_until="domcontentloaded", timeout=45000)
        pg.wait_for_timeout(2200)
        texts = [pg.inner_text("body")]
        # walk every one of the event's own tabs before deciding anything
        TABS = ("Overview", "Matches", "Players", "Draws", "Events", "Factsheet")
        clicked = []
        for label in TABS:
            try:
                el = pg.query_selector(f"text={label}")
                if el:
                    el.click(timeout=4000)
                    pg.wait_for_timeout(1800)
                    texts.append(pg.inner_text("body"))
                    clicked.append(label)
            except Exception:
                continue
        block = "\n".join(dict.fromkeys(this_event_only(t) for t in texts))[:20000]
        # did we actually reach a page that lists divisions?
        e["saw_divisions"] = bool(
            re.search(r"\bdivision", block, re.I)
            or re.search(r"\b(?:U|Under\s?)(?:1[02468])\b", block)
        )
        e["tabs_read"] = clicked
    except Exception as ex:
        e["unverified"] = True
        return e, None          # a technical failure must not delete an event
    if ADAPTIVE_NAME.search(e["name"]) or ADAPTIVE_PAGE.search(block):
        return e, "adaptive or police event"
    # the page states its own dates in the timeline block
    MONTHS = dict(jan=1, feb=2, mar=3, apr=4, may=5, jun=6, jul=7, aug=8, sep=9, oct=10, nov=11, dec=12)
    def grab(label):
        m = re.search(label + r"[^\d]{0,60}(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s*(\d{4})?", block, re.I)
        if not m:
            return None
        mon = MONTHS.get(m.group(2).lower()[:3])
        if not mon:
            return None
        year = int(m.group(3)) if m.group(3) else int((e.get("date") or "2027-01-01")[:4])
        try:
            d = datetime.date(year, mon, int(m.group(1)))
        except ValueError:
            return None
        # a deadline without a year is almost always before the tournament
        if not m.group(3) and e.get("date") and d.isoformat() > e["date"]:
            try:
                d = datetime.date(year - 1, mon, int(m.group(1)))
            except ValueError:
                return None
        return d.isoformat()
    close = grab(r"closing deadline")
    if close:
        e["regEnd"] = close
    opens = grab(r"entry opens")
    if opens:
        e["opens"] = opens
    # the Events tab is a table: Name <tab> Draws <tab> Entries
    divs = []
    for line in block.split("\n"):
        parts = line.split("\t")
        if len(parts) == 3 and parts[1].strip().isdigit() and parts[2].strip().isdigit():
            nm2 = parts[0].strip()
            if re.search(r"(U|Under\s?)?1[02]\b", nm2, re.I) and re.search(r"singles|\bBS\b|\bGS\b|\bS\b", nm2, re.I):
                low = nm2.lower()
                ball = "green" if "green" in low else "orange" if ("orange" in low or "red" in low) else "yellow"
                divs.append({"name": nm2[:40], "entries": int(parts[2]), "ball": ball})
    if divs:
        e["u12"] = divs
    nm = re.search(r"\bevents\b[^\d]{0,20}(\d{1,2})\s*\n", block, re.I)
    if nm:
        e["divisionCount"] = int(nm.group(1))
    ages = sorted({int(a) for a in re.findall(r"\b(?:U|Under\s?)(\d{2})\b", block)})
    over = re.search(r"(\d{1,2})\s*(?:years?|yrs?)\s*(?:and|&)\s*over", block, re.I)
    min_age = int(over.group(1)) if over else None
    e["ages"] = ages
    # The event's own name is the strongest signal; the page mentions both
    # colours constantly (menus, other divisions), so it cannot be trusted alone.
    _nm = (e.get("name") or "").lower()
    _blk = block or ""
    if "yellow ball" in _nm:
        e["ball"] = "yellow"
    elif "green ball" in _nm:
        e["ball"] = "green"
    elif re.search(r"green ball", _blk, re.I) and re.search(r"yellow ball", _blk, re.I):
        e["ball"] = "?"          # both colours on the page — cannot tell
    elif re.search(r"green ball", _blk, re.I):
        e["ball"] = "green"
    elif re.search(r"yellow ball", _blk, re.I):
        e["ball"] = "yellow"
    else:
        e["ball"] = "?"
    # invitation language means he cannot enter, whatever divisions exist
    invite = re.search(r"do not sign up until|by invitation only|invitation only|entry by invitation", block, re.I)
    if invite:
        print("   invitation wording:", invite.group(0)[:60])
        return e, "invitation only"
    # a published junior division wins over members-only wording
    if {12, 14, 16, 18} & set(ages):
        if re.search(r"members only", block, re.I):
            e["note"] = "members only — check before entering"
        return e, None
    bad = BAD_PAGE.search(block)
    if bad:
        return e, "page says: " + bad.group(0)
    if min_age is not None and AGE < min_age:
        return e, f"only {min_age} years and over"
    if not ages and GOOD.search(e["name"]):
        return e, None          # no division published yet, but it is a junior event
    if ages:
        return e, "only " + "/".join(str(a) + "U" for a in ages) + " divisions — nothing he can enter"
    if not e.get("saw_divisions"):
        # we never reached a page that lists divisions — do not call it ineligible
        e["note"] = "divisions not shown on the event pages — check before entering"
        return e, None
    return e, "no 12U, 14U or 16U division — nothing he can enter"


def dedupe_key(e):
    return (re.sub(r"[^a-z0-9]", "", e["name"].lower())[:26], e["date"])


_TID = re.compile(r"[?&]id=([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", re.I)


def tournament_id(url):
    """The GUID in a Tennis Australia URL — the same tournament whatever page it is."""
    m = _TID.search(url or "")
    return m.group(1).lower() if m else ""


def clean_pinned_title(t):
    """A page title carries the site name. "2026 OC JC Bulleen ... | All Tournaments
    – Tennis Australia" is the same event as "2026 OC JC Bulleen ..."."""
    t = re.sub(r"\s*[|\u2013\u2014-]\s*All Tournaments.*$", "", t or "", flags=re.I)
    t = re.sub(r"^All Tournaments\s*[\u2013\u2014-]\s*Tennis Australia\s*[\u2013\u2014-]\s*", "", t, flags=re.I)
    t = re.sub(r"\s*[|\u2013\u2014-]\s*Draws\s*$", "", t, flags=re.I)
    t = re.sub(r"\s*[|\u2013\u2014-]\s*Tennis Australia\s*$", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


def sane_date(d):
    """A date scraped off a page can be a footer year: one pinned event came back
    as 2011-10-31. Only keep a date close to today."""
    if not d:
        return None
    try:
        return d if abs(int(str(d)[:4]) - int(today_iso[:4])) <= 2 else None
    except Exception:
        return None


def merge_calendar(events, rows, state="VIC"):
    """Fold the competitive-play calendar into the list.

    The calendar is the only source that states both an end date and the ball
    series. It used to be add-only, so an event the finder already had (Bulleen)
    never picked either up, and a row it did add used the keys "d"/"s" while
    everything else reads "date"/"where" — the first added row would have crashed
    the sort. Both are fixed here.
    """
    def key(n):
        return re.sub(r"[^a-z0-9]+", "", (n or "").lower())

    by_key = {key(e.get("name")): e for e in events}
    added = merged = 0
    for r in rows or []:
        if r.get("state") and r["state"] != state:
            continue                       # the Melbourne journey stays Victorian
        if r.get("ball") in ("orange", "red"):
            continue                       # not his level yet
        k = key(r.get("n"))
        if not k:
            continue
        e = by_key.get(k)
        if e is not None:
            changed = False
            if r.get("end") and not e.get("end"):
                e["end"] = r["end"]; changed = True
            if r.get("ball") and (not e.get("ball") or e.get("ball") == "?"):
                e["ball"] = r["ball"]; changed = True
            if r.get("series") and not e.get("series"):
                e["series"] = r["series"]; changed = True
            if changed:
                merged += 1
            continue
        new = {"name": r["n"], "src": "ta", "date": r["d"], "end": r.get("end") or "",
               "where": r.get("venue") or "", "ball": r.get("ball") or "",
               "series": r.get("series") or "", "state": r.get("state") or "",
               "url": "", "dropped": None, "calendar": True}
        events.append(new)
        by_key[k] = new
        added += 1
    return added, merged

def dedupe_by_tournament(events):
    """One tournament arrives up to three ways: harvested, a pinned tournament link,
    and a pinned draws link. Keep the fullest record, drop the rest."""
    def rank(e):
        return (1 if not e.get("pinned") else 0,
                1 if e.get("ball") else 0,
                1 if e.get("divisionCount") else 0,
                1 if e.get("saw_divisions") else 0,
                len(e.get("name") or ""))
    out, at = [], {}
    for e in events:
        tid = tournament_id(e.get("url"))
        if not tid:
            out.append(e)
            continue
        if tid not in at:
            at[tid] = len(out)
            out.append(e)
        elif rank(e) > rank(out[at[tid]]):
            out[at[tid]] = e
    return out


load_home()
load_clubs()
raw_utr = utr_events()
club_events = utr_club_events(HOME_CLUBS)
print(f"Club events at your clubs: {len(club_events)} | clubs seen: {len(UTR_CLUBS)}")
raw_ta = ta_events()
pool = []
for e in raw_utr + raw_ta:
    if not e["date"]:
        print("DROP no date:", e["name"][:50]); continue
    if e["date"] < today:
        print("DROP past:", e["date"], e["name"][:50]); continue
    pool.append(e)
kept = {}
from playwright.sync_api import sync_playwright
with sync_playwright() as _pw:
    _b = _pw.chromium.launch(args=["--no-sandbox"])
    _pg = _b.new_page()
    for e in sorted(pool, key=lambda x: x["src"] != "utr"):
        e, why = verify_on_page(_pg, e)
        if why:
            if "adaptive" in str(why):
                print(f"HIDE adaptive: {e['name'][:50]}")
                REJECTED.append({"name": e["name"], "reason": "disability or adaptive category"})
                continue
            e["dropped"] = why
            print(f"TAGGED dropped ({why}):", e["name"][:48])
        kept.setdefault(dedupe_key(e), e)
    _b.close()
events = list(kept.values())

# categories learned in the app: tier and major, matched on words in any order
for _e in events:
    _c = rules.categorised(_e.get("name"), _cats)
    if _c:
        _e["t"] = _c.get("tier") or _e.get("t")
        if _c.get("major"):
            _e["major"] = True
    if rules.is_major(_e.get("name")):
        _e["major"] = True

# events we cannot classify: shown in the card, and in the list only when near
uncertain = []
for _e in list(events):
    if rules.is_uncertain(_e, _cats):
        uncertain.append({k: _e.get(k) for k in ("name", "date", "url", "src", "km", "where")})
        if (_e.get("km") or 999) > 60:
            events.remove(_e)
print(f"uncertain: {len(uncertain)}")

# keep what the last run found: a listing page that misses an event must not
# make it disappear. Each missing event is re-checked on its own page.
try:
    _prev_events = json.loads(pathlib.Path("events.json").read_text()).get("events") or []
except Exception:
    _prev_events = []
if _prev_events:
    _now = {(e.get("name") or "").strip().lower() for e in events}
    _carried = 0
    for _old in _prev_events:
        _nm = (_old.get("name") or "").strip()
        if not _nm or _nm.lower() in _now:
            continue
        _u = _old.get("url") or ""
        if not _u:
            continue
        _p = fetch_html(_u)
        if not _p or len(_p) < 500:
            continue
        if re.search(r"not found|no longer available|cancelled", _p, re.I):
            continue
        if _nm[:28].lower() not in _p.lower():
            continue                       # the page no longer mentions it
        _old["carried"] = True             # seen last run, still live upstream
        events.append(_old)
        _now.add(_nm.lower())
        _carried += 1
    if _carried:
        print(f"carried over {_carried} events the listing missed")

# anything the user registered stays in the list, even if the listings lose it
try:
    _state = json.loads(pathlib.Path("state.json").read_text())
    _pinned = _state.get("pinned") or {}
except Exception:
    _pinned = {}
_have = {(e.get("name") or "").strip().lower() for e in events}
_have_ids = {tournament_id(e.get("url")) for e in events} - {""}
_links = list(_state.get("links") or [])
try:
    for _line in pathlib.Path("pinned_links.txt").read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and _line not in _links:
            _links.append(_line)
except Exception:
    pass
for _link in _links[:60]:
    if not _link or not isinstance(_link, str):
        continue
    _page = fetch_html(_link) or ""
    if len(_page) < 300:
        print("link: could not read", _link[-40:])
        continue
    _t = re.search(r"<title[^>]*>([^<]{5,160})</title>", _page, re.I)
    _title = clean_pinned_title(_t.group(1)) if _t else ""
    if not _title or _title.lower() in _have:
        continue
    _tid = tournament_id(_link)
    if _tid and _tid in _have_ids:
        print("link: already listed, not adding a second copy", _link[-40:])
        continue
    _m = re.search(r"(\d{1,2}\s+[A-Z][a-z]{2}\s+\d{2,4})", _page)
    _d = None
    if _m:
        for _f in ("%d %b %y", "%d %b %Y"):
            try:
                _d = datetime.datetime.strptime(_m.group(1), _f).date().isoformat(); break
            except Exception:
                pass
    events.append({"name": _title[:110], "date": sane_date(_d) or today_iso, "src": "ta", "url": _link,
                   "note": "added by you — not in the listings", "pinned": True})
    _have.add(_title.lower())
    if _tid:
        _have_ids.add(_tid)
    print("link: kept", _title[:50])
for _name, _url in _pinned.items():
    if not _name or not _url or _name.strip().lower() in _have:
        continue
    _page = fetch_html(_url) or ""
    if not _page:
        print("pinned: could not read", _name[:40])
        continue
    _m = re.search(r"(\d{1,2}\s+[A-Z][a-z]{2}\s+\d{2,4})", _page)
    _d = None
    if _m:
        for _f in ("%d %b %y", "%d %b %Y"):
            try:
                _d = datetime.datetime.strptime(_m.group(1), _f).date().isoformat(); break
            except Exception:
                pass
    events.append({"name": clean_pinned_title(_name)[:110], "date": sane_date(_d) or today_iso, "src": "ta", "url": _url,
                   "note": "registered — not in the current listings", "pinned": True})
    print("pinned: kept", _name[:44])

# his own club's events are never dropped and never hidden, whatever their state
have = {(e.get("name") or "").strip().lower() for e in events}
for ce in club_events:
    key = (ce.get("name") or "").strip().lower()
    if not key or key in have:
        continue
    ce["note"] = "Your club — members-only or internal entry"
    events.append(ce)
    have.add(key)

events = dedupe_by_tournament(events)   # one tournament, one row
events.sort(key=lambda e: (e["date"], e["src"] != "utr", e["name"]))  # by date, merged
print("after eligibility + dedupe:", len(events), "of", len(pool))

# --- safety guard: never replace a good list with a much smaller one ---
prev = None
try:
    prev = json.loads(pathlib.Path("events.json").read_text())
except Exception:
    pass
if prev and prev.get("count", 0) >= 20 and len(events) < prev["count"] * 0.75:
    print(f"ABORT: harvest found {len(events)} events, previous file had {prev['count']}. "
          "Keeping the previous list.")
    raise SystemExit(0)

# what this run changed, so the app can show a diff
prev_names = {e["name"] for e in (prev.get("events") or [])} if prev else set()
cur_names = {e["name"] for e in events}
club_index = dict(UTR_CLUBS)
for c in HOME_CLUBS:
    club_index[c["id"]] = c["name"]

today_iso = datetime.datetime.now(zoneinfo.ZoneInfo("Australia/Melbourne")).date().isoformat()
for e in events:
    if (e.get("date") or "") < today_iso:
        REJECTED.append({"name": e["name"], "reason": "already played — kept for the record"})

run_report = {
    "added": sorted(cur_names - prev_names)[:60],
    "gone": sorted(prev_names - cur_names)[:60],
    "tagged": [{"name": e["name"], "reason": e.get("dropped")}
               for e in events if e.get("dropped")][:80],
}


# --- Tennis Australia competitive play calendar -----------------------------
# The finder caps at 40 results per query and gives no end date. The calendar
# is a plain table: start, end, venue, state and the ball series.
try:
    import ta_calendar
    _cal = ta_calendar.parse(ta_calendar.fetch())
except Exception as _exc:
    _cal = []
    print("calendar skipped:", type(_exc).__name__, str(_exc)[:60])

if _cal:
    _added, _merged = merge_calendar(events, _cal)
    print("calendar added:", _added, "of", len(_cal), "rows",
          "| calendar merged into listed events:", _merged)

out = {"generated": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
       "count": len(events),
       "dropped": sum(1 for e in events if e.get("dropped")),
       "run": run_report,
       "rejected": REJECTED[:200],
       "uncertain": uncertain[:120],
       "clubs": [{"id": k, "name": v} for k, v in club_index.items() if v],
       "utr": sum(1 for e in events if e["src"] == "utr"),
       "ta": sum(1 for e in events if e["src"] == "ta"),
       "events": events}
pathlib.Path("events.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
print(f"{len(events)} events: {out['utr']} UTR, {out['ta']} TA")
for e in events[:5]:
    print("  ", e["date"], e["src"], (e["name"] or "<blank>")[:60])
