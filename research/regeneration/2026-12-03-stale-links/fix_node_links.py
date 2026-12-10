"""
Make dialogue_nodes match the options, so the admin tree draws the lines the
game actually follows. Lesson trees (n_l*) only; Unity is not affected, since
for a line with options it follows the options and ignores dialogue_nodes.

1. Add the missing links: an option leads somewhere but dialogue_nodes has no
   (target, line) row, e.g. the bubble tea menu -> large / medium / small.
2. Remove stale links: a line with options still lists a child that none of
   its options lead to any more (left over from routing answers through echo
   lines). A child that would be left with no parent is kept: the wasabi and
   Thai chili echo lines wait for a reviewer's POJ.
3. Remove n_l4_v1_size_ask, a player line nothing leads to ("I would like a
   bubble tea please. What sizes do you have?"); the menu's options go straight
   to the sizes. Its audio file is left in place.

Checks: every path the game can take is unchanged, and every line the game can
reach is still in the admin tree.

Preview:  .venv\\Scripts\\python.exe research/regeneration/2026-12-03-stale-links/fix_node_links.py
Apply:    .venv\\Scripts\\python.exe research/regeneration/2026-12-03-stale-links/fix_node_links.py --apply
"""

import argparse
import datetime
import os
import shutil
import sqlite3
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DB = os.path.join(REPO_DIR, "backend", "database", "hok_lesson_data.db")

DEAD_LINES = ["n_l4_v1_size_ask"]


def lesson(node):
    return bool(node) and node.startswith("n_l")


def game_walk(con):
    """Every path from a root, the way Unity walks: options if any, else next_nodes."""
    opts, kids = {}, {}
    for node, nxt in con.execute("SELECT node_id, next_node_id FROM options"):
        opts.setdefault(node, []).append(nxt)
    for node, parent in con.execute("SELECT node_id, parent_node_id FROM dialogue_nodes"):
        kids.setdefault(parent, []).append(node)
    roots = [r[0] for r in con.execute(
        "SELECT node_id FROM dialogue_nodes WHERE parent_node_id = 'n_000' ORDER BY node_id")]
    paths, reached = [], set()

    def step(path, node):
        reached.add(node)
        if node in path:
            paths.append(tuple(path) + (f"loop@{node}",))
            return
        path = path + [node]
        nxt = [n for n in opts[node] if n] if node in opts else kids.get(node, [])
        if node not in opts and len(nxt) > 1:
            nxt = []  # Unity's Continue button ends the dialogue here (NPC.cs)
        if not nxt:
            paths.append(tuple(path))
        for n in nxt:
            step(path, n)

    for r in roots:
        step([], r)
    return sorted(paths), reached


def admin_reach(con):
    """Lines the admin tree shows: everything under a root through dialogue_nodes."""
    kids = {}
    for node, parent in con.execute("SELECT node_id, parent_node_id FROM dialogue_nodes"):
        kids.setdefault(parent, []).append(node)
    seen, todo = set(), ["n_000"]
    while todo:
        for k in kids.get(todo.pop(), []):
            if k not in seen:
                seen.add(k)
                todo.append(k)
    return seen


def plan(con):
    opts = {}
    for node, nxt in con.execute("SELECT node_id, next_node_id FROM options"):
        opts.setdefault(node, set()).add(nxt)
    rows = con.execute("SELECT node_id, parent_node_id, npc_id FROM dialogue_nodes").fetchall()
    have = {(n, p) for n, p, _ in rows}
    npc_of = {n: npc for n, _, npc in rows}

    add = sorted({(nxt, line, npc_of.get(line)) for line, targets in opts.items() for nxt in targets
                  if lesson(line) and lesson(nxt) and (nxt, line) not in have and line not in DEAD_LINES})
    after = have | {(n, p) for n, p, _ in add}

    dead = set(DEAD_LINES)
    remove = []
    for n, p, _ in rows:
        if n in dead or p in dead:
            remove.append((n, p))
        elif lesson(p) and p in opts and n not in opts[p]:
            if any(q != p and q not in dead for m, q in after if m == n):
                remove.append((n, p))
            else:
                print(f"  kept {p} -> {n}: it is {n}'s only parent")
    for line in DEAD_LINES:
        if con.execute("SELECT COUNT(*) FROM options WHERE node_id = ? OR next_node_id = ?",
                       (line, line)).fetchone()[0]:
            sys.exit(f"{line} has or is reached by options; nothing changed.")
        did = con.execute("SELECT dialogue_id FROM dialogues WHERE node_id = ?", (line,)).fetchone()
        if did and con.execute("SELECT COUNT(*) FROM words WHERE dialogue_id = ?", did).fetchone()[0]:
            sys.exit(f"{line} carries key words; nothing changed.")
    return add, sorted(remove)


def change(path, add, remove):
    con = sqlite3.connect(path)
    with con:
        con.executemany("INSERT INTO dialogue_nodes (node_id, parent_node_id, npc_id) VALUES (?, ?, ?)", add)
        con.executemany("DELETE FROM dialogue_nodes WHERE node_id = ? AND parent_node_id = ?", remove)
        for line in DEAD_LINES:
            con.execute("DELETE FROM dialogues WHERE node_id = ?", (line,))
    return con


def check(before, con):
    paths, reached = game_walk(con)
    shown = admin_reach(con)
    ok = paths == before[0] and reached == before[1] - set(DEAD_LINES)
    print(f"  game paths: {len(before[0])} -> {len(paths)}, identical: {paths == before[0]}")
    print(f"  lines the game reaches: {len(before[1])} -> {len(reached)}")
    hidden = sorted(n for n in reached if n not in shown and n != "n_000")
    print(f"  reachable lines missing from the admin tree: {hidden}")
    extra = sorted(n for n in shown if lesson(n) and n not in reached)
    print(f"  lesson lines in the admin tree the game never reaches: {extra}")
    return ok and not hidden


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    con = sqlite3.connect(DB)
    before = game_walk(con)
    print("Before:")
    print(f"  lesson lines in the admin tree the game never reaches: "
          f"{sorted(n for n in admin_reach(con) if lesson(n) and n not in before[1])}")
    add, remove = plan(con)
    con.close()
    print(f"\nAdd {len(add)} links (option leads there, no row yet):")
    for n, p, npc in add:
        print(f"  {p} -> {n}  ({npc})")
    print(f"Remove {len(remove)} links:")
    for n, p in remove:
        print(f"  {p} -> {n}")
    print(f"Remove dead lines: {DEAD_LINES}")

    tmpdir = tempfile.mkdtemp()
    preview = os.path.join(tmpdir, "preview.db")
    shutil.copy2(DB, preview)
    print("\nOn a copy of the DB:")
    con = change(preview, add, remove)
    ok = check(before, con)
    con.close()
    shutil.rmtree(tmpdir, ignore_errors=True)
    if not ok:
        sys.exit("Check failed; nothing changed.")
    if not args.apply:
        print("\nPreview only. Run with --apply to write.")
        sys.exit(0)

    stamp = datetime.datetime.now().strftime("%H%M%S")
    backup = os.path.join(HERE, f"hok_lesson_data.before-{stamp}.db")
    shutil.copy2(DB, backup)
    con = change(DB, add, remove)
    print("\nOn the DB:")
    ok = check(before, con)
    con.close()
    if not ok:
        shutil.copy2(backup, DB)
        sys.exit(f"Check failed; restored the DB from {backup}.")
    print(f"\nApplied. Backup: {backup}")
