"""
Reorder the reviewers' line-review CSV into the order the game plays it.

Within each conversation group the rows follow the dialogue tree from the
vendor's root node:
  - a node with options lists its options in order; each option is followed by
    the lines its branch leads to
  - if the branches meet again, every branch is listed before the node where
    they meet, which then continues the conversation
  - if they never meet, each branch is listed whole, one after another
Lines the game can no longer reach go to the end of their group.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-14-translation-audit/reorder_review.py <input.csv>
Writes <input>.ordered.csv next to this script.
"""

import csv
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DB = os.path.join(REPO_DIR, "backend", "database", "hok_lesson_data.db")
HEADER_ROWS = 4  # two notes, a blank row, the column header
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

src = sys.argv[1]
with open(src, encoding="utf-8-sig", newline="") as f:
    all_rows = list(csv.reader(f))
head, body = all_rows[:HEADER_ROWS], all_rows[HEADER_ROWS:]

con = sqlite3.connect(DB)
children = {}
for node, parent in con.execute("SELECT node_id, parent_node_id FROM dialogue_nodes"):
    children.setdefault(parent, []).append(node)
options = {}
for node, oid, text, nxt in con.execute(
        "SELECT node_id, option_id, option_TEXT, next_node_id FROM options ORDER BY rowid"):
    options.setdefault(node, []).append((oid, text.split(" / ")[0].strip(), nxt))
# Voucher Adventure reuses vendor names; the review covers the lessons only.
root_of = {name: node for node, name in con.execute(
    "SELECT node_id, vendor_name FROM vendors WHERE node_id LIKE 'n_l%'")}


def steps(node):
    """What follows a node in the game: ('opts', [...]) or ('next', node) or ('end', None)."""
    if options.get(node):
        return "opts", options[node]
    kids = children.get(node, [])
    return ("next", kids[0]) if len(kids) == 1 else ("end", None)


def reachable(start):
    seen, todo = [], [start]
    while todo:
        n = todo.pop(0)
        if n in seen or n is None:
            continue
        seen.append(n)
        kind, val = steps(n)
        todo += [o[2] for o in val] if kind == "opts" else ([val] if kind == "next" else [])
    return seen


def walk(node, stop, out, done):
    """Emit ('node', id) / ('opt', option_id, english) items from node until a node in stop."""
    while node and node not in stop and node not in done:
        out.append(("node", node))
        done.add(node)
        kind, val = steps(node)
        if kind == "next":
            node = val
            continue
        if kind == "end":
            return
        # options: find where all branches meet again (first node every branch reaches)
        reach = [reachable(o[2]) for o in val]
        join = next((n for n in reach[0] if all(n in r for r in reach[1:])), None) if len(val) > 1 else None
        # If the meeting point lies past an outer one, the branches still stop there,
        # but the outer flow lists it when it gets there.
        later = bool(join) and any(join in reachable(s) for s in stop)
        for oid, english, nxt in val:
            out.append(("opt", oid, english))
            walk(nxt, stop | ({join} if join else set()), out, done)
        if not join or join in stop or later:
            return
        node = join


order_of = {}  # (group, key) -> position
for group in [r[0] for r in body if r[0]]:
    vendor = group.split("·", 1)[1].strip()
    out = []
    walk(root_of[vendor], set(), out, set())
    for i, item in enumerate(out):
        key = item[1] + ".wav" if item[0] == "node" else ("opt", item[2])
        order_of.setdefault((group, key), i)

# Regroup the CSV rows and sort each group
groups, current = [], None
for r in body:
    if r[0]:
        current = [r[0], []]
        groups.append(current)
    current[1].append(r)

result, unreached = [], []
for label, rows in groups:
    def key(r):
        k = ("opt", r[2].strip()) if "option" in r[1] else r[5]
        return order_of.get((label, k), 10_000)
    rows = sorted(rows, key=key)  # stable: unreached rows keep their old order at the end
    for r in rows:
        r[0] = ""
        if key(r) == 10_000:
            unreached.append((label, r[5] or r[2]))
    rows[0][0] = label
    result += rows

dst = os.path.join(HERE, os.path.splitext(os.path.basename(src))[0] + ".ordered.csv")
with open(dst, "w", encoding="utf-8-sig", newline="") as f:
    csv.writer(f).writerows(head + result)
print(f"{len(result)} rows ({len(body)} in) -> {dst}")
print(f"\nNot reachable in the game, moved to the end of their group ({len(unreached)}):")
for label, what in unreached:
    print(f"  {label:45} {what}")
