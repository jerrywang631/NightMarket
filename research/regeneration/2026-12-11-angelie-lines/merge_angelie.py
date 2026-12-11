"""
Put Angelie's two DB commits (6b34857, 8510b1c) on top of the reviewer fixes.

The reviewer fixes (2026-12-10-reviewer-fixes) were never committed, so pulling
her commits meant setting them aside: hok_lesson_data.before-pull.db in this
folder is the DB as it stood with them. This script copies it, then makes every
row change her commits made (397996e -> 8510b1c): rows she removed or changed
must be found exactly as she found them, or nothing is written.

Her Mochi lines (n_v007_*) are copies of the Tube Rice Pudding lines from before
the reviewer fixes and play the same files (audio-clips/n_l2_v4_*.wav), which
the fixes re-recorded. Each copy takes the HAN and POJ of the line whose file it
plays, so text and recording match again.

    .venv\\Scripts\\python.exe research/regeneration/2026-12-11-angelie-lines/merge_angelie.py
"""

import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DB = os.path.join(REPO_DIR, "backend", "database", "hok_lesson_data.db")
WORK = os.path.join(HERE, "hok_lesson_data.before-pull.db")
BASE, THEIRS = "397996e", "8510b1c"
GIT_DB = "backend/database/hok_lesson_data.db"
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def git_db(rev, folder):
    path = os.path.join(folder, f"{rev}.db")
    with open(path, "wb") as f:
        f.write(subprocess.run(["git", "-C", REPO_DIR, "show", f"{rev}:{GIT_DB}"],
                               capture_output=True, check=True).stdout)
    return path


def rows(con, table):
    return con.execute(f"SELECT * FROM {table}").fetchall()


def stem(path):
    return os.path.splitext(os.path.basename(path or ""))[0]


def main():
    tmp = tempfile.mkdtemp()
    base = sqlite3.connect(git_db(BASE, tmp))
    theirs = sqlite3.connect(git_db(THEIRS, tmp))
    out_path = os.path.join(tmp, "merged.db")
    shutil.copy2(WORK, out_path)
    out = sqlite3.connect(out_path)

    tables = [r[0] for r in base.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table in tables:
        cols = [r[1] for r in base.execute(f"PRAGMA table_info({table})")]
        before, after = set(rows(base, table)), set(rows(theirs, table))
        gone, new = before - after, after - before
        if not gone and not new:
            continue
        where = " AND ".join(f'"{c}" IS ?' for c in cols)
        for r in sorted(gone, key=str):
            found = out.execute(f"SELECT rowid FROM {table} WHERE {where} LIMIT 1", r).fetchone()
            if not found:
                sys.exit(f"{table}: {r} was changed on this side too. Nothing written.")
            out.execute(f"DELETE FROM {table} WHERE rowid = ?", found)
        marks = ", ".join("?" for _ in cols)
        out.executemany(f"INSERT INTO {table} VALUES ({marks})", sorted(new, key=str))
        print(f"{table}: -{len(gone)} +{len(new)}")

    print("\nMochi lines take the text of the line whose recording they play:")
    for node, han, poj, audio in out.execute(
            "SELECT node_id, translation_HAN, translation_POJ, audio_clip FROM dialogues "
            "WHERE npc_id = 'npc_007' ORDER BY node_id").fetchall():
        src = out.execute("SELECT translation_HAN, translation_POJ FROM dialogues WHERE node_id = ?",
                          (stem(audio),)).fetchone()
        if not src or src == (han, poj):
            continue
        out.execute("UPDATE dialogues SET translation_HAN = ?, translation_POJ = ? WHERE node_id = ?",
                    (src[0], src[1], node))
        print(f"  {node:16} {han} / {poj}\n  {'':16} -> {src[0]} / {src[1]}  ({stem(audio)})")

    out.commit()
    out.close()
    shutil.copy2(out_path, DB)
    print(f"\nWrote {DB}")


if __name__ == "__main__":
    main()
