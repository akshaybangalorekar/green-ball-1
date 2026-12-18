import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ta_calendar as tc

def main():
    tc.selftest()
    # live check, only when the network allows it
    try:
        html = tc.fetch()
    except Exception as exc:
        print("live fetch skipped:", type(exc).__name__)
        return
    rows = tc.parse(html)
    print("live rows:", len(rows))
    assert rows, "no rows parsed from the live calendar"
    vic = [r for r in rows if r["state"] == "VIC"]
    print("VIC rows:", len(vic))
    assert all(r["d"] for r in rows), "a row is missing its start date"
    assert any(r["end"] for r in rows), "no end dates parsed at all"
    print("sample:", rows[0])

main()
