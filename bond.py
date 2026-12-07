"""
🏦 BOND → docs/bond.html   채권 운용역·심사역이 매일 보는 지표를 한 페이지(탭 4개)에

  탭 7개: 커브·금리 / 크레딧 / 상대가치 / 수급(준비 중) / 리스크 / 심사(준비 중) / 가이드
  각 그래프·표 아래: 💬 오늘 코멘트(데이터로 자동 생성) + 📖 개념·읽는 법(펼침)
  커브·금리   국고 커브 오늘/1주/1개월/1년 전 비교, 만기별 변화, 기울기·금리 기대
  크레딧      등급 × 만기 스프레드 매트릭스(rv.py), 업권별 3년 스프레드 비교
  상대가치    버터플라이, 캐리·롤다운 랭킹(rv.py), 스프레드 z-점수 Top
  리스크      포지션 DV01 계산기, 시나리오 손익, 과거 스트레스(레고랜드·코로나) 재현

1년 중 위치 = 최근 약 260영업일 중 오늘보다 낮았던 날의 비율 (0=1년 최저, 100=1년 최고)
z-점수     = (오늘 − 1년 평균) ÷ 1년 표준편차
"""
import json
import os

import pandas as pd

import rv

YEAR = 260
KTB = [(1, "ktb1"), (2, "ktb2"), (3, "ktb3"), (5, "ktb5"), (10, "ktb10"), (20, "ktb20"), (30, "ktb30")]

SLOPES = [  # (이름, 계산, 설명)
    ("국고 2·10년", ("ktb10", "ktb2"), "+ 클수록 가파름 · 경기·물가 기대"),
    ("국고 3·10년", ("ktb10", "ktb3"), "대시보드 기본 장단기 스프레드"),
    ("국고 10·30년", ("ktb30", "ktb10"), "− 면 초장기 역전 · 보험·연기금 수요"),
    ("통안 1년 − 기준금리", ("msb1", "bok_rate"), "+ 면 인상 기대, − 면 인하 기대"),
    ("국고 2년 − 기준금리", ("ktb2", "bok_rate"), "1~2년 정책금리 경로 기대"),
    ("CP − CD (91일)", ("cp91", "cd91"), "단기 자금시장 긴장도"),
]
SECTOR3 = [  # 업권별 3년 스프레드 (vs 국고 3년 민평, CP는 vs CD)
    ("은행채 AAA", "bank_aaa", "ktb3_mp"), ("여전채 AA−", "yeojeon_aa", "ktb3_mp"), ("여전채 A+", "yeojeon_a_plus", "ktb3_mp"),
    ("회사채 AA−", "corp_aa_mp", "ktb3_mp"), ("회사채 A−", "corp_a_minus", "ktb3_mp"), ("회사채 BBB+", "corp_bbb_plus", "ktb3_mp"),
]
ZSET = [  # 상대가치 z-점수 후보: (이름, A, B)  값 = (A − B) × 100 bp
    ("A− − AA− (회사채 3년 등급 격차)", "corp_a_minus", "corp_aa_mp"),
    ("BBB+ − AA− (회사채 3년 등급 격차)", "corp_bbb_plus", "corp_aa_mp"),
    ("여전채 A+ − AA− (3년)", "yeojeon_a_plus", "yeojeon_aa"),
    ("여전채 AA− 5년 − 1년", "yeojeon_aa_5y", "yeojeon_aa_1y"),
    ("여전채 AA− − 은행채 AAA (3년)", "yeojeon_aa", "bank_aaa"),
    ("여전채 AA− − 회사채 AA− (3년)", "yeojeon_aa", "corp_aa_mp"),
    ("회사채 AA− 5년 − 3년", "corp_aa_mp_5y", "corp_aa_mp"),
    ("국고 3·10년", "ktb10", "ktb3"),
    ("국고 10·30년", "ktb30", "ktb10"),
    ("CP − CD", "cp91", "cd91"),
]
STRESS = [  # (이름, 시작, 끝, 설명)
    ("레고랜드 사태", "2022-09-27", "2022-10-25", "2022.9.28 강원도 ABCP 지급보증 철회 → 단기·크레딧 시장 경색"),
    ("코로나 급변", "2020-03-06", "2020-03-23", "2020.3 글로벌 유동성 위기 → 장기 금리·크레딧 동반 급등"),
    ("2022 긴축 가속", "2022-05-31", "2022-06-30", "인플레이션 쇼크 → 전 구간 급등"),
]


def _s(df, a, b=None):
    if a not in df.columns or (b and b not in df.columns):
        return None
    s = (df[a] - df[b]) * 100 if b else df[a]
    s = s.dropna()
    return s if len(s) > 40 else None


def _stats(s):
    y = s.iloc[-YEAR:]
    sd = float(y.std())
    ago = lambda n: round(float(s.iloc[-1] - s.iloc[-1 - n]), 1) if len(s) > n else None
    return {"now": round(float(s.iloc[-1]), 1), "avg": round(float(y.mean()), 1),
            "z": round((float(s.iloc[-1]) - float(y.mean())) / sd, 2) if sd > 0 else 0.0,
            "pct": round(float((y.iloc[:-1] < y.iloc[-1]).mean() * 100)), "d1": ago(1), "d5": ago(5), "d20": ago(20),
            "date": s.index[-1].strftime("%m/%d")}


def _sgn(v, unit="bp", nd=1):
    return "—" if v is None else f"{v:+.{nd}f}{unit}"


def _cls(v):
    return "" if v is None else ("up" if v > 0 else "down" if v < 0 else "")


# ---------------------------------------------------------------- 커브·금리
def curve_tab(df):
    last = df.index.max()
    snaps = []
    for lab, off in [("오늘", 0), ("1주 전", 5), ("1개월 전", 21), ("1년 전", 252)]:
        sub = df[[c for _, c in KTB]].dropna(how="all")
        if len(sub) <= off:
            continue
        row = sub.iloc[-1 - off]
        snaps.append({"label": f"{lab} ({row.name.strftime('%y.%m.%d')})", "y": [None if pd.isna(row[c]) else round(float(row[c]), 3) for _, c in KTB]})
    trs = ""
    for t, c in KTB:
        s = df[c].dropna()
        if not len(s):
            continue
        d = {n: (float(s.iloc[-1] - s.iloc[-1 - k]) * 100 if len(s) > k else None) for n, k in [("d1", 1), ("d5", 5), ("d20", 21)]}
        trs += (f'<tr><td class="l">{t}년</td><td><b>{s.iloc[-1]:.3f}%</b></td>' +
                "".join(f'<td class="{_cls(d[k])}">{_sgn(d[k])}</td>' for k in ("d1", "d5", "d20")) + "</tr>")
    cards = ""
    for name, (a, b), desc in SLOPES:
        s = _s(df, a, b)
        if s is None:
            continue
        st = _stats(s)
        cards += (f'<div class="card k"><div class="l">{name}</div><div class="v">{st["now"]:+.1f}<small>bp</small></div>'
                  f'<div class="m">1주 {_sgn(st["d5"])} · 1년 중 {st["pct"]} · z {st["z"]:+.1f}</div><div class="m">{desc}</div></div>')
    return snaps, trs, cards


# ---------------------------------------------------------------- 크레딧
def sector_rows(df):
    out = ""
    for name, a, b in SECTOR3:
        s = _s(df, a, b)
        if s is None:
            continue
        st = _stats(s)
        out += (f'<tr><td class="l">{name}</td><td><b>{st["now"]:.0f}bp</b></td>' +
                "".join(f'<td class="{_cls(st[k])}">{_sgn(st[k])}</td>' for k in ("d1", "d5", "d20")) +
                f'<td>{st["pct"]}</td><td>{st["z"]:+.1f}</td></tr>')
    return out


# ---------------------------------------------------------------- 상대가치
def ztop(df, n=5):
    rows = []
    for name, a, b in ZSET:
        s = _s(df, a, b)
        if s is None:
            continue
        rows.append((name, _stats(s)))
    rows.sort(key=lambda r: -abs(r[1]["z"]))
    out = ""
    for name, st in rows[:n]:
        side = "평소보다 넓음" if st["z"] > 0 else "평소보다 좁음"
        out += (f'<tr><td class="l">{name}<div class="yy">{side} · 1년 평균 {st["avg"]:+.1f}bp</div></td>'
                f'<td><b>{st["now"]:+.1f}bp</b></td><td><b>{st["z"]:+.2f}</b></td><td>{st["pct"]}</td></tr>')
    return out


def ztop_first(df):
    best = None
    for name, a, b in ZSET:
        sr = _s(df, a, b)
        if sr is None:
            continue
        st = _stats(sr)
        if best is None or abs(st["z"]) > abs(best[1]["z"]):
            best = (name, st)
    if not best:
        return ""
    n, st = best
    side = "평소보다 넓어요" if st["z"] > 0 else "평소보다 좁아요"
    return f"지금 가장 이례적인 건 <b>{n}</b>이에요. {st['now']:+.1f}bp로 1년 평균({st['avg']:+.1f}bp)보다 {side} (z {st['z']:+.2f})."


# ---------------------------------------------------------------- 리스크
def risk_payload(df):
    curves = {}
    for name, pts in rv.CURVES:
        pp = [(t, round(float(df[c].dropna().iloc[-1]), 3)) for t, c in pts if c in df.columns and df[c].notna().any()]
        if len(pp) >= 1:
            curves[name] = pp
    stress = []
    for name, a, b, desc in STRESS:
        w = df.loc[a:b]
        if len(w) < 5:
            continue
        ktb = [(t, round(float((w[c].dropna().iloc[-1] - w[c].dropna().iloc[0]) * 100), 1)) for t, c in KTB
               if c in w and w[c].notna().sum() > 2]
        cs = w["corp_aa"] - w["ktb3"] if {"corp_aa", "ktb3"} <= set(w.columns) else None
        cred = round(float((cs.dropna().iloc[-1] - cs.dropna().iloc[0]) * 100), 1) if cs is not None and cs.notna().sum() > 2 else 0.0
        stress.append({"name": name, "desc": desc, "from": a, "to": b, "ktb": ktb, "credit": cred})
    return {"curves": curves, "stress": stress}


# ---------------------------------------------------------------- 가이드 · 자동 코멘트
def _regime(d2, d10):
    if d2 is None or d10 is None:
        return "판단 불가"
    if abs(d2) < 2 and abs(d10) < 2:
        return "거의 그대로(보합)"
    if d2 >= 0 and d10 >= 0:
        return "베어 스티프닝(장기가 더 오름)" if d10 > d2 else "베어 플래트닝(단기가 더 오름)"
    if d2 <= 0 and d10 <= 0:
        return "불 스티프닝(단기가 더 내림)" if d2 < d10 else "불 플래트닝(장기가 더 내림)"
    return "트위스트(단기·장기가 반대로 움직임)"


_MEAN = {
    "베어 스티프닝": "성장·물가 기대가 올라가거나 장기채 공급(발행) 부담이 커질 때 자주 나와요.",
    "베어 플래트닝": "기준금리 인상 기대가 커질 때 전형적인 모습이에요.",
    "불 스티프닝": "기준금리 인하 기대가 커질 때 전형적인 모습이에요.",
    "불 플래트닝": "경기 둔화 우려나 장기채 수요(보험·연기금, 안전자산 선호)가 강할 때 나와요.",
    "트위스트": "단기는 정책 기대, 장기는 성장·수급처럼 서로 다른 힘이 작용하고 있다는 뜻이에요.",
}


def _mean(reg):
    for k, v in _MEAN.items():
        if reg.startswith(k):
            return v
    return ""


def comments(df):
    c = {}
    s2, s10 = df.get("ktb2"), df.get("ktb10")
    def chg(s, n):
        s = s.dropna() if s is not None else None
        return float(s.iloc[-1] - s.iloc[-1 - n]) * 100 if s is not None and len(s) > n else None
    w2, w10, m2, m10 = chg(s2, 5), chg(s10, 5), chg(s2, 21), chg(s10, 21)
    rw, rm = _regime(w2, w10), _regime(m2, m10)
    moves = []
    for t, col in KTB:
        v = chg(df.get(col), 21)
        if v is not None:
            moves.append((abs(v), t, v))
    big = max(moves) if moves else None
    c["curve"] = (f"최근 1주는 <b>{rw}</b>, 1개월로 보면 <b>{rm}</b>이에요. {_mean(rm)}"
                  + (f" 1개월 동안 가장 크게 움직인 구간은 <b>{big[1]}년({big[2]:+.1f}bp)</b>이에요." if big else ""))
    lv = [(t, float(df[col].dropna().iloc[-1])) for t, col in KTB if col in df and df[col].notna().any()]
    if len(lv) >= 3:
        hi = max(lv, key=lambda x: x[1]); lo = min(lv, key=lambda x: x[1])
        shape = "우상향(정상)" if lv[-1][1] > lv[0][1] + 0.1 else "역전(장기가 더 낮음)" if lv[-1][1] < lv[0][1] - 0.1 else "평평"
        c["curve"] += f" 오늘 커브 모양은 <b>{shape}</b>이고, 금리가 가장 높은 곳은 {hi[0]}년, 가장 낮은 곳은 {lo[0]}년이에요."
    sec = []
    for name, a, b in SECTOR3:
        s = _s(df, a, b)
        if s is not None and len(s) > 21:
            sec.append((float(s.iloc[-1] - s.iloc[-22]), name))
    if sec:
        wide, tight = max(sec), min(sec)
        c["sector"] = (f"1개월 동안 가장 많이 벌어진 업권은 <b>{wide[1]}({wide[0]:+.1f}bp)</b>, 가장 많이 좁혀진 업권은 "
                       f"<b>{tight[1]}({tight[0]:+.1f}bp)</b>이에요. 모든 업권이 같이 움직이면 시장 전체(금리·수급) 요인, 한 업권만 튀면 그 업권 고유 이슈일 가능성이 커요.")
    return c


def _g(title, concept, how, today=""):
    t = f'<div class="today">💬 <b>오늘 코멘트</b> · {today}</div>' if today else ""
    return (f'{t}<details class="guide"><summary>📖 {title} — 개념·읽는 법</summary>'
            f'<div class="gc"><p><b>기본 개념</b><br>{concept}</p><p><b>읽는 법</b><br>{how}</p></div></details>')


GUIDE_TAB = """
  <section id="guide">
    <h2>📘 BOND 가이드</h2>
    <p class="lead">BOND 메뉴의 숫자를 읽는 데 필요한 기본 개념이에요. 각 탭의 「📖 개념·읽는 법」을 펼치면 그 화면에 맞춘 설명이 있어요.</p>
    <div class="card gl">
      <h3>매일 보는 순서 (운용역 루틴)</h3>
      <ol>
        <li><b>커브·금리</b> — 오늘 금리가 어느 만기에서, 어느 방향으로 움직였나? (정책 기대 vs 성장·수급)</li>
        <li><b>크레딧</b> — 국고 대비 가산금리가 넓어졌나 좁아졌나? 특정 업권만인가, 전체인가?</li>
        <li><b>상대가치</b> — 평소와 가장 다른 격차는? 커브의 어느 구간이 싸고 비싼가?</li>
        <li><b>리스크</b> — 내 포지션은 1bp에 얼마나 흔들리나? 최악의 시나리오에선?</li>
      </ol>
      <h3>금리·커브</h3>
      <dl>
        <dt>수익률 곡선(커브)</dt><dd>만기(1년~30년)별 금리를 이은 선. 보통 만기가 길수록 금리가 높은 <b>우상향</b>이고, 단기가 더 높으면 <b>역전</b>(경기 둔화 신호로 많이 해석).</dd>
        <dt>bp (베이시스 포인트)</dt><dd>0.01%p. 3.50% → 3.62%면 12bp 상승.</dd>
        <dt>스티프닝 / 플래트닝</dt><dd>장단기 금리 차가 벌어지면 스티프닝, 좁혀지면 플래트닝.</dd>
        <dt>불(Bull) / 베어(Bear)</dt><dd>금리가 내리면(채권값 오름) 불, 오르면(채권값 내림) 베어. 둘을 합쳐 「불 스티프닝」처럼 불러요.</dd>
        <dt>금리 기대 (통안·국고 2년 − 기준금리)</dt><dd>1~2년물은 앞으로의 기준금리 평균을 반영해요. 기준금리보다 높으면 시장이 인상을, 낮으면 인하를 가격에 넣고 있다는 뜻.</dd>
      </dl>
      <h3>크레딧</h3>
      <dl>
        <dt>민평 (시가평가 기준수익률)</dt><dd>채권평가사들이 매일 매기는 등급·만기별 대표 금리의 평균. 거래가 드문 회사채의 「시세」 역할을 해요. 출처: 금융투자협회.</dd>
        <dt>크레딧 스프레드</dt><dd>회사채(또는 금융채) 금리 − 같은 만기 국고 금리. 신용위험·유동성에 대한 보상(가산금리)이에요. 넓어지면 신용 경계, 좁아지면 크레딧 선호.</dd>
        <dt>등급 스프레드</dt><dd>낮은 등급 − 높은 등급 금리 차(예: A− − AA−). 벌어지면 투자자가 하위 등급을 피한다는 뜻(신용 차별화).</dd>
        <dt>여전채</dt><dd>카드·캐피탈사(여신전문금융회사)가 발행하는 채권. 예금이 없어 채권 조달 의존도가 높아서, 조달 시장 경색에 가장 먼저 반응해요.</dd>
        <dt>CP − CD</dt><dd>기업어음(CP) 91일 − 양도성예금증서(CD) 91일. 단기 자금시장의 긴장도. 레고랜드 사태 때 100bp 넘게 벌어졌어요.</dd>
      </dl>
      <h3>상대가치</h3>
      <dl>
        <dt>1년 중 위치</dt><dd>최근 약 260영업일 중 오늘보다 낮았던 날의 비율. 0이면 1년 최저, 100이면 1년 최고. 스프레드라면 높을수록 「싸다」.</dd>
        <dt>z-점수</dt><dd>(오늘 − 1년 평균) ÷ 1년 표준편차. ±1은 흔한 범위, ±2를 넘으면 이례적. 평균으로 돌아오리라 보는 게 「평균 회귀」 전략이지만, 구조 변화면 안 돌아올 수도 있어요.</dd>
        <dt>버터플라이</dt><dd>2 × 가운데 만기 − 짧은 만기 − 긴 만기. 가운데(배, belly)가 양 끝(날개, wing)보다 싼지 비싼지를 하나의 숫자로 봐요.</dd>
        <dt>캐리</dt><dd>채권을 들고만 있어도 받는 이자 수익(− 조달 비용).</dd>
        <dt>롤다운</dt><dd>시간이 지나 잔존만기가 짧아지면, 우상향 커브에선 더 낮은 금리로 평가돼 가격이 오르는 효과. 커브가 가파른 구간일수록 커요.</dd>
        <dt>손익분기 (breakeven)</dt><dd>(캐리 + 롤다운) ÷ 듀레이션. 보유 기간 동안 금리가 이만큼 오르기 전까지는 이익. 금리 상승에 대한 「쿠션」이에요.</dd>
      </dl>
      <h3>리스크</h3>
      <dl>
        <dt>듀레이션</dt><dd>금리가 1%p 움직일 때 채권 가격이 몇 % 움직이는지. 만기가 길수록, 쿠폰이 낮을수록 커요. 듀레이션 3이면 금리 +1%p에 가격 약 −3%.</dd>
        <dt>DV01</dt><dd>금리가 1bp 움직일 때 손익 금액. 100억 × 듀레이션 3 × 0.0001 ≈ 300만원. 포지션 크기를 비교하는 공통 단위예요.</dd>
        <dt>볼록성(컨벡시티)</dt><dd>금리가 크게 움직일 때 듀레이션만으로 계산한 것보다 손실은 작고 이익은 큰 효과. 시나리오 계산은 가격을 다시 매겨서 이 효과까지 반영해요.</dd>
        <dt>시나리오 · 스트레스</dt><dd>시나리오는 가정(평행 +50bp 등), 스트레스는 실제 과거 사건의 움직임을 지금 포지션에 그대로 적용한 것. 「최악의 날 내가 얼마나 잃나」를 미리 보는 도구예요.</dd>
      </dl>
    </div>
  </section>
"""


# ---------------------------------------------------------------- 렌더
def render(df: pd.DataFrame, built: str) -> str:
    df = df.sort_index()
    asof = df.index.max().strftime("%Y-%m-%d")
    snaps, ktb_rows, slope_cards = curve_tab(df)
    mrows, cheap, rich = rv.matrix(df)
    mx = "".join(f'<tr><th>{r["name"]}</th>{"".join(rv._cell_html(c) for c in r["cells"])}</tr>' for r in mrows)
    lst = lambda xs: ", ".join(f'<b>{c["name"]}</b>({c["sp"]:.0f}bp, 1년 중 {c["pct"]})' for c in xs) or "—"
    missing = sum(1 for r in mrows for c in r["cells"] if "sp" not in c)
    miss = (f'<div class="muted" style="margin-top:6px">— 칸 {missing}개는 1·5년 민평을 새로 받는 중이에요. PC 실행기가 한 번 돌면 채워져요.</div>' if missing else "")
    fl = rv.flies(df)
    fly_html = ""
    for f in fl:
        side = "배(가운데)가 <b>싸다</b>" if f["z"] > 1 else "배(가운데)가 <b>비싸다</b>" if f["z"] < -1 else "1년 평균 근처"
        fly_html += (f'<div class="card fly"><div class="fh"><b>{f["name"]} 버터플라이</b><span class="muted">{f["date"]}</span></div>'
                     f'<div class="kv"><div><div class="l">오늘</div><div class="v">{f["now"]:+.1f}bp</div></div>'
                     f'<div><div class="l">1년 평균</div><div class="v">{f["avg"]:+.1f}bp</div></div>'
                     f'<div><div class="l">z-점수</div><div class="v">{f["z"]:+.2f}</div></div>'
                     f'<div><div class="l">1년 중</div><div class="v">{f["pct"]}</div></div></div>'
                     f'<div class="msg">{side} · 5일 {_sgn(f["d5"])}</div>'
                     f'<div style="position:relative;height:160px"><canvas data-fly="{f["name"]}"></canvas></div></div>')
    cr = rv.carry(df)
    cr_rows = "".join(
        f'<tr><td class="l"><b>{i + 1}. {r["name"]}</b><div class="yy">{r["y"]:.3f}% · 듀레이션 {r["dur"]:.1f}</div></td>'
        f'<td>{r["carry"]:+.2f}%</td><td class="{"pos" if r["roll"] >= 0 else "neg"}">{r["roll"]:+.2f}%</td>'
        f'<td><b>{r["tot"]:+.2f}%</b></td><td><b>{r["be"]:.0f}bp</b></td></tr>' for i, r in enumerate(cr[:10]))
    data = {"snaps": snaps, "tenors": [t for t, _ in KTB], "fly": {f["name"]: f["hist"] for f in fl}, "risk": risk_payload(df)}
    rep = {"__ASOF__": asof, "__BUILT__": built, "__KTBROWS__": ktb_rows, "__SLOPES__": slope_cards,
           "__MX__": mx, "__CHEAP__": lst(cheap), "__RICH__": lst(rich), "__MISS__": miss, "__SECTOR__": sector_rows(df),
           "__FLY__": fly_html or '<div class="muted">데이터 부족</div>', "__CR__": cr_rows, "__ZTOP__": ztop(df),
           "__DATA__": json.dumps(data, ensure_ascii=False)}
    cm = comments(df)
    z1 = ztop_first(df)
    best_roll = max(cr, key=lambda r: r["roll"]) if cr else None
    fl_txt = " ".join(f'{f["name"]}는 z {f["z"]:+.1f}로 ' + ("가운데가 이례적으로 <b>싸요</b>." if f["z"] > 1.5 else "가운데가 이례적으로 <b>비싸요</b>." if f["z"] < -1.5 else "평소 범위예요.") for f in fl)
    rep.update({
        "__G_CURVE__": _g("커브 그래프", "가로축은 만기(1~30년), 세로축은 금리예요. 굵은 파란 선이 오늘, 주황·보라·회색 점선이 1주·1개월·1년 전 커브예요. 선과 선 사이 간격이 그 기간 동안 금리가 움직인 크기예요.",
            "① 선 전체가 위/아래로 평행 이동 → 금리 수준 자체의 변화. ② <b>왼쪽(단기)만</b> 움직임 → 기준금리 기대 변화. ③ <b>오른쪽(장기)만</b> 움직임 → 성장·물가 전망이나 장기채 수급 변화. ④ 기울기가 가팔라지면 스티프닝, 평평해지면 플래트닝이에요. 금리가 오르며 가팔라지면 「베어 스티프닝」처럼 방향(불/베어)과 모양을 합쳐 불러요.", cm.get("curve", "")),
        "__G_SLOPE__": _g("기울기·금리 기대 카드", "기울기는 두 만기의 금리 차(bp)예요. 「통안 1년 − 기준금리」, 「국고 2년 − 기준금리」는 시장이 예상하는 기준금리 경로를, 「CP − CD」는 단기 자금시장의 긴장도를 보여줘요.",
            "카드의 숫자는 오늘 값, 「1년 중」은 최근 1년 범위에서의 위치, z는 평소에서 벗어난 정도예요. 예) 통안 1년 − 기준금리가 +40bp 이상이면 1년 안에 인상 1~2회를 가격에 넣은 상태, 0 근처면 동결, 마이너스면 인하 기대. CP − CD가 1년 중 90 이상이면 단기 조달이 빡빡하다는 경고예요."),
        "__G_MATRIX__": _g("크레딧 매트릭스", "각 칸은 「그 업권·등급·만기의 민평 금리 − 같은 만기 국고 민평 금리」(bp)예요. 숫자가 클수록 투자자가 위험 보상을 많이 요구한다는 뜻이에요. 색은 그 칸이 최근 1년 중 어디에 있는지를 보여줘요.",
            "① <b>가로(같은 등급, 만기만 다름)</b>로 보면 기간 프리미엄 — 5년이 1년보다 훨씬 넓으면 장기 신용위험·수급 부담. ② <b>세로(같은 만기, 등급 다름)</b>로 보면 신용 차별화 — 아래로 갈수록 급하게 넓어지면 하위 등급 회피. ③ <b>색</b>으로 「평소 대비」를 봐요 — 숫자 자체가 커도 평소 수준이면 회색, 평소보다 넓으면 초록. ④ 5일 변화가 계속 + 면 지금 벌어지는 중이라 서두를 필요 없어요."),
        "__G_SECTOR__": _g("업권별 스프레드 표", "업권별 3년 민평 스프레드와 1일·1주·1개월 변화예요. 1년 중 위치와 z로 평소와 비교해요.",
            "여러 업권이 <b>같이</b> 넓어지면 시장 전체 요인(금리 급등, 자금 이탈), <b>한 업권만</b> 넓어지면 그 업권 이슈(예: 여전채만 → 2금융권 조달·PF 우려). 상위 등급(은행채·AA−)보다 하위 등급(A−·BBB+)이 먼저 움직이는지도 보세요 — 신용 경계가 퍼지는 순서예요.", cm.get("sector", "")),
        "__G_Z__": _g("z-점수 Top 5", "등급 간·만기 간·업권 간 격차 중에서 1년 평균으로부터 가장 멀리 간 것을 순서대로 보여줘요. z = (오늘 − 1년 평균) ÷ 1년 표준편차.",
            "|z| 1 미만은 일상 범위, 1~2는 눈여겨볼 만함, 2 이상은 이례적이에요. 이례적인 격차는 평균으로 돌아갈 「기회」일 수도, 시장 구조가 바뀐 「신호」일 수도 있어요. 왜 벌어졌는지(뉴스, 발행 물량, 정책)를 같이 확인하는 게 핵심이에요.", z1),
        "__G_FLY__": _g("버터플라이 그래프", "2 × 가운데 만기 − 짧은 만기 − 긴 만기 (bp). 파란 선이 매일 값, 점선이 1년 평균이에요.",
            "선이 점선보다 <b>위</b>면 가운데 만기가 양 끝보다 상대적으로 싸고(금리가 높음), <b>아래</b>면 비싸요. 운용역은 이걸 보고 「가운데를 사고 양 끝을 판다(또는 반대)」 같은 커브 내 상대가치 매매를 해요. 기준금리 기대가 바뀌는 시기엔 2~3년 구간이 먼저 움직여 버터플라이가 크게 흔들려요.", fl_txt),
        "__G_CARRY__": _g("캐리·롤다운 랭킹", "3개월 들고 있을 때 「이자(캐리) + 커브를 따라 내려오는 효과(롤다운)」가 얼마인지, 그리고 금리가 몇 bp 오르면 그 이익이 다 사라지는지(손익분기)를 계산해요.",
            "손익분기가 클수록 금리 상승에 덜 취약해요. 만기가 짧으면 듀레이션이 작아 손익분기가 커지기 쉬워요. 롤다운이 큰 구간은 커브가 가파른 구간이에요. 단, 신용위험(부도·등급 하락)은 빠져 있으니 낮은 등급이 위에 오는 건 위험 보상이라고 생각하세요.",
            (f'롤다운이 가장 큰 구간은 <b>{best_roll["name"]}</b>({best_roll["roll"]:+.2f}%)예요.' if best_roll else "")),
        "__G_DV01__": _g("DV01·듀레이션", "듀레이션은 금리 1%p 변화에 대한 가격 변화율(%), DV01은 금리 1bp 변화에 대한 손익 금액이에요. 예) 100억, 듀레이션 3 → DV01 ≈ 300만원.",
            "DV01이 크다 = 금리에 크게 베팅하고 있다는 뜻이에요. 운용역은 「이 포트폴리오 DV01이 얼마냐」로 리스크 한도를 관리해요. 같은 금액이라도 30년물은 3년물보다 DV01이 약 6배 커요. 금액·종류·만기를 바꿔 가며 감을 익혀 보세요."),
        "__G_SCEN__": _g("시나리오 손익", "미리 정한 금리 변화(평행 이동, 기울기 변화, 크레딧 확대)를 줬을 때 포지션 손익이에요. 가격을 다시 매겨서 계산해서 볼록성 효과까지 들어가 있어요.",
            "「평행 +100bp」 손실이 감당 가능한지가 기본 점검이에요. 스티프닝에서 손실이 크면 장기물 비중이 큰 것, 크레딧 확대에서 손실이 크면 회사채·여전채 비중이 큰 거예요. 내 포지션의 약점이 어느 시나리오인지 찾는 게 목적이에요."),
        "__G_STRESS__": _g("과거 스트레스 재현", "실제 위기 기간 동안 국고 만기별 금리와 크레딧 스프레드가 움직인 만큼을 지금 포지션에 그대로 적용해요.",
            "레고랜드(2022.10)는 금리보다 <b>크레딧·단기시장</b> 충격, 코로나(2020.3)는 <b>장기 금리·크레딧 동반</b> 충격, 2022 긴축은 <b>전 구간 금리 급등</b>이었어요. 어떤 사건에서 크게 잃는지가 내 포지션이 어떤 위험에 노출됐는지 알려줘요."),
        "__GUIDETAB__": GUIDE_TAB,
    })
    html = HTML
    for k, v in rep.items():
        html = html.replace(k, v)
    return html


HTML = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BOND · Rates & Spreads Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
  :root { --bg:#0f1419; --card:#1a2028; --line:#2a323d; --fg:#e6e9ee; --muted:#8b95a3; --accent:#4dabf7; --up:#ff6b6b; --down:#4dabf7; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif; background:var(--bg); color:var(--fg); line-height:1.6; }
  .wrap { max-width:900px; margin:0 auto; padding:24px 16px 64px; }
  a { color:var(--accent); text-decoration:none; }
  h1 { font-size:24px; margin:8px 0 4px; } h2 { font-size:17px; margin:24px 0 6px; }
  .sub, .muted { color:var(--muted); font-size:13px; }
  .lead { color:var(--muted); font-size:13.5px; margin:0 0 10px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
  .tabs { display:flex; gap:2px; border-bottom:1px solid var(--line); margin:14px 0 4px; overflow-x:auto; scrollbar-width:none; } .tabs::-webkit-scrollbar { display:none; }
  .tabs button { background:none; border:none; color:var(--muted); font-size:15px; padding:10px 11px; cursor:pointer; white-space:nowrap; border-bottom:2px solid transparent; margin-bottom:-1px; font-family:inherit; }
  .tabs button.on { color:var(--fg); border-bottom-color:var(--accent); font-weight:700; }
  section { display:none; } section.on { display:block; }
  .grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(160px,1fr)); gap:10px; }
  .k .l { font-size:12.5px; color:var(--muted); } .k .v { font-size:22px; font-weight:800; line-height:1.3; } .k .v small { font-size:12px; margin-left:2px; }
  .k .m { font-size:11.5px; color:var(--muted); line-height:1.45; }
  .t { width:100%; border-collapse:collapse; font-size:13px; } .t td, .t th { border-bottom:1px solid var(--line); padding:6px 4px; text-align:right; white-space:nowrap; }
  .t th { color:var(--muted); font-weight:600; font-size:12px; } .t td.l, .t th.l { text-align:left; white-space:normal; }
  .yy { font-size:11px; color:var(--muted); font-weight:400; }
  .up { color:var(--up); } .down { color:var(--down); } .pos { color:#69db7c; } .neg { color:#ff8787; }
  .scroll { overflow-x:auto; }
  .mx { width:100%; border-collapse:separate; border-spacing:4px; }
  .mx th { font-size:13px; text-align:left; font-weight:700; white-space:nowrap; padding-right:4px; }
  .mx thead th { text-align:center; color:var(--muted); font-weight:600; }
  .mx td { border-radius:8px; padding:7px 4px; text-align:center; vertical-align:middle; }
  .mx .s { font-size:18px; font-weight:800; line-height:1.2; } .mx .s small { font-size:11px; font-weight:600; margin-left:1px; }
  .mx .p, .mx .d { font-size:11px; line-height:1.35; opacity:.85; }
  .c5 { background:rgba(32,201,151,.38); } .c4 { background:rgba(32,201,151,.18); } .c3 { background:rgba(139,149,163,.10); }
  .c2 { background:rgba(255,146,43,.18); } .c1 { background:rgba(255,146,43,.38); } .na { color:var(--muted); background:rgba(139,149,163,.06); }
  .legend { display:flex; gap:8px; flex-wrap:wrap; font-size:11.5px; margin-top:8px; color:var(--muted); }
  .soon li { margin:6px 0; } .soon .tg { display:inline-block; font-size:11px; font-weight:700; border-radius:4px; padding:0 6px; margin-right:6px; background:rgba(255,212,59,.25); }
  .legend i { display:inline-block; width:14px; height:10px; border-radius:3px; margin-right:3px; vertical-align:-1px; }
  .pick { margin-top:10px; font-size:13.5px; line-height:1.7; }
  .fly { margin-bottom:12px; } .fh { display:flex; justify-content:space-between; align-items:baseline; }
  .kv { display:grid; grid-template-columns:repeat(4,1fr); gap:6px; margin:8px 0; }
  .kv .l { font-size:11.5px; color:var(--muted); } .kv .v { font-size:17px; font-weight:800; }
  .msg { font-size:13.5px; margin-bottom:8px; }
  .pos-row { display:grid; grid-template-columns:1.1fr 1.5fr .8fr 28px; gap:6px; margin-bottom:6px; align-items:center; }
  .pos-row input, .pos-row select { width:100%; background:var(--bg); color:var(--fg); border:1px solid var(--line); border-radius:8px; padding:7px 6px; font-size:14px; font-family:inherit; }
  .pos-row button, .addbtn { background:none; border:1px solid var(--line); color:var(--muted); border-radius:8px; cursor:pointer; font-family:inherit; }
  .pos-row button { height:34px; } .addbtn { padding:6px 12px; font-size:13px; margin-top:4px; }
  .hdr { font-size:11.5px; color:var(--muted); }
  .tot { display:grid; grid-template-columns:repeat(3,1fr); gap:8px; margin-top:12px; }
  .box { background:rgba(139,149,163,.08); border-radius:10px; padding:8px 10px; } .box .l { font-size:11.5px; color:var(--muted); } .box .v { font-size:18px; font-weight:800; }
  details { margin-top:10px; font-size:13px; color:var(--muted); } summary { cursor:pointer; color:var(--fg); }
  .today { margin:10px 0 0; font-size:13.5px; line-height:1.65; background:rgba(77,171,247,.10); border-left:3px solid var(--accent); border-radius:6px; padding:8px 10px; }
  details.guide { margin:8px 0 4px; background:var(--card); border:1px solid var(--line); border-radius:10px; padding:8px 12px; }
  details.guide summary { font-weight:700; font-size:13.5px; } details.guide .gc p { margin:8px 0; color:var(--fg); font-size:13.5px; line-height:1.7; }
  .gl h3 { font-size:15px; margin:18px 0 6px; } .gl h3:first-child { margin-top:0; } .gl ol { padding-left:20px; font-size:14px; } .gl li { margin:4px 0; }
  .gl dt { font-weight:700; font-size:14px; margin-top:10px; } .gl dd { margin:2px 0 0; font-size:13.5px; color:var(--muted); line-height:1.65; }
</style></head>
<body><div class="wrap">
  <h1>🏦 BOND</h1>
  <div class="sub">채권 운용역·심사역이 보는 지표 · 기준일 __ASOF__ · 페이지 생성 __BUILT__</div>
  <div class="tabs" id="btabs">
    <button data-t="curve">커브·금리</button><button data-t="credit">크레딧</button><button data-t="rv">상대가치</button><button data-t="flow">수급</button><button data-t="risk">리스크</button><button data-t="review">심사</button><button data-t="guide">📘 가이드</button>
  </div>

  <!-- ① 커브·금리 -->
  <section id="curve">
    <h2>국고 커브 비교</h2>
    <p class="lead">오늘 커브를 1주·1개월·1년 전과 겹쳐 봐요. 어느 구간이 움직였는지가 핵심이에요(단기만 = 정책 기대, 장기만 = 성장·물가·수급).</p>
    <div class="card"><div style="position:relative;height:230px"><canvas id="cvChart"></canvas></div></div>
    __G_CURVE__
    <h2>만기별 금리와 변화</h2>
    <div class="card scroll"><table class="t"><thead><tr><th class="l">만기</th><th>금리</th><th>1일</th><th>1주</th><th>1개월</th></tr></thead><tbody>__KTBROWS__</tbody></table></div>
    <h2>기울기 · 금리 기대</h2>
    <div class="grid">__SLOPES__</div>
    __G_SLOPE__
  </section>

  <!-- ② 크레딧 -->
  <section id="credit">
    <h2>등급 × 만기 스프레드 매트릭스</h2>
    <p class="lead">같은 만기 국고 민평 대비 가산금리(bp)와 최근 1년 중 위치예요. <b>초록 = 넓음 = 싸다</b>, <b>주황 = 좁음 = 비싸다</b>.</p>
    <div class="card">
      <table class="mx"><thead><tr><th></th><th>1년</th><th>3년</th><th>5년</th></tr></thead><tbody>__MX__</tbody></table>
      <div class="legend"><span><i class="c5"></i>80+ 매우 쌈</span><span><i class="c4"></i>60~80</span><span><i class="c3"></i>보통</span><span><i class="c2"></i>20~40</span><span><i class="c1"></i>20 미만 매우 비쌈</span></div>
      __MISS__
      <div class="pick">🟢 상대적으로 <b>싼</b> 칸: __CHEAP__<br>🟠 상대적으로 <b>비싼</b> 칸: __RICH__</div>
      __G_MATRIX__
      <details><summary>심사역은 이렇게 봐요</summary>
        한 칸만 튀면 그 업권·등급 고유 이슈(예: 여전채만 넓음 → 2금융권 조달 우려), 한 줄(등급) 전체가 넓으면 그 등급 신용 우려,
        한 열(만기) 전체가 넓으면 기간 프리미엄·수급 문제일 가능성이 커요. 스프레드가 넓어지는 속도(5일 변화)도 같이 보세요.
      </details>
    </div>
    <h2>업권별 3년 스프레드</h2>
    <div class="card scroll"><table class="t"><thead><tr><th class="l">업권</th><th>스프레드</th><th>1일</th><th>1주</th><th>1개월</th><th>1년 중</th><th>z</th></tr></thead><tbody>__SECTOR__</tbody></table></div>
    __G_SECTOR__
  </section>

  <!-- ③ 상대가치 -->
  <section id="rv">
    <h2>평소와 가장 다른 스프레드 Top 5</h2>
    <p class="lead">등급 간·만기 간·업권 간 격차 중 1년 평균에서 가장 멀리 간 것들이에요. |z| ≥ 2면 이례적 — 되돌림(평균 회귀) 후보이거나 구조 변화의 신호예요.</p>
    <div class="card scroll"><table class="t"><thead><tr><th class="l">격차</th><th>오늘</th><th>z</th><th>1년 중</th></tr></thead><tbody>__ZTOP__</tbody></table></div>
    __G_Z__
    <h2>커브 버터플라이</h2>
    <p class="lead">2×가운데 − 짧은 쪽 − 긴 쪽 (bp). + 면 가운데가 싸고, − 면 비싸요.</p>
    __FLY__
    __G_FLY__
    <h2>캐리·롤다운 랭킹 (3개월 보유)</h2>
    <p class="lead">곡선 불변·자기자본 가정. 손익분기 = 금리가 이만큼 오르기 전까진 이익. <b>신용위험은 빠져 있어서</b> 같은 등급끼리 비교하는 게 공정해요.</p>
    <div class="card scroll"><table class="t"><thead><tr><th class="l">구간</th><th>캐리</th><th>롤다운</th><th>합계</th><th>손익<br>분기</th></tr></thead><tbody>__CR__</tbody></table>
      <div class="muted" style="margin-top:8px">조달금리·보유기간을 바꿔 보려면 <a href="calc.html">🧮 캐리 계산기</a>.</div></div>
    __G_CARRY__
  </section>

  <!-- ④ 수급 (준비 중) -->
  <section id="flow">
    <h2>수급 — 돈은 어디로 흐르나</h2>
    <p class="lead">기관·외국인의 매수 여력과 공급 물량이에요. 새 데이터를 PC 실행기로 받아야 해서 다음 단계에서 하나씩 채워요.</p>
    <div class="card soon"><ul>
      <li><span class="tg">준비 중</span><b>채권형펀드·MMF 자금 유출입</b> (KOFIA) — 기관 매수 여력의 선행 지표</li>
      <li><span class="tg">준비 중</span><b>국고채 입찰 결과</b> — 낙찰금리·응찰률, 월간 발행 계획</li>
      <li><span class="tg">준비 중</span><b>국채선물 3·10년 외국인 순매수</b> — 외국인 방향성</li>
      <li><span class="tg">검토 중</span><b>외국인 채권 보유·순매수</b>, <b>회사채 수요예측 경쟁률·미매각</b></li>
    </ul></div>
  </section>

  <!-- ⑤ 리스크 -->
  <section id="risk">
    <h2>내 포지션 DV01</h2>
    <p class="lead">보유 채권을 넣으면 금리가 1bp 움직일 때 손익(DV01)과 시나리오별 손익을 계산해요. 액면 근처 이표채(반기 이자) 가정, 오늘 곡선으로 재평가.</p>
    <div class="card">
      <div class="pos-row hdr"><div>금액 (억원)</div><div>종류</div><div>만기 (년)</div><div></div></div>
      <div id="pos"></div>
      <button class="addbtn" id="add">+ 채권 추가</button>
      <div class="tot" id="tot"></div>
    </div>
    __G_DV01__
    <h2>시나리오 손익</h2>
    <div class="card scroll"><table class="t" id="scen"></table>
      <div class="muted" style="margin-top:6px">스티프닝 = 2년 이하 −10bp, 10년 이상 +20bp (사이는 직선) · 플래트닝 = 반대 · 크레딧 확대 = 국고 외 채권만 +50bp</div></div>
    __G_SCEN__
    <h2>과거 스트레스 재현</h2>
    <p class="lead">그때 실제로 움직인 국고 만기별 변화와 크레딧 스프레드(회사채 AA− − 국고 3년) 변화를 지금 포지션에 그대로 적용해요.</p>
    <div class="card scroll"><table class="t" id="stress"></table></div>
    __G_STRESS__
  </section>

  <!-- ⑥ 심사 (준비 중) -->
  <section id="review">
    <h2>심사 — 발행사와 업권의 신용</h2>
    <p class="lead">지금 볼 수 있는 심사 관점 지표는 <a href="#credit" onclick="show('credit')">크레딧 탭</a>의 매트릭스·업권별 스프레드예요. 아래 항목은 다음 단계에서 채워요.</p>
    <div class="card soon"><ul>
      <li><span class="tg">준비 중</span><b>업권 건전성</b> — 캐피탈·카드 연체율, 부동산 PF 노출 (금감원 분기 통계)</li>
      <li><span class="tg">준비 중</span><b>발행사 카드</b> — 관심 발행사의 등급·민평 스프레드·부채비율·이자보상배율·단기차입 비중 (DART 공시 API)</li>
      <li><span class="tg">검토 중</span><b>신용등급·아웃룩 변경 목록</b>과 상향/하향 비율</li>
      <li><span class="tg">검토 중</span><b>회사채 만기 도래 규모</b> — 차환 부담</li>
    </ul></div>
  </section>
__GUIDETAB__</div>
<script>
const D = __DATA__;
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
// 탭
const tabs = [...document.querySelectorAll("#btabs button")];
function show(t){ tabs.forEach(b => b.classList.toggle("on", b.dataset.t === t));
  document.querySelectorAll("section").forEach(s => s.classList.toggle("on", s.id === t));
  history.replaceState(null, "", "#" + t); }
tabs.forEach(b => b.onclick = () => show(b.dataset.t));
show((location.hash || "#curve").slice(1).replace(/[^a-z]/g, "") || "curve");
document.querySelectorAll('a[data-go]').forEach(a => a.onclick = e => { e.preventDefault(); show(a.dataset.go); scrollTo(0, 0); });
if (!document.querySelector("section.on")) show("curve");

// 차트
if (window.Chart) {
  Chart.defaults.color = css("--muted"); Chart.defaults.borderColor = css("--line"); Chart.defaults.font.size = 11;
  const COL = ["#4dabf7", "#ffa94d", "#da77f2", css("--muted")];
  new Chart(document.getElementById("cvChart"), { type:"line",
    data:{ labels:D.tenors.map(t => t + "년"), datasets:D.snaps.map((s, i) => ({ label:s.label, data:s.y, borderColor:COL[i], backgroundColor:COL[i],
      borderWidth:i ? 1.4 : 2.4, borderDash:i === 3 ? [4,4] : [], pointRadius:i ? 2 : 3, spanGaps:true })) },
    options:{ responsive:true, maintainAspectRatio:false, interaction:{ mode:"index", intersect:false },
      plugins:{ legend:{ position:"bottom", labels:{ boxWidth:12 } } }, scales:{ y:{ ticks:{ callback:v => v.toFixed(2) + "%" } } } } });
  document.querySelectorAll("canvas[data-fly]").forEach(cv => {
    const h = D.fly[cv.dataset.fly]; if (!h) return;
    const avg = h.v.reduce((a, b) => a + b, 0) / h.v.length;
    new Chart(cv, { type:"line", data:{ labels:h.d, datasets:[
      { label:"버터플라이 (bp)", data:h.v, borderColor:"#4dabf7", borderWidth:1.6, pointRadius:0 },
      { label:"1년 평균", data:h.v.map(() => avg), borderColor:css("--muted"), borderDash:[4,4], borderWidth:1, pointRadius:0 } ]},
      options:{ responsive:true, maintainAspectRatio:false, interaction:{ mode:"index", intersect:false },
        plugins:{ legend:{ display:false } }, scales:{ x:{ ticks:{ maxTicksLimit:5 } } } } });
  });
}

// 리스크: 포지션 → DV01 · 시나리오 · 스트레스
const R = D.risk, NAMES = Object.keys(R.curves);
function interp(pts, t){ if (!pts.length) return null; if (t <= pts[0][0]) return pts[0][1]; if (t >= pts[pts.length-1][0]) return pts[pts.length-1][1];
  for (let i = 0; i < pts.length - 1; i++){ const [t0,y0] = pts[i], [t1,y1] = pts[i+1]; if (t0 <= t && t <= t1) return y0 + (y1-y0)*(t-t0)/(t1-t0); } return null; }
function price(c, y, T){ const n = Math.max(1, Math.round(T*2)), r = y/200, cp = c/2; let p = 0;
  for (let k = 1; k <= n; k++) p += cp / Math.pow(1+r, k); return p + 100 / Math.pow(1+r, n); }
const KEY = "nois-bond-pos";
let P = JSON.parse(localStorage.getItem(KEY) || "null") || [{ amt:100, cv:"국고채", T:3 }, { amt:50, cv:NAMES.includes("여전채 AA−") ? "여전채 AA−" : "국고채", T:3 }];
const shiftScen = {
  "평행 +25bp": (T, cr) => 25, "평행 +50bp": (T, cr) => 50, "평행 +100bp": (T, cr) => 100, "평행 −50bp": (T, cr) => -50,
  "스티프닝": T => T <= 2 ? -10 : T >= 10 ? 20 : -10 + 30*(T-2)/8, "플래트닝": T => T <= 2 ? 10 : T >= 10 ? -20 : 10 - 30*(T-2)/8,
  "크레딧 확대 +50bp": (T, cr) => cr ? 50 : 0 };
const fmt = v => (v >= 0 ? "+" : "−") + Math.abs(v).toLocaleString("ko-KR", { maximumFractionDigits:1 });
function pnl(dy){ // dy(T, isCredit) → bp, 결과: 억원
  return P.reduce((s, p) => { const pts = R.curves[p.cv] || []; const y = interp(pts, p.T); if (y == null || !p.amt) return s;
    const cr = p.cv !== "국고채"; return s + p.amt * (price(y, y + dy(p.T, cr)/100, p.T) - price(y, y, p.T)) / 100; }, 0); }
function draw(){
  localStorage.setItem(KEY, JSON.stringify(P));
  const box = document.getElementById("pos"); box.innerHTML = "";
  P.forEach((p, i) => {
    const row = document.createElement("div"); row.className = "pos-row";
    row.innerHTML = `<input type="number" min="0" step="10" value="${p.amt}"><select>${NAMES.map(n => `<option ${n === p.cv ? "selected" : ""}>${n}</option>`).join("")}</select>
      <input type="number" min="0.5" max="30" step="0.5" value="${p.T}"><button title="삭제">✕</button>`;
    const [a, s, t, x] = row.children;
    a.oninput = () => { p.amt = +a.value; calc(); }; s.onchange = () => { p.cv = s.value; calc(); }; t.oninput = () => { p.T = +t.value; calc(); };
    x.onclick = () => { P.splice(i, 1); draw(); }; box.appendChild(row);
  });
  calc();
}
document.getElementById("add").onclick = () => { P.push({ amt:100, cv:"국고채", T:5 }); draw(); };
function calc(){
  localStorage.setItem(KEY, JSON.stringify(P));
  const amt = P.reduce((s, p) => s + (+p.amt || 0), 0);
  const dv01 = -pnl(() => 1) * 1e4;   // 억원 → 만원
  let wy = 0, wd = 0;
  P.forEach(p => { const y = interp(R.curves[p.cv] || [], p.T); if (y == null) return; const d = (price(y, y - 0.01, p.T) - price(y, y + 0.01, p.T)) / (2 * 0.0001 * price(y, y, p.T));
    wy += p.amt * y; wd += p.amt * d; });
  document.getElementById("tot").innerHTML =
    `<div class="box"><div class="l">총 금액</div><div class="v">${amt.toLocaleString("ko-KR")}억</div></div>` +
    `<div class="box"><div class="l">DV01 (1bp당)</div><div class="v">${Math.round(dv01).toLocaleString("ko-KR")}만원</div></div>` +
    `<div class="box"><div class="l">평균 금리 · 듀레이션</div><div class="v">${amt ? (wy/amt).toFixed(2) : "—"}% · ${amt ? (wd/amt).toFixed(2) : "—"}</div></div>`;
  let h = "<tr><th class='l'>시나리오</th><th>손익</th><th>금액 대비</th></tr>";
  for (const [n, f] of Object.entries(shiftScen)){ const v = pnl(f);
    h += `<tr><td class="l">${n}</td><td class="${v >= 0 ? "pos" : "neg"}"><b>${fmt(v)}억</b></td><td>${amt ? fmt(v/amt*100) + "%" : "—"}</td></tr>`; }
  document.getElementById("scen").innerHTML = h;
  let s = "<tr><th class='l'>사건 (기간)</th><th>국고 3년·10년</th><th>크레딧</th><th>손익</th></tr>";
  for (const e of R.stress){ const f = (T, cr) => interp(e.ktb, T) + (cr ? e.credit : 0), v = pnl(f);
    s += `<tr><td class="l"><b>${e.name}</b><div class="yy">${e.from} ~ ${e.to} · ${e.desc}</div></td>
      <td>${fmt(interp(e.ktb, 3))} · ${fmt(interp(e.ktb, 10))}bp</td><td>${fmt(e.credit)}bp</td><td class="${v >= 0 ? "pos" : "neg"}"><b>${fmt(v)}억</b></td></tr>`; }
  document.getElementById("stress").innerHTML = s;
}
draw();
</script></body></html>"""


def write(docs: str, df: pd.DataFrame, built: str):
    with open(os.path.join(docs, "bond.html"), "w", encoding="utf-8") as f:
        f.write(render(df, built))
