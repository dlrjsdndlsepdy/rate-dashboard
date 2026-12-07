"""
📐 상대가치 → docs/rv.html  ("어디가 싸고 어디가 비싼가")

1) 크레딧 매트릭스: 등급 × 만기(1·3·5년) 스프레드 = 크레딧 민평 − 같은 만기 국고 민평 (bp)
   1년 중 위치(최근 약 260영업일 중 오늘보다 낮았던 날의 비율)로 색칠
   위치가 높을수록 스프레드가 넓음 = 국고 대비 싸다(가산금리를 많이 줌), 낮을수록 비싸다
2) 커브 버터플라이: 2·5·10년 = 2×5년 − 2년 − 10년,  1·3·5년 = 2×3년 − 1년 − 5년  (bp, ECOS 국고)
   + 이면 가운데(배)가 양 끝보다 금리가 높음 = 배가 싸다,  − 이면 배가 비싸다
3) 캐리·롤다운 랭킹: 3개월 보유, 곡선 불변, 자기자본(조달 0) 가정
   손익분기 = (캐리 + 롤다운) ÷ 보유 후 수정듀레이션 → 금리가 이만큼 오르기 전까진 이익
   (calc.py 와 같은 근사식)
"""
import json
import math
import os

import pandas as pd

YEAR = 260      # 1년 ≈ 260영업일
HOLD = 0.25     # 보유 기간 (년) = 3개월

KTB_MP = {1: "ktb1_mp", 3: "ktb3_mp", 5: "ktb5_mp"}
MATRIX = [  # (표시 이름, {만기: 컬럼})
    ("은행채 AAA", {1: "bank_aaa_1y", 3: "bank_aaa", 5: "bank_aaa_5y"}),
    ("여전채 AA−", {1: "yeojeon_aa_1y", 3: "yeojeon_aa", 5: "yeojeon_aa_5y"}),
    ("여전채 A+", {1: "yeojeon_a_plus_1y", 3: "yeojeon_a_plus", 5: "yeojeon_a_plus_5y"}),
    ("회사채 AA−", {1: "corp_aa_mp_1y", 3: "corp_aa_mp", 5: "corp_aa_mp_5y"}),
    ("회사채 A−", {1: "corp_a_minus_1y", 3: "corp_a_minus", 5: "corp_a_minus_5y"}),
    ("회사채 BBB+", {1: "corp_bbb_plus_1y", 3: "corp_bbb_plus", 5: "corp_bbb_plus_5y"}),
]
CURVES = [  # 캐리 랭킹용 곡선 (만기, 컬럼)
    ("국고채", [(1, "ktb1"), (2, "ktb2"), (3, "ktb3"), (5, "ktb5"), (10, "ktb10"), (20, "ktb20"), (30, "ktb30")]),
] + [(n, sorted(m.items())) for n, m in MATRIX]


def _pct(s: pd.Series):
    s = s.dropna().iloc[-YEAR:]
    if len(s) < 40:
        return None
    return round(float((s.iloc[:-1] < s.iloc[-1]).mean() * 100))


def _chg(s: pd.Series, n=5):
    s = s.dropna()
    return round(float(s.iloc[-1] - s.iloc[-1 - n]), 1) if len(s) > n else None


def matrix(df):
    rows, cells = [], []
    for name, m in MATRIX:
        row = {"name": name, "cells": []}
        for t in (1, 3, 5):
            c, k = m.get(t), KTB_MP.get(t)
            if c in df.columns and k in df.columns and df[c].notna().sum() > 40:
                sp = ((df[c] - df[k]) * 100).dropna()
                cell = {"t": t, "y": round(float(df[c].dropna().iloc[-1]), 3), "sp": round(float(sp.iloc[-1]), 1),
                        "d5": _chg(sp), "pct": _pct(sp), "date": sp.index[-1].strftime("%m/%d"), "name": f"{name} {t}년"}
                cells.append(cell)
            else:
                cell = {"t": t}
            row["cells"].append(cell)
        rows.append(row)
    ok = [c for c in cells if c.get("pct") is not None]
    cheap = sorted(ok, key=lambda c: -c["pct"])[:3]
    rich = sorted(ok, key=lambda c: c["pct"])[:3]
    return rows, cheap, rich


def flies(df):
    out = []
    for name, (a, b, c) in [("2·5·10년", ("ktb2", "ktb5", "ktb10")), ("1·3·5년", ("ktb1", "ktb3", "ktb5"))]:
        if not {a, b, c} <= set(df.columns):
            continue
        f = ((2 * df[b] - df[a] - df[c]) * 100).dropna()
        if len(f) < 60:
            continue
        y = f.iloc[-YEAR:]
        now, avg, sd = float(f.iloc[-1]), float(y.mean()), float(y.std())
        z = (now - avg) / sd if sd > 0 else 0.0
        out.append({"name": name, "legs": (a, b, c), "now": round(now, 1), "avg": round(avg, 1), "z": round(z, 2),
                    "pct": _pct(f), "d5": _chg(f), "date": f.index[-1].strftime("%Y-%m-%d"),
                    "hist": {"d": [d.strftime("%Y-%m-%d") for d in y.index], "v": [round(float(v), 1) for v in y]}})
    return out


def _dur(y, t):
    y = max(y, 1e-4) / 100
    return (1 - (1 + y / 2) ** (-2 * t)) / y


def _interp(pts, t):
    for (t0, y0), (t1, y1) in zip(pts, pts[1:]):
        if t0 <= t <= t1:
            return y0 + (y1 - y0) * (t - t0) / (t1 - t0)
    return None


def carry(df):
    out = []
    for name, pts in CURVES:
        pp = [(t, float(df[c].dropna().iloc[-1])) for t, c in pts if c in df.columns and df[c].notna().any()]
        if len(pp) < 2:
            continue
        for t, y0 in pp:
            te = t - HOLD
            ye = _interp(pp, te)
            if ye is None:
                continue
            de = _dur(ye, te)
            c_ = y0 * HOLD                     # %
            r_ = de * (y0 - ye)                # %
            tot = c_ + r_
            out.append({"name": f"{name} {t}년", "y": round(y0, 3), "carry": round(c_, 3), "roll": round(r_, 3),
                        "tot": round(tot, 3), "be": round(tot / de * 100, 1), "dur": round(de, 2)})
    return sorted(out, key=lambda r: -r["be"])


def _cell_html(c):
    if "sp" not in c:
        return '<td class="na">—</td>'
    p = c["pct"]
    cls = "na" if p is None else ("c5" if p >= 80 else "c4" if p >= 60 else "c3" if p > 40 else "c2" if p > 20 else "c1")
    d5 = "" if c["d5"] is None else f'<div class="d">{c["d5"]:+.1f}bp/5일</div>'
    pp = "" if p is None else f'<div class="p">1년 중 {p}</div>'
    return f'<td class="{cls}"><div class="s">{c["sp"]:.0f}<small>bp</small></div>{pp}{d5}</td>'


def render(df: pd.DataFrame, built: str) -> str:
    df = df.sort_index()
    rows, cheap, rich = matrix(df)
    fl = flies(df)
    cr = carry(df)
    asof = df.index.max().strftime("%Y-%m-%d")
    kof = [c["date"] for r in rows for c in r["cells"] if "date" in c]
    kof_asof = max(kof) if kof else "—"

    mx = "".join(f'<tr><th>{r["name"]}</th>{"".join(_cell_html(c) for c in r["cells"])}</tr>' for r in rows)
    lst = lambda xs: ", ".join(f'<b>{c["name"]}</b>({c["sp"]:.0f}bp, 1년 중 {c["pct"]})' for c in xs) or "—"
    missing = sum(1 for r in rows for c in r["cells"] if "sp" not in c)
    miss_note = (f'<div class="muted" style="margin-top:6px">— 칸 {missing}개는 1·5년 민평을 새로 받는 중이에요. PC 실행기가 한 번 돌고 나면 채워져요.</div>'
                 if missing else "")

    fly_html = ""
    for f in fl:
        side = "배(가운데)가 <b>싸다</b> — 가운데 금리가 양 끝보다 높음" if f["z"] > 1 else \
               "배(가운데)가 <b>비싸다</b> — 가운데 금리가 양 끝보다 낮음" if f["z"] < -1 else "1년 평균 근처 — 뚜렷한 쏠림 없음"
        d5 = "" if f["d5"] is None else f' · 5일 {f["d5"]:+.1f}bp'
        fly_html += f'''<div class="card fly"><div class="fh"><b>{f["name"]} 버터플라이</b><span class="muted">{f["date"]}</span></div>
  <div class="kv"><div><div class="l">오늘</div><div class="v">{f["now"]:+.1f}bp</div></div>
  <div><div class="l">1년 평균</div><div class="v">{f["avg"]:+.1f}bp</div></div>
  <div><div class="l">z-점수</div><div class="v">{f["z"]:+.2f}</div></div>
  <div><div class="l">1년 중 위치</div><div class="v">{f["pct"]}</div></div></div>
  <div class="msg">{side}{d5}</div>
  <div style="position:relative;height:170px"><canvas data-fly="{f["name"]}"></canvas></div></div>'''

    cr_rows = "".join(
        f'<tr><td class="l"><b>{i + 1}. {r["name"]}</b><div class="yy">{r["y"]:.3f}% · 듀레이션 {r["dur"]:.1f}</div></td>'
        f'<td>{r["carry"]:+.2f}%</td><td class="{"pos" if r["roll"] >= 0 else "neg"}">{r["roll"]:+.2f}%</td>'
        f'<td><b>{r["tot"]:+.2f}%</b></td><td><b>{r["be"]:.0f}bp</b></td></tr>'
        for i, r in enumerate(cr[:10]))
    best_roll = max(cr, key=lambda r: r["roll"]) if cr else None
    roll_note = (f'롤다운이 가장 큰 구간은 <b>{best_roll["name"]}</b>({best_roll["roll"]:+.2f}%)예요. 곡선이 가파른 구간일수록 롤다운이 커요.'
                 if best_roll else "")

    hist = {f["name"]: f["hist"] for f in fl}
    return HTML.replace("__MX__", mx).replace("__CHEAP__", lst(cheap)).replace("__RICH__", lst(rich)) \
        .replace("__MISS__", miss_note).replace("__FLY__", fly_html or '<div class="muted">데이터 부족</div>') \
        .replace("__CR__", cr_rows).replace("__ROLL__", roll_note).replace("__ASOF__", asof) \
        .replace("__KASOF__", kof_asof).replace("__BUILT__", built) \
        .replace("__HIST__", json.dumps(hist, ensure_ascii=False))


HTML = r"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>상대가치 · Rates & Spreads Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<style>
  :root { --bg:#0f1419; --card:#1a2028; --line:#2a323d; --fg:#e6e9ee; --muted:#8b95a3; --accent:#4dabf7; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:-apple-system,"Apple SD Gothic Neo","Malgun Gothic",sans-serif; background:var(--bg); color:var(--fg); line-height:1.6; }
  .wrap { max-width:860px; margin:0 auto; padding:24px 16px 64px; }
  a { color:var(--accent); text-decoration:none; }
  h1 { font-size:24px; margin:8px 0 4px; } h2 { font-size:18px; margin:26px 0 6px; }
  .sub, .muted { color:var(--muted); font-size:13px; }
  .lead { color:var(--muted); font-size:13.5px; margin:0 0 10px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
  table { width:100%; border-collapse:separate; border-spacing:4px; }
  .mx th { font-size:13px; text-align:left; font-weight:700; white-space:nowrap; padding-right:4px; }
  .mx thead th { text-align:center; color:var(--muted); font-weight:600; }
  .mx td { border-radius:8px; padding:7px 4px; text-align:center; vertical-align:middle; }
  .mx .s { font-size:18px; font-weight:800; line-height:1.2; } .mx .s small { font-size:11px; font-weight:600; margin-left:1px; }
  .mx .p, .mx .d { font-size:11px; line-height:1.35; opacity:.85; }
  .c5 { background:rgba(32,201,151,.38); } .c4 { background:rgba(32,201,151,.18); } .c3 { background:rgba(139,149,163,.10); }
  .c2 { background:rgba(255,146,43,.18); } .c1 { background:rgba(255,146,43,.38); } .na { color:var(--muted); background:rgba(139,149,163,.06); }
  .legend { display:flex; gap:6px; flex-wrap:wrap; font-size:11.5px; margin-top:8px; color:var(--muted); align-items:center; }
  .legend i { display:inline-block; width:14px; height:10px; border-radius:3px; margin-right:3px; vertical-align:-1px; }
  .pick { margin-top:10px; font-size:13.5px; line-height:1.7; }
  .fly { margin-bottom:12px; } .fh { display:flex; justify-content:space-between; align-items:baseline; }
  .kv { display:grid; grid-template-columns:repeat(4,1fr); gap:6px; margin:8px 0; }
  .kv .l { font-size:11.5px; color:var(--muted); } .kv .v { font-size:17px; font-weight:800; }
  .msg { font-size:13.5px; margin-bottom:8px; }
  .cr { border-collapse:collapse; font-size:13px; } .cr td, .cr th { border-bottom:1px solid var(--line); padding:6px 4px; text-align:right; white-space:nowrap; }
  .cr th { color:var(--muted); font-weight:600; font-size:12px; } .cr td.l, .cr th.l { text-align:left; white-space:normal; } .cr .yy { font-size:11px; color:var(--muted); font-weight:400; }
  .scroll { overflow-x:auto; }
  .pos { color:#69db7c; } .neg { color:#ff8787; }
  details { margin-top:10px; font-size:13px; color:var(--muted); } summary { cursor:pointer; color:var(--fg); }
</style></head>
<body><div class="wrap">
  <h1>📐 상대가치</h1>
  <div class="sub">어디가 싸고 어디가 비싼가 · 금리 기준일 __ASOF__ · 민평 기준일 __KASOF__ · 페이지 생성 __BUILT__</div>

  <h2>① 크레딧 매트릭스 (국고 대비 스프레드)</h2>
  <p class="lead">같은 만기 국고 민평보다 금리를 얼마나 더 주는지(bp)와, 그게 최근 1년 중 어디쯤인지예요. <b>초록일수록 넓음 = 싸다</b>, <b>주황일수록 좁음 = 비싸다</b>.</p>
  <div class="card">
    <table class="mx"><thead><tr><th></th><th>1년</th><th>3년</th><th>5년</th></tr></thead><tbody>__MX__</tbody></table>
    <div class="legend"><span><i class="c5"></i>1년 중 80+ 매우 쌈</span><span><i class="c4"></i>60~80</span><span><i class="c3"></i>보통</span><span><i class="c2"></i>20~40</span><span><i class="c1"></i>20 미만 매우 비쌈</span></div>
    __MISS__
    <div class="pick">🟢 상대적으로 <b>싼</b> 칸: __CHEAP__<br>🟠 상대적으로 <b>비싼</b> 칸: __RICH__</div>
    <details><summary>어떻게 읽나요?</summary>
      스프레드가 1년 중 높은 위치면 국고 대비 보상이 평소보다 크다는 뜻이라 "싸다"고 봐요. 다만 넓어진 데는 이유(신용 우려, 수급 부담)가 있을 수 있으니,
      같은 등급의 다른 만기나 다른 업권과 비교해서 그 칸만 튀는지 확인하는 게 상대가치의 핵심이에요. 예) 여전채 AA−만 넓고 회사채 AA−는 평범하면 → 2금융권 고유 이슈.
    </details>
  </div>

  <h2>② 커브 버터플라이</h2>
  <p class="lead">가운데 만기(배)가 양 끝(날개)보다 싼지 비싼지를 봐요. 2×가운데 − 짧은 쪽 − 긴 쪽 (bp). z-점수가 ±1을 넘으면 평소와 다르게 쏠린 상태예요.</p>
  __FLY__

  <h2>③ 캐리·롤다운 랭킹 (3개월 보유)</h2>
  <p class="lead">오늘 사서 3개월 들고 있을 때, 금리가 얼마나 올라야 본전인지(손익분기) 순서예요. 곡선 불변·자기자본 가정. 손익분기가 클수록 금리 상승에 대한 <b>쿠션</b>이 두꺼워요. 단, <b>신용위험은 빠져 있어요</b>. 낮은 등급이 위에 오는 건 그만큼 부도 위험을 보상받는 몫이라, 같은 등급끼리 비교하는 게 공정해요.</p>
  <div class="card scroll"><table class="cr"><thead><tr><th class="l">구간</th><th>캐리</th><th>롤다운</th><th>합계</th><th>손익<br>분기</th></tr></thead><tbody>__CR__</tbody></table>
    <div class="muted" style="margin-top:8px">__ROLL__ 직접 바꿔 보려면 <a href="calc.html">🧮 캐리 계산기</a>에서 조달금리·보유기간을 넣어 보세요.</div></div>
</div>
<script>
const HIST = __HIST__;
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
if (window.Chart) {
  Chart.defaults.color = css("--muted"); Chart.defaults.borderColor = css("--line"); Chart.defaults.font.size = 11;
  document.querySelectorAll("canvas[data-fly]").forEach(cv => {
    const h = HIST[cv.dataset.fly]; if (!h) return;
    const avg = h.v.reduce((a, b) => a + b, 0) / h.v.length;
    new Chart(cv, { type:"line", data:{ labels:h.d, datasets:[
      { label:"버터플라이 (bp)", data:h.v, borderColor:"#4dabf7", borderWidth:1.6, pointRadius:0 },
      { label:"1년 평균", data:h.v.map(() => avg), borderColor:css("--muted"), borderDash:[4,4], borderWidth:1, pointRadius:0 } ]},
      options:{ responsive:true, maintainAspectRatio:false, interaction:{ mode:"index", intersect:false },
        plugins:{ legend:{ display:false } }, scales:{ x:{ ticks:{ maxTicksLimit:5 } } } } });
  });
}
</script></body></html>"""


def write(docs: str, df: pd.DataFrame, built: str):
    with open(os.path.join(docs, "rv.html"), "w", encoding="utf-8") as f:
        f.write(render(df, built))
