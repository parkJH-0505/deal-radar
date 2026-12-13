"""Rule-based, reproducible scoring. Every point carries a reason string so the
judgment step (and the user) can see exactly why a company surfaced."""
from __future__ import annotations

import datetime as dt
import re

from .tech import industry_of, is_tech


def age_years(est_dt: str | None, today: dt.date) -> float | None:
    if not est_dt or len(est_dt) < 8:
        return None
    try:
        d = dt.datetime.strptime(est_dt[:8], "%Y%m%d").date()
    except ValueError:
        return None
    return round((today - d).days / 365.25, 1)


def excluded(name: str, patterns: list[str]) -> bool:
    return any(re.search(p, name or "") for p in patterns)


def score(c: dict, cfg: dict, today: dt.date) -> tuple[int, list[str]]:
    w = cfg["weights"]
    pts, why = 0, []

    def add(k: str, reason: str):
        nonlocal pts
        v = w.get(k, 0)
        if v:
            pts += v
            why.append(f"{reason} ({v:+d})")

    src = set(c.get("sources", []))

    if c.get("dart_first_audit"):
        add("dart_first_audit", f"{c['dart_first_audit'][:4]}년 처음 감사보고서 제출")

    age = c.get("age_years")
    if age is not None:
        basis = "" if c.get("age_basis", "").startswith("설립일") else "(추정)"
        if age <= 2:
            add("age_le_2y", f"업력 {age}년{basis}")
        elif age <= 3:
            add("age_le_3y", f"업력 {age}년{basis}")
        elif age <= cfg["global"]["max_company_age_years"]:
            add("age_le_max", f"업력 {age}년{basis}")

    fin = c.get("financials") or {}
    rev, prev = fin.get("revenue"), fin.get("revenue_prev")
    if rev:
        why.append(f"매출 {rev / 1e8:,.0f}억(추정)")
        if rev >= 50_000_000_000:  # 얼리 스테이지 테제: 이미 500억+ 는 늦다
            add("late_stage_size", f"매출 {rev / 1e8:,.0f}억: 이미 큰 회사")
    if rev and prev and prev > 0:
        g = (rev - prev) / prev
        if g >= 10:  # 10배+ 는 대개 전기가 설립 첫 부분연도 → 성장률로 쓰지 않는다
            why.append(f"매출 성장 {g:.0%} (전기 부분연도 추정, 점수 제외)")
        elif g >= 0.5:
            add("revenue_growth_ge_50pct", f"매출 성장 {g:.0%}")
        elif g >= 0.25:
            add("revenue_growth_ge_25pct", f"매출 성장 {g:.0%}")
    op = fin.get("op_income")
    if rev and op is not None and rev > 0:
        m = op / rev
        if m >= 0.60:  # 영업회사로 보기 어려운 이익률 (투자·임대·지분법 수익 위주)
            why.append(f"영업이익률 {m:.0%} (비정상적으로 높음, 점수 제외)")
        elif m >= 0.10:
            add("op_margin_ge_10pct", f"영업이익률 {m:.0%}")
        elif m < 0:
            add("op_margin_negative", f"영업적자 {m:.0%}")

    for sig in c.get("localdata", []):
        if sig["kind"] == "expansion":
            add("localdata_expansion",
                f"{sig['industry']} 신규 인허가 {sig['new_sites']}건 (기존 사업장 보유, 증설)")
        elif sig["kind"] == "chain_rollout":
            add("localdata_chain_rollout",
                f"{sig['industry']} 같은 브랜드 신규 매장 {sig['new_sites']}곳 (체인 확장)")
        elif sig["kind"] == "multi_new":
            add("localdata_multi_new", f"{sig['industry']} 신규 공장급 인허가 {sig['new_sites']}건")

    nps = c.get("nps") or {}
    g12 = nps.get("growth_12m")
    if g12 is not None:
        if g12 >= 1.0:
            add("headcount_growth_12m_ge_100pct", f"고용 12개월 {g12:+.0%}")
        elif g12 >= 0.5:
            add("headcount_growth_12m_ge_50pct", f"고용 12개월 {g12:+.0%}")
        elif g12 >= 0.25:
            add("headcount_growth_12m_ge_25pct", f"고용 12개월 {g12:+.0%}")
    elif nps.get("growth_12m_from_zero") and (nps.get("headcount") or 0) >= 20:
        add("headcount_new_scaleup", f"12개월 전 미가입 → 현재 {nps['headcount']}명")
    hc = nps.get("headcount") or 0
    if hc:
        why.append(f"국민연금 가입자 {hc}명")
        cap = cfg["global"].get("max_headcount") or 80
        if 5 <= hc <= cap:
            add("early_team_size", f"팀 {hc}명 (얼리 스테이지 규모)")
        elif hc > cap:  # 2026-12-13 사용자: 20명 이하만, 그 위는 티켓사이즈 밖
            add("over_ticket_size", f"가입자 {hc}명: 티켓사이즈(≤{cap}명) 밖")
    up, obs, jump = nps.get("up_months"), nps.get("months_observed"), nps.get("max_jump_share")
    if up is not None and obs and up >= obs - 2 and (jump is None or jump <= 0.5):
        add("steady_growth", f"{obs}개월 중 {up}개월 증가·유지 (꾸준히 쌓인 성장)")
    elif jump is not None and jump > 0.6 and hc >= 30:
        add("lumpy_growth", f"증가분의 {jump:.0%}가 한 달에 몰림 (분할·양수·전환 의심)")
    # 사람 신호: 누가 남고, 누가 들어오고, 빨라지는가
    churn = nps.get("churn_12m")
    if churn is not None and hc >= 10:
        if churn <= 0.30 and (g12 or 0) >= 0.5:
            add("low_churn_growth", f"성장 중 이직 낮음: 12개월 상실 {churn:.0%} (평균 인원 대비)")
        elif churn >= 0.90:
            add("high_churn", f"이직 높음: 12개월 상실 {churn:.0%} (평균 인원 대비, 회전문 의심)")
    kh = nps.get("key_hire")
    if kh:
        add("key_hire", f"핵심 인력 합류 추정 {kh['ym'][:4]}.{kh['ym'][4:]} (신규 1인당 고지 {kh['implied_bill'] / 1e4:.0f}만원)")
    if nps.get("accel"):
        add("hiring_acceleration", f"고용 가속: 최근 3개월 {nps['growth_3m']:+.0%} (직전 3개월 {nps['growth_3m_prev']:+.0%})")
    co = nps.get("cohort")
    if co and co["top_pct"] <= 5:  # 성장 후보 자체가 빠른 회사들이라 상위 10%는 29%가 해당 → 5%로
        add("cohort_top", f"{co['industry']}·업력 {co['band']} 동료 {co['peers']}곳 중 고용 성장 상위 {co['top_pct']:.0f}%")
    bph = nps.get("bill_per_head")
    if bph and bph >= 400_000:
        add("bill_per_head_high", f"1인당 고지금액 {bph / 1e4:.0f}만원 (상위 15% 보수 수준)")
    bpc = nps.get("bill_per_head_change_12m")
    if bpc is not None and bpc >= 0.10:
        add("bill_per_head_rising", f"1인당 고지금액 12개월 {bpc:+.0%}")

    # 설립 첫 회계연도(부분연도)부터 매출 30억+ = 기존 사업을 새 법인으로 옮긴 경우가 대부분
    # (2026-11-05 판단: 유로윈스피아·아진일렉트론·미도식품 모두 이 패턴으로 탈락)
    # 다만 개인사업이 법인으로 전환한 작은 사업은 오히려 찾는 대상이므로, 첫해 매출을
    # 연환산해 200억 이상일 때만 '대형 기존 사업 이전'으로 본다 (미도식품: 2개월 83억 → 연 498억).
    est, fa = str(c.get("est_dt") or ""), str(c.get("dart_first_audit") or "")
    if prev and est[:6].isdigit() and fa[:4].isdigit() and int(est[:4]) == int(fa[:4]) - 2:
        months = 13 - int(est[4:6])
        annual = prev * 12 / max(months, 1)
        if annual >= 20_000_000_000:
            add("transplant_first_year", f"설립 첫해 매출 {prev / 1e8:,.0f}억({months}개월, "
                f"연환산 {annual / 1e8:,.0f}억): 대형 기존 사업 이전 의심")

    # 설립 3년 이내인데 처음부터 큰 회사 = 대기업 분할·합작·사업양수 법인일 공산이 크다.
    if age is not None and age <= 3:
        big_rev = rev and rev >= 150_000_000_000
        transplanted = nps.get("growth_12m_from_zero") and (nps.get("headcount") or 0) >= 150
        if big_rev or transplanted:
            add("likely_spinoff", "설립 직후부터 대형(매출 1,500억+ 또는 0→150명+): 분할·합작 의심")

    # 외국 본사의 한국 법인 (예: 'OO코리아 유한회사'): 투자 대상이 아님 → 판단 단계에서 확인
    if re.search(r"코리아\s*(주식회사|유한회사|\(유\)|\(주\))?$|^(주식회사|유한회사)\s*\S*코리아$",
                 (c.get("name") or "").strip()):
        add("foreign_subsidiary_hint", "상호가 'OO코리아' 형태: 외국계 한국법인 의심")

    im = c.get("industry_momentum")
    if im:
        cg = im.get("cohort_growth_12m")
        add("industry_momentum", f"업종 모멘텀 {im['rank']}위: {im['industry']} "
            f"(젊은 법인 신설 {im['formation_yoy']:+.0%}, 고용 {cg:+.0%})" if cg is not None
            else f"업종 모멘텀 {im['rank']}위: {im['industry']}")

    fd = c.get("food")
    if fd:
        if fd.get("sku_burst"):
            add("food_sku_burst", f"최근 6개월 신규 품목 {fd['new_items']}개·유형 {fd['item_types']}종 (다품종)")
        if fd.get("haccp_new"):
            h = fd["haccp_new"]
            add("food_haccp_new", f"HACCP 첫 지정 {h[:4]}.{h[4:6]} ({fd.get('haccp_item') or '-'}): 대형 채널 입점 선행")

    cv = c.get("conversion")
    if cv:
        a = cv.get("indiv_adopt", "")
        add("converted_from_sole", f"개인사업({a[:4]}.{a[4:6]}~, 최대 {cv.get('indiv_peak_headcount')}명) → "
            f"법인 전환 {cv.get('months_since_conversion')}개월 전")

    induty = str(c.get("induty_code") or "")
    for th in cfg.get("theses", {}).values():
        if (th.get("tech") and is_tech(industry_of(c), cfg)) or \
                any(induty.startswith(p) for p in th.get("dart_industry_prefixes", [])):
            add("thesis_industry_match", f"테제 업종: {th['label']}")
            break

    # HACCP alone (~1,600 first designations per half-year) is not an independent discovery:
    # 'food' counts as a source only when it carries the 다품종 signal.
    if fd and not fd.get("sku_burst"):
        src.discard("food")
    if len(src) >= 2:  # discovery sources: dart, localdata, nps (panel scan), food
        add("multi_source_bonus", "복수 소스 동시 포착: " + ", ".join(sorted(src)))

    return pts, why
