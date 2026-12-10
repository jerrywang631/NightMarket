"""
Second round of key word fixes, decided with the user on 2026-11-13:
  - 老板好 on two lines that now say 你好 -> the key word becomes 你好
  - three lines whose English dropped half the Chinese get it back, then bind
  - 请问 (no such meaning in its line) and 过敏 (always swallowed by 我对牛肉过敏) are removed

    .venv\\Scripts\\python.exe research/regeneration/2026-11-12-keywords/fix_keywords_round2.py           # preview
    .venv\\Scripts\\python.exe research/regeneration/2026-11-12-keywords/fix_keywords_round2.py --apply
"""

import argparse
import datetime
import os
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DB = os.path.join(REPO_DIR, "backend", "database", "hok_lesson_data.db")

# node_id: (old English, new English). HAN / POJ / audio already say the missing half.
SENTENCES = {
    "n_l2_v4_order": ("I will take one.", "No worries, I will take one."),
    "n_l2_v4_reject": ("This is already the best price.", "Sorry, I cannot. This is already the best price."),
    "n_l3_v3_decline": ("It sounds delicious but I am too full.",
                        "It sounds delicious but I am too full. No thank you."),
}
# word_id: (word, translation, context or None to keep)
WORDS = {
    "w_l0_006": ("你好", "Hi (lí hó)", "The everyday greeting, used with anyone, vendors included"),
    "w_l1_001": ("你好", "Hello (lí hó)", "The everyday greeting; vendors use it to greet customers too"),
    "w_l2_014": ("没关系", "No worries (bô-kuan-hē)", None),
    "w_l2_013": ("不行", "I cannot (put-hâng)", None),
    "w_l3_002": ("不用了，谢谢", "No thank you (put-iong-ah, tsia-tsia)", None),
}
DELETE = {"w_l0_004": "请问", "w_l3_007": "过敏"}

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

con = sqlite3.connect(DB)
for node, (old, new) in SENTENCES.items():
    now = con.execute("SELECT dialogue FROM dialogues WHERE node_id = ?", (node,)).fetchone()
    if not now or now[0] not in (old, new):
        sys.exit(f"{node} is {now!r}, expected {old!r}; nothing changed.")
    print(f"sentence {node:18} {old!r} -> {new!r}")

english_after = {n: new for n, (_, new) in SENTENCES.items()}
for word_id, (word, translation, context) in WORDS.items():
    row = con.execute("SELECT w.word, w.translation, d.node_id, d.dialogue FROM words w JOIN dialogues d "
                      "ON d.dialogue_id = w.dialogue_id WHERE w.word_id = ?", (word_id,)).fetchone()
    if not row:
        sys.exit(f"{word_id} not found; nothing changed.")
    sentence = english_after.get(row[2], row[3])
    target = translation.split("(")[0].strip()
    if target.lower() not in sentence.lower():
        sys.exit(f"{word_id}: {target!r} not in {sentence!r}; nothing changed.")
    print(f"word     {word_id:9} {row[0]} {row[1]!r} -> {word} {translation!r}   [{sentence}]")
for word_id, word in DELETE.items():
    row = con.execute("SELECT word FROM words WHERE word_id = ?", (word_id,)).fetchone()
    if not row or row[0] != word:
        sys.exit(f"{word_id} is {row!r}, expected {word}; nothing changed.")
    print(f"delete   {word_id:9} {word}")

if not args.apply:
    print("\nPreview only. Add --apply.")
    sys.exit(0)

backup = os.path.join(HERE, f"hok_lesson_data.before-{datetime.datetime.now():%H%M%S}.db")
shutil.copy2(DB, backup)
with con:
    for node, (_, new) in SENTENCES.items():
        con.execute("UPDATE dialogues SET dialogue = ? WHERE node_id = ?", (new, node))
    for word_id, (word, translation, context) in WORDS.items():
        con.execute("UPDATE words SET word = ?, translation = ? WHERE word_id = ?", (word, translation, word_id))
        if context:
            con.execute("UPDATE words SET context = ? WHERE word_id = ?", (context, word_id))
    for word_id in DELETE:
        con.execute("DELETE FROM words WHERE word_id = ?", (word_id,))
print(f"\nBackup: {backup}")
