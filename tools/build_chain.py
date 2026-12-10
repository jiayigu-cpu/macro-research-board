# -*- coding: utf-8 -*-
"""把「华为产业链图谱」单文件版改造成与看板同一套视觉语言的独立页面。

用法（在 repo 根目录）：
    python3 tools/build_chain.py [源 html] [输出 html]
默认源为 ../huawei-chain/index.html（数据包解压后的单文件版），
默认输出 public/chain/index.html。

改造是逐条断言替换：源文件一旦换版，脚本会在计数不符时报错退出，
而不是静默产出一个半改造的页面。重跑前先确认源 md5 是否变化。
"""
import colorsys
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _find_src():
    """源文件优先级：命令行参数 > 环境变量 > 同级 huawei-chain/ > 家目录下任一。"""
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    env = os.environ.get("HW_CHAIN_SRC")
    if env:
        return Path(env)
    for cand in (ROOT.parent / "huawei-chain" / "index.html",
                 Path.home() / "WorkBuddy" / "huawei-chain" / "index.html"):
        if cand.is_file():
            return cand
    hits = sorted(Path.home().glob("WorkBuddy/*/huawei-chain/index.html"))
    return hits[0] if hits else Path("huawei-chain/index.html")


SRC = _find_src()
DST = Path(sys.argv[2] if len(sys.argv) > 2
           else ROOT / "public" / "chain" / "index.html")
if not SRC.is_file():
    raise SystemExit(f"找不到源文件：{SRC}\n用法：python3 tools/build_chain.py <源 html> [输出 html]")

html = SRC.read_text(encoding="utf-8")
orig_len = len(html)

def sub(old, new, n=1, tag=""):
    global html
    cnt = html.count(old)
    if cnt != n:
        raise SystemExit(f"[FAIL {tag}] 期望 {n} 处，实际 {cnt} 处: {old[:80]!r}")
    html = html.replace(old, new)

# ---------- 1. 去掉内嵌字体（约 360KB base64），改用与看板一致的系统字栈 ----------
html, k = re.subn(r"@font-face\{[^\n]*?\}\n", "", html)
if k != 2:
    raise SystemExit(f"[FAIL font] 删除了 {k} 个 @font-face，期望 2")

SANS = ("-apple-system,BlinkMacSystemFont,\"PingFang SC\",\"Hiragino Sans GB\","
        "\"Microsoft YaHei\",\"Source Han Sans SC\",\"Noto Sans CJK SC\",sans-serif")
MONO = "\"SF Mono\",\"JetBrains Mono\",\"Roboto Mono\",Menlo,Consolas,monospace"

# body 与 .cat-name 用的是同一串，共 2 处；.node text 是短串 1 处
sub('font-family:"HWSC","Hiragino Sans GB","Heiti SC","PingFang SC","Microsoft YaHei","Arial Unicode MS",sans-serif;',
    f"font-family:{SANS};", 2, "body+cat-font")
sub('font-family:"HWSC","Hiragino Sans GB","Heiti SC",sans-serif;',
    f"font-family:{SANS};", 1, "node-font")

# ---------- 2. 变量换成看板色板 ----------
sub("""    --bg:#060910;
    --panel:rgba(15,21,33,.82);
    --line:rgba(120,150,190,.14);
    --txt:#e8eef8;
    --dim:#8b9ab3;
    --hw:#e8384f;""",
    """    --bg:#050a12;            /* 与宏观看板同一底色 */
    --bg-soft:#070d17;
    --panel:#0b131e;
    --panel-soft:rgba(11,19,30,.9);
    --glass:rgba(150,220,210,.03);
    --glass-2:rgba(150,220,210,.06);
    --line:rgba(96,190,182,.14);
    --line-2:rgba(96,190,182,.26);
    --txt:#e8f2f1;
    --ink-2:#aebfc6;
    --dim:#6a8090;
    --accent:#2fbdb0;
    --accent-2:#45c6e0;
    --accent-soft:rgba(47,189,176,.11);
    --alt:#8c9bf0;
    --hw:#d84450;            /* 中心华为沿用看板红 */
    --gold:#c9a227;          /* 哈勃参股环 */
    --mono:"SF Mono","JetBrains Mono","Roboto Mono",Menlo,Consolas,monospace;""",
    1, "vars")

# ---------- 3. 连线与节点色 ----------
sub(".link{stroke:#6b86ad;opacity:.13;}", ".link{stroke:rgba(96,190,182,.55);opacity:.15;}", 1, "link")
sub(".link.trunk{opacity:.30;stroke:#8aa6cc;}", ".link.trunk{opacity:.34;stroke:rgba(126,226,210,.8);}", 1, "trunk")
sub(".link.direct{opacity:.20;stroke:#e8384f;}", ".link.direct{opacity:.22;stroke:var(--hw);}", 1, "direct")
sub(".link.xspoke{opacity:.075;}", ".link.xspoke{opacity:.07;}", 1, "xspoke")
sub(".link.lit{opacity:.92 !important;stroke-width:1.6px;}",
    ".link.lit{opacity:.95 !important;stroke-width:1.6px;}", 1, "lit")
sub(".node.center .center-dot{fill:var(--hw);stroke:#ff8497;stroke-width:2.5;}",
    ".node.center .center-dot{fill:var(--hw);stroke:#e8909a;stroke-width:2.2;}", 1, "center")
sub(".node .dot{stroke:rgba(6,9,16,.85);stroke-width:1.2;}",
    ".node .dot{stroke:rgba(5,10,18,.9);stroke-width:1.2;opacity:.94;}", 1, "dot")
sub(".node.center .halo{fill:rgba(232,56,79,.13);stroke:rgba(232,56,79,.35);stroke-width:1;}",
    ".node.center .halo{fill:rgba(216,68,80,.10);stroke:rgba(216,68,80,.24);stroke-width:1;}", 1, "halo")
sub(".hb-ring{fill:none;stroke:#f0b429;stroke-width:1.1;stroke-dasharray:2.5 2.5;opacity:.85;}",
    ".hb-ring{fill:none;stroke:var(--gold);stroke-width:1.1;stroke-dasharray:2.5 2.5;opacity:.62;}", 1, "hb")
sub("font-size:calc(10.5px * var(--fs,1)); fill:#c8d4e5; pointer-events:none;",
    "font-size:calc(10.5px * var(--fs,1)); fill:var(--ink-2); pointer-events:none;", 1, "nodetext")
sub("font-size:calc(15px * var(--fs,1)); font-weight:800; fill:#ffffff; opacity:1; letter-spacing:.8px;",
    "font-size:calc(14px * var(--fs,1)); font-weight:700; fill:var(--txt); opacity:1; letter-spacing:.6px;", 1, "catname")

# ---------- 4. 13 个一级环节：统一 S/L，只走色相环 ----------
OLD_COLORS = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#14b8a6", "#06b6d4",
              "#3b82f6", "#8b5cf6", "#d946ef", "#f472b6", "#fb7185", "#84cc16", "#94a3b8"]
HUES = [352, 18, 38, 60, 86, 132, 168, 196, 214, 236, 262, 288]   # 最后一个灰蓝单独给

def hsl_hex(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h / 360.0, l, s)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))

NEW_COLORS = [hsl_hex(h, 0.36, 0.54) for h in HUES] + ["#6e7f93"]
for i, (o, n) in enumerate(zip(OLD_COLORS, NEW_COLORS)):
    sub(f'"color": "{o}",', f'"color": "{n}",', 1, f"color{i}")

# ---------- 5. 弹层与图例 ----------
sub("background:#0c1220;", "background:var(--panel-soft);", 1, "tip-bg")
sub("background:#0b101a;", "background:rgba(11,19,30,.92);", 1, "legend-bg")
sub(".lg:hover{background:rgba(255,255,255,.06); color:#fff;}",
    ".lg:hover{background:var(--glass-2); color:var(--txt);}", 1, "lg-hover")
sub(".lg.active{background:rgba(232,56,79,.2); color:#fff; box-shadow:inset 0 0 0 1px rgba(232,56,79,.4);}",
    ".lg.active{background:var(--accent-soft); color:var(--txt);"
    " box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--accent) 40%,transparent);}", 1, "lg-active")
sub("font-size:9.5px; color:#e8384f; margin-top:9px; letter-spacing:1px;",
    "font-size:9.5px; color:var(--accent); margin-top:9px; letter-spacing:1px;", 1, "tt-lab")
sub(".tt-h{font-size:13.5px; font-weight:700; color:#fff; display:flex; align-items:center; gap:7px;}",
    ".tt-h{font-size:13px; font-weight:700; color:var(--txt); display:flex; align-items:center; gap:7px;}", 1, "tt-h")
sub(".tt-row{font-size:11.5px; color:#cfdcec; line-height:1.62; margin-top:3px;}",
    ".tt-row{font-size:11.5px; color:var(--ink-2); line-height:1.62; margin-top:3px;}", 1, "tt-row")
sub(".tt-meta{\n    font-size:10px; color:#6b7d95; margin-top:9px;\n    padding-top:8px; border-top:1px solid rgba(120,150,190,.14);\n  }",
    ".tt-meta{\n    font-size:10px; color:var(--dim); margin-top:9px;\n    padding-top:8px; border-top:1px solid var(--line);\n  }", 1, "tt-meta")
sub(".tt-sub{font-size:10.5px; color:#8ba0ba; margin-top:4px; letter-spacing:.2px;}",
    ".tt-sub{font-size:10.5px; color:var(--dim); margin-top:4px; letter-spacing:.2px;}", 1, "tt-sub")

# ---------- 6. 追加「看板皮肤层」 ----------
SKIN = """
  /* ================= 与宏观看板统一的皮肤层 ================= */
  body{font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei","Source Han Sans SC","Noto Sans CJK SC",sans-serif;}

  /* 冷色氛围底：两处弱光晕 + 34px 点阵，与看板 body 同构 */
  #stage{
    background:
      radial-gradient(1200px 560px at 50% 46%, rgba(36,168,163,.13), transparent 66%),
      radial-gradient(1000px 480px at 84% 8%, rgba(38,120,170,.11), transparent 62%),
      radial-gradient(circle, rgba(126,226,210,.055) 1px, transparent 1px) 0 0 / 34px 34px,
      var(--bg);
  }

  /* 顶栏：看板 .top 的玻璃条 + 底部渐细线 */
  header{
    padding:14px 22px 12px;
    background:color-mix(in srgb, var(--bg) 74%, transparent);
    backdrop-filter:blur(18px) saturate(160%);
    -webkit-backdrop-filter:blur(18px) saturate(160%);
    border-bottom:1px solid var(--line);
  }
  header::after{
    content:""; position:absolute; left:0; right:0; bottom:-1px; height:1px;
    background:linear-gradient(90deg,transparent,rgba(47,189,176,.5) 22%,rgba(69,198,224,.34) 60%,transparent);
    opacity:.7; pointer-events:none;
  }
  .brand h1{font-size:16px; font-weight:700; letter-spacing:.2px; gap:10px;}
  .brand h1 i{
    width:18px; height:18px; border-radius:6px;
    background:linear-gradient(150deg,#8fe9d3,#2fbdb0 50%,#247f8f);
    box-shadow:0 0 20px -4px rgba(47,189,176,.85);
  }
  .brand p{color:var(--dim); letter-spacing:.02em;}
  .brand p b{color:var(--ink-2); font-weight:600;}
  .brand p.src{color:var(--dim); opacity:.72;}

  /* 控件：胶囊 + 细线 + 玻璃 */
  .search input{
    height:28px; padding:0 12px 0 29px; border-radius:999px;
    background:var(--glass); border:1px solid var(--line-2);
    color:var(--txt); font-size:12px;
  }
  .search input::placeholder{color:var(--dim);}
  .search input:focus{border-color:color-mix(in srgb,var(--accent) 55%,transparent); background:var(--accent-soft); width:210px;}
  .search svg{left:10px; top:8px; opacity:.45;}
  .zbtn{
    width:28px; height:28px; border-radius:999px;
    background:var(--glass); border:1px solid var(--line-2); color:var(--ink-2); font-size:14px;
  }
  .zbtn:hover{background:var(--accent-soft); color:var(--txt); border-color:color-mix(in srgb,var(--accent) 45%,transparent);}

  /* 图例：看板的小胶囊组 */
  #legend{
    border:1px solid var(--line); border-radius:14px; padding:8px 10px; gap:4px;
    background:rgba(11,19,30,.9);
    backdrop-filter:blur(12px); -webkit-backdrop-filter:blur(12px);
    box-shadow:0 1px 0 rgba(255,255,255,.04) inset, 0 24px 48px -34px rgba(0,0,0,.9);
  }
  .lg{color:var(--ink-2); font-size:11px; padding:4px 8px; border-radius:999px;}
  .lg i{width:6px; height:6px; border-radius:50%;}
  .lg span{color:var(--dim); font-size:9.5px; font-family:var(--mono);}

  /* 提示卡 */
  #tip{
    border-radius:14px; border:1px solid var(--line-2);
    box-shadow:0 1px 0 rgba(255,255,255,.04) inset, 0 30px 60px -30px rgba(0,0,0,.95);
  }
  .tt-lab{letter-spacing:.12em; font-weight:600;}

  .hint{color:var(--dim); opacity:.8;}
  .hint b{color:var(--ink-2);}

  /* 回到看板 */
  .back{
    position:fixed; left:20px; bottom:16px; z-index:30;
    display:inline-flex; align-items:center; gap:6px;
    height:26px; padding:0 12px; border-radius:999px;
    border:1px solid var(--line); background:var(--glass); color:var(--ink-2);
    font-size:11px; text-decoration:none; letter-spacing:.02em;
    backdrop-filter:blur(10px); -webkit-backdrop-filter:blur(10px);
    transition:color .15s, border-color .15s, background .15s;
  }
  .back:hover{color:var(--txt); border-color:color-mix(in srgb,var(--accent) 45%,transparent); background:var(--accent-soft);}
  .back svg{opacity:.75;}

  /* 窄屏：顶栏收紧、图例改横向滚动、提示文字让位 */
  @media (max-width:820px){
    header{padding:10px 14px 9px; gap:7px;}
    .brand{min-width:0;}
    .tools{gap:6px;}
    .brand h1{font-size:14px; gap:8px;}
    .brand h1 i{width:16px; height:16px; border-radius:5px;}
    .brand p{font-size:10px; margin-top:4px;}
    .brand p.src{display:none;}
    .tools{gap:6px;}
    .search input{width:120px; padding:0 10px 0 26px; font-size:11.5px;}
    .search input:focus{width:104px;}
    .search svg{left:8px; top:8px;}
    .zbtn{width:26px; height:26px; font-size:13px;}
    #legend{
      bottom:70px; left:50%; max-width:calc(100vw - 24px);
      flex-wrap:nowrap; overflow-x:auto; justify-content:flex-start;
      padding:7px 9px; border-radius:12px; scrollbar-width:none;
    }
    #legend::-webkit-scrollbar{display:none;}
    .lg{flex:0 0 auto; font-size:10.5px; padding:4px 7px;}
    .hint{display:none;}
    .back{left:12px; bottom:12px; height:24px; padding:0 10px; font-size:10.5px;}
  }
  @media (max-width:640px){
    /* 窄屏不放搜索框与两行说明，顶栏只留标题与缩放控件 */
    .search{display:none;}
    .brand p{display:none;}
    header{padding:9px 12px 8px; min-height:44px;}
    /* 顶栏工具区改为绝对定位，避免 flex 溢出把按钮推到屏外 */
    .tools{position:absolute; right:12px; top:8px;}
  }
"""
sub("</style>", SKIN + "</style>", 1, "skin")

# ---------- 7. 回到看板的入口 ----------
BACK = """<a class="back" href="../index.html" title="返回宏观量化看板">
  <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M15 5l-7 7 7 7"/></svg>
  宏观量化看板
</a>
<div id="legend"></div>"""
sub('<div id="legend"></div>', BACK, 1, "back")

DST.parent.mkdir(parents=True, exist_ok=True)
DST.write_text(html, encoding="utf-8")
print(f"写入 {DST}")
print(f"体积 {orig_len/1024:.0f}KB -> {len(html)/1024:.0f}KB")
print("新环节色:", " ".join(NEW_COLORS))
