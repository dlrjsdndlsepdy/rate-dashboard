"""
PWA(설치형 웹앱) 설정: docs/ 에 manifest.json · sw.js · 아이콘을 만들고, 모든 페이지에 설치 정보를 넣음.
build_dashboard.py, build_us.py 마지막에 finalize()가 호출됨 (여러 번 실행돼도 안전).
"""
import glob
import json
import os
import struct
import zlib

APP_NAME = "NOIS"
SHORT_NAME = "NOIS"
BG = (15, 20, 25)            # #0f1419
MARK = "<!--pwa-->"

MANIFEST = {
    "name": APP_NAME,
    "short_name": SHORT_NAME,
    "description": "한국·미국 금리·크레딧 스프레드 일별 대시보드와 규칙 기반 해석",
    "start_url": "./index.html",
    "scope": "./",
    "display": "standalone",
    "background_color": "#0f1419",
    "theme_color": "#0f1419",
    "lang": "ko",
    "icons": [
        {"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
    "shortcuts": [
        {"name": "증시 한눈에", "url": "./markets.html"},
        {"name": "오늘의 해석", "url": "./daily.html"},
        {"name": "미국 대시보드", "url": "./us.html"},
        {"name": "주간 요약", "url": "./weekly.html"},
        {"name": "BOND", "url": "./bond.html"},
    ],
}

# 서비스워커: 항상 최신 데이터를 먼저 받고(network-first), 인터넷이 없으면 마지막으로 본 화면을 보여줌
SW = """const CACHE = "rate-dashboard-v8";
const CORE = ["./", "./index.html", "./markets.html", "./daily.html", "./us.html", "./us-daily.html", "./guide.html", "./logic.html", "./weekly.html", "./calc.html", "./bond.html", "./manifest.json", "./icon-192.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(CACHE).then(c => c.addAll(CORE)).catch(() => {})); self.skipWaiting(); });
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  e.respondWith(fetch(e.request).then(r => {
    const copy = r.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)).catch(() => {}); return r;
  }).catch(() => caches.match(e.request, { ignoreSearch: true })));
});
"""


# 화면 테마: 자동(휴대폰 설정 따름) / 라이트 / 다크. 선택은 기기에 저장(localStorage)되어 모든 페이지에 적용.
# 각 페이지의 :root 색 변수를 html[data-theme=light] 에서 덮어씀 (선택자 우선순위가 더 높음).
THEME_HEAD = """<script>
(function(){
  var m = localStorage.getItem("nois-theme") || "auto";
  var t = m === "auto" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : m;
  document.documentElement.setAttribute("data-theme", t);
  document.documentElement.setAttribute("data-theme-mode", m);
  if (localStorage.getItem("nois-design") === "ws") document.documentElement.setAttribute("data-design", "ws");
})();
</script>
<style>
html[data-theme=light] { color-scheme:light; --bg:#f4f6f9; --card:#ffffff; --line:#dbe0e6; --fg:#1a1f26; --muted:#5c6773;
  --accent:#1c7ed6; --up:#e03131; --down:#1c7ed6; --warn:#e67700; --pos:#2b8a3e; --neg:#e03131; --box:#eef1f5; }
html[data-theme=dark] { color-scheme:dark; }
html[data-theme=light] .k, html[data-theme=light] .cm, html[data-theme=light] .cp, html[data-theme=light] .mc { background:var(--box) !important; }
html[data-theme=light] select, html[data-theme=light] input { background:#fff !important; }
html[data-theme=light] .pos, html[data-theme=light] td.g, html[data-theme=light] .chip.p { color:var(--pos) !important; }
html[data-theme=light] .neg, html[data-theme=light] td.r, html[data-theme=light] .chip.n { color:var(--neg) !important; }
html[data-theme=light] .chip.p { border-color:#8ce99a !important; } html[data-theme=light] .chip.n { border-color:#ffa8a8 !important; }
html[data-theme=light] .up { color:var(--up) !important; } html[data-theme=light] .down { color:var(--down) !important; }
html[data-theme=light] dl.basics dd, html[data-theme=light] td.why { color:#3d4652 !important; }
html[data-theme=light] .ranges button.on, html[data-theme=light] .tag, html[data-theme=light] #pwaBtn { color:#fff !important; }
html[data-theme=light] [style*="color:#ffd43b"] { color:#e67700 !important; }
html[data-theme=light] [style*="color:#63e6be"] { color:#0ca678 !important; }
html[data-theme=light] [style*="color:#da77f2"] { color:#ae3ec9 !important; }
html[data-theme=light] button[style*="#1f2731"] { background:var(--box) !important; color:var(--fg) !important; border-color:var(--line) !important; }
/* ── 공통 앱 화면: 상단 바 · 하단 탭 · 읽기 쉬운 기본 스타일 ── */
body { font-size:15px; line-height:1.65; -webkit-font-smoothing:antialiased; padding-bottom:calc(72px + env(safe-area-inset-bottom)); }
.wrap { padding-top:12px !important; }
h1 { font-size:22px !important; letter-spacing:-0.3px; margin:10px 0 4px !important; }
h2 { font-size:17px !important; letter-spacing:-0.2px; margin-top:28px !important; }
.sub { font-size:12.5px !important; color:var(--muted); }
.card, .panel, .item { border-radius:14px !important; }
html[data-theme=light] .card, html[data-theme=light] .panel, html[data-theme=light] .item { box-shadow:0 1px 3px rgba(16,24,40,.06); }
.tabs { flex-wrap:nowrap !important; overflow-x:auto; scrollbar-width:none; -webkit-overflow-scrolling:touch; }
.tabs::-webkit-scrollbar { display:none; }
.tabs button { white-space:nowrap; padding:10px 12px !important; }
.ranges { flex-wrap:wrap; }
#appbar { position:sticky; top:0; z-index:50; display:flex; align-items:center; gap:10px;
  padding:calc(10px + env(safe-area-inset-top)) 16px 10px; background:var(--bg); border-bottom:1px solid var(--line); }
#appbar .brand { font-weight:800; font-size:17px; letter-spacing:.5px; color:var(--fg); }
#appbar .pg { color:var(--muted); font-size:13px; flex:1; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
#designBtn { margin-left:auto; flex:none; background:var(--card); color:var(--fg); border:1px solid var(--line);
  border-radius:999px; padding:6px 10px; font-size:13px; font-weight:700; cursor:pointer; }
html[data-design=ws] #designBtn { border-color:#d4af37; color:#d4af37; }
#themeBtn { flex:none; background:var(--card); color:var(--fg); border:1px solid var(--line);
  border-radius:999px; padding:6px 12px; font-size:13px; font-weight:700; cursor:pointer; }
#tabbar { position:fixed; left:0; right:0; bottom:0; z-index:50; display:flex; background:var(--card);
  border-top:1px solid var(--line); padding-bottom:env(safe-area-inset-bottom); }
#tabbar a, #tabbar button { flex:1; display:flex; flex-direction:column; align-items:center; gap:1px; padding:8px 0 7px;
  color:var(--muted); font-size:11px; font-weight:600; background:none; border:none; cursor:pointer; text-decoration:none; font-family:inherit; margin:0; border-radius:0; box-shadow:none; line-height:1.3; }
#tabbar .nois-ic { font-size:19px; line-height:1.2; }
#tabbar .on { color:var(--accent); }
#moresheet { position:fixed; left:0; right:0; bottom:calc(58px + env(safe-area-inset-bottom)); z-index:49; display:none;
  background:var(--card); border-top:1px solid var(--line); box-shadow:0 -8px 24px rgba(0,0,0,.18); padding:6px 0; }
#moresheet.open { display:block; }
#moresheet a { display:block; padding:12px 20px; color:var(--fg); font-size:15px; text-decoration:none; }
#moresheet a.on { color:var(--accent); font-weight:700; }
#pwaBtn { bottom:calc(72px + env(safe-area-inset-bottom)) !important; }
</style>
"""

# 테마 버튼: 누를 때마다 자동 → 라이트 → 다크 순서로 바뀜. 차트가 있는 페이지는 새 색으로 다시 그리려고 새로고침.
THEME_BODY = """<script>
(function(){
  var de = document.documentElement;
  /* 테마: 자동 → 라이트 → 다크 */
  var NEXT = { auto:"light", light:"dark", dark:"auto" };
  var LABEL = { auto:"🌗 자동", light:"☀️ 라이트", dark:"🌙 다크" };
  function meta(){ var c = getComputedStyle(de).getPropertyValue("--bg").trim();
    document.querySelectorAll('meta[name="theme-color"]').forEach(function(x){ x.setAttribute("content", c); }); }

  /* 페이지 목록 (하단 탭 4개 + 더보기) */
  var TABS = [["index.html","🇰🇷","한국"],["daily.html","🧭","해석"],["bond.html","🏦","BOND"],["markets.html","📈","증시"],["us.html","🇺🇸","미국"]];
  var MORE = [["weekly.html","🗓️ 주간 요약"],["calc.html","🧮 캐리 계산기"],["us-daily.html","🧭 미국 오늘의 해석"],["guide.html","📘 지표 가이드"],["logic.html","🧩 해석 로직"]];
  var cur = location.pathname.split("/").pop() || "index.html";
  var NAMES = {"index.html":"한국 대시보드","daily.html":"오늘의 해석","markets.html":"증시 한눈에","us.html":"미국 대시보드",
    "weekly.html":"주간 요약","calc.html":"캐리 계산기","bond.html":"BOND","us-daily.html":"미국 오늘의 해석","guide.html":"지표 가이드","logic.html":"해석 로직"};

  /* 상단 바: NOIS · 현재 페이지 · 테마 버튼(우상단) */
  var bar = document.createElement("div"); bar.id = "appbar";
  bar.innerHTML = '<span class="brand">NOIS</span><span class="pg">' + (NAMES[cur] || "") + '</span>';
  var b = document.createElement("button"); b.id = "themeBtn"; b.title = "화면 모드 바꾸기";
  b.textContent = LABEL[de.getAttribute("data-theme-mode")] || LABEL.auto;
  b.onclick = function(){
    var m = NEXT[de.getAttribute("data-theme-mode")] || "light";
    localStorage.setItem("nois-theme", m);
    if (window.Chart) { location.reload(); return; }
    var t = m === "auto" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : m;
    de.setAttribute("data-theme", t); de.setAttribute("data-theme-mode", m); b.textContent = LABEL[m]; meta();
  };
  /* 디자인: 기본 ↔ 월스트리트(실제 사진 배경) */
  var d = document.createElement("button"); d.id = "designBtn"; d.title = "디자인 바꾸기 (기본 / 월스트리트)";
  function dl(){ d.textContent = de.getAttribute("data-design") === "ws" ? "🏛 월가" : "🏛 기본"; }
  d.onclick = function(){
    var on = de.getAttribute("data-design") !== "ws";
    localStorage.setItem("nois-design", on ? "ws" : "basic");
    if (on) de.setAttribute("data-design", "ws"); else de.removeAttribute("data-design");
    dl();
  };
  dl();
  bar.appendChild(d);
  bar.appendChild(b);
  document.body.insertBefore(bar, document.body.firstChild);

  /* 하단 탭 + 더보기 */
  var tb = document.createElement("nav"); tb.id = "tabbar";
  TABS.forEach(function(t){ tb.insertAdjacentHTML("beforeend",
    '<a href="' + t[0] + '"' + (t[0] === cur ? ' class="on"' : '') + '><span class="nois-ic">' + t[1] + '</span>' + t[2] + '</a>'); });
  var inMore = MORE.some(function(m){ return m[0] === cur; });
  var mb = document.createElement("button"); if (inMore) mb.className = "on";
  mb.innerHTML = '<span class="nois-ic">☰</span>더보기'; tb.appendChild(mb);
  var sh = document.createElement("div"); sh.id = "moresheet";
  sh.innerHTML = MORE.map(function(m){ return '<a href="' + m[0] + '"' + (m[0] === cur ? ' class="on"' : '') + '>' + m[1] + '</a>'; }).join("");
  mb.onclick = function(e){ e.stopPropagation(); sh.classList.toggle("open"); };
  document.addEventListener("click", function(e){ if (!sh.contains(e.target)) sh.classList.remove("open"); });
  document.body.appendChild(sh); document.body.appendChild(tb);

  /* 페이지마다 흩어져 있던 이동 링크 줄은 하단 탭이 대신하므로 숨김 */
  var w = document.querySelector(".wrap");
  if (w) {
    var f = w.firstElementChild;
    if (f && f.tagName === "DIV" && f.children.length && Array.prototype.every.call(f.children, function(c){ return c.tagName === "A"; })) f.remove();
    w.querySelectorAll(".back").forEach(function(x){ x.remove(); });
    w.querySelectorAll(".sub").forEach(function(sub){
      var links = sub.querySelectorAll('a[href*=".html"]'); if (!links.length) return;
      links.forEach(function(a){ a.remove(); });
      sub.innerHTML = sub.innerHTML.replace(/(\\s*·\\s*)+(<br>\\s*)?(\\s*·\\s*)*$/, "").replace(/(\\s*·\\s*){2,}/g, " · ").replace(/<br>\\s*$/, "");
    });
  }
  meta();
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", function(){
    if (de.getAttribute("data-theme-mode") === "auto") location.reload();
  });
})();
</script>
"""

HEAD = f"""{MARK}
<link rel="manifest" href="manifest.json">
<meta name="theme-color" content="#0f1419">
<link rel="icon" href="icon-192.png">
<link rel="apple-touch-icon" href="icon-192.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="{APP_NAME}">
""" + THEME_HEAD

# 안드로이드 크롬: 설치 가능할 때만 '앱 설치' 버튼을 띄움 (아이폰은 Safari 공유 → 홈 화면에 추가)
BODY = """<script>
if ("serviceWorker" in navigator) { navigator.serviceWorker.register("sw.js").catch(() => {}); }
let _pwaEvt = null;
window.addEventListener("beforeinstallprompt", e => {
  e.preventDefault(); _pwaEvt = e;
  if (document.getElementById("pwaBtn")) return;
  const b = document.createElement("button"); b.id = "pwaBtn"; b.textContent = "📱 앱 설치";
  b.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:99;background:#4dabf7;color:#0b1015;border:none;border-radius:999px;padding:10px 16px;font-weight:700;font-size:14px;box-shadow:0 4px 12px rgba(0,0,0,.4);cursor:pointer";
  b.onclick = async () => { b.remove(); _pwaEvt.prompt(); _pwaEvt = null; };
  document.body.appendChild(b);
});
</script>
""" + THEME_BODY


# ---------------------------------------------------------------------------
# 아이콘: 외부 패키지 없이 PNG 직접 생성 (어두운 배경 + 상승 막대 3개 + 흰 꺾은선)
# ---------------------------------------------------------------------------
def _png(w, h, rows):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(r) for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _icon(size):
    s = size / 512
    px = [[list(BG) for _ in range(size)] for _ in range(size)]

    def rect(x0, y0, x1, y1, col):
        for y in range(max(0, int(y0 * s)), min(size, int(y1 * s))):
            for x in range(max(0, int(x0 * s)), min(size, int(x1 * s))):
                px[y][x] = list(col)

    # 막대 (안전 영역 안쪽: maskable 대비 가장자리 여백)
    rect(130, 290, 190, 380, (77, 171, 247))    # 파랑
    rect(226, 230, 286, 380, (255, 169, 77))    # 주황
    rect(322, 170, 382, 380, (105, 219, 124))   # 초록
    rect(118, 392, 394, 402, (139, 149, 163))   # 바닥선
    # 꺾은선 (두께 있는 선)
    pts = [(140, 250), (230, 200), (290, 215), (380, 130)]
    r = 9 * s
    for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
        n = int(max(abs(xb - xa), abs(yb - ya)) * s) + 1
        for i in range(n + 1):
            cx, cy = (xa + (xb - xa) * i / n) * s, (ya + (yb - ya) * i / n) * s
            for y in range(int(cy - r), int(cy + r) + 1):
                for x in range(int(cx - r), int(cx + r) + 1):
                    if 0 <= x < size and 0 <= y < size and (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                        px[y][x] = [230, 233, 238]
    return _png(size, size, [sum(row, []) for row in px])


def write_assets(docs):
    os.makedirs(docs, exist_ok=True)
    with open(os.path.join(docs, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(MANIFEST, f, ensure_ascii=False, indent=2)
    with open(os.path.join(docs, "sw.js"), "w", encoding="utf-8") as f:
        f.write(SW)
    for n in (192, 512):
        p = os.path.join(docs, f"icon-{n}.png")
        if not os.path.exists(p):
            with open(p, "wb") as f:
                f.write(_icon(n))


def inject(path):
    with open(path, encoding="utf-8") as f:
        html = f.read()
    if MARK in html:
        return
    html = html.replace("</head>", HEAD + "</head>", 1)
    i = html.rfind("</body>")
    html = html[:i] + BODY + html[i:] if i >= 0 else html + BODY
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)


def finalize(docs):
    write_assets(docs)
    for p in glob.glob(os.path.join(docs, "*.html")):
        inject(p)
    print("PWA 설정 완료: manifest.json, sw.js, 아이콘")
    try:                      # 디자인 v2 미리보기 (docs/v2/) — 실패해도 본 앱에는 영향 없음
        import v2
        v2.build(docs)
    except Exception as e:  # noqa: BLE001
        print(f"[경고] 디자인 v2 생성 생략: {e}")


if __name__ == "__main__":
    finalize(os.path.join(os.path.dirname(__file__), "docs"))
