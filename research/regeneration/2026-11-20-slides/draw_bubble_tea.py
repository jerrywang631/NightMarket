"""
Draw the bubble tea dialogue before and after the 11-12 branch merge as 1920x1080
slide images. Numbers come from replaying every button choice with Unity's rules
(options first; one next line -> Continue; several next lines and no options -> end):
  before (2026-11-12-branch-merge/hok_lesson_data.before-233210.db): 6 paths, 0 reach the end
  after  (backend/database/hok_lesson_data.db):                       240 paths, 240 give the drink

    python research/regeneration/2026-11-20-slides/draw_bubble_tea.py
Writes before.html/after.html and renders PNGs with headless Chrome into
"Claude outputs/bubble-tea-dialogue/".
"""

import html
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
OUT = os.path.join(REPO, "Claude outputs", "bubble-tea-dialogue")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
os.makedirs(OUT, exist_ok=True)

C = dict(ink="#172120", muted="#5A6764", npc="#E3F1ED", npc_s="#0E6A5B", ply="#FFF3D4", ply_s="#B57F06",
         btn="#FFFFFF", btn_s="#7A8784", bad="#C0432F", good="#2E8A57", zone="#F4F6F5", zone_s="#9AA6A3")
FONT = "'Segoe UI','Microsoft YaHei',Arial,sans-serif"


def t(x, y, s, size=22, w=400, fill=None, anchor="start", italic=False):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="{fill or C["ink"]}" '
            f'text-anchor="{anchor}"{" font-style=\"italic\"" if italic else ""}>{html.escape(s)}</text>')


def box(x, y, w, h, kind, lines, size=22):
    fill, stroke = (C["npc"], C["npc_s"]) if kind == "NPC" else (C["ply"], C["ply_s"])
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>',
           t(x + 14, y + 24, "VENDOR" if kind == "NPC" else "PLAYER", 13, 700, stroke)]
    for i, line in enumerate(lines):
        out.append(t(x + 14, y + 54 + i * (size + 6), line, size, 500))
    return "".join(out)


def echo(x, y, w, s, h=46):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{C["ply"]}" stroke="{C["ply_s"]}" stroke-width="2"/>'
            + t(x + 12, y + h / 2 + 7, s, 19, 500))


def button(x, y, w, s, h=40, bad=False, tag=None):
    stroke = C["bad"] if bad else C["btn_s"]
    dash = ' stroke-dasharray="7 5"' if bad else ""
    out = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2}" fill="{C["btn"]}" stroke="{stroke}" stroke-width="2"{dash}/>'
           + t(x + 16, y + h / 2 + 7, s, 18, 600, C["bad"] if bad else C["ink"]))
    if tag:
        out += t(x + w - 12, y + h / 2 + 6, tag, 15, 700, C["good"], "end")
    return out


def badge(x, y, s, color, w=None):
    w = w or (len(s) * 10 + 26)
    return (f'<rect x="{x}" y="{y}" width="{w}" height="30" rx="15" fill="{color}"/>'
            + t(x + w / 2, y + 21, s, 15, 700, "#FFFFFF", "middle"))


def arrow(points, color=None):
    d = "M " + " L ".join(f"{x} {y}" for x, y in points)
    return f'<path d="{d}" fill="none" stroke="{color or C["muted"]}" stroke-width="2.2" marker-end="url(#a)"/>'


def stat(x, y, big, small, color):
    return t(x, y, big, 40, 700, color) + t(x, y + 28, small, 17, 500, C["muted"])


def page(title, sub, body):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" font-family="{FONT}">
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
<path d="M0 0 L10 5 L0 10 z" fill="{C["muted"]}"/></marker></defs>
<rect width="1920" height="1080" fill="#FFFFFF"/>
{t(60, 78, title, 46, 700)}
{t(60, 116, sub, 22, 400, C["muted"])}
{body}
</svg>'''
    return f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;background:#fff}}</style>{svg}'


# ---------------------------------------------------------------- before
b = []
b.append(stat(1240, 80, "6", "possible paths", C["ink"]))
b.append(stat(1400, 80, "0", "reach the end", C["bad"]))
b.append(stat(1580, 80, "0", "give the bubble tea", C["bad"]))
b.append(stat(1770, 80, "12/24", "lines never shown", C["bad"]))

# greeting -> menu
b.append(box(40, 395, 190, 76, "NPC", ["Greetings."]))
b.append(arrow([(230, 433), (278, 433)]))
b.append(box(280, 300, 340, 250, "NPC", ["What would you like?"]))
sizes = ["Large bubble tea please!", "Medium bubble tea please!", "Small bubble tea please!"]
for i, s in enumerate(sizes):
    b.append(button(300, 380 + i * 52, 300, s))
# size echoes
for i, s in enumerate(["Large please.", "Medium please.", "Small please."]):
    cy = 400 + i * 52
    b.append(arrow([(600, cy), (676, cy)]))
    b.append(echo(680, cy - 23, 190, s))
    if i:
        b.append(badge(884, cy - 15, "ENDS", C["bad"], 70))
# sugar question with the ice buttons
b.append(arrow([(870, 400), (930, 400), (930, 300), (976, 300)]))
b.append(box(980, 230, 360, 330, "NPC", ["What sugar level would", "you like?"], 21))
ices = ["No ice!", "Less ice!", "Normal ice!", "Extra ice!"]
for i, s in enumerate(ices):
    b.append(button(1000, 325 + i * 52, 320, s, bad=True))
b.append(t(1160, 600, "Asks about sugar, shows the ice buttons", 19, 700, C["bad"], "middle"))
for i, s in enumerate(["No ice please.", "Less ice please.", "Normal ice please.", "Extra ice please."]):
    cy = 345 + i * 52
    b.append(arrow([(1320, cy), (1386, cy)]))
    b.append(echo(1390, cy - 23, 180, s))
    if i:
        b.append(badge(1580, cy - 15, "ENDS", C["bad"], 70))
# topping question: no buttons, 4 next lines -> end
b.append(arrow([(1570, 345), (1615, 345), (1615, 270), (1656, 270)]))
b.append(box(1660, 200, 230, 250, "NPC", ["Which topping would", "you like?"], 20))
b.append(t(1674, 318, "No buttons here, and 4", 16, 500, C["muted"]))
b.append(t(1674, 340, "possible next lines, so", 16, 500, C["muted"]))
b.append(t(1674, 362, "the game ends the talk.", 16, 500, C["muted"]))
b.append(badge(1674, 395, "ENDS", C["bad"], 70))

# never shown
b.append(f'<rect x="40" y="660" width="1850" height="390" rx="16" fill="{C["zone"]}" stroke="{C["zone_s"]}" stroke-width="2" stroke-dasharray="10 8"/>')
b.append(t(70, 702, "Never shown to the player", 24, 700, C["muted"]))
b.append(t(390, 702, "Each set of buttons was attached one question too late, so these lines are skipped.", 19, 400, C["muted"]))

b.append(box(70, 730, 560, 290, "PLAYER", ["I would like a bubble tea please.", "What sizes do you have?"], 21))
for i, s in enumerate(["No sugar!", "30% sugar!", "Half sugar!", "70% sugar!", "Full sugar!"]):
    b.append(button(90 + (i % 3) * 176, 850 + (i // 3) * 52, 164, s))
b.append(t(90, 1000, "The sugar buttons were attached here.", 17, 600, C["muted"]))

b.append(box(670, 730, 600, 290, "NPC", ["What ice level would you like."], 21))
for i, s in enumerate(["Tapioca pearls please!", "Coconut jelly please!", "Red bean please!", "No toppings!"]):
    b.append(button(690 + (i % 2) * 284, 820 + (i // 2) * 52, 272, s, tag="+ drink"))
b.append(t(690, 950, "The topping buttons, the only ones that put", 17, 600, C["muted"]))
b.append(t(690, 972, "the bubble tea in your bag (+ drink), were here.", 17, 600, C["muted"]))

b.append(f'<rect x="1310" y="730" width="550" height="290" rx="12" fill="#FFFFFF" stroke="{C["zone_s"]}" stroke-width="2"/>')
b.append(t(1330, 762, "Also never reached", 17, 700, C["muted"]))
lines = ["No sugar / 30% / Half / 70% / Full sugar please.", "Tapioca pearls / Coconut jelly / Red bean /",
         "No toppings please."]
for i, s in enumerate(lines):
    b.append(t(1330, 800 + i * 30, s, 18, 500))
b.append(box(1330, 920, 380, 82, "NPC", ["Here is your bubble tea."], 21))

open(os.path.join(HERE, "before.html"), "w", encoding="utf-8").write(
    page("Bubble tea dialogue: before", "Lesson 4, Bubble Tea Vendor. Every button choice replayed with the game's rules.", "".join(b)))

# ---------------------------------------------------------------- after
a = []
a.append(stat(1240, 80, "240", "possible paths", C["ink"]))
a.append(stat(1440, 80, "240", "reach the end", C["good"]))
a.append(stat(1640, 80, "240", "give the bubble tea", C["good"]))

cols = [
    (["What would you like?"], ["Large bubble tea please!", "Medium bubble tea please!", "Small bubble tea please!"]),
    (["What sugar level would", "you like?"], ["No sugar!", "30% sugar!", "Half sugar!", "70% sugar!", "Full sugar!"]),
    (["What ice level would", "you like."], ["No ice!", "Less ice!", "Normal ice!", "Extra ice!"]),
    (["Which topping would", "you like?"], ["Tapioca pearls please!", "Coconut jelly please!", "Red bean please!", "No toppings!"]),
]
MID = 480
a.append(box(40, MID - 38, 170, 76, "NPC", ["Greetings."]))
x, w = 250, 300
prev_right = 210
for qi, (q, opts) in enumerate(cols):
    top = 70 + len(q) * 26
    h = top + len(opts) * 52 + 8
    y = MID - h / 2
    a.append(arrow([(prev_right, MID), (x - 4, MID)]))
    a.append(box(x, y, w, h, "NPC", q, 20))
    for i, s in enumerate(opts):
        a.append(button(x + 14, y + top + i * 52, w - 28, s, tag="+ drink" if qi == 3 else None))
    prev_right = x + w
    x += w + 44
a.append(arrow([(prev_right, MID), (x - 4, MID)]))
a.append(box(x, MID - 60, 240, 120, "NPC", ["Here is your", "bubble tea."], 21))
a.append(badge(x, MID + 76, "Bubble tea added to bag", C["good"], 240))

a.append(f'<rect x="40" y="860" width="1850" height="170" rx="16" fill="{C["zone"]}" stroke="{C["zone_s"]}" stroke-width="2"/>')
a.append(t(70, 905, "What changed", 24, 700, C["ink"]))
for i, s in enumerate([
        "Each button now sits under the question it answers and leads straight to the next question.",
        "Each button plays the Hokkien of the answer line it replaced, so no audio was lost.",
        "Every topping button adds the bubble tea to the bag. The same fix covers oyster omelette, tofu pudding and shaved ice: 264 paths, all complete."]):
    a.append(t(70, 945 + i * 32, s, 20, 400, C["muted"]))

open(os.path.join(HERE, "after.html"), "w", encoding="utf-8").write(
    page("Bubble tea dialogue: after", "Same vendor after the 11-12 fix. Every button choice replayed with the game's rules.", "".join(a)))

for name in ("before", "after"):
    src = os.path.join(HERE, f"{name}.html")
    png = os.path.join(OUT, f"bubble-tea-{name}.png")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1920,1080",
                    "--force-device-scale-factor=1", f"--screenshot={png}", "file:///" + src.replace("\\", "/")],
                   check=True, capture_output=True)
    print(png)
