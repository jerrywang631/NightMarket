"""
Before / after of the key word tooltip fixes, replayed on every key word.

Before: research/regeneration/2026-11-12-keywords/hok_lesson_data.before-003215.db
        + WordHoverHandler.cs as it was before commit 6476ca6be
After:  backend/database/hok_lesson_data.db (current)
        + the current WordHoverHandler.cs

For each key word: is the line it hangs on reachable in the conversation, and does its
English turn into a clickable link? Writes tooltip_before_after.json next to this script.
"""

import json
import os
import re
import sqlite3
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
REG = os.path.dirname(HERE)
BEFORE_DB = os.path.join(REG, "2026-11-12-keywords", "hok_lesson_data.before-003215.db")
AFTER_DB = os.path.join(REG, "..", "..", "backend", "database", "hok_lesson_data.db")
sys.stdout.reconfigure(encoding="utf-8")


def load(db):
    con = sqlite3.connect(db)
    lines = {did: (node, eng or "") for node, did, eng in con.execute(
        "SELECT node_id, dialogue_id, dialogue FROM dialogues")}
    words = {}
    for wid, did, word, tr in con.execute("SELECT word_id, dialogue_id, word, translation FROM words"):
        words[wid] = dict(id=wid, did=did, word=word, tr=tr or "")
    # reachable nodes: roots hang off n_000; a node with options goes only to the options'
    # targets, otherwise to its children (NPC.cs)
    children, opts, npc = {}, {}, dict(con.execute("SELECT npc_id, npc_name FROM npcs"))
    node_npc = {}
    for node, parent, npc_id in con.execute("SELECT node_id, parent_node_id, npc_id FROM dialogue_nodes"):
        children.setdefault(parent, []).append(node)
        node_npc[node] = npc.get(npc_id, npc_id)
    for node, target in con.execute("SELECT node_id, next_node_id FROM options"):
        opts.setdefault(node, []).append(target)
    seen, stack = set(), list(children.get("n_000", []))
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n)
        stack.extend(opts.get(n) or children.get(n, []))
    return lines, words, seen, node_npc


def english_targets_old(tr):
    t = tr.split("(")[0].strip()
    return [t] if t else []


def english_targets_new(tr):
    return [a.strip() for a in tr.split("(")[0].split("/") if a.strip()]


def run_old(text, kws):
    """Old WordHoverHandler: one Regex.Replace per key word, in order, over the
    already-tagged text; the link text is the key word's own casing."""
    for kw in kws:
        for t in english_targets_old(kw["tr"]):
            if t.lower() not in text.lower():
                continue
            rep = f'<link="{kw["word"]}"><u><color=#FFD700>{t}</color></u></link>'
            text = re.sub(re.escape(t), lambda m: rep, text, flags=re.I)
    return text


def run_new(text, kws):
    targets = {}
    for kw in kws:
        for t in english_targets_new(kw["tr"]):
            targets.setdefault(t.lower(), kw)
    if not targets:
        return text
    pattern = "|".join(re.escape(t) for t in sorted(targets, key=len, reverse=True))
    return re.sub(pattern, lambda m: f'<link="{targets[m.group(0).lower()]["word"]}"><u><color=#FFD700>{m.group(0)}</color></u></link>',
                  text, flags=re.I)


TAG = re.compile(r'<link="([^"]*)">|</link>|</?u>|<color=[^>]*>|</color>')


def segments(markup):
    """Split TMP markup into display segments. A link that sits inside another
    link, or has one inside it, is broken: TMP cannot click it."""
    segs, stack, instances = [], [], []
    pos = 0
    for m in TAG.finditer(markup):
        if m.start() > pos:
            segs.append([markup[pos:m.start()], [i for i in stack]])
        tok = m.group(0)
        if tok.startswith("<link="):
            instances.append(dict(word=m.group(1), broken=bool(stack)))
            for i in stack:
                instances[i]["broken"] = True
            stack.append(len(instances) - 1)
        elif tok == "</link>" and stack:
            stack.pop()
        pos = m.end()
    if pos < len(markup):
        segs.append([markup[pos:], list(stack)])
    out = []
    for text, inst in segs:
        if not inst:
            out.append(dict(t=text))
        else:
            words = [instances[i]["word"] for i in inst]
            out.append(dict(t=text, w=words[-1], broken=any(instances[i]["broken"] for i in inst)))
    clickable = {x["word"] for x in instances if not x["broken"]}
    broken = {x["word"] for x in instances if x["broken"]} - clickable
    return out, clickable, broken


def state(db, runner):
    lines, words, reachable, node_npc = load(db)
    by_line = {}
    for w in words.values():
        by_line.setdefault(w["did"], []).append(w)
    result = {}
    for did, kws in by_line.items():
        node, eng = lines.get(did, (None, ""))
        segs, clickable, broken = segments(runner(eng, sorted(kws, key=lambda k: k["id"])))
        for kw in kws:
            if node is None:
                status = "noline"
            elif kw["word"] in clickable:
                status = "clickable" if node in reachable else "unreachable"
            elif kw["word"] in broken:
                status = "broken"
            else:
                status = "nomatch"
            result[kw["id"]] = dict(word=kw["word"], tr=kw["tr"], node=node, vendor=node_npc.get(node),
                                    line=eng, segs=segs, status=status, reachable=node in reachable)
    return result


before = state(BEFORE_DB, run_old)
after = state(AFTER_DB, run_new)

rows = []
for wid in sorted(set(before) | set(after)):
    b, a = before.get(wid), after.get(wid)
    rows.append(dict(id=wid, lesson=int(wid[3]), before=b, after=a,
                     status_before=b["status"] if b else "absent",
                     status_after=a["status"] if a else "removed"))

json.dump(rows, open(os.path.join(HERE, "tooltip_before_after.json"), "w", encoding="utf-8"),
          ensure_ascii=False)
print("before:", Counter(r["status_before"] for r in rows))
print("after: ", Counter(r["status_after"] for r in rows))
print("changes:", Counter((r["status_before"], r["status_after"]) for r in rows))
for r in rows:
    if r["status_after"] != "clickable":
        x = r["after"] or r["before"]
        print(" ", r["id"], x["word"], r["status_before"], "->", r["status_after"], "|", x["line"])
