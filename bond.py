"""
🏦 BOND → docs/bond.html   채권 운용역·심사역이 매일 보는 지표를 한 페이지(탭 4개)에

  탭 6개: 커브·금리 / 크레딧 / 상대가치 / 수급(준비 중) / 리스크 / 심사(준비 중)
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
</style></head>
<body><div class="wrap">
  <h1>🏦 BOND</h1>
  <div class="sub">채권 운용역·심사역이 보는 지표 · 기준일 __ASOF__ · 페이지 생성 __BUILT__</div>
  <div class="tabs" id="btabs">
    <button data-t="curve">커브·금리</button><button data-t="credit">크레딧</button><button data-t="rv">상대가치</button><button data-t="flow">수급</button><button data-t="risk">리스크</button><button data-t="review">심사</button>
  </div>

  <!-- ① 커브·금리 -->
  <section id="curve">
    <h2>국고 커브 비교</h2>
    <p class="lead">오늘 커브를 1주·1개월·1년 전과 겹쳐 봐요. 어느 구간이 움직였는지가 핵심이에요(단기만 = 정책 기대, 장기만 = 성장·물가·수급).</p>
    <div class="card"><div style="position:relative;height:230px"><canvas id="cvChart"></canvas></div></div>
    <h2>만기별 금리와 변화</h2>
    <div class="card scroll"><table class="t"><thead><tr><th class="l">만기</th><th>금리</th><th>1일</th><th>1주</th><th>1개월</th></tr></thead><tbody>__KTBROWS__</tbody></table></div>
    <h2>기울기 · 금리 기대</h2>
    <div class="grid">__SLOPES__</div>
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
      <details><summary>심사역은 이렇게 봐요</summary>
        한 칸만 튀면 그 업권·등급 고유 이슈(예: 여전채만 넓음 → 2금융권 조달 우려), 한 줄(등급) 전체가 넓으면 그 등급 신용 우려,
        한 열(만기) 전체가 넓으면 기간 프리미엄·수급 문제일 가능성이 커요. 스프레드가 넓어지는 속도(5일 변화)도 같이 보세요.
      </details>
    </div>
    <h2>업권별 3년 스프레드</h2>
    <div class="card scroll"><table class="t"><thead><tr><th class="l">업권</th><th>스프레드</th><th>1일</th><th>1주</th><th>1개월</th><th>1년 중</th><th>z</th></tr></thead><tbody>__SECTOR__</tbody></table></div>
  </section>

  <!-- ③ 상대가치 -->
  <section id="rv">
    <h2>평소와 가장 다른 스프레드 Top 5</h2>
    <p class="lead">등급 간·만기 간·업권 간 격차 중 1년 평균에서 가장 멀리 간 것들이에요. |z| ≥ 2면 이례적 — 되돌림(평균 회귀) 후보이거나 구조 변화의 신호예요.</p>
    <div class="card scroll"><table class="t"><thead><tr><th class="l">격차</th><th>오늘</th><th>z</th><th>1년 중</th></tr></thead><tbody>__ZTOP__</tbody></table></div>
    <h2>커브 버터플라이</h2>
    <p class="lead">2×가운데 − 짧은 쪽 − 긴 쪽 (bp). + 면 가운데가 싸고, − 면 비싸요.</p>
    __FLY__
    <h2>캐리·롤다운 랭킹 (3개월 보유)</h2>
    <p class="lead">곡선 불변·자기자본 가정. 손익분기 = 금리가 이만큼 오르기 전까진 이익. <b>신용위험은 빠져 있어서</b> 같은 등급끼리 비교하는 게 공정해요.</p>
    <div class="card scroll"><table class="t"><thead><tr><th class="l">구간</th><th>캐리</th><th>롤다운</th><th>합계</th><th>손익<br>분기</th></tr></thead><tbody>__CR__</tbody></table>
      <div class="muted" style="margin-top:8px">조달금리·보유기간을 바꿔 보려면 <a href="calc.html">🧮 캐리 계산기</a>.</div></div>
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
    <h2>시나리오 손익</h2>
    <div class="card scroll"><table class="t" id="scen"></table>
      <div class="muted" style="margin-top:6px">스티프닝 = 2년 이하 −10bp, 10년 이상 +20bp (사이는 직선) · 플래트닝 = 반대 · 크레딧 확대 = 국고 외 채권만 +50bp</div></div>
    <h2>과거 스트레스 재현</h2>
    <p class="lead">그때 실제로 움직인 국고 만기별 변화와 크레딧 스프레드(회사채 AA− − 국고 3년) 변화를 지금 포지션에 그대로 적용해요.</p>
    <div class="card scroll"><table class="t" id="stress"></table></div>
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
</div>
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
