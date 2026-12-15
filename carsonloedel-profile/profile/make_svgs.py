"""Builds the cyan HUD-style SVG panels for the GitHub profile README.
Edit CONFIG below, run `python3 make_svgs.py`, then commit the assets/ folder."""
import os
from html import escape

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
os.makedirs(OUT, exist_ok=True)

# ============================ CONFIG ============================
NAME = "CARSON LOEDEL"
ROLE = "ML CONTRACTOR @ SOLSTONE // CS @ COLORADO STATE // AI & ML"
BIO = [
    "Fine-tuning and distilling vision-language models at Solstone.",
    "Senior CS student who also ships C++ firmware and data tools.",
]
LANGS = [("PYTHON", 9), ("C++", 8), ("JAVA", 8), ("C", 7), ("SQL", 7), ("MATLAB", 5)]  # level /10
TOOL_GROUPS = [
    ("ML / DATA", ["LoRA / 4-bit", "Distillation", "Vision-language models", "Model evaluation", "scikit-learn", "pandas", "Jupyter"]),
    ("EMBEDDED", ["Arduino Mega", "FT800", "State machines", "HMI design"]),
    ("BIG DATA / DB", ["PySpark", "HDFS", "Streamlit", "PostgreSQL", "SQL Server", "Epicor ERP"]),
    ("WORKFLOW", ["Git / GitHub", "VS Code", "Agile & Scrum", "Slack"]),
]
PROJECTS = [  # name, line 1, line 2, stack, status
    ("SOLSTONE-JOURNAL", "LoRA-distilled VLM sorts screen captures by activity;",
     "near large-model accuracy, cheaper per frame.", "VLM · 4-BIT LORA · DISTILLATION · GITHUB.COM/SOLSTONE-JOURNAL", "IN PROGRESS"),
    ("AGENT-SKILL-CLASSIFIER", "Local LLM vs keyword baseline on 270 hand-labeled skills,",
     "11 categories: micro-F1 0.60 vs 0.36.", "PYTHON · OLLAMA · QWEN 4B · SKLEARN · CS440 TEAM PROJECT", "COMPLETE"),
    ("NBA-OUTCOME-PREDICTOR", "40+ seasons · 6 models · 15+ engineered team stats;",
     "leak-free time-series CV.", "PYTHON · SKLEARN · PANDAS", "COMPLETE"),
    ("US-ACCIDENT-HOTSPOTS", "7.7M accident records on Spark/HDFS: grid hotspots,",
     "K-Means clusters, filterable Streamlit map.", "PYSPARK · HDFS · K-MEANS · STREAMLIT · CS435 TEAM PROJECT", "COMPLETE"),
]
JOBS = [  # (title, company/dates, bullets)
    ("MACHINE LEARNING CONTRACTOR", "SOLSTONE / SOL PBC · REMOTE · NOV 2026 – NOW", [
        "LoRA-distilled a small VLM to classify screens",
        "Near large-model accuracy, lower cost per frame",
        "4-bit LoRA on a consumer GPU (fp32 compute fix)",
        "Eval pipeline: leak-free test set, scorecards",
        "Fixed a mobile-screen drop by retraining",
        "Resumable overnight train / label / score runs",
    ]),
    ("ASTECH ENGINEERED PRODUCTS", "IT INTERN · SUMMER 2026", [
        "C++ firmware for a touchscreen ribbon-cutter",
        "2 touchscreen HMIs deployed to the production floor",
        "Python + Epicor ERP live dashboard, 30-min auto-refresh",
    ]),
]
EDUCATION_HEAD = ("COLORADO STATE UNIVERSITY", "B.S. CS · AI/ML · MINOR MATH · MAY 2027")
EDUCATION = [
    "Machine Learning · Artificial Intelligence",
    "Database Systems · Operating Systems · Algorithms",
    "Big Data (CS435) · Intro to AI (CS440)",
    "Seeking: ML / software / embedded roles",
]
LOCATION = "FORT COLLINS, CO"
TYPING = ["fine-tuning VLMs with LoRA...", "distilling big models into small ones...",
          "building eval scorecards...", "writing C++ firmware...", "shipping to production..."]
CURRENTLY = "ML contractor at Solstone, distilling vision-language models · CS senior at CSU"
# Filled in automatically by the weekly GitHub Action (leave as is)
import datetime
LAST_SYNC = os.environ.get("LAST_SYNC") or datetime.date.today().isoformat()
PUBLIC_REPOS = os.environ.get("PUBLIC_REPOS", "")
# ===============================================================

BG, PANEL, CY, CYD, CYL, TXT, DIM, MAG = ("#03070d", "#061220", "#00e5ff", "#0b4a5e",
                                         "#7df3ff", "#d8f7ff", "#3d6b7a", "#ff2bd6")
FONT = "font-family=\"'JetBrains Mono','Fira Code','Cascadia Code',Consolas,'DejaVu Sans Mono',monospace\""
CW = 0.6  # monospace char width factor


def t(x, y, s, size=13, fill=TXT, weight="400", anchor="start", extra=""):
    return (f'<text x="{x}" y="{y}" {FONT} font-size="{size}" fill="{fill}" '
            f'font-weight="{weight}" text-anchor="{anchor}" {extra}>{escape(s)}</text>')


def defs(w, h):
    return f'''<defs>
<pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M24 0H0V24" fill="none" stroke="{CY}" stroke-opacity=".06"/></pattern>
<pattern id="scan" width="3" height="3" patternUnits="userSpaceOnUse"><rect width="3" height="1" fill="#000" opacity=".25"/></pattern>
<filter id="glow" x="-20%" y="-50%" width="140%" height="200%"><feGaussianBlur stdDeviation="2.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<linearGradient id="sweep" x1="0" x2="1"><stop offset="0" stop-color="{CY}" stop-opacity="0"/><stop offset=".5" stop-color="{CY}" stop-opacity=".12"/><stop offset="1" stop-color="{CY}" stop-opacity="0"/></linearGradient>
</defs>'''


def shell(w, h, code, title):
    """Outer HUD frame with notched corners, header strip and scan sweep."""
    n = 16
    outline = (f"M{10+n} 10 H{w-10-n} L{w-10} {10+n} V{h-10-n} L{w-10-n} {h-10} "
               f"H{10+n} L10 {h-10-n} V{10+n} Z")
    b = defs(w, h)
    b += f'<rect width="{w}" height="{h}" fill="{BG}" rx="6"/>'
    b += f'<path d="{outline}" fill="{PANEL}" stroke="{CY}" stroke-opacity=".55" stroke-width="1.2"/>'
    b += f'<path d="{outline}" fill="url(#grid)"/>'
    # header strip
    b += f'<path d="M{10+n} 10 H{260} L{248} 34 H10 V{10+n} Z" fill="{CY}" fill-opacity=".14"/>'
    b += t(30, 27, f"[{code}]", 11, CY, "700") + t(30 + (len(code) + 3) * 11 * CW, 27, title, 11, CYL, "500")
    b += f'<line x1="270" y1="22" x2="{w-120}" y2="22" stroke="{CY}" stroke-opacity=".25" stroke-dasharray="2 6"/>'
    for i in range(3):
        b += (f'<rect x="{w-100+i*16}" y="17" width="10" height="10" fill="{CY}" opacity=".3">'
              f'<animate attributeName="opacity" values=".2;1;.2" dur="1.5s" begin="{i*0.3}s" repeatCount="indefinite"/></rect>')
    # thick corner brackets
    L = 22
    for d in [f"M4 {4+L} V4 H{4+L}", f"M{w-4-L} 4 H{w-4} V{4+L}",
              f"M4 {h-4-L} V{h-4} H{4+L}", f"M{w-4-L} {h-4} H{w-4} V{h-4-L}"]:
        b += f'<path d="{d}" stroke="{CY}" stroke-width="2.5" fill="none" filter="url(#glow)"/>'
    return b


def finish(w, h, body):
    sweep = (f'<rect x="-200" y="10" width="200" height="{h-20}" fill="url(#sweep)">'
             f'<animate attributeName="x" values="-200;{w}" dur="6s" repeatCount="indefinite"/></rect>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'{body}{sweep}<rect width="{w}" height="{h}" fill="url(#scan)" rx="6"/></svg>')


def box(x, y, w, h, title=None):
    b = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{BG}" fill-opacity=".55" stroke="{CYD}"/>'
    b += f'<path d="M{x} {y+10} V{y} H{x+10} M{x+w-10} {y+h} H{x+w} V{y+h-10}" stroke="{CY}" stroke-width="2" fill="none"/>'
    if title:
        b += f'<rect x="{x+12}" y="{y-8}" width="{len(title)*11*CW+16}" height="16" fill="{PANEL}"/>'
        b += t(x + 20, y + 4, title, 11, CY, "700", "start", 'letter-spacing="1"')
    return b


def tag(x, y, s):
    w = len(s) * 11 * CW + 18
    b = (f'<path d="M{x+6} {y} H{x+w} V{y+16} L{x+w-6} {y+22} H{x} V{y+6} Z" fill="{CY}" fill-opacity=".08" stroke="{CY}" stroke-opacity=".6"/>'
         + t(x + w / 2, y + 15, s, 11, CYL, "500", "middle"))
    return b, w


# ---------------------------------------------------------------- panels
def typing_line(x, y, phrases, size=14, slot=3.2):
    """Cycles phrases with a type / hold / delete effect (pure SVG, discrete steps)."""
    T = slot * len(phrases)
    cw = size * CW
    out = t(x, y, "$", size, MAG, "700")
    x0 = x + cw * 2
    for i, ph in enumerate(phrases):
        start = i * slot
        pts = [(0.0, 0)]
        for j in range(1, len(ph) + 1):
            pts.append((start + 0.05 + j * 0.055, j))
        hold_end = start + slot - 0.05 - len(ph) * 0.02
        for j in range(len(ph) - 1, -1, -1):
            pts.append((hold_end + (len(ph) - j) * 0.02, j))
        pts = [(min(tm, T - 0.001), n) for tm, n in pts]
        # dedupe / strictly increasing
        clean = []
        for tm, n in pts:
            if clean and tm <= clean[-1][0]:
                tm = clean[-1][0] + 0.0005
            clean.append((tm, n))
        kt = ";".join(f"{tm / T:.4f}" for tm, _ in clean)
        vals_w = ";".join(f"{n * cw:.1f}" for _, n in clean)
        cid = f"tc{i}"
        out += (f'<clipPath id="{cid}"><rect x="{x0}" y="{y - size}" height="{size * 1.5}" width="0">'
                f'<animate attributeName="width" dur="{T}s" repeatCount="indefinite" calcMode="discrete" '
                f'keyTimes="{kt}" values="{vals_w}"/></rect></clipPath>')
        out += t(x0, y, ph, size, CYL, "600", "start", f'clip-path="url(#{cid})"')
        vals_x = ";".join(f"{x0 + n * cw + 2:.1f}" for _, n in clean)
        if i == 0:
            cur_kt, cur_vals = [], []
        # cursor follows whichever phrase is active
        cur_kt += [(tm, x0 + n * cw + 2) for tm, n in clean if start <= tm < start + slot]
    cur_kt.sort()
    times = [0.0] + [tm for tm, _ in cur_kt]
    xs = [x0 + 2] + [xx for _, xx in cur_kt]
    kt = ";".join(f"{tm / T:.4f}" for tm in times)
    out += (f'<rect x="{x0 + 2}" y="{y - size + 2}" width="{cw * 0.9:.1f}" height="{size + 2}" fill="{CY}">'
            f'<animate attributeName="x" dur="{T}s" repeatCount="indefinite" calcMode="discrete" keyTimes="{kt}" '
            f'values="{";".join(f"{v:.1f}" for v in xs)}"/>'
            f'<animate attributeName="opacity" values="1;1;0;0" dur="0.9s" repeatCount="indefinite"/></rect>')
    return out


def neural_net(cx0, cy0, w, h):
    layers = [4, 6, 6, 3]
    xs = [cx0 + i * w / (len(layers) - 1) for i in range(len(layers))]
    nodes = []
    for li, n in enumerate(layers):
        gap = h / (max(layers))
        top = cy0 + (h - (n - 1) * gap) / 2
        nodes.append([(xs[li], top + k * gap) for k in range(n)])
    out = ""
    import random
    rnd = random.Random(7)
    for li in range(len(layers) - 1):
        for a in nodes[li]:
            for bpt in nodes[li + 1]:
                out += f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{bpt[0]:.1f}" y2="{bpt[1]:.1f}" stroke="{CY}" stroke-opacity=".13"/>'
    # travelling signals
    for k in range(18):
        li = k % (len(layers) - 1)
        a = rnd.choice(nodes[li]); bpt = rnd.choice(nodes[li + 1])
        col = MAG if k % 5 == 0 else CY
        begin = li * 0.6 + rnd.random() * 0.4
        out += (f'<circle r="3" fill="{col}" filter="url(#glow)" opacity="0">'
                f'<animateMotion path="M{a[0]:.1f} {a[1]:.1f} L{bpt[0]:.1f} {bpt[1]:.1f}" dur="2.4s" begin="{begin:.2f}s" '
                f'repeatCount="indefinite" keyPoints="0;1;1" keyTimes="0;.3;1" calcMode="linear"/>'
                f'<animate attributeName="opacity" values="1;1;0;0" keyTimes="0;.29;.3;1" dur="2.4s" begin="{begin:.2f}s" repeatCount="indefinite"/></circle>')
    for li, layer in enumerate(nodes):
        for (x, y) in layer:
            out += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{BG}" stroke="{CY}" stroke-opacity=".7"/>'
            out += (f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{CY}" filter="url(#glow)">'
                    f'<animate attributeName="opacity" values=".25;1;.25" dur="2.4s" begin="{li * 0.6:.1f}s" repeatCount="indefinite"/></circle>')
    out += t(xs[0], cy0 + h + 24, "INPUT", 9, DIM, "700", "middle", 'letter-spacing="1.5"')
    out += t(xs[-1], cy0 + h + 24, "OUTPUT", 9, DIM, "700", "middle", 'letter-spacing="1.5"')
    return out


def header():
    w, h = 900, 330
    b = shell(w, h, "01", "SYS://PROFILE.INIT")
    boot = ["> booting profile.sys ........ OK", "> loading modules: ml, embedded, backend ... OK",
            "> status: ML CONTRACTOR @ SOLSTONE · ACTIVE"]
    for i, line in enumerate(boot):
        b += (f'<g opacity="0"><animate attributeName="opacity" from="0" to="1" begin="{0.4+i*0.5}s" '
              f'dur=".1s" fill="freeze"/>' + t(40, 66 + i * 17, line, 11, DIM if i < 2 else MAG, "500") + '</g>')
    b += t(40, 160, NAME, 44, CY, "800", "start", 'letter-spacing="3" filter="url(#glow)"')
    b += f'<line x1="40" y1="178" x2="590" y2="178" stroke="{CY}" stroke-opacity=".4"/>'
    b += t(40, 200, ROLE, 12, CYL, "600")
    b += typing_line(40, 232, TYPING, 14)
    for i, line in enumerate(BIO):
        b += t(40, 262 + i * 18, line, 11.5, TXT)
    b += neural_net(650, 70, 190, 170)
    foot = f"LAST SYNC {LAST_SYNC}" + (f"  ·  {PUBLIC_REPOS} PUBLIC REPOS" if PUBLIC_REPOS else "") + f"  ·  {LOCATION}"
    b += t(w - 34, h - 22, foot, 9.5, DIM, "600", "end", 'letter-spacing="1"')
    return finish(w, h, b)


def skills():
    w = 900
    rows = (len(TOOL_GROUPS) + 1) // 2
    h = 74 + 40 + len(LANGS) * 26 + 30 + rows * 96 + 10
    b = shell(w, h, "02", "SYS://SKILLS.MATRIX")
    y0 = 70
    b += box(30, y0, w - 60, len(LANGS) * 26 + 26, "LANGUAGES")
    for i, (lang, lvl) in enumerate(LANGS):
        y = y0 + 26 + i * 26
        b += t(50, y + 4, lang, 12, TXT, "600")
        for k in range(20):
            on = k < lvl * 2
            b += (f'<rect x="{150 + k*30}" y="{y-8}" width="24" height="12" '
                  f'fill="{CY if on else CYD}" fill-opacity="{0.9 - k*0.025 if on else .35}"/>')
        b += t(w - 50, y + 4, f"{lvl*10:>3}%", 11, CY, "700", "end")
    y1 = y0 + len(LANGS) * 26 + 26 + 30
    bw = (w - 60 - 16) / 2
    for i, (title, items) in enumerate(TOOL_GROUPS):
        x, y = 30 + (i % 2) * (bw + 16), y1 + (i // 2) * 96
        b += box(x, y, bw, 80, title)
        cx, cy = x + 14, y + 20
        for s in items:
            tw = len(s) * 11 * CW + 18
            if cx + tw > x + bw - 10:
                cx, cy = x + 14, cy + 28
            tg, tw = tag(cx, cy, s)
            b += tg
            cx += tw + 8
    return finish(w, h, b)


def projects():
    w = 900
    n = len(PROJECTS)
    h = 70 + n * 86 + 30
    b = shell(w, h, "03", "SYS://PROJECTS.LOG")
    for i, (name, l1, l2, stack, status) in enumerate(PROJECTS):
        y = 62 + i * 86
        b += box(30, y, w - 60, 72)
        b += t(48, y + 24, f"0{i+1}", 22, CYD, "800")
        b += t(92, y + 22, name, 15, CY, "700", "start", 'filter="url(#glow)"')
        b += t(92, y + 42, l1 + " " + l2, 11.5, TXT)
        b += t(92, y + 60, "› " + stack, 10.5, DIM, "600")
        sw = len(status) * 11 * CW + 30
        col = "#29ff8a" if status == "COMPLETE" else "#ffd23f"
        b += f'<rect x="{w-48-sw}" y="{y+12}" width="{sw}" height="20" fill="none" stroke="{col}" stroke-opacity=".7"/>'
        b += f'<circle cx="{w-48-sw+11}" cy="{y+22}" r="3" fill="{col}"/>'
        b += t(w - 48 - sw / 2 + 6, y + 26, status, 11, col, "700", "middle")
    return finish(w, h, b)


def career():
    w = 900
    exp_rows = sum(2 + len(b) for _, _, b in JOBS) + (len(JOBS) - 1) * 0.6
    edu_rows = 2 + len(EDUCATION)
    bh = 30 + max(exp_rows, edu_rows) * 22
    h = 104 + bh + 30
    b = shell(w, h, "04", "SYS://CAREER.STATUS")
    b += (f'<circle cx="44" cy="70" r="5" fill="{MAG}"><animate attributeName="r" values="4;7;4" dur="1.6s" repeatCount="indefinite"/></circle>')
    b += t(58, 75, "CURRENTLY: " + CURRENTLY, 12, MAG, "700")
    bw = (w - 60 - 16) / 2
    # experience column
    x, y = 30, 104
    b += box(x, y, bw, bh, "EXPERIENCE")
    cy = y + 26
    for i, (title, sub, bullets) in enumerate(JOBS):
        b += t(x + 16, cy, title, 13, CY, "700")
        if i == 0:
            b += f'<rect x="{x+bw-62}" y="{cy-12}" width="46" height="16" fill="{MAG}" fill-opacity=".15" stroke="{MAG}"/>'
            b += t(x + bw - 39, cy, "NOW", 10, MAG, "700", "middle")
        b += t(x + 16, cy + 18, sub, 10.5, DIM, "600")
        cy += 42
        for line in bullets:
            b += t(x + 16, cy, "▸ " + line, 11, TXT)
            cy += 22
        cy += 13
    # education column
    x = 30 + bw + 16
    b += box(x, y, bw, bh, "EDUCATION")
    b += t(x + 16, y + 26, EDUCATION_HEAD[0], 13, CY, "700")
    b += t(x + 16, y + 44, EDUCATION_HEAD[1], 10.5, DIM, "600")
    for k, line in enumerate(EDUCATION):
        b += t(x + 16, y + 70 + k * 22, "▸ " + line, 11, TXT)
    return finish(w, h, b)



def activity():
    w, h = 900, 120
    b = shell(w, h, "05", "SYS://ACTIVITY.LOG")
    b += t(w / 2, 74, "GITHUB ACTIVITY & STATS", 22, CY, "800", "middle", 'letter-spacing="3" filter="url(#glow)"')
    b += t(w / 2, 98, "CONTRIBUTIONS // COMMIT HISTORY // ACTIVE STREAK", 11, DIM, "600", "middle", 'letter-spacing="1.5"')
    return finish(w, h, b)



def button(label, icon, fill, fg, value=None, glow=False):
    """Small clickable-button image. Two-part if value is given."""
    fs = 12
    lw = len(label) * (fs * CW + 1) + (34 if icon else 0) + 28
    vw = len(value) * (fs * CW + 1) + 28 if value else 0
    w, h = lw + vw, 34
    b = f'<defs><filter id="g"><feGaussianBlur stdDeviation="2"/></filter></defs>'
    b += f'<rect x="1" y="1" width="{w-2}" height="{h-2}" rx="3" fill="{fill}" stroke="{CY}" stroke-opacity="{.9 if glow else .5}"/>'
    x = 14
    if icon:
        b += f'<rect x="{x}" y="8" width="18" height="18" rx="3" fill="{fg}" fill-opacity=".15" stroke="{fg}"/>'
        b += t(x + 9, 21, icon, 10, fg, "800", "middle")
        x += 28
    b += t(x, 22, label, fs, fg, "800", "start", 'letter-spacing="1"')
    if value:
        b += f'<rect x="{lw}" y="1" width="{vw-1}" height="{h-2}" rx="0" fill="{CYD}"/>'
        b += f'<rect x="{w-4}" y="1" width="3" height="{h-2}" rx="0" fill="{CYD}"/>'
        b += t(lw + vw / 2, 22, value, fs, CYL, "800", "middle", 'letter-spacing="1"')
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{b}</svg>'


BUTTONS = {
    "btn-linkedin": ("LINKEDIN", "in", "#0A66C2", "#ffffff", None),
    "btn-github": ("GITHUB", "</>", BG, CY, None),
    "btn-location": ("BASED IN", None, BG, TXT, "FORT COLLINS, CO"),
    "btn-solstone": ("SOLSTONE JOURNAL", "›", BG, MAG, None),
    "btn-cs440": ("SKILL CLASSIFIER", "›", BG, CY, None),
    "btn-cs435": ("HOTSPOT MAP", "›", BG, CY, None),
    "btn-repos": ("VIEW ALL REPOSITORIES", "›", BG, CY, None),
    "btn-hire": ("HIRING? LET'S CONNECT ON LINKEDIN", "in", CY, BG, None),
}
for fname, (label, icon, fill, fg, value) in BUTTONS.items():
    with open(os.path.join(OUT, f"{fname}.svg"), "w") as f:
        f.write(button(label, icon, fill, fg, value))

for fname, fn in [("header", header), ("skills", skills), ("projects", projects), ("career", career), ("activity", activity)]:
    with open(os.path.join(OUT, f"{fname}.svg"), "w") as f:
        f.write(fn())
print("built:", os.listdir(OUT))
