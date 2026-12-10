"""
Every line of the Voucher Adventure mini-game in one CSV, in play order:
English, Chinese characters, POJ and the audio file each line plays.

Vendor lines come from backend/voucher_adventure/content.py (what the game shows);
the guide's line and all buttons come from hok_lesson_data.db.
The DB copies of the vendor lines are checked against content.py.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-14-translation-audit/voucher_lines.py
Writes voucher_lines.csv next to this script.
"""

import csv
import os
import sqlite3
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BACKEND = os.path.join(REPO_DIR, "backend")
sys.path.insert(0, BACKEND)
from voucher_adventure.content import BASE_OFFER_DEFINITIONS, calculate_prices  # noqa: E402

DB = os.path.join(BACKEND, "database", "hok_lesson_data.db")
AUDIO = os.path.join(BACKEND, "audio-clips")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

con = sqlite3.connect(DB)
db_line = {r[0]: r[1:] for r in con.execute(
    "SELECT node_id, dialogue, translation_HAN, translation_POJ, audio_clip FROM dialogues "
    "WHERE node_id LIKE 'n_va%'")}
db_opts = {}
for node, oid, text in con.execute(
        "SELECT node_id, option_id, option_TEXT FROM options WHERE node_id LIKE 'n_va%' ORDER BY rowid"):
    english, _, han = text.partition(" / ")
    db_opts.setdefault(node, []).append((oid, english.strip(), han.strip()))


def seconds(wav):
    path = os.path.join(AUDIO, wav)
    if not wav or not os.path.exists(path):
        return ""
    with wave.open(path) as w:
        return f"{w.getnframes() / w.getframerate():.1f}"


rows, problems = [], []


def add(vendor, step, speaker, ident, english, han, poj, wav, note=""):
    if wav and not os.path.exists(os.path.join(AUDIO, wav)):
        problems.append(f"{ident}: {wav} is missing")
        note = (note + "；" if note else "") + "音频文件不存在"
    rows.append({
        "顺序": len(rows) + 1, "摊位": vendor, "步骤": step, "说话人": speaker, "ID": ident,
        "英文": english, "汉字": han, "POJ": poj, "音频": wav, "秒数": seconds(wav), "备注": note,
    })


def add_options(vendor, step, node, note=""):
    for oid, english, han in db_opts.get(node, []):
        add(vendor, step, "PLAYER（按钮）", oid, english, han, "", "", note)


# The guide who starts the game
intro = db_line["n_va_guide_intro"]
add("Voucher Guide", "开场介绍", "NPC", "n_va_guide_intro", intro[0], intro[1], intro[2],
    os.path.basename(intro[3]))
add_options("Voucher Guide", "开场按钮", "n_va_guide_intro", "只显示英文和汉字，没有 POJ 和音频")

# Five vendors; each game picks one price variant (A/B/C) per vendor
for offer in BASE_OFFER_DEFINITIONS:
    vendor, root, offer_node = offer["vendor_name"], offer["root_node_id"], offer["offer_node_id"]
    for key, (english, han, poj) in offer["greet"].items():
        node = root if key == "A" else f"{root}_{key}"
        base, _, total = calculate_prices(offer, key)
        add(vendor, f"报价（价格 {key}）", "NPC", node, english, han, poj, f"{node}.wav",
            f"每局随机抽 A/B/C 其中一个；这一档原价 ${base / 100:g}，优惠后 ${total / 100:g}")
        if db_line.get(node, ())[:3] != (english, han, poj):
            problems.append(f"{node}: DB text differs from content.py")
    add_options(vendor, "问优惠（按钮）", root, "A/B/C 三档同一句；只显示英文和汉字，没有 POJ 和音频")
    english, han, poj = offer["offer_dialogue"]
    add(vendor, "说明优惠", "NPC", offer_node, english, han, poj, f"{offer_node}.wav",
        f"优惠：{offer['label_en']} / {offer['label_han']}；A/B/C 三档共用这句和这段音频")
    for key in offer["variants"]:
        node = offer_node if key == "A" else f"{offer_node}_{key}"
        if db_line.get(node, ())[:3] != (english, han, poj):
            problems.append(f"{node}: DB text differs from content.py")
    add_options(vendor, "确认（按钮）", offer_node, "A/B/C 三档同一句；只显示英文和汉字，没有 POJ 和音频；按下后进入算价题（题目只有英文）")

# Every n_va wav should appear above
used = {r["音频"] for r in rows if r["音频"]}
for f in sorted(os.listdir(AUDIO)):
    if f.startswith("n_va") and f not in used:
        problems.append(f"{f} is not used by any line")

out = os.path.join(HERE, "voucher_lines.csv")
with open(out, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

print(f"{len(rows)} rows, {len(used)} audio files -> {out}")
print("problems:" if problems else "no problems")
for p in problems:
    print("  " + p)
