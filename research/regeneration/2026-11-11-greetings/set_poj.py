"""
Set a hand-picked POJ on every lesson line whose HAN and POJ match, and
regenerate their audio with TTS. Used to turn 老板好！ / Thâu-ke hó! into
老板好！ / Lāu-pán hó! (the reading the level_1 quiz uses). The translator
always reads 老板 as thâu-ke, so this skips it and only runs TTS.

Preview (no changes):
    .venv\\Scripts\\python.exe research/regeneration/2026-11-11-greetings/set_poj.py
Apply:
    .venv\\Scripts\\python.exe research/regeneration/2026-11-11-greetings/set_poj.py --apply

The DB and the old wavs are backed up to <out>/laupan-before/ first.
"""

import argparse
import csv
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

parser = argparse.ArgumentParser()
parser.add_argument("--han", default="老板好！")
parser.add_argument("--old-poj", default="Thâu-ke hó!")
parser.add_argument("--new-poj", default="Lāu-pán hó!")
parser.add_argument("--skip", nargs="*", default=[], metavar="NODE_ID", help="lines to leave alone")
parser.add_argument("--out", default=HERE)
parser.add_argument("--apply", action="store_true", help="write the DB and audio (default: preview)")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

con = sqlite3.connect(DB)
rows = con.execute(
    "SELECT node_id, dialogue FROM dialogues "
    "WHERE node_id LIKE 'n_l%' AND translation_HAN = ? AND translation_POJ = ? ORDER BY node_id",
    (args.han, args.old_poj),
).fetchall()
rows = [r for r in rows if r[0] not in set(args.skip)]

print(f"{len(rows)} lines: HAN {args.han}  POJ {args.old_poj!r} -> {args.new_poj!r}")
for node_id, english in rows:
    print(f"  {node_id:16} {english}")
if not rows:
    sys.exit("Nothing to change.")
if not args.apply:
    print("\nPreview only. Add --apply to write the DB and regenerate audio.")
    sys.exit(0)

backup_dir = os.path.join(args.out, f"laupan-before-{datetime.datetime.now():%H%M%S}")
os.makedirs(backup_dir)
shutil.copy2(DB, os.path.join(backup_dir, "hok_lesson_data.db"))
for node_id, _ in rows:
    wav = os.path.join(AUDIO_DIR, f"{node_id}.wav")
    if os.path.exists(wav):
        shutil.copy2(wav, backup_dir)
print(f"\nBackup: {backup_dir}")

print("Loading TTS model...")
sys.path.insert(0, BACKEND_DIR)
from models.hok_tts import HokTTS  # noqa: E402
tts = HokTTS()

log_path = os.path.join(args.out, "laupan-log.csv")
new_log = not os.path.exists(log_path)
with open(log_path, "a", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f)
    if new_log:
        writer.writerow(["node_id", "english", "han", "old_poj", "new_poj", "status"])
    for i, (node_id, english) in enumerate(rows, 1):
        try:
            tts.generate_tts(node_id, args.new_poj)
        except Exception as e:
            status = f"audio failed, DB not changed: {type(e).__name__}: {e}"
        else:
            con.execute(
                "UPDATE dialogues SET translation_POJ = ?, audio_clip = ? WHERE node_id = ?",
                (args.new_poj, f"audio-clips/{node_id}.wav", node_id),
            )
            con.commit()
            status = "ok"
        writer.writerow([node_id, english, args.han, args.old_poj, args.new_poj, status])
        f.flush()
        print(f"[{i}/{len(rows)}] {node_id}: {status}")

print(f"\nLog: {log_path}")
