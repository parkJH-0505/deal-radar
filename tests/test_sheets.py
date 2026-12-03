from radar import sheets as S


def test_upsert_preserves_user_columns_and_adds_new_rows():
    # a sheet from before 후보 등록일 / 등급 / 요약·개요 / note columns existed, in the old order
    legacy = [S.KEY, "회사명", "상태", "이유 태그", "내 코멘트", "점수", "소스", "업력(년)", "고용(명)",
              "고용 12개월(%)", "매출(억, 추정)", "영업이익률(%)", "외부투자", "왜 지금", "반박 검증", "점수 사유",
              "근거 링크", "홈페이지", "첫 포착", "최근 포착", "내 메모(사용자 추가)"]
    old = {S.KEY: "dart:1", "회사명": "딥다이브", "상태": "관심", "이유 태그": "+수익구조", "내 코멘트": "광고비 비중 확인",
           "점수": "80", "소스": "DART", "업력(년)": "5.1", "매출(억, 추정)": "915", "영업이익률(%)": "11",
           "외부투자": "없음 확인", "첫 포착": "2026-11-05", "최근 포착": "2026-11-05", "내 메모(사용자 추가)": "따로 적은 것"}
    existing = [legacy, [old.get(c, "") for c in legacy]]
    grid = S.merge_candidates(existing, [
        {S.KEY: "dart:1", "회사명": "딥다이브", "등급": "B", "점수": 84, "상태": "신규", "내 코멘트": "",
         "첫 포착": "2026-11-09", "최근 포착": "2026-11-09"},
        {S.KEY: "nps:123456:지신", "회사명": "지신", "점수": 82, "최근 포착": "2026-11-09"},
    ])
    h = grid[0]
    row = dict(zip(h, grid[1]))
    assert row["상태"] == "관심" and row["내 코멘트"] == "광고비 비중 확인"   # user cols untouched
    assert row["점수"] == "84" and row["첫 포착"] == "2026-11-05"           # system cols refreshed, first-seen kept
    assert row["내 메모(사용자 추가)"] == "따로 적은 것"                      # user's extra column survives
    assert h.index("등급") == h.index("회사명") + 1 and h.index(S.BRIEF) == h.index("등급") + 1 and row["등급"] == "B"
    assert h.index("사업·제품") == h.index("최근 포착") + 1                 # note columns after the old ones
    new = dict(zip(h, grid[2]))
    assert new["상태"] == "신규" and new["첫 포착"] == "2026-11-09"


def test_snapshot_and_lens_markdown():
    rec = {S.KEY: "dart:1", "회사명": "딥다이브", "상태": "패스", "이유 태그": "-이미 큼"}
    cand = [S.CAND_COLS, [rec.get(c, "") for c in S.CAND_COLS]]
    lens = [S.LENS_COLS, ["2026-11-05", "직접", "B2B 반복매출이면 인원이 적어도 본다", "", ""],
            ["2026-11-05", "Claude", "얼리 스테이지", "사용자 메시지", "가중치"], ["", "", "", "", ""]]
    snap = S.snapshot(cand, lens)
    assert snap["candidates"][0]["상태"] == "패스" and len(snap["lens"]) == 2
    md = S.lens_markdown(snap)
    assert "B2B 반복매출" in md and md.index("최우선") < md.index("Claude가 피드백")


def test_only_ab_create_rows_but_existing_rows_get_regraded():
    existing = [S.CAND_COLS, [("dart:1" if c == S.KEY else "") for c in S.CAND_COLS]]
    ups = [{S.KEY: "dart:1", "등급": "C"}, {S.KEY: "nps:2:가", "등급": "A"},
           {S.KEY: "nps:3:나", "등급": "B"}, {S.KEY: "nps:4:다", "등급": "D"}, {S.KEY: "loc:옛형식"}]
    keys = [u[S.KEY] for u in S.only_listable(existing, ups)]
    assert keys == ["dart:1", "nps:2:가", "nps:3:나", "loc:옛형식"]


def test_align_rows_follows_sheet_header():
    header, rows = S.align_rows(["날짜", S.KEY, "판정"], [{"날짜": "d", S.KEY: "k", "등급": "C", "판정": "보류"}])
    assert header == ["날짜", S.KEY, "판정", "등급"] and rows == [["d", "k", "보류", "C"]]


def test_registration_date_first_column_new_rows_and_backfill():
    legacy = [c for c in S.CAND_COLS if c not in (S.REG, S.BRIEF, *S.NOTE_CAND_COLS)]
    old = {S.KEY: "dart:1", "회사명": "딥다이브", "상태": "관심"}
    existing = [legacy, [old.get(c, "") for c in legacy]]
    grid = S.merge_candidates(existing, [{S.KEY: "nps:2:가", "등급": "A", "회사명": "가"},
                                         {S.KEY: "dart:1", S.REG: "2030-01-01", "점수": 90}],
                              registered={"dart:1": "2026-11-05"}, today="2026-11-25")
    h = grid[0]
    assert h[0] == S.REG
    rows = {r[h.index(S.KEY)]: dict(zip(h, r)) for r in grid[1:]}
    assert rows["dart:1"][S.REG] == "2026-11-05"          # backfilled from judgments, not overwritten
    assert rows["dart:1"]["상태"] == "관심" and rows["dart:1"]["점수"] == "90"
    assert rows["nps:2:가"][S.REG] == "2026-11-25"        # new row: today


def test_registration_dates_from_judgments(tmp_path):
    (tmp_path / "2026-11-05.md").write_text("## 생존\n| 키 | 회사 |\n|---|---|\n| dart:1 | a |\n", encoding="utf-8")
    (tmp_path / "2026-11-07.md").write_text(
        "## 판정\n| 키 | 등급 | 회사 |\n|---|---|---|\n| dart:1 | A | a |\n| nps:2:b | C | b |\n| nps:3:c | B | c |\n",
        encoding="utf-8")
    assert S.registration_dates(tmp_path) == {"dart:1": "2026-11-05", "nps:3:c": "2026-11-07"}


def test_merge_note_keeps_old_fields_and_history():
    old = S.merge_note(None, {S.KEY: "nps:1:가", "등급": "C", "조사일": "2026-11-20", "회사 개요": "· 2024 설립",
                              "트랙션": "· 고용 5→10명"})
    new = S.merge_note(old, {S.KEY: "nps:1:가", "등급": "B", "조사일": "2026-11-26", "트랙션": "· 고용 5→14명",
                             "회사 개요": ""})
    assert new["회사 개요"] == "· 2024 설립" and new["트랙션"] == "· 고용 5→14명" and new["등급"] == "B"
    assert new["이력"] == [{"조사일": "2026-11-20", "등급": "C"}, {"조사일": "2026-11-26", "등급": "B"}]


def test_note_fills_candidate_row_with_brief_cell():
    note = {S.KEY: "nps:1:지티과학", S.SUMMARY: "하남 바이오 연구용 시약 유통사",
            "회사 개요": "· 업력 1.8년\n· 발견 소스: 국민연금", "트랙션": "· 5→13명", "출처": "· https://x",
            "왜 지금": "", "조사일": "2026-11-25", "노트 상태": "완성 2026-11-25"}
    rec = S.note_to_cand(note)
    assert rec[S.BRIEF] == "[한 줄 요약] : 하남 바이오 연구용 시약 유통사\n\n[회사 개요]\n· 업력 1.8년\n· 발견 소스: 국민연금"
    assert rec["트랙션"] == "· 5→13명" and rec["근거 링크"] == "· https://x" and "왜 지금" not in rec
    existing = [S.CAND_COLS, [("nps:1:지티과학" if c == S.KEY else "관심" if c == "상태" else "") for c in S.CAND_COLS]]
    grid = S.merge_candidates(existing, [rec])
    row = dict(zip(grid[0], grid[1]))
    assert row[S.BRIEF].startswith("[한 줄 요약]") and row["상태"] == "관심" and row["노트 상태"] == "완성 2026-11-25"
    assert S.note_path("nps:653860:허그유어스킨").name == "nps_653860_허그유어스킨.json"


def test_user_column_order_is_kept():
    order = list(reversed(S.CAND_COLS))  # whatever order the user drags columns into
    existing = [order, [("dart:1" if c == S.KEY else "관심" if c == "상태" else "") for c in order]]
    grid = S.merge_candidates(existing, [{S.KEY: "dart:1", "점수": 80, "등급": "B"},
                                         {S.KEY: "nps:2:가", "등급": "A", "회사명": "가"}], today="2026-12-02")
    assert grid[0] == order
    rows = {r[order.index(S.KEY)]: dict(zip(order, r)) for r in grid[1:]}
    assert rows["dart:1"]["상태"] == "관심" and rows["dart:1"]["점수"] == "80" and rows["nps:2:가"]["상태"] == "신규"


def test_brief_strips_bullet_from_summary():
    assert S.brief_text({S.SUMMARY: "· 고체탈취제 브랜드 '위프'"}) == "[한 줄 요약] : 고체탈취제 브랜드 '위프'"


def test_slack_memo_accumulates():
    a = S.merge_note(None, {S.KEY: "k", S.SLACK_MEMO: "· 12/04 박준홍: 대표 아는 사람 있음"})
    b = S.merge_note(a, {S.KEY: "k", S.SLACK_MEMO: "· 12/04 박준홍: 대표 아는 사람 있음\n· 12/05 이한길: 홈쇼핑 비중 확인 필요"})
    assert b[S.SLACK_MEMO] == "· 12/04 박준홍: 대표 아는 사람 있음\n· 12/05 이한길: 홈쇼핑 비중 확인 필요"


def test_lens_markdown_has_team_section():
    snap = {"lens": [{"날짜": "d", "누가": "팀 · 이한길", "관점": "홈쇼핑 의존 브랜드는 보수적으로"},
                     {"날짜": "d", "누가": "직접 · 슬랙", "관점": "율무팩 같은 단일 히트는 재구매율부터"}]}
    md = S.lens_markdown(snap)
    assert "홈쇼핑 의존 브랜드는 보수적으로" in md and "율무팩 같은 단일 히트는 재구매율부터" in md
