"""
The translator is greedy, so the same Chinese always gives the same POJ. For the
five echo lines whose POJ is wrong in candidates.csv, try other wordings of the
Chinese through the same pipeline (Simplified -> Traditional -> POJ).
Results go to variants.csv next to this file; the DB is not touched.

    .venv\\Scripts\\python.exe research/regeneration/2026-12-03-echo-lines-rest/translate_variants.py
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

# option_id: (what is wrong now, other wordings to try)
VARIANTS = {
    "o_l3_v1_002": ("chhò͘ is vinegar, not sauce", ["照烧酱！", "原味的照烧酱！", "我要原味照烧酱！"]),
    "o_l3_v1_003": ("O͘-bah-sáng is 'obasan' (old lady)", ["芥末！", "山葵！", "我要芥末！"]),
    "o_l3_v1_004": ("tiⁿ-chhò͘ is sweet vinegar", ["甜辣酱！", "泰式辣酱！", "我要泰式甜辣酱！"]),
    "o_l4_v2_003": ("hô͘-sîn is a housefly", ["加土豆！", "加花生仁！", "我要加花生！"]),
    "o_l4_v3_004": ("phòng-siau is unrelated", ["不用糖水！", "糖水不要！", "不要加糖水！"]),
}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    translator = HokTranslation()
    out = os.path.join(HERE, "variants.csv")
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["option_id", "problem_now", "simplified", "traditional", "poj", "status", "seconds"])
        for option_id, (problem, wordings) in VARIANTS.items():
            for simplified in wordings:
                trad = to_traditional(simplified)
                t = time.time()
                try:
                    poj, status = translator.translate(trad, "POJ"), "ok"
                except ValueError as e:
                    poj, status = "", f"rejected: {e}"
                w.writerow([option_id, problem, simplified, trad, poj, status, f"{time.time() - t:.1f}"])
                f.flush()
                print(f"{option_id} {simplified} -> {trad} -> {poj} ({status})", flush=True)
    print("Wrote", out)
