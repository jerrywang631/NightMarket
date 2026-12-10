"""
1. 豆花 / 剉冰 key words: their lines' English had dropped the first half
   ("Welcome! Our tofu pudding ..."), so the key word had nothing to link to.
   Put the full English back; Chinese, POJ and audio already say it.
2. Option voice lines: four player options had POJ but no audio. Generate it with
   the backend TTS from the stored POJ (no re-translation).
   o_l0_v1_004 "One please." had a wrong POJ (chhiáⁿ-chē = "please sit"); it gets
   the POJ the other "I want one" options use.
   "Continue" (o_l0_complete_001) is a UI button and stays silent.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-19-quiz-fixes/fix_options_keywords.py          # preview
    .venv\\Scripts\\python.exe research/regeneration/2026-11-19-quiz-fixes/fix_options_keywords.py --apply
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
AUDIO_DIR = os.path.join(BACKEND_DIR, "audio-clips")
sys.stdout.reconfigure(encoding="utf-8")

ENGLISH = {
    "d_l4_v2_002": "Welcome! Our tofu pudding is really soft today! Which topping would you like?",
    "d_l4_v3_002": "Welcome! Our shaved ice is really refreshing! What toppings would you like?",
}
KEYWORDS = {"d_l4_v2_002": "tofu pudding", "d_l4_v3_002": "shaved ice"}

# option_id -> POJ to voice (None = keep the stored POJ)
OPTIONS = {
    "o_l0_v1_001": None,                 # Yes please!            Hó--lah!
    "o_l0_v1_004": "Góa beh chi̍t ê.",   # One please.            was Chi̍t--ê chhiáⁿ-chē.
    "o_l2_v4_001": None,                 # Can it be cheaper?     Kám ē-sái khah sio̍k--leh?
    "o_l2_v4_002": None,                 # No worries, I will take one.
}

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()

con = sqlite3.connect(DB)

print("== Key word lines")
for did, english in ENGLISH.items():
    old, han = con.execute("SELECT dialogue, translation_HAN FROM dialogues WHERE dialogue_id = ?", (did,)).fetchone()
    words = [w for (w,) in con.execute("SELECT word FROM words WHERE dialogue_id = ?", (did,))]
    assert KEYWORDS[did] in english.lower()
    print(f"{did} ({', '.join(words)}): {han}\n  - {old}\n  + {english}")

print("\n== Option audio")
plan = {}
for oid, new_poj in OPTIONS.items():
    text = con.execute("SELECT option_TEXT FROM options WHERE option_id = ?", (oid,)).fetchone()[0]
    poj, audio = con.execute(
        "SELECT translation_POJ, audio_clip FROM option_translations WHERE option_id = ?", (oid,)).fetchone()
    assert not audio, f"{oid} already has audio {audio}"
    plan[oid] = new_poj or poj
    change = f"  POJ {poj} -> {new_poj}" if new_poj and new_poj != poj else f"  POJ {poj}"
    print(f"{oid}  {text}\n{change}\n  audio -> audio-clips/{oid}.wav")

if not args.apply:
    sys.exit("\nPreview only. Add --apply to back up the DB, generate the audio and write the DB.")

backup_dir = os.path.join(HERE, f"before-{datetime.datetime.now():%H%M%S}")
os.makedirs(backup_dir)
shutil.copy2(DB, os.path.join(backup_dir, "hok_lesson_data.db"))
print(f"\nBackup: {backup_dir}")

print("Loading TTS model...")
sys.path.insert(0, BACKEND_DIR)
from models.hok_tts import HokTTS  # noqa: E402
tts = HokTTS()
made = []
try:
    for oid, poj in plan.items():
        tts.generate_tts(oid, poj)
        made.append(oid)
except Exception as e:
    for oid in made:
        os.remove(os.path.join(AUDIO_DIR, f"{oid}.wav"))
    sys.exit(f"TTS failed, DB not changed and new audio removed: {type(e).__name__}: {e}")

with con:
    for did, english in ENGLISH.items():
        con.execute("UPDATE dialogues SET dialogue = ? WHERE dialogue_id = ?", (english, did))
    for oid, poj in plan.items():
        con.execute("UPDATE option_translations SET translation_POJ = ?, audio_clip = ? WHERE option_id = ?",
                    (poj, f"audio-clips/{oid}.wav", oid))
print("Done.")
