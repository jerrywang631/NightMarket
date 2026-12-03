"""
Run the usual POJ pipeline (Simplified -> Traditional -> translator -> POJ) on
candidate lines for the last three key words, without touching the DB.
Results go to candidates.csv next to this file.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-26-keyword-lines/translate_candidates.py
"""

import csv
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "backend")
sys.path.insert(0, BACKEND_DIR)
from models.zh_convert import to_traditional  # noqa: E402
from models.hok_translation import HokTranslation  # noqa: E402

# (key word, node it would sit on, English shown, Simplified Chinese)
CANDIDATES = [
    ("珍珠奶茶", "n_l4_v1_complete", "Here is your bubble tea.", "好的！你的珍珠奶茶来了！"),
    ("多放一点", "n_l4_v2_more_syrup", "More syrup please.", "多放一点！"),
    ("多放一点", "n_l4_v2_more_syrup", "More syrup please.", "糖水多放一点！"),
    ("多放", "n_l4_v2_more_syrup", "More syrup please.", "多放！"),
    ("少放点", "n_l4_v2_less_syrup", "Less syrup please.", "少放点！"),
    ("少放一点", "n_l4_v2_less_syrup", "Less syrup please.", "少放一点！"),
    ("少放一点", "n_l4_v2_less_syrup", "Less syrup please.", "糖水少放一点！"),
    ("少放", "n_l4_v2_less_syrup", "Less syrup please.", "少放！"),
]

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
translator = HokTranslation()
out = os.path.join(HERE, "candidates.csv")
with open(out, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["key_word", "node_id", "english", "simplified", "traditional", "poj", "status", "seconds"])
    for key, node, english, simplified in CANDIDATES:
        trad = to_traditional(simplified)
        t = time.time()
        try:
            poj, status = translator.translate(trad, "POJ"), "ok"
        except ValueError as e:
            poj, status = "", f"rejected: {e}"
        w.writerow([key, node, english, simplified, trad, poj, status, f"{time.time() - t:.1f}"])
        f.flush()
        print(f"{simplified} -> {trad} -> {poj} ({status})", flush=True)
print("Wrote", out)
