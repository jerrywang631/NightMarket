"""
Point each key word's English at the words its sentence actually uses, so Unity
can underline it (WordHoverHandler looks for the English before "(" in the
sentence). The reading in parentheses is kept; the tooltip shows the Chinese
word, that reading and the context, not this English.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-12-keywords/rebind_keywords.py           # preview
    .venv\\Scripts\\python.exe research/regeneration/2026-11-12-keywords/rebind_keywords.py --apply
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

# word_id -> English as the sentence says it
REBIND = {
    "w_l0_005": "Where did you buy",          # 在哪里买     Where did you buy it?
    "w_l0_011": "How many would you like",    # 你要几个     How many would you like?
    "w_l0_012": "Enjoy",                      # 请慢用       Here you go! Enjoy!
    "w_l0_008": "try one",                    # 试吃         Would you like to try one?
    "w_l2_003": "I will take two",            # 来两个吧     I will take two then, thank you.
    "w_l2_006": "30% discount",               # 打七折       ...there is a 30% discount!
    "w_l2_007": "a box",                      # 一盒         ...buy a box of six...
    "w_l2_010": "have a deal",                # 做活动       We have a deal today!
    "w_l2_012": "Can it be a little cheaper?",  # 可以便宜点吗
    "w_l3_013": "original sauce",             # 原味照烧酱
    "w_l3_005": "steam it first, then fry it",  # 先蒸过再炸
    "w_l3_006": "Does this contain",          # 这个里面有...吗
    "w_l4_009": "What ice level",             # 几分冰
    "w_l4_002": "Large",                      # 大杯
    "w_l4_003": "What sugar level",           # 几分糖
    "w_l4_014": "Which topping",              # 加什么料
    "w_l4_018": "add more",                   # 多放一点
    "w_l4_019": "less",                       # 少放点       Taro please and less syrup.
}

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

con = sqlite3.connect(DB)
changes = []
for word_id, english in REBIND.items():
    row = con.execute("SELECT w.word, w.translation, d.dialogue, d.node_id FROM words w "
                      "JOIN dialogues d ON d.dialogue_id = w.dialogue_id WHERE w.word_id = ?",
                      (word_id,)).fetchone()
    if not row:
        sys.exit(f"{word_id} not found; nothing changed.")
    word, old, sentence, node = row
    if english.lower() not in sentence.lower():
        sys.exit(f"{word_id}: {english!r} is not in {sentence!r}; nothing changed.")
    reading = old[old.index("("):] if "(" in old else ""
    new = f"{english} {reading}".strip()
    changes.append((word_id, new))
    print(f"{node:22} {word:8} {old!r:40} -> {new!r}\n{'':31}{sentence}")

if not args.apply:
    print("\nPreview only. Add --apply.")
    sys.exit(0)

backup = os.path.join(HERE, f"hok_lesson_data.before-{datetime.datetime.now():%H%M%S}.db")
shutil.copy2(DB, backup)
with con:
    con.executemany("UPDATE words SET translation = ? WHERE word_id = ?", [(n, w) for w, n in changes])
print(f"\nBackup: {backup}\n{len(changes)} key words rebound.")
