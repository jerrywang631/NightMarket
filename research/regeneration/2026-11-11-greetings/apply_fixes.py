"""
Re-apply the 2026-11-11 greeting fixes to hok_lesson_data.db after pulling the
teammate's DB (git can't merge the binary file, so the edits are redone as SQL).

Each field is only changed if it still holds the old value; a field that already
holds the new value is reported and left alone. Anything else stops the script.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-11-greetings/apply_fixes.py [--l3v2-han 你欲食啥物？]
"""

import argparse
import os
import sqlite3
import sys

REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DB = os.path.join(REPO_DIR, "backend", "database", "hok_lesson_data.db")

parser = argparse.ArgumentParser()
parser.add_argument("--l3v2-han", help="new HAN for n_l3_v2_greet (left alone if omitted)")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# (node_id, column, old value, new value)
FIXES = [
    ("n_l0_v1_greet", "translation_HAN", "好。", "你好。"),
    ("n_l0_v1_greet", "translation_POJ", "Hó.", "Lí hó."),
    ("n_l2_v1_greet", "dialogue", "Hello! Test", "Hello!"),
]
if args.l3v2_han:
    FIXES.append(("n_l3_v2_greet", "translation_HAN", "老板好！", args.l3v2_han))

con = sqlite3.connect(DB)
for node_id, col, old, new in FIXES:
    row = con.execute(f"SELECT {col} FROM dialogues WHERE node_id = ?", (node_id,)).fetchone()
    if row is None:
        sys.exit(f"{node_id} not found; nothing written.")
    if row[0] == new:
        print(f"already done  {node_id}.{col} = {new!r}")
    elif row[0] == old:
        print(f"will change   {node_id}.{col}: {old!r} -> {new!r}")
    else:
        sys.exit(f"{node_id}.{col} is {row[0]!r}, expected {old!r}; nothing written.")

for node_id, col, old, new in FIXES:
    con.execute(f"UPDATE dialogues SET {col} = ? WHERE node_id = ? AND {col} = ?", (new, node_id, old))
con.commit()

print("\nNow:")
for node_id in sorted({f[0] for f in FIXES}):
    print(con.execute("SELECT node_id, dialogue, translation_HAN, translation_POJ FROM dialogues "
                      "WHERE node_id = ?", (node_id,)).fetchone())
