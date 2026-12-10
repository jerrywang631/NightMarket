"""
Where does each lesson line's current Hokkien come from?

For every lesson dialogue line and dialogue-option translation in the current
hok_lesson_data.db, line up:
  Chinese as stored (HAN column)  ->  Traditional Chinese fed to the translator
  ->  the translator's POJ  ->  the POJ in the DB now
and say which run produced it, or that it was written directly (by hand or copied).

Sources:
  2026-10-25-traditional  full re-translation (log.csv + the DB backed up before it)
  2026-11-04-respace      script added spaces to POJ (no translation)
  2026-11-11-greetings    greetings and prices re-translated (log.csv)
  2026-11-12-branch-merge option translations copied from answer lines
  2026-11-13-l2v3-tree    l2_v3 re-translated (translations.json; model_poj = hand-edited)
  2026-11-12-keywords     English sentences completed by hand (round 2)

    .venv\\Scripts\\python.exe research/regeneration/2026-11-14-translation-audit/audit.py
Writes translation_audit.csv next to this script.
"""

import csv
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REGEN = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(os.path.dirname(REGEN))
sys.path.insert(0, os.path.join(REPO_DIR, "backend"))
from models.zh_convert import to_traditional  # noqa: E402

DB = os.path.join(REPO_DIR, "backend", "database", "hok_lesson_data.db")
BEFORE_1025 = os.path.join(REGEN, "2026-10-25-traditional", "hok_lesson_data.before-171503.db")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


log_1025 = {r["node_id"]: r for r in read_csv(os.path.join(REGEN, "2026-10-25-traditional", "log.csv"))
            if r["status"] == "ok"}
respace = {r["node_id"]: r for r in read_csv(os.path.join(REGEN, "2026-11-04-respace", "log.csv"))
           if r["status"] == "ok"}
log_1111 = {r["node_id"]: r for r in read_csv(os.path.join(REGEN, "2026-11-11-greetings", "log.csv"))
            if r["status"] == "ok"}
with open(os.path.join(REGEN, "2026-11-13-l2v3-tree", "translations.json"), encoding="utf-8") as f:
    tr_1113 = json.load(f)

# English sentences completed by hand on 2026-11-13 (fix_keywords_round2.py)
ENGLISH_1113 = {"n_l2_v4_order", "n_l2_v4_reject", "n_l3_v3_decline"}
# Option translations copied from answer lines on 2026-11-12 (merge_branches.py)
sys.path.insert(0, os.path.join(REGEN, "2026-11-12-branch-merge"))
MERGE_PLAN = {}
with open(os.path.join(REGEN, "2026-11-12-branch-merge", "merge_branches.py"), encoding="utf-8") as f:
    src = f.read()
exec(src[src.index("PLAN = {"):src.index("NO_COPY_REASON")], {}, MERGE_PLAN)
COPIED_FROM = {oid: plan[2] for oid, plan in MERGE_PLAN["PLAN"].items() if plan[2]}

con = sqlite3.connect(DB)
old = sqlite3.connect(BEFORE_1025)
old_rows = {r[0]: r[1:] for r in old.execute(
    "SELECT node_id, dialogue, translation_HAN, translation_POJ FROM dialogues")}
vendor_of = {r[0]: r[1] for r in con.execute("SELECT npc_id, vendor_name FROM vendors")}

rows = []
for node, english, han, poj, npc, speaker in con.execute(
        "SELECT node_id, dialogue, translation_HAN, translation_POJ, npc_id, speaker_type FROM dialogues "
        "WHERE node_id LIKE 'n_l%' ORDER BY node_id"):
    before = old_rows.get(node)
    notes = []
    if node in tr_1113:
        t = tr_1113[node]
        trad, model = to_traditional(t["han"]), t.get("model_poj") or t["poj"]
        if t.get("model_poj"):
            source = "2026-11-13 我手改（模型结果不对）"
        else:
            source = "2026-11-13 模型重译"
    elif node in log_1111:
        trad, model = log_1111[node]["source_text"], log_1111[node]["new_poj"]
        source = "2026-11-11 模型重译"
    elif node in log_1025:
        trad, model = log_1025[node]["source_text"], log_1025[node]["new_poj"]
        source = "2026-10-25 模型重译"
        if node in respace and poj == respace[node]["new_poj"]:
            source = "2026-10-25 模型重译 + 11-04 脚本补空格"
    else:
        trad, model, source = to_traditional(han or ""), "", "不在任何翻译记录里"

    if model and poj != model and "手改" not in source and "补空格" not in source:
        source += "；但现在的 POJ 和记录不一样（被别处改过）"
    if before is None:
        notes.append("10-25 之后新加的句子")
    else:
        if english != before[0]:
            notes.append(f"英文改过，原来是：{before[0]}")
        if han != before[1]:
            notes.append(f"中文改过，原来是：{before[1]}")
    if node in ENGLISH_1113:
        notes.append("2026-11-13 我补全了英文")
    rows.append({
        "类型": "对话", "ID": node, "摊位": vendor_of.get(npc, npc), "说话人": speaker or "",
        "英文": english, "中文（数据库原样）": han or "", "繁体（送进翻译器的）": trad,
        "模型输出 POJ": model, "现在的 POJ": poj or "",
        "现在的 POJ 来源": source, "备注": "；".join(notes),
    })

for oid, node, text, han, poj, audio in con.execute(
        "SELECT o.option_id, o.node_id, o.option_TEXT, t.translation_HAN, t.translation_POJ, t.audio_clip "
        "FROM options o JOIN option_translations t ON t.option_id = o.option_id "
        "WHERE o.node_id LIKE 'n_l%' AND coalesce(t.translation_POJ, '') <> '' ORDER BY o.node_id"):
    if oid in tr_1113:
        t = tr_1113[oid]
        trad, model = to_traditional(t["han"]), t.get("model_poj") or t["poj"]
        source = "2026-11-13 我手改（模型结果不对）" if t.get("model_poj") else "2026-11-13 模型重译"
    elif oid in COPIED_FROM:
        trad, model = "", ""
        source = f"2026-11-12 我从复述句 {COPIED_FROM[oid]} 直接复制"
    elif oid == "o_l2_v3_001":
        trad, model, source = "", "", "2026-11-13 我从复述句 n_l2_v3_try 直接复制"
    else:
        trad, model, source = "", "", "Unity 游戏里自动翻译生成的（没有记录）"
    rows.append({
        "类型": "选项", "ID": oid, "摊位": node, "说话人": "PLAYER",
        "英文": text, "中文（数据库原样）": han or "", "繁体（送进翻译器的）": trad,
        "模型输出 POJ": model, "现在的 POJ": poj, "现在的 POJ 来源": source, "备注": "",
    })

out = os.path.join(HERE, "translation_audit.csv")
with open(out, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)

from collections import Counter  # noqa: E402
print(f"{len(rows)} rows -> {out}\n")
for k, n in Counter(r["现在的 POJ 来源"] for r in rows).most_common():
    print(f"  {n:4}  {k}")
print("\n英文或中文改过的：", sum(1 for r in rows if "改过" in r["备注"]))
