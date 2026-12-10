"""
Data-flow diagram (1920x1080) of how Hokkien text, POJ and audio reach the game.
Every box names a real file, table or route in NightMarket / LinguaQuestGame.

    python research/regeneration/2026-11-20-slides/draw_architecture.py
"""

import html
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
OUT = os.path.join(REPO, "Claude outputs", "bubble-tea-dialogue")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"

C = dict(ink="#172120", muted="#5A6764", off="#EEF1F8", off_s="#4A5A8C", be="#E3F1ED", be_s="#0E6A5B",
         un="#FFF3D4", un_s="#B57F06", bad="#C0432F", warn="#B57F06", white="#FFFFFF", line="#9AA6A3")
FONT = "'Segoe UI','Microsoft YaHei',Arial,sans-serif"
MONO = "'Cascadia Mono','Consolas',monospace"


def t(x, y, s, size=20, w=400, fill=None, anchor="start", mono=False):
    fam = f' font-family="{MONO}"' if mono else ""
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{w}" fill="{fill or C["ink"]}" '
            f'text-anchor="{anchor}"{fam}>{html.escape(s)}</text>')


def panel(x, y, w, h, fill, stroke, title, sub):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="{fill}" stroke="{stroke}" stroke-width="2.5"/>'
            + t(x + 22, y + 40, title, 26, 700, stroke) + t(x + 22, y + 68, sub, 17, 400, C["muted"]))


def card(x, y, w, h, title, lines, stroke, mono_title=True):
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{C["white"]}" stroke="{stroke}" stroke-width="1.8"/>',
           t(x + 14, y + 28, title, 18, 700, C["ink"], mono=mono_title)]
    for i, line in enumerate(lines):
        out.append(t(x + 14, y + 54 + i * 23, line, 15.5, 400, C["muted"]))
    return "".join(out)


def arrow(points, color=None, dash=False, width=2.4, marker="a"):
    d = "M " + " L ".join(f"{x} {y}" for x, y in points)
    da = ' stroke-dasharray="9 7"' if dash else ""
    return f'<path d="{d}" fill="none" stroke="{color or C["muted"]}" stroke-width="{width}"{da} marker-end="url(#{marker})"/>'


s = []
# columns
s.append(panel(40, 150, 560, 760, C["off"], C["off_s"], "Content pipeline", "Scripts run before release; output is stored"))
s.append(panel(680, 150, 560, 760, C["be"], C["be_s"], "Backend (Flask)", "NightMarket/backend, hok_lesson_data.db"))
s.append(panel(1320, 150, 560, 760, C["un"], C["un_s"], "Unity game", "LinguaQuestGame, reads what the backend stores"))

# pipeline
s.append(card(64, 240, 512, 150, "zh_convert.py  →  hok_translation.py",
              ["Simplified Chinese converted to Traditional,", "then the Taigi translator writes POJ.",
               "Fix: SentencePiece decode keeps word spaces.", "Before: 97.4% of lines broken. After: 0/157."], C["off_s"]))
s.append(card(64, 405, 512, 96, "hok_tts.py",
              ["Turns stored POJ into audio-clips/*.wav", "(lines, options, quiz choices)."], C["off_s"]))
s.append(card(64, 516, 512, 96, "check_poj.py  ·  regenerate_poj.py",
              ["Screens every lesson line for 6 POJ problems;", "regenerates the lines that fail."], C["off_s"]))
s.append(card(64, 627, 512, 120, "import_unity_quizzes.py",
              ["Copies the Unity question banks", "(Level N Questions.asset) and their choice", "audio into backend/quizzes/*.json."], C["off_s"]))
s.append(card(64, 762, 512, 120, "Fix scripts (research/regeneration/…)",
              ["Dialogue tree merge, key word rebinding,", "l2_v3 rebuild, l2_v2 split, option audio.", "Each one backs up the DB first."], C["off_s"], mono_title=False))

# backend storage
s.append(card(704, 240, 512, 232, "hok_lesson_data.db",
              ["dialogues: English, 汉字, POJ, audio, speaker_type",
               "words: key words (English phrase + reading)",
               "options: button text and next line",
               "option_translations: button POJ + audio",
               "", ], C["be_s"]))
s.append(t(718, 432, "speaker_type and option_translations are new", 15.5, 600, C["be_s"]))
s.append(t(718, 454, "this term; Unity used to guess both.", 15.5, 600, C["be_s"]))
s.append(card(704, 505, 248, 96, "quizzes/*.json", ["6 levels", "choice text, poj, audio"], C["be_s"]))
s.append(card(968, 505, 248, 96, "audio-clips/*.wav", ["lines, options,", "quiz choices"], C["be_s"]))
# routes
s.append(f'<rect x="704" y="620" width="512" height="262" rx="10" fill="{C["white"]}" stroke="{C["be_s"]}" stroke-width="1.8"/>')
s.append(t(718, 648, "Routes the game calls", 18, 700))
routes = [("GET /api/v1/dialogue/<node_id>", "line + POJ + audio + speaker_type + key words + options"),
          ("GET /api/v1/quizzes/<level_id>", "before 11-05: 404 for 5 of 6 levels; now 6/6"),
          ("GET /audio-clips/<file>", "wav for any line, option or choice")]
for i, (r, d) in enumerate(routes):
    s.append(t(718, 684 + i * 64, r, 17, 600, C["be_s"], mono=True))
    s.append(t(718, 708 + i * 64, d, 15.5, 400, C["muted"]))

# unity
s.append(card(1344, 240, 512, 96, "BackendConfig  ·  APIManager.cs",
              ["Base URL (Render or localhost).", "Merge fix 11-04 restored BaseUrl."], C["un_s"]))
s.append(card(1344, 351, 512, 150, "NPC.cs",
              ["Shows the line, who is speaking (speaker_type),", "option buttons; plays line and option audio.",
               "11-13: only the vendor on screen redraws.", "11-19: no voice generated for UI buttons."], C["un_s"]))
s.append(card(1344, 516, 512, 96, "WordHoverHandler.cs",
              ["Turns key word English into links.", "Clickable key words: 28 → 58."], C["un_s"]))
s.append(card(1344, 627, 512, 150, "HokkienQuizLauncher  ·  HokkienQuizManager",
              ["Loads the level's quiz; falls back to the", "local bank if the request fails.",
               "Choices show POJ only, shuffled each run;", "long explanations shrink to fit."], C["un_s"]))

# arrows: pipeline -> db / json / wav
s.append(arrow([(576, 315), (700, 315)]))
s.append(arrow([(576, 453), (660, 453), (660, 488), (1092, 488), (1092, 501)]))
s.append(arrow([(576, 687), (650, 687), (650, 560), (700, 560)]))
# routes -> unity: dialogue feeds NPC.cs and the key word links, quizzes feed the quiz, audio feeds NPC.cs
s.append(arrow([(1216, 684), (1262, 684), (1262, 420), (1340, 420)], C["be_s"]))
s.append(arrow([(1262, 570), (1340, 570)], C["be_s"]))
s.append(arrow([(1216, 812), (1282, 812), (1282, 470), (1340, 470)], C["be_s"]))
s.append(arrow([(1216, 748), (1302, 748), (1302, 700), (1340, 700)], C["be_s"]))

# removed path + remaining path
s.append(f'<rect x="40" y="930" width="1840" height="120" rx="14" fill="{C["white"]}" stroke="{C["line"]}" stroke-width="1.8"/>')
s.append(f'<line x1="70" y1="975" x2="140" y2="975" stroke="{C["bad"]}" stroke-width="4" stroke-dasharray="9 7"/>')
s.append(t(110, 984, "✕", 26, 700, C["bad"], "middle"))
s.append(t(160, 982, "Removed 11-05:", 19, 700, C["bad"]))
s.append(t(310, 982, "Unity translated and voiced quiz choices while playing and wrote the results back as unchecked rows. Quiz content now comes only from quizzes/*.json.", 17, 400, C["ink"]))
s.append(f'<line x1="70" y1="1025" x2="140" y2="1025" stroke="{C["warn"]}" stroke-width="4" stroke-dasharray="9 7"/>')
s.append(t(160, 1032, "Still there:", 19, 700, C["warn"]))
s.append(t(282, 1032, "a dialogue button with no stored POJ or audio is still translated while playing (/api/admin/model/translate-option, tts-option). Buttons with no Chinese skip it.", 17, 400, C["ink"]))

svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080" font-family="{FONT}">
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse">
<path d="M0 0 L10 5 L0 10 z" fill="context-stroke"/></marker></defs>
<rect width="1920" height="1080" fill="#FFFFFF"/>
{t(40, 70, "How Hokkien text and audio reach the game", 44, 700)}
{t(40, 110, "Translate and voice once, store it, and serve it; the game only reads. Every box is a real file, table or route.", 21, 400, C["muted"])}
{"".join(s)}
</svg>'''
src = os.path.join(HERE, "architecture.html")
open(src, "w", encoding="utf-8").write(f'<!doctype html><meta charset="utf-8"><style>html,body{{margin:0;background:#fff}}</style>{svg}')
png = os.path.join(OUT, "architecture.png")
subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1920,1080",
                "--force-device-scale-factor=1", f"--screenshot={png}", "file:///" + src.replace("\\", "/")],
               check=True, capture_output=True)
print(png)
