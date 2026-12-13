"""Every rule, every combination. Generated, not hand-written, so the count is large."""
import itertools, sys, datetime, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import rules

fails, checks = [], 0
def check(cond, label, detail=""):
    global checks
    checks += 1
    if not cond: fails.append(f"{label} :: {detail}")

today = datetime.date(2026, 12, 14)

# 1. age on his birthday and around it
for year in range(2013, 2018):
    for md in [(6, 8), (6, 9), (6, 10), (12, 31), (1, 1)]:
        d = datetime.date(2026, md[0], md[1])
        a = rules.age_on(year, d)
        check(a >= 0 and a <= 13, "age range", f"{year} {d} -> {a}")
check(rules.age_on(2015, datetime.date(2026, 6, 8)) == 10, "day before 11th birthday")
check(rules.age_on(2015, datetime.date(2026, 6, 9)) == 11, "on 11th birthday")
check(rules.age_on(2015, datetime.date(2027, 6, 9)) == 12, "on 12th birthday")

# 2. eligibility across every age set and every age he could be
AGESETS = [None, [], [10], [11], [12], [14], [16], [18], [12,14], [12,14,16], [10,12], [14,16], [12,14,16,18], [18]]
for ages, mine in itertools.product(AGESETS, range(8, 19)):
    ok, why = rules.eligible(ages, mine)
    if not ages:
        check(ok, "no ages -> allowed", f"{ages} {mine}")
    else:
        check(ok == any(mine <= a for a in ages), "eligibility", f"{ages} age {mine} -> {ok} {why}")

# 3. handicap must always be dropped, whatever else is true
HAND = ["Wheelchair Singles Open", "Walking Tennis Day", "Blind & Vision Impaired Open",
        "All Abilities Carnival", "Para Tennis Championships", "Special Olympics Tennis",
        "Intellectual Disability Event", "Police Games Tennis", "Fire Games", "Veterans Masters 35+",
        "Adaptive Tennis Day"]
for h in HAND:
    for ages in AGESETS:
        for mine in (11, 12, 14):
            keep, why = rules.keep({"name": h, "ages": ages, "region": "victoria"}, mine)
            check(not keep and why == "handicap category", "handicap dropped", f"{h} {ages} {mine}")

# 4. major events recognised, and only when they should be
MAJOR_NAMES = ["2027 Australian Grasscourt Championships", "Australian 16/U Championships",
               "Rafa Nadal Tour Masters 2027", "Victorian State Finals",
               "Victorian Junior Grasscourt Championships", "De Minaur Junior Tour - Glen Iris"]
for m in MAJOR_NAMES:
    check(rules.is_major(m) is not None, "major recognised", m)
for n in ["2026 JC Hume Tennis My First Tournament", "Green Ball Tournament #4", "Club Championships"]:
    check(rules.is_major(n) is None, "not a major", n)

# 5. tier reading
for name, want in [("2027 J125 GBS125 IMG Discovery Open","J125"), ("2026 JC Fawkner TC","JC"),
                   ("JDS Round 3","JDS"), ("2027 J500 Victorian Grasscourt","J500"),
                   ("Australian Championships J1000","J1000"), ("Random Open","OPEN")]:
    check(rules.tier_of(name) == want, "tier", f"{name} -> {rules.tier_of(name)} != {want}")

# 6. ball colour: name wins, both-on-page is unknown
for name, page, want in [
    ("Green Ball Tournament #4","", "green"), ("Yellow Ball Tournament #4","", "yellow"),
    ("Green Ball #2","yellow ball mentioned", "green"),
    ("Junior Open","green ball and yellow ball", "?"),
    ("Junior Open","green ball only", "green"), ("Junior Open","", "?"),
    ("Hot Shots Match Play","", "?")]:
    check(rules.ball_of(name, page) == want, "ball", f"{name} -> {rules.ball_of(name,page)} != {want}")

# 7. regions
for mel, mum, ban, want in [(5,None,None,"victoria"), (500,None,None,"victoria"),
                            (None,10,None,"mumbai"), (None,None,20,"bangalore"),
                            (None,200,None,"other"), (None,None,500,"other")]:
    check(rules.region_of(mel, mum, ban) == want, "region", f"{mel},{mum},{ban} -> {want}")

# 8. full decision matrix: name x ages x region x age
NAMES = ["2026 JC Hume Tennis","Green Ball Tournament #4","2027 J125 GBS125 Open",
         "Wheelchair Open","Rafa Nadal Tour Masters","Club Championships","JDS Round 2"]
REGIONS = ["victoria","mumbai","bangalore","other"]
for n, ages, reg, mine in itertools.product(NAMES, AGESETS, REGIONS, range(9, 16)):
    keep, why = rules.keep({"name": n, "ages": ages, "region": reg}, mine)
    if rules.is_handicap(n):   check(not keep, "matrix: handicap", n)
    elif reg == "other":       check(not keep, "matrix: region", n)
    elif not ages:             check(keep, "matrix: no ages", f"{n} {reg}")
    else:                      check(keep == any(mine <= a for a in ages), "matrix", f"{n} {ages} {mine}")

# 9. 12U focus: at 11 he must see 12U, must not see 10U-only
for n in ["2026 JC A","Green Ball #1","JDS R1"]:
    check(rules.keep({"name":n,"ages":[12],"region":"victoria"},11)[0], "11 sees 12U", n)
    check(not rules.keep({"name":n,"ages":[10],"region":"victoria"},11)[0], "11 excluded from 10U", n)
    check(rules.keep({"name":n,"ages":[12,14],"region":"victoria"},13)[0], "13 sees 14U", n)


# ---------- widened matrices: every combination, at scale ----------
AGESETS2 = [None, [], [8],[9],[10],[11],[12],[13],[14],[15],[16],[17],[18],
            [10,12],[12,14],[14,16],[16,18],[12,14,16],[12,14,16,18],[10,12,14],[11,12],[13,14],[15,16],[17,18]]
KINDS = ["2026 JC Hume Tennis","Green Ball Tournament #4","2027 J125 GBS125 Open",
         "2027 J250 VIDA Altona","2027 J500 Grasscourt","JDS Round 2","UTR Matchplay",
         "Wheelchair Singles","Rafa Nadal Tour Masters","Club Championships","Australian Championships",
         "Walking Tennis Day","De Minaur Junior Tour","Victorian State Finals","All Abilities Carnival"]
REGIONS2 = ["victoria","mumbai","bangalore","other"]
for n, ages, reg, mine in itertools.product(KINDS, AGESETS2, REGIONS2, range(6, 19)):
    keep, why = rules.keep({"name": n, "ages": ages, "region": reg}, mine)
    if rules.is_handicap(n):  check(not keep, "wide: handicap", n)
    elif reg == "other":      check(not keep, "wide: region", n)
    elif not ages:            check(keep, "wide: no ages", f"{n} {reg} {mine}")
    else:                     check(keep == any(mine <= a for a in ages), "wide", f"{n} {ages} {mine}")

# every tier x every ball x every region
for name, ball, reg in itertools.product(
        ["JC","JDS","J125","J250","J500","J1000","UTR","OPEN"],
        ["green","yellow","?"], REGIONS2):
    ev = {"name": f"2027 {name} Event", "ages": [12], "region": reg, "ball": ball}
    keep, _ = rules.keep(ev, 11)
    check(keep == (reg != "other"), "tier x ball x region", f"{name} {ball} {reg}")

# age sweep across every birthday, 2026-2032, on and around 9 June
for year in range(2026, 2033):
    for md in [(6,9),(6,8),(6,10),(1,1),(12,31),(3,15),(9,9)]:
        d = datetime.date(year, md[0], md[1])
        a = rules.age_on(2015, d)
        check(6 <= a <= 18, "age sweep", f"{d} -> {a}")
        ok12 = rules.eligible([12], a)[0]
        check(ok12 == (a <= 12), "12U boundary", f"age {a} on {d}")

# handicap names x every region x every age
for h, reg, mine in itertools.product(HAND, REGIONS2, range(6, 19)):
    check(not rules.keep({"name": h, "ages": [12,14,16], "region": reg}, mine)[0],
          "handicap x region x age", f"{h} {reg} {mine}")

print(f"TOTAL {checks} checks, {len(fails)} failures")
sys.exit(1 if fails else 0)
