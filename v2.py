"""
디자인 v2 미리보기 → docs/v2/   (지금 앱은 그대로, 같은 페이지를 다른 디자인으로 한 벌 더)

- docs/*.html 을 docs/v2/ 로 복사하면서 v2 스타일(STYLE)을 끼워 넣음 → 데이터·기능은 본 앱과 완전히 같음
- 배경: 실제 월스트리트 사진(뉴욕증권거래소 정면) — Wikimedia Commons, Dietmar Rabich, CC BY-SA 4.0
  빌드 때 한 번 내려받아 docs/v2/bg.jpg 로 저장(이미 있으면 건너뜀). 실패하면 직접 그린 벡터(bg.svg)가 대신 보임
  라이선스 조건(저작자 표시)에 따라 각 페이지 맨 아래에 출처를 적음
- 글자가 잘 보이게 배경 위에 어두운(라이트 모드는 밝은) 막을 덮고, 카드는 반투명 유리 느낌
- v2 페이지는 서비스워커를 쓰지 않음(본 앱 캐시와 섞이지 않게). 아이콘·manifest는 본 앱 것을 사용
pwa.finalize() 마지막에 build() 호출.
"""
import glob
import os
import random
import re

MARK = "<!--v2-->"

# 월스트리트 디자인 CSS. %R% = 적용 범위(v2 페이지는 html, 본 앱은 html[data-design=ws]), %IMG% = 사진 경로
WS_TMPL = """
%R% { background:#05080d; }
%R% body { background:transparent !important; }
%R% body::before { content:""; position:fixed; inset:0; z-index:-2; background:url(%IMG%bg.jpg) center 30% / cover no-repeat, #0a1220 url(%IMG%bg.svg) center bottom / cover no-repeat;
  filter:saturate(.75) blur(1.5px); transform:scale(1.03); }
%R% body::after { content:""; position:fixed; inset:0; z-index:-1;
  background:linear-gradient(180deg, rgba(5,8,13,.55) 0%, rgba(5,8,13,.68) 40%, rgba(5,8,13,.80) 100%); }
%R%[data-theme=light] body::after { background:linear-gradient(180deg, rgba(244,246,249,.78) 0%, rgba(244,246,249,.85) 40%, rgba(244,246,249,.90) 100%); }
%R%, %R%[data-theme=dark] { --card:rgba(14,20,30,.80) !important; --line:rgba(255,255,255,.10) !important; --accent:#d4af37 !important; }
%R%[data-theme=light] { --card:rgba(255,255,255,.88) !important; --line:rgba(16,24,40,.10) !important; --accent:#9a7b1c !important; }
%R% .card, %R% .panel, %R% .item, %R% details.guide, %R% #tabbar, %R% #moresheet { backdrop-filter:blur(10px) saturate(1.2); -webkit-backdrop-filter:blur(10px) saturate(1.2); }
%R% #appbar { background:rgba(5,8,13,.55) !important; backdrop-filter:blur(12px); -webkit-backdrop-filter:blur(12px); border-bottom-color:rgba(212,175,55,.35) !important; }
%R%[data-theme=light] #appbar { background:rgba(255,255,255,.70) !important; }
%R% #appbar .brand { font-family:Georgia,"Times New Roman",serif; letter-spacing:2px; color:#d4af37 !important; }
%R%[data-theme=light] #appbar .brand { color:#9a7b1c !important; }
%R% .wrap > h1, %R% .wrap > .sub, %R% .wrap > h2, %R% .lead, %R% .desc { text-shadow:0 1px 3px rgba(0,0,0,.6); }
%R%[data-theme=light] .wrap > h1, %R%[data-theme=light] .wrap > .sub, %R%[data-theme=light] .wrap > h2, %R%[data-theme=light] .lead, %R%[data-theme=light] .desc { text-shadow:none; }
%R% h1 { font-family:Georgia,"Times New Roman","Apple SD Gothic Neo",serif; letter-spacing:.2px; }
%R% .tabs button.on, %R% #btabs button.on { border-bottom-color:#d4af37 !important; }
%R% .ranges button.on, %R% .subtabs button.on { background:#d4af37 !important; border-color:#d4af37 !important; color:#111 !important; }
%R% #tabbar .on { color:#d4af37 !important; }
%R%[data-theme=light] #tabbar .on { color:#9a7b1c !important; }
#v2credit { display:none; text-align:center; font-size:10px; opacity:.6; padding:8px 12px calc(110px + env(safe-area-inset-bottom)); }
%R% #v2credit { display:block; }
#v2credit a { color:inherit; }
"""


def ws_css(root: str, img: str) -> str:
    return WS_TMPL.replace("%R%", root).replace("%IMG%", img)


STYLE = ("<!--v2-->\n<style>\n/* ── v2: 월스트리트 배경 ── */" + ws_css("html", "") + """
#appbar .brand::after { content:" v2"; font-family:inherit; font-size:11px; letter-spacing:0; opacity:.7; }
#v2note { position:fixed; left:50%; transform:translateX(-50%); bottom:calc(66px + env(safe-area-inset-bottom)); z-index:60;
  background:rgba(212,175,55,.95); color:#111; font-size:12px; font-weight:700; border-radius:999px; padding:4px 12px; white-space:nowrap; box-shadow:0 4px 12px rgba(0,0,0,.3); }
#v2note a { color:#111; text-decoration:underline; margin-left:6px; }
</style>
""")

# 본 앱 페이지용: 상단 🏛 버튼으로 '월스트리트' 디자인을 켜면(html[data-design=ws]) 적용
MAIN_MARK = "<!--ws-->"
MAIN_STYLE = MAIN_MARK + "\n<style>\n/* ── 월스트리트 디자인 (🏛 버튼) ── */" + ws_css("html[data-design=ws]", "v2/") + "</style>\n"

PHOTO_URL = ("https://upload.wikimedia.org/wikipedia/commons/thumb/d/db/"
             "New_York_City_%28New_York%2C_USA%29%2C_Wall_Street_--_2012_--_6614.jpg/"
             "1280px-New_York_City_%28New_York%2C_USA%29%2C_Wall_Street_--_2012_--_6614.jpg")
PHOTO_PAGE = ("https://commons.wikimedia.org/wiki/"
              "File:New_York_City_(New_York,_USA),_Wall_Street_--_2012_--_6614.jpg")

CREDIT = ("""<div id="v2credit">배경 사진: <a href="%s" target="_blank" rel="noopener">Dietmar Rabich</a> / Wikimedia Commons / """
        """<a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener">CC BY-SA 4.0</a> (흐림·어둡게 처리)</div>""") % PHOTO_PAGE
NOTE = CREDIT + """<div id="v2note">v2 미리보기<a href="../index.html">← 지금 디자인</a></div>"""


def _photo(path: str):
    """배경 사진을 한 번만 내려받음 (이미 있으면 그대로)."""
    if os.path.exists(path) and os.path.getsize(path) > 10000:
        return
    import urllib.request
    req = urllib.request.Request(PHOTO_URL, headers={"User-Agent": "NOIS-dashboard-build/1.0 (GitHub Pages; github.com/dlrjsdndlsepdy/rate-dashboard)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        if len(data) > 10000:
            with open(path, "wb") as f:
                f.write(data)
            print(f"v2 배경 사진 저장: {len(data)//1024}KB")
    except Exception as e:  # noqa: BLE001
        print(f"[경고] v2 배경 사진 다운로드 실패(그림 배경 사용): {e}")


def _bg_svg(w=1200, h=2000, seed=7):
    rnd = random.Random(seed)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMax slice">',
           '<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
           '<stop offset="0" stop-color="#050a16"/><stop offset=".55" stop-color="#0d1b33"/><stop offset="1" stop-color="#1c2c47"/></linearGradient>'
           '<linearGradient id="glow" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f5c46b" stop-opacity="0"/>'
           '<stop offset="1" stop-color="#f5c46b" stop-opacity=".22"/></linearGradient>'
           '<linearGradient id="stone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a4252"/><stop offset="1" stop-color="#232a36"/></linearGradient></defs>',
           f'<rect width="{w}" height="{h}" fill="url(#sky)"/>']
    for _ in range(140):  # 별
        out.append(f'<circle cx="{rnd.uniform(0, w):.0f}" cy="{rnd.uniform(0, h * .45):.0f}" r="{rnd.uniform(.6, 1.8):.1f}" fill="#fff" opacity="{rnd.uniform(.2, .7):.2f}"/>')
    ground = h - 260

    def tower(x, bw, bh, col, lit=.35):
        y = ground - bh
        out.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" fill="{col}"/>')
        if rnd.random() < .4:  # 첨탑
            out.append(f'<rect x="{x + bw / 2 - 3}" y="{y - 60}" width="6" height="60" fill="{col}"/>')
        for wy in range(int(y) + 14, int(ground) - 10, 22):
            for wx in range(int(x) + 8, int(x + bw) - 10, 16):
                if rnd.random() < lit:
                    c = rnd.choice(["#ffd88a", "#ffe9b8", "#f5c46b", "#cfe3ff"])
                    out.append(f'<rect x="{wx}" y="{wy}" width="7" height="11" fill="{c}" opacity="{rnd.uniform(.45, .95):.2f}"/>')

    # 뒤쪽(먼) 빌딩
    x = -20
    while x < w:
        bw = rnd.randint(70, 150)
        tower(x, bw, rnd.randint(500, 1150), "#101a2b", lit=.18)
        x += bw + rnd.randint(-10, 10)
    # 앞쪽 빌딩 (가운데 비워 두기)
    for x0, x1 in [(-30, 330), (870, 1230)]:
        x = x0
        while x < x1:
            bw = rnd.randint(90, 170)
            tower(x, bw, rnd.randint(600, 1000), "#0a1220", lit=.32)
            x += bw + rnd.randint(4, 14)
    # 가운데: 고전 양식 기둥 건물 (박공지붕 + 기둥 6개)
    bx, bwid, top = 340, 520, ground - 520
    out.append(f'<rect x="{bx - 20}" y="{top}" width="{bwid + 40}" height="520" fill="url(#stone)"/>')
    out.append(f'<polygon points="{bx - 40},{top} {bx + bwid / 2},{top - 120} {bx + bwid + 40},{top}" fill="#454e60"/>')
    out.append(f'<polygon points="{bx},{top - 12} {bx + bwid / 2},{top - 100} {bx + bwid},{top - 12}" fill="#2b3240"/>')
    out.append(f'<rect x="{bx - 40}" y="{top}" width="{bwid + 80}" height="26" fill="#4d5669"/>')
    for i in range(6):
        cx = bx + 20 + i * (bwid - 40) / 5
        out.append(f'<rect x="{cx - 20}" y="{top + 26}" width="40" height="420" fill="#5a6478"/>')
        out.append(f'<rect x="{cx - 26}" y="{top + 26}" width="52" height="14" fill="#6a7489"/>')
        for k in range(5):
            out.append(f'<rect x="{cx - 14 + k * 7}" y="{top + 42}" width="2" height="398" fill="#4a5366" opacity=".7"/>')
    for i in range(5):  # 기둥 사이 따뜻한 빛
        gx = bx + 20 + i * (bwid - 40) / 5 + 22
        out.append(f'<rect x="{gx}" y="{top + 60}" width="{(bwid - 40) / 5 - 44}" height="386" fill="#f5c46b" opacity=".16"/>')
    out.append(f'<rect x="{bx - 60}" y="{ground - 54}" width="{bwid + 120}" height="54" fill="#3a4252"/>')
    for k in range(4):  # 계단
        out.append(f'<rect x="{bx - 60 - k * 18}" y="{ground - 14 * (k + 1)}" width="{bwid + 120 + k * 36}" height="14" fill="#{["4a5366", "434b5d", "3c4455", "353c4c"][k]}"/>')
    # 깃발
    fx = bx + bwid / 2
    out.append(f'<rect x="{fx - 2}" y="{top - 250}" width="4" height="150" fill="#8a93a6"/>')
    out.append(f'<rect x="{fx + 2}" y="{top - 248}" width="70" height="42" fill="#1d3a6e"/>')
    for k in range(4):
        out.append(f'<rect x="{fx + 2}" y="{top - 248 + 10 + k * 8}" width="70" height="4" fill="#b83a3a" opacity=".85"/>')
    # 거리, 불빛
    out.append(f'<rect x="0" y="{ground}" width="{w}" height="260" fill="#070b12"/>')
    out.append(f'<rect x="0" y="{ground - 300}" width="{w}" height="300" fill="url(#glow)"/>')
    for lx in (120, 300, 900, 1080):  # 가로등
        out.append(f'<rect x="{lx}" y="{ground - 150}" width="5" height="150" fill="#2a3242"/>')
        out.append(f'<circle cx="{lx + 2}" cy="{ground - 152}" r="9" fill="#ffd88a"/><circle cx="{lx + 2}" cy="{ground - 152}" r="40" fill="#ffd88a" opacity=".12"/>')
    # WALL ST 도로 표지판
    sx, sy = 822, ground - 250
    out.append(f'<rect x="{sx + 60}" y="{sy + 40}" width="6" height="210" fill="#2a3242"/>')
    out.append(f'<rect x="{sx}" y="{sy}" width="128" height="38" rx="5" fill="#1f6b3a" stroke="#e8f0ea" stroke-width="3"/>')
    out.append(f'<text x="{sx + 64}" y="{sy + 27}" font-family="Arial,Helvetica,sans-serif" font-size="21" font-weight="700" fill="#fff" text-anchor="middle" letter-spacing="2">WALL ST</text>')
    # 시세 전광판
    ty = ground + 40
    out.append(f'<rect x="0" y="{ty}" width="{w}" height="46" fill="#03060a"/>')
    tick = "KTB  ·  UST  ·  CREDIT SPREAD  ·  YIELD CURVE  ·  KOSPI  ·  USD/KRW  ·  CP  ·  CD  ·  BOND  ·  NOIS"  # 장식용(숫자 없음)
    out.append(f'<text x="20" y="{ty + 31}" font-family="Courier New,monospace" font-size="24" fill="#3ddc84" opacity=".85">{tick}</text>')
    out.append('</svg>')
    return "\n".join(out)


def build(docs: str):
    v2 = os.path.join(docs, "v2")
    os.makedirs(v2, exist_ok=True)
    with open(os.path.join(v2, "bg.svg"), "w", encoding="utf-8") as f:
        f.write(_bg_svg())
    _photo(os.path.join(v2, "bg.jpg"))
    n = 0
    for p in glob.glob(os.path.join(docs, "*.html")):
        with open(p, encoding="utf-8") as f:
            html = f.read()
        if "rv-demo" in p:
            continue
        if MAIN_MARK in html:                       # 본 앱용 블록은 v2 복사본에서 빼기
            html = html.replace(MAIN_STYLE, "").replace(CREDIT, "")
        html = html.replace('href="manifest.json"', 'href="../manifest.json"')
        html = re.sub(r'(href|src)="icon-(\d+)\.png"', r'\1="../icon-\2.png"', html)
        html = html.replace('navigator.serviceWorker.register("sw.js")', 'Promise.resolve()')
        if MARK not in html:
            html = html.replace("</head>", STYLE + "</head>", 1)
            i = html.rfind("</body>")
            html = html[:i] + NOTE + html[i:] if i >= 0 else html + NOTE
        with open(os.path.join(v2, os.path.basename(p)), "w", encoding="utf-8") as f:
            f.write(html)
        n += 1
    for p in glob.glob(os.path.join(docs, "*.html")):   # 본 앱 페이지에도 월스트리트 디자인(버튼으로 켜고 끔)
        if "rv-demo" in p:
            continue
        with open(p, encoding="utf-8") as f:
            html = f.read()
        if MAIN_MARK in html:
            continue
        html = html.replace("</head>", MAIN_STYLE + "</head>", 1)
        i = html.rfind("</body>")
        html = html[:i] + CREDIT + html[i:] if i >= 0 else html + CREDIT
        with open(p, "w", encoding="utf-8") as f:
            f.write(html)
    print(f"디자인 v2 미리보기: docs/v2/ ({n}개 페이지)")


if __name__ == "__main__":
    build(os.path.join(os.path.dirname(__file__), "docs"))
