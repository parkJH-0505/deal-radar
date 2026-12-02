"""Read-only look at the 후보 tab header (no writes). Used before changing sheet code."""
from __future__ import annotations

from . import sheets as S


def main() -> None:
    sh = S._open()
    ws = sh.worksheet(S.CAND_TAB)
    h = ws.row_values(1)
    print("tabs:", [w.title for w in sh.worksheets()])
    print("후보 header (%d):" % len(h))
    for i, c in enumerate(h, 1):
        print(f"  {i:2d} {c}")
    print("missing vs code:", [c for c in S.CAND_COLS if c not in h])
    print("extra vs code:", [c for c in h if c not in S.CAND_COLS])
    print("duplicates:", sorted({c for c in h if h.count(c) > 1}))
    print("rows:", len(ws.col_values(h.index(S.KEY) + 1)) - 1 if S.KEY in h else "no key column")


if __name__ == "__main__":
    main()
