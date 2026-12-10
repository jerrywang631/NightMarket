"""
Run the usual POJ pipeline (Simplified -> Traditional -> translator -> POJ) on
the echo lines for the 26 player answers that still skip theirs, without
touching the DB. Each distinct Chinese line is translated once.
Results go to candidates.csv next to this file, next to the POJ already in the
DB (the option's own, and the existing echo line's where there is one).

    .venv\\Scripts\\python.exe research/regeneration/2026-12-03-echo-lines-rest/translate_candidates.py
"""

import csv
import os
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BACKEND_DIR = os.path.join(REPO_DIR, "backend")
DB = os.path.join(BACKEND_DIR, "database", "hok_lesson_data.db")
sys.path.insert(0, BACKEND_DIR)
from models.zh_convert import to_traditional  # noqa: E402
from models.hok_translation import HokTranslation  # noqa: E402

# option_id -> (echo line node, English shown, Simplified Chinese)
# Existing echo lines keep their node; new ones are made by apply_echo_lines.py.
ECHO = {
    # l0_v1 Pineapple cake
    "o_l0_v1_002": ("n_l0_v1_no_thanks", "No thank you.", "不用了，谢谢。"),
    "o_l0_v1_003": ("n_l0_v1_will_try", "Okay, I will try one.", "好，我试一个。"),
    "o_l0_v1_004": ("n_l0_v1_one", "One please.", "我要一个。"),
    "o_l0_v1_005": ("n_l0_v1_two", "Two please.", "我要两个。"),
    "o_l0_v1_006": ("n_l0_v1_three", "Three please.", "我要三个。"),
    # l1 three stalls: price -> how many
    "o_l1_v1_002": ("n_l1_v1_take_one", "I'll take one.", "我要一个。"),
    "o_l1_v1_003": ("n_l1_v1_take_three", "I'll take three.", "我要三个。"),
    "o_l1_v2_002": ("n_l1_v2_take_one", "I'll take one.", "我要一个。"),
    "o_l1_v2_003": ("n_l1_v2_take_three", "I'll take three.", "我要三个。"),
    "o_l1_v3_002": ("n_l1_v3_take_one", "I'll take one.", "我要一个。"),
    "o_l1_v3_003": ("n_l1_v3_take_three", "I'll take three.", "我要三个。"),
    # l2_v3 Hsinchu meatballs
    "o_l2_v3_002": ("n_l2_v3_why_hsinchu", "That's such a moving story. Why is Hsinchu in the name?",
                    "太感人了。为什么叫新竹贡丸？"),
    "o_l2_v3_003": ("n_l2_v3_whatis", "What is this?", "这是什么？"),
    "o_l2_v3_004": ("n_l2_v3_story_ask", "Is there a story behind it?", "这背后有故事吗？"),
    "o_l2_v3_005": ("n_l2_v3_take_one", "It's delicious! I will take one.", "好好吃！我要一份。"),
    # l3_v1 Sauces
    "o_l3_v1_001": ("n_l3_v1_which_sauce", "Which sauce do you have?", "有哪些酱？"),
    "o_l3_v1_002": ("n_l3_v1_original", "Original sauce please!", "原味照烧酱！"),
    "o_l3_v1_003": ("n_l3_v1_wasabi", "Wasabi please!", "哇沙米！"),
    "o_l3_v1_004": ("n_l3_v1_thai_chili", "Thai sweet chili sauce please!", "泰式甜辣酱！"),
    # l4_v2 Tofu pudding toppings (red bean / taro lines also named the syrup; now match the option)
    "o_l4_v2_001": ("n_l4_v2_red_bean", "Red bean please!", "加红豆！"),
    "o_l4_v2_002": ("n_l4_v2_taro", "Taro please!", "加芋头！"),
    "o_l4_v2_003": ("n_l4_v2_peanut", "Peanut please.", "加花生！"),
    "o_l4_v2_004": ("n_l4_v2_grass_jelly", "Grass jelly please.", "加仙草！"),
    # l4_v3 Shaved ice syrup
    "o_l4_v3_004": ("n_l4_v3_no_sugar", "No syrup please.", "不要糖水！"),
    "o_l4_v3_005": ("n_l4_v3_half_sugar", "Half syrup please.", "半糖！"),
    "o_l4_v3_006": ("n_l4_v3_full_sugar", "Full syrup please.", "全糖！"),
}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    con = sqlite3.connect(DB)
    translator = HokTranslation()
    done = {}  # simplified -> (traditional, poj, status, seconds)
    out = os.path.join(HERE, "candidates.csv")
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["option_id", "echo_node", "new_node", "english", "simplified", "traditional",
                    "poj_new", "poj_option_now", "poj_echo_now", "status", "seconds"])
        for option_id, (node, english, simplified) in ECHO.items():
            if simplified not in done:
                trad = to_traditional(simplified)
                t = time.time()
                try:
                    poj, status = translator.translate(trad, "POJ"), "ok"
                except ValueError as e:
                    poj, status = "", f"rejected: {e}"
                done[simplified] = (trad, poj, status, f"{time.time() - t:.1f}")
            trad, poj, status, secs = done[simplified]
            opt = con.execute("SELECT translation_POJ FROM option_translations WHERE option_id = ?",
                              (option_id,)).fetchone()
            echo = con.execute("SELECT translation_POJ FROM dialogues WHERE node_id = ?", (node,)).fetchone()
            w.writerow([option_id, node, "no" if echo else "yes", english, simplified, trad, poj,
                        opt[0] if opt else "", echo[0] if echo else "", status, secs])
            f.flush()
            print(f"{option_id} {simplified} -> {trad} -> {poj} ({status})", flush=True)
    print("Wrote", out)
