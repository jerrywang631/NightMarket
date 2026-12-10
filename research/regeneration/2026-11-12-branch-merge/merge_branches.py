"""
Make every answer in a multiple-choice step lead on, not just the first one.

A node has one parent, so only one answer node could lead to the next question;
the other answers ended the conversation. Instead of new columns or copying the
tree per combination, each option now jumps straight to the next question, and
the player's line (HAN / POJ / audio of the old answer node) moves onto the
option itself, where Unity shows the POJ under the button and plays it on click.

The old answer nodes stay in the DB, unreached. Nothing is deleted.

Preview:  .venv\\Scripts\\python.exe research/regeneration/2026-11-12-branch-merge/merge_branches.py
Apply:    .venv\\Scripts\\python.exe research/regeneration/2026-11-12-branch-merge/merge_branches.py --apply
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

# option_id: (move to node or None, next node, copy player line from node or None, new option text or None)
# A None in the third slot is listed in the preview with the reason.
PLAN = {
    # ── l4_v1 Bubble Tea: size -> sugar -> ice -> topping -> complete ──
    "o_l4_v1_001": (None, "n_l4_v1_sugar_ask", "n_l4_v1_large", "Large please! / 大杯！"),
    "o_l4_v1_002": (None, "n_l4_v1_sugar_ask", "n_l4_v1_medium", "Medium please! / 中杯！"),
    "o_l4_v1_003": (None, "n_l4_v1_sugar_ask", "n_l4_v1_small", "Small please! / 小杯！"),
    "o_l4_v1_004": ("n_l4_v1_sugar_ask", "n_l4_v1_ice_ask", "n_l4_v1_no_sugar", None),
    "o_l4_v1_005": ("n_l4_v1_sugar_ask", "n_l4_v1_ice_ask", "n_l4_v1_30_sugar", None),
    "o_l4_v1_006": ("n_l4_v1_sugar_ask", "n_l4_v1_ice_ask", "n_l4_v1_50_sugar", None),
    "o_l4_v1_007": ("n_l4_v1_sugar_ask", "n_l4_v1_ice_ask", "n_l4_v1_70_sugar", None),
    "o_l4_v1_008": ("n_l4_v1_sugar_ask", "n_l4_v1_ice_ask", "n_l4_v1_100_sugar", None),
    "o_l4_v1_009": ("n_l4_v1_ice_ask", "n_l4_v1_topping_ask", "n_l4_v1_no_ice", None),
    "o_l4_v1_010": ("n_l4_v1_ice_ask", "n_l4_v1_topping_ask", "n_l4_v1_less_ice", None),
    "o_l4_v1_011": ("n_l4_v1_ice_ask", "n_l4_v1_topping_ask", "n_l4_v1_normal_ice", None),
    "o_l4_v1_012": ("n_l4_v1_ice_ask", "n_l4_v1_topping_ask", "n_l4_v1_extra_ice", None),
    "o_l4_v1_013": ("n_l4_v1_topping_ask", "n_l4_v1_complete", "n_l4_v1_pearl", None),
    "o_l4_v1_014": ("n_l4_v1_topping_ask", "n_l4_v1_complete", "n_l4_v1_coconut", None),
    "o_l4_v1_015": ("n_l4_v1_topping_ask", "n_l4_v1_complete", "n_l4_v1_red_bean", None),
    "o_l4_v1_016": ("n_l4_v1_topping_ask", "n_l4_v1_complete", "n_l4_v1_no_topping", None),
    # ── l3_v1 Oyster Omelette: sauce -> complete ──
    "o_l3_v1_002": (None, "n_l3_v1_complete", "n_l3_v1_original", None),
    "o_l3_v1_003": (None, "n_l3_v1_complete", "n_l3_v1_wasabi", None),
    "o_l3_v1_004": (None, "n_l3_v1_complete", "n_l3_v1_thai_chili", None),
    # ── l4_v2 Tofu Pudding: topping -> syrup -> complete ──
    "o_l4_v2_001": (None, "n_l4_v2_adjust_ask", "n_l4_v1_red_bean", None),  # 加红豆 from bubble tea
    "o_l4_v2_002": (None, "n_l4_v2_adjust_ask", None, None),
    "o_l4_v2_003": (None, "n_l4_v2_adjust_ask", "n_l4_v2_peanut", None),
    "o_l4_v2_004": (None, "n_l4_v2_adjust_ask", "n_l4_v2_grass_jelly", None),
    "o_l4_v2_005": (None, "n_l4_v2_complete", "n_l4_v2_more_syrup", None),
    "o_l4_v2_006": (None, "n_l4_v2_complete", None, None),
    "o_l4_v2_007": (None, "n_l4_v2_complete", "n_l4_v2_fine", "It is fine as is, thank you! / 这样就好了，谢谢！"),
    # ── l4_v3 Shaved Ice: topping -> syrup -> complete ──
    "o_l4_v3_001": (None, "n_l4_v3_syrup_ask", "n_l4_v3_taro_ball", None),
    "o_l4_v3_002": (None, "n_l4_v3_syrup_ask", "n_l4_v3_red_bean", None),
    "o_l4_v3_003": (None, "n_l4_v3_syrup_ask", "n_l4_v3_mung_bean", None),
    "o_l4_v3_004": (None, "n_l4_v3_complete", None, None),
    "o_l4_v3_005": (None, "n_l4_v3_complete", "n_l4_v3_half_sugar", None),
    "o_l4_v3_006": (None, "n_l4_v3_complete", "n_l4_v3_full_sugar", None),
}
NO_COPY_REASON = {
    "o_l4_v2_002": "n_l4_v2_taro also says 'and less syrup'; 加芋头 alone has no audio yet",
    "o_l4_v2_006": "n_l4_v2_less_syrup is mistranslated (足濟的請你著愛來食喔)",
    "o_l4_v3_004": "n_l4_v3_no_sugar is mistranslated (Mài kā góa phòng-siau)",
}

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

con = sqlite3.connect(DB)


def node_exists(node_id):
    return con.execute("SELECT 1 FROM dialogues WHERE node_id = ?", (node_id,)).fetchone()


changes = []
for option_id, (move_to, next_node, copy_from, new_text) in PLAN.items():
    row = con.execute("SELECT node_id, option_TEXT, next_node_id FROM options WHERE option_id = ?",
                      (option_id,)).fetchone()
    if not row:
        sys.exit(f"{option_id} not found; nothing changed.")
    for n in filter(None, (move_to, next_node, copy_from)):
        if not node_exists(n):
            sys.exit(f"{option_id}: node {n} not found; nothing changed.")
    line = None
    if copy_from:
        line = con.execute("SELECT translation_HAN, translation_POJ, audio_clip FROM dialogues "
                           "WHERE node_id = ?", (copy_from,)).fetchone()
    changes.append((option_id, row, move_to or row[0], next_node, new_text or row[1], copy_from, line))

current_vendor = None
for option_id, (node, text, nxt), new_node, new_next, new_text, copy_from, line in changes:
    vendor = option_id[2:7]
    if vendor != current_vendor:
        print(f"\n== {vendor}")
        current_vendor = vendor
    print(f"  {option_id}  {new_text}")
    if new_node != node:
        print(f"      on node   {node} -> {new_node}")
    print(f"      goes to   {nxt} -> {new_next}")
    if new_text != text:
        print(f"      text      {text!r} -> {new_text!r}")
    if line:
        print(f"      Hokkien   {line[0]}  {line[1]}  ({line[2]}, from {copy_from})")
    else:
        print(f"      Hokkien   (none) {NO_COPY_REASON.get(option_id, '')}")

if not args.apply:
    print("\nPreview only. Add --apply to write the DB.")
    sys.exit(0)

backup = os.path.join(HERE, f"hok_lesson_data.before-{datetime.datetime.now():%H%M%S}.db")
shutil.copy2(DB, backup)
with con:
    for option_id, _, new_node, new_next, new_text, _, line in changes:
        con.execute("UPDATE options SET node_id = ?, next_node_id = ?, option_TEXT = ? WHERE option_id = ?",
                    (new_node, new_next, new_text, option_id))
        if line:
            con.execute("DELETE FROM option_translations WHERE option_id = ?", (option_id,))
            con.execute("INSERT INTO option_translations (option_id, translation_HAN, translation_POJ, "
                        "audio_clip) VALUES (?, ?, ?, ?)", (option_id, *line))
print(f"\nBackup: {backup}\n{len(changes)} options updated.")
