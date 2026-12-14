"""Adaptive windows: no gaps, no truncation, no runaway splitting."""
import sys, pathlib, random, datetime, itertools
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import rules

fails, checks = [], 0
def check(c, label, detail=""):
    global checks
    checks += 1
    if not c: fails.append(f"{label} :: {detail}")

D = datetime.date
CAP = 40

# 1. splitting always overlaps by exactly the boundary day
for a, b in [(D(2026,12,1), D(2026,12,31)), (D(2026,1,1), D(2026,1,2)), (D(2026,6,1), D(2026,6,30))]:
    parts = rules.split(a, b)
    check(len(parts) == 2, "two halves", f"{a} {b}")
    check(parts[0][1] == parts[1][0], "shared boundary", f"{parts}")
    check(parts[0][0] == a and parts[1][1] == b, "spans the range", f"{parts}")

# 2. a quiet window is accepted whole
def quiet(a, b): return 5
check(rules.plan(D(2026,12,1), D(2026,12,31), quiet) == [(D(2026,12,1), D(2026,12,31))], "quiet kept whole")

# 3. a full window is split until every part is under the cap
def busy(a, b): return (b - a).days * 10          # density grows with width
w = rules.plan(D(2026,12,1), D(2026,12,31), busy)
check(all((b - a).days * 10 < CAP for a, b in w), "every window under cap", f"{[(a,b) for a,b in w][:3]}")
check(len(w) > 1, "busy was split")

# 4. no gaps: every day of the month is inside some window
for month in range(1, 13):
    last = (D(2026, month % 12 + 1, 1) - datetime.timedelta(days=1)).day
    start, end = D(2026, month, 1), D(2026, month, last)
    w = rules.plan(start, end, busy)
    d = start
    while d <= end:
        check(rules.covered(w, d), "no gap", f"{d}")
        d += datetime.timedelta(days=1)

# 5. randomised: 500 months, random event dates, nothing may be lost
random.seed(7)
for trial in range(500):
    start = D(2026, random.randint(1, 12), 1)
    end = start + datetime.timedelta(days=random.randint(20, 60))
    events = sorted({start + datetime.timedelta(days=random.randint(0, (end - start).days))
                     for _ in range(random.randint(1, 120))})
    def count(a, b, ev=events): return sum(1 for e in ev if a <= e <= b)
    w = rules.plan(start, end, count)
    for e in events:
        check(rules.covered(w, e), "random: every event in some window", f"{e} {w}")
    for a, b in w:
        check(count(a, b) < CAP or (b - a).days <= 1, "random: window under cap", f"{a}-{b} {count(a,b)}")

# 6. a single day at the cap cannot be split further — it is accepted, not looped
def always_full(a, b): return CAP
w = rules.plan(D(2026,12,5), D(2026,12,5), always_full)
check(w == [(D(2026,12,5), D(2026,12,5))], "one day accepted", str(w))

# 7. runaway protection: a fetcher that always says full still terminates
w = rules.plan(D(2026,1,1), D(2026,12,31), always_full)
check(len(w) < 5000, "terminates", str(len(w)))

print(f"{checks} checks, {len(fails)} failures")
for f in fails[:20]: print(" FAIL", f)
sys.exit(1 if fails else 0)
