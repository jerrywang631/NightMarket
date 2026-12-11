"""
Write fixes.csv (from build_fixes.py) into the lesson DB and voice every line
whose POJ changed.

- A line (dialogues) gets its HAN and POJ, and new TTS audio at
  audio-clips/<node_id>.wav when the POJ changed.
- An option (option_translations) gets its HAN and POJ. If the line it shares a
  recording with (its echo line, or the line whose file it plays now) gets the
  same POJ, the option plays that line's new file; otherwise it gets its own
  audio-clips/<option_id>.wav.
- Stops without changing anything if the DB no longer holds the "now" text
  fixes.csv was built from.

Preview:  .venv\\Scripts\\python.exe research/regeneration/2026-12-10-reviewer-fixes/apply_reviewer_fixes.py
Apply:    .venv\\Scripts\\python.exe research/regeneration/2026-12-10-reviewer-fixes/apply_reviewer_fixes.py --apply

On --apply the DB is copied to hok_lesson_data.before-<time>.db and every audio
file about to be overwritten to audio-before/ in this folder, unless a
previous run already saved an older copy there.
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
AUDIO_DIR = os.path.join(BACKEND_DIR, "audio-clips")
DB = os.path.join(BACKEND_DIR, "database", "hok_lesson_data.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def stem(path):
    return os.path.splitext(os.path.basename((path or "").replace("\\", "/")))[0]


def plan(con):
    with open(os.path.join(HERE, "fixes.csv"), encoding="utf-8-sig") as f:
        fixes = list(csv.DictReader(f))
    lines = {f["id"]: f for f in fixes if f["kind"] == "node"}
    steps, drift = [], []
    for f in fixes:
        if f["kind"] == "node":
            row = con.execute("SELECT translation_HAN, translation_POJ, audio_clip FROM dialogues "
                              "WHERE node_id = ?", (f["id"],)).fetchone()
        else:
            row = con.execute("SELECT t.translation_HAN, t.translation_POJ, t.audio_clip, o.next_node_id "
                              "FROM options o LEFT JOIN option_translations t ON t.option_id = o.option_id "
                              "WHERE o.option_id = ?", (f["id"],)).fetchone()
        if not row or ((row[0] or ""), (row[1] or "")) != (f["HAN now"], f["POJ now"]):
            drift.append(f["id"])
            continue
        new_voice = f["POJ new"] != f["POJ now"]
        audio, tts = row[2] or "", None
        if f["kind"] == "node" and new_voice:
            audio, tts = f"audio-clips/{f['id']}.wav", f["id"]
        elif f["kind"] == "option" and new_voice:
            shared = [n for n in (row[3], stem(row[2]))
                      if n in lines and lines[n]["POJ new"] == f["POJ new"]]
            if shared:
                audio = f"audio-clips/{shared[0]}.wav"
            else:
                audio, tts = f"audio-clips/{f['id']}.wav", f["id"]
        steps.append(dict(kind=f["kind"], id=f["id"], row=f["sheet row"], han=f["HAN new"],
                          poj=f["POJ new"], audio=audio, tts=tts))
    if drift:
        sys.exit(f"The DB changed since fixes.csv was built ({drift}); rerun build_fixes.py. Nothing changed.")
    return steps


def write(con, steps):
    with con:
        for s in steps:
            if s["kind"] == "node":
                con.execute("UPDATE dialogues SET translation_HAN = ?, translation_POJ = ?, audio_clip = ? "
                            "WHERE node_id = ?", (s["han"], s["poj"], s["audio"], s["id"]))
            else:
                con.execute("INSERT INTO option_translations (option_id, translation_HAN, translation_POJ, "
                            "audio_clip) VALUES (?, ?, ?, ?) ON CONFLICT(option_id) DO UPDATE SET "
                            "translation_HAN = excluded.translation_HAN, "
                            "translation_POJ = excluded.translation_POJ, audio_clip = excluded.audio_clip",
                            (s["id"], s["han"], s["poj"], s["audio"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()

    con = sqlite3.connect(DB)
    steps = plan(con)
    voiced = [s for s in steps if s["tts"]]
    shared = [s for s in steps if s["kind"] == "option" and not s["tts"] and s["audio"]]
    print(f"{len(steps)} rows to write: {sum(s['kind'] == 'node' for s in steps)} lines, "
          f"{sum(s['kind'] == 'option' for s in steps)} options")
    print(f"{len(voiced)} new recordings; {len(shared)} options play their line's recording")
    for s in steps:
        if s["kind"] == "option":
            print(f"  {s['id']:18} -> {s['audio'] or '(no audio)'}{'  (new TTS)' if s['tts'] else ''}")
    if not args.apply:
        print("\nPreview only. Run with --apply to write.")
        sys.exit(0)

    stamp = datetime.datetime.now().strftime("%H%M%S")
    backup = os.path.join(HERE, f"hok_lesson_data.before-{stamp}.db")
    shutil.copy2(DB, backup)
    old_audio = os.path.join(HERE, "audio-before")
    os.makedirs(old_audio, exist_ok=True)
    for s in voiced:
        src = os.path.join(AUDIO_DIR, f"{s['tts']}.wav")
        dst = os.path.join(old_audio, f"{s['tts']}.wav")
        if os.path.exists(src) and not os.path.exists(dst):  # keep the oldest copy
            shutil.copy2(src, dst)

    sys.path.insert(0, BACKEND_DIR)
    from models.hok_tts import HokTTS  # noqa: E402
    tts = HokTTS()
    for i, s in enumerate(voiced, 1):
        print(f"[{i}/{len(voiced)}]", end=" ")
        tts.generate_tts(s["tts"], s["poj"])

    write(con, steps)
    con.close()
    print(f"\nWrote {len(steps)} rows and {len(voiced)} recordings. "
          f"DB backup: {backup}; old audio: {old_audio}")
