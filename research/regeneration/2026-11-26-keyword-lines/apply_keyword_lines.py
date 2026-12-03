"""
Make the last three hidden key words clickable (珍珠奶茶, 多放一点, 少放一点).

- 珍珠奶茶 moves to the bubble tea ending line "Here is your bubble tea."
  (n_l4_v1_complete), which every bubble tea path reaches. That line is unchanged.
- Tofu pudding syrup: the three syrup options lead through the player's echo line
  again, like the bubble tea and shaved ice choices. The two syrup echo lines get
  the POJ from candidates.csv (Simplified -> Traditional -> translator, greedy) and
  new TTS audio; 多放一点 / 少放一点 move onto them.

Preview:  .venv\\Scripts\\python.exe research/regeneration/2026-11-26-keyword-lines/apply_keyword_lines.py
Apply:    .venv\\Scripts\\python.exe research/regeneration/2026-11-26-keyword-lines/apply_keyword_lines.py --apply
"""

import argparse
import datetime
import os
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BACKEND_DIR = os.path.join(REPO_DIR, "backend")
DB = os.path.join(BACKEND_DIR, "database", "hok_lesson_data.db")

# echo line: (HAN, POJ) -- POJ from candidates.csv
ECHO_LINES = {
    "n_l4_v2_more_syrup": ("糖水多放一点！", "Thn̂g-chúi ke khǹg--chi̍t-sut-á!"),
    "n_l4_v2_less_syrup": ("糖水少放一点！", "Thn̂g-chúi khah chió pàng--chi̍t-sut-á!"),
}
# option: (echo line it now leads to, new button text or None)
OPTIONS = {
    "o_l4_v2_005": ("n_l4_v2_more_syrup", "More syrup please! / 糖水多放一点！"),
    "o_l4_v2_006": ("n_l4_v2_less_syrup", "Less syrup please! / 糖水少放一点！"),
    "o_l4_v2_007": ("n_l4_v2_fine", None),
}
NEXT = "n_l4_v2_complete"
# word_id: (dialogue_id, word, translation)
WORDS = {
    "w_l4_001": ("d_l4_v1_023", "珍珠奶茶", "Bubble Tea / Pearl Milk Tea"),
    "w_l4_018": ("d_l4_v2_009", "多放一点", "More syrup (ke khǹg--chi̍t-sut-á)"),
    "w_l4_019": ("d_l4_v2_010", "少放一点", "Less syrup (khah chió pàng--chi̍t-sut-á)"),
}

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

con = sqlite3.connect(DB)
for node, (han, poj) in ECHO_LINES.items():
    old = con.execute("SELECT dialogue, translation_HAN, translation_POJ, audio_clip FROM dialogues "
                      "WHERE node_id = ?", (node,)).fetchone()
    print(f"{node}: {old}\n    -> HAN {han} | POJ {poj} | new audio audio-clips/{node}.wav")
for option_id, (echo, text) in OPTIONS.items():
    old = con.execute("SELECT option_TEXT, next_node_id FROM options WHERE option_id = ?",
                      (option_id,)).fetchone()
    print(f"{option_id}: {old} -> ({text or old[0]!r}, {echo})")
    kids = [r[0] for r in con.execute("SELECT node_id FROM dialogue_nodes WHERE parent_node_id = ?",
                                      (echo,))]
    if kids not in ([], [NEXT]):
        sys.exit(f"{echo} already leads to {kids}; nothing changed.")
    if not kids:
        print(f"    + dialogue_nodes ({NEXT}, parent {echo})")
for word_id, (dlg, word, tr) in WORDS.items():
    old = con.execute("SELECT dialogue_id, word, translation FROM words WHERE word_id = ?",
                      (word_id,)).fetchone()
    line, = con.execute("SELECT dialogue FROM dialogues WHERE dialogue_id = ?", (dlg,)).fetchone()
    if not any(a.strip().lower() in line.lower() for a in tr.split("(")[0].split("/")):
        sys.exit(f"{word_id}: {tr!r} does not match {line!r}; nothing changed.")
    print(f"{word_id}: {old} -> ({dlg}, {word}, {tr})  on {line!r}")
con.close()

if not args.apply:
    print("\nPreview only. Run with --apply to write.")
    sys.exit(0)

stamp = datetime.datetime.now().strftime("%H%M%S")
backup = os.path.join(HERE, f"hok_lesson_data.before-{stamp}.db")
shutil.copy2(DB, backup)

sys.path.insert(0, BACKEND_DIR)
from managers.dialogue_manager import audio_filename  # noqa: E402
from models.hok_tts import HokTTS  # noqa: E402

tts = HokTTS()
audio = {node: "audio-clips/" + audio_filename(tts.generate_tts(node, poj))
         for node, (_, poj) in ECHO_LINES.items()}

con = sqlite3.connect(DB)
with con:
    for node, (han, poj) in ECHO_LINES.items():
        con.execute("UPDATE dialogues SET translation_HAN = ?, translation_POJ = ?, audio_clip = ? "
                    "WHERE node_id = ?", (han, poj, audio[node], node))
    for option_id, (echo, text) in OPTIONS.items():
        con.execute("UPDATE options SET next_node_id = ? WHERE option_id = ?", (echo, option_id))
        if text:
            con.execute("UPDATE options SET option_TEXT = ? WHERE option_id = ?", (text, option_id))
            han, poj = ECHO_LINES[echo]
            # Options play no audio any more; keep their stored text in step with the line.
            con.execute("INSERT INTO option_translations (option_id, translation_HAN, translation_POJ, audio_clip) "
                        "VALUES (?, ?, ?, '') ON CONFLICT(option_id) DO UPDATE SET "
                        "translation_HAN = excluded.translation_HAN, translation_POJ = excluded.translation_POJ, "
                        "audio_clip = ''", (option_id, han, poj))
        npc, = con.execute("SELECT npc_id FROM dialogue_nodes WHERE node_id = ?", (echo,)).fetchone()
        con.execute("INSERT OR IGNORE INTO dialogue_nodes (node_id, parent_node_id, npc_id) VALUES (?, ?, ?)",
                    (NEXT, echo, npc))
    for word_id, (dlg, word, tr) in WORDS.items():
        con.execute("UPDATE words SET dialogue_id = ?, word = ?, translation = ? WHERE word_id = ?",
                    (dlg, word, tr, word_id))
print(f"\nApplied. Audio: {audio}\nBackup: {backup}")
