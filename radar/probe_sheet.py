"""Read-only look at the 후보 tab header (no writes). Used before changing sheet code."""
from __future__ import annotations

from . import sheets as S


def main() -> None:
    sh = S._open()
    ws = sh.worksheet(S.CAND_TAB)
    h = ws.row_values(1)
    print("tabs:", [(w.title, w.id) for w in sh.worksheets()])
    print("후보 header (%d):" % len(h))
    for i, c in enumerate(h, 1):
        print(f"  {i:2d} {c}")
    print("missing vs code:", [c for c in S.CAND_COLS if c not in h])
    print("extra vs code:", [c for c in h if c not in S.CAND_COLS])
    print("duplicates:", sorted({c for c in h if h.count(c) > 1}))
    print("rows:", len(ws.col_values(h.index(S.KEY) + 1)) - 1 if S.KEY in h else "no key column")
    meta = sh.fetch_sheet_metadata({"fields": "sheets(properties(sheetId,title),conditionalFormats)"})
    for x in meta["sheets"]:
        rules = x.get("conditionalFormats", [])
        vals = [r.get("booleanRule", {}).get("condition", {}).get("values", [{}])[0].get("userEnteredValue")
                for r in rules]
        cols = sorted({rg.get("startColumnIndex") for r in rules for rg in r.get("ranges", [])})
        print(f"conditional formats {x['properties']['title']}: {len(rules)} rules {vals} on col index {cols}")


if __name__ == "__main__":
    main()
