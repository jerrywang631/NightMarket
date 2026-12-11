"""
Translate and voice the two lines Angelie changed:

- n_a_1796970611422 (Sausage Vendor, new): "Here you go! Enjoy!" had no HAN, POJ
  or audio. It takes the reviewer's text for the same English in the same
  lesson (n_l3_v4_complete, Minced Pork Rice).
- n_a_1796859988379 (Tutorial Vendor, last line): the English now gives a
  fortune ticket, but HAN, POJ and audio were the old line's. The new sentence
  is spliced into the old HAN and POJ, which are otherwise unchanged. POJ from
  translate_ticket.py (candidates.txt, 2nd), with "phôe-siuⁿ--lí" -> "phôe-siuⁿ lāi"
  as the 1st candidate has it.

Each line gets new TTS audio at audio-clips/<node_id>.wav. Stops without
changing anything if either line no longer holds the English and HAN this was
written for.

Preview:  .venv\\Scripts\\python.exe research/regeneration/2026-12-11-angelie-lines/apply_new_lines.py
Apply:    .venv\\Scripts\\python.exe research/regeneration/2026-12-11-angelie-lines/apply_new_lines.py --apply

On --apply the DB is copied to hok_lesson_data.before-<time>.db and any audio
file about to be overwritten to audio-before/ in this folder.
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
AUDIO_DIR = os.path.join(BACKEND_DIR, "audio-clips")
DB = os.path.join(BACKEND_DIR, "database", "hok_lesson_data.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

OLD_FIRST_HAN = "好了，你已經準備好在夜市到處聊天了。"
OLD_FIRST_POJ = "Hó--ah, lí í-keng chún-pī hó tī iā-chhī-á sì-kè khai-káng--ah."
TICKET_HAN = "送你一張幸運券！會放在你的背包裡，之後用得到！"
TICKET_POJ = "Sàng lí chi̍t tiuⁿ hó-ūn-chèng! Ē khǹg tī lí ê phôe-siuⁿ lāi, lo̍h-bóe iōng ē tio̍h--lah!"

LINES = [
    # node_id, English expected, HAN expected now
    ("n_a_1796970611422", "Here you go! Enjoy!", ""),
    ("n_a_1796859988379",
     "Alright, you're all set to start chatting around the market. Here's a fortune ticket for you. "
     "It'll be in your backpack for later! Now go take a look around. There's more to discover!",
     "好了，你已經準備好在夜市到處聊天了。去四處看看吧！還有更多東西等你發現！"),
]


def plan(con):
    steps = []
    for node, english, han_now in LINES:
        row = con.execute("SELECT dialogue, translation_HAN, translation_POJ FROM dialogues "
                          "WHERE node_id = ?", (node,)).fetchone()
        if not row or row[0] != english or (row[1] or "") != han_now:
            sys.exit(f"{node} changed since this was written: {row}. Nothing changed.")
        if node == "n_a_1796970611422":
            han, poj = con.execute("SELECT translation_HAN, translation_POJ FROM dialogues "
                                   "WHERE node_id = 'n_l3_v4_complete'").fetchone()
        else:
            assert row[1].startswith(OLD_FIRST_HAN) and row[2].startswith(OLD_FIRST_POJ)
            han = OLD_FIRST_HAN + TICKET_HAN + row[1][len(OLD_FIRST_HAN):]
            poj = OLD_FIRST_POJ + " " + TICKET_POJ + row[2][len(OLD_FIRST_POJ):]
        steps.append(dict(id=node, english=english, han_now=row[1], poj_now=row[2], han=han, poj=poj,
                          audio=f"audio-clips/{node}.wav"))
    return steps


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    con = sqlite3.connect(DB)
    steps = plan(con)
    for s in steps:
        print(f"{s['id']}\n  EN   {s['english']}\n  HAN  {s['han_now'] or '(none)'}\n    -> {s['han']}"
              f"\n  POJ  {s['poj_now'] or '(none)'}\n    -> {s['poj']}\n  audio -> {s['audio']}\n")
    if not args.apply:
        print("Preview only. Run with --apply to write.")
        sys.exit(0)

    stamp = datetime.datetime.now().strftime("%H%M%S")
    backup = os.path.join(HERE, f"hok_lesson_data.before-{stamp}.db")
    shutil.copy2(DB, backup)
    old_audio = os.path.join(HERE, "audio-before")
    os.makedirs(old_audio, exist_ok=True)
    for s in steps:
        src = os.path.join(AUDIO_DIR, f"{s['id']}.wav")
        dst = os.path.join(old_audio, f"{s['id']}.wav")
        if os.path.exists(src) and not os.path.exists(dst):
            shutil.copy2(src, dst)

    sys.path.insert(0, BACKEND_DIR)
    from models.hok_tts import HokTTS  # noqa: E402
    tts = HokTTS()
    for s in steps:
        tts.generate_tts(s["id"], s["poj"])

    with con:
        for s in steps:
            con.execute("UPDATE dialogues SET translation_HAN = ?, translation_POJ = ?, audio_clip = ? "
                        "WHERE node_id = ?", (s["han"], s["poj"], s["audio"], s["id"]))
    con.close()
    print(f"Wrote {len(steps)} lines and recordings. DB backup: {backup}; old audio: {old_audio}")
