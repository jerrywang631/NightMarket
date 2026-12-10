"""
Split n_l2_v2_complete ("Here you go! May your business prosper!", one NPC line)
into two lines:

    n_l2_v2_complete  NPC     Here you go!                 來唷！            Lâi--ah!
    n_l2_v2_bless     PLAYER  May your business prosper!   恭喜恁生理興旺！  Kiong-hí lín seng-lí heng-ōng!

The Hokkien is the translator's own output for the old combined line, cut in two,
so nothing is re-translated. Both lines get fresh TTS audio. The 生意兴隆 key word
moves to the new line. The player's line is a child of n_l2_v2_complete, so Unity
shows "Here you go!" -> Continue -> "May your business prosper!" -> end.

Preview (no changes):
    .venv\\Scripts\\python.exe research/regeneration/2026-11-12-l2v2-split/split_l2v2.py
Apply:
    .venv\\Scripts\\python.exe research/regeneration/2026-11-12-l2v2-split/split_l2v2.py --apply

Other wording:  --bless-han 祝你生理興隆！ --bless-poj "Chiok lí seng-lí hing-lông!"
The DB and the old wav are backed up to before-<time>/ next to this script first.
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

OLD, NEW = "n_l2_v2_complete", "n_l2_v2_bless"
NEW_DIALOGUE_ID, WORD_ID = "d_l2_v2_007", "w_l2_008"

parser = argparse.ArgumentParser()
parser.add_argument("--vendor-text", default="Here you go!")
parser.add_argument("--vendor-han", default="來唷！")
parser.add_argument("--vendor-poj", default="Lâi--ah!")
parser.add_argument("--bless-text", default="May your business prosper!")
parser.add_argument("--bless-han", default="恭喜恁生理興旺！")
parser.add_argument("--bless-poj", default="Kiong-hí lín seng-lí heng-ōng!")
parser.add_argument("--apply", action="store_true", help="write the DB and audio (default: preview)")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

con = sqlite3.connect(DB)
cols = [c[1] for c in con.execute("PRAGMA table_info(dialogues)")]
if "speaker_type" not in cols:
    sys.exit("dialogues.speaker_type is missing; run backend/set_speaker.py first.")
old = con.execute(
    "SELECT dialogue, translation_HAN, translation_POJ, npc_id FROM dialogues WHERE node_id = ?",
    (OLD,)).fetchone()
node = con.execute("SELECT npc_id FROM dialogue_nodes WHERE node_id = ?", (OLD,)).fetchone()
if not old or not node:
    sys.exit(f"{OLD} not found; nothing changed.")
if con.execute("SELECT 1 FROM dialogue_nodes WHERE node_id = ? UNION "
               "SELECT 1 FROM dialogues WHERE node_id = ?", (NEW, NEW)).fetchone():
    sys.exit(f"{NEW} already exists; the split was already applied.")
children = con.execute("SELECT node_id FROM dialogue_nodes WHERE parent_node_id = ?", (OLD,)).fetchall()
if children:
    sys.exit(f"{OLD} already has children {children}; check the tree by hand.")

print("Now:")
print(f"  {OLD:18} NPC     {old[0]}  /  {old[1]}  /  {old[2]}")
print("After:")
print(f"  {OLD:18} NPC     {args.vendor_text}  /  {args.vendor_han}  /  {args.vendor_poj}")
print(f"  {NEW:18} PLAYER  {args.bless_text}  /  {args.bless_han}  /  {args.bless_poj}")
print(f"  key word {WORD_ID} (生意兴隆) moves from {OLD} to {NEW}")
if not args.apply:
    print("\nPreview only. Add --apply to write the DB and regenerate both audio clips.")
    sys.exit(0)

backup_dir = os.path.join(HERE, f"before-{datetime.datetime.now():%H%M%S}")
os.makedirs(backup_dir)
shutil.copy2(DB, os.path.join(backup_dir, "hok_lesson_data.db"))
old_wav = os.path.join(AUDIO_DIR, f"{OLD}.wav")
if os.path.exists(old_wav):
    shutil.copy2(old_wav, backup_dir)
print(f"\nBackup: {backup_dir}")

print("Loading TTS model...")
sys.path.insert(0, BACKEND_DIR)
from models.hok_tts import HokTTS  # noqa: E402
tts = HokTTS()
try:
    tts.generate_tts(OLD, args.vendor_poj)
    tts.generate_tts(NEW, args.bless_poj)
except Exception as e:
    shutil.copy2(os.path.join(backup_dir, f"{OLD}.wav"), old_wav)
    sys.exit(f"TTS failed, DB not changed and old audio restored: {type(e).__name__}: {e}")

with con:
    con.execute(
        "UPDATE dialogues SET dialogue = ?, translation_HAN = ?, translation_POJ = ?, "
        "audio_clip = ?, speaker_type = 'NPC' WHERE node_id = ?",
        (args.vendor_text, args.vendor_han, args.vendor_poj, f"audio-clips/{OLD}.wav", OLD))
    con.execute("INSERT INTO dialogue_nodes (node_id, parent_node_id, npc_id) VALUES (?, ?, ?)",
                (NEW, OLD, node[0]))
    con.execute(
        "INSERT INTO dialogues (node_id, dialogue_id, dialogue, translation_HAN, translation_POJ, "
        "audio_clip, npc_id, speaker_type) VALUES (?, ?, ?, ?, ?, ?, ?, 'PLAYER')",
        (NEW, NEW_DIALOGUE_ID, args.bless_text, args.bless_han, args.bless_poj,
         f"audio-clips/{NEW}.wav", old[3]))
    con.execute("UPDATE words SET dialogue_id = ? WHERE word_id = ?", (NEW_DIALOGUE_ID, WORD_ID))

print("Done. Audio:")
print(f"  {old_wav}")
print(f"  {os.path.join(AUDIO_DIR, NEW + '.wav')}")
