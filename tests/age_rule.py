"""Unit test for the minimum-age rule. Run: python tests/age_rule.py"""
import sys
src = open("events.py").read()
ns = {}
exec(compile(src[:src.index("raw_utr = utr_events()")], "events.py", "exec"), ns)
min_age_from, AGE = ns["min_age_from"], ns["AGE"]

CASES = [
    ("limit : 18 yo minimum", 18),
    ("Aged 12+", 12),
    ("Open to players 16 and over", 16),
    ("18 AND UNDER Juniors", None),
    ("under 18", None),
    ("U12 and U14", None),
    ("", None),
]
fails = 0
for text, want in CASES:
    got = min_age_from(text)
    ok = got == want
    if not ok:
        fails += 1
    print(f"{'PASS' if ok else 'FAIL'}  {text!r:32} expected={want} got={got}")
print(f"\n{fails} failure(s) of {len(CASES)}")
sys.exit(1 if fails else 0)
