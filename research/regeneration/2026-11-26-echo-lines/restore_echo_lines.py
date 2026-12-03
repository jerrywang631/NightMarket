"""
Route answers through the player's echo line again, so the key words on those
lines can be clicked.

The Nov 12 branch merge (../2026-11-12-branch-merge/merge_branches.py) made each
option jump straight to the next question, because dialogue_nodes allowed one
parent per node and only one answer node could lead on. That left the player's
echo lines (and the key words on them, e.g. 无糖, 去冰, 珍珠) unreachable.

1. dialogue_nodes gets PRIMARY KEY (node_id, parent_node_id), so a node can
   have several parents. The table is rebuilt (SQLite cannot alter a key);
   every row is kept.
2. Each option points at its echo line, and each echo line gets its option's
   old target as its one child. Unity shows a node with no options and exactly
   one next node with its Continue button, so no Unity change is needed.
3. n_l0_v1_yes takes its option's HAN / POJ / audio; its own POJ is broken.

Not covered (no usable echo line):
  w_l4_001 珍珠奶茶, w_l4_018 多放一点, w_l4_019 少放点

Preview:  python research/regeneration/2026-11-26-echo-lines/restore_echo_lines.py
Apply:    python research/regeneration/2026-11-26-echo-lines/restore_echo_lines.py --apply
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

# option_id -> echo line node
ROUTES = {
    # l0_v1 Pineapple cake: "Would you like to try one?" -> Yes
    "o_l0_v1_001": "n_l0_v1_yes",
    # l4_v1 Bubble tea: size -> sugar -> ice -> topping
    "o_l4_v1_001": "n_l4_v1_large",
    "o_l4_v1_002": "n_l4_v1_medium",
    "o_l4_v1_003": "n_l4_v1_small",
    "o_l4_v1_004": "n_l4_v1_no_sugar",
    "o_l4_v1_005": "n_l4_v1_30_sugar",
    "o_l4_v1_006": "n_l4_v1_50_sugar",
    "o_l4_v1_007": "n_l4_v1_70_sugar",
    "o_l4_v1_008": "n_l4_v1_100_sugar",
    "o_l4_v1_009": "n_l4_v1_no_ice",
    "o_l4_v1_010": "n_l4_v1_less_ice",
    "o_l4_v1_011": "n_l4_v1_normal_ice",
    "o_l4_v1_012": "n_l4_v1_extra_ice",
    "o_l4_v1_013": "n_l4_v1_pearl",
    "o_l4_v1_014": "n_l4_v1_coconut",
    "o_l4_v1_015": "n_l4_v1_red_bean",
    "o_l4_v1_016": "n_l4_v1_no_topping",
    # l4_v3 Shaved ice: topping
    "o_l4_v3_001": "n_l4_v3_taro_ball",
    "o_l4_v3_002": "n_l4_v3_red_bean",
    "o_l4_v3_003": "n_l4_v3_mung_bean",
}

# Echo lines whose own HAN / POJ / audio are wrong; they take the option's instead.
# n_l0_v1_yes reads "Sī sī sī, góa liáu-kái" x4 ("yes yes yes, I understand" x4).
TAKE_OPTION_LINE = {"n_l0_v1_yes": "好啊！"}

NEW_TABLE = """CREATE TABLE dialogue_nodes (
            node_id TEXT NOT NULL,
            parent_node_id TEXT NOT NULL,
            npc_id TEXT,
            PRIMARY KEY (node_id, parent_node_id)
        )"""


def walk(con):
    """Every path from a root, the way Unity walks: options if any, else next_nodes."""
    opts, kids = {}, {}
    for node, nxt in con.execute("SELECT node_id, next_node_id FROM options"):
        opts.setdefault(node, []).append(nxt)
    for node, parent in con.execute("SELECT node_id, parent_node_id FROM dialogue_nodes"):
        kids.setdefault(parent, []).append(node)
    roots = [r[0] for r in con.execute(
        "SELECT node_id FROM dialogue_nodes WHERE parent_node_id = 'n_000' ORDER BY node_id")]
    paths, ends, reached = {}, {}, set()

    def step(root, node, on_path):
        reached.add(node)
        if node in on_path:  # a dialogue that loops back; count it once as a loop end
            paths[root] = paths.get(root, 0) + 1
            ends.setdefault(root, set()).add(f"loop@{node}")
            return
        on_path = on_path | {node}
        nxt = [n for n in opts[node] if n] if node in opts else kids.get(node, [])
        if node not in opts and len(nxt) > 1:
            nxt = []  # Unity's Continue button ends the dialogue here (NPC.cs)
        if not nxt:
            paths[root] = paths.get(root, 0) + 1
            ends.setdefault(root, set()).add(node)
        for n in nxt:
            step(root, n, on_path)

    for r in roots:
        step(r, r, frozenset())
    return paths, ends, reached


def plan(con):
    links, rows, lines = [], [], []
    for option_id, echo in ROUTES.items():
        row = con.execute("SELECT node_id, next_node_id FROM options WHERE option_id = ?",
                          (option_id,)).fetchone()
        if not row:
            sys.exit(f"{option_id} not found; nothing changed.")
        at, target = row
        if target == echo:
            continue  # already applied
        npc, = con.execute("SELECT npc_id FROM dialogue_nodes WHERE node_id = ?", (echo,)).fetchone()
        if con.execute("SELECT COUNT(*) FROM options WHERE node_id = ?", (echo,)).fetchone()[0]:
            sys.exit(f"{echo} has options of its own; nothing changed.")
        kids = [r[0] for r in con.execute(
            "SELECT node_id FROM dialogue_nodes WHERE parent_node_id = ?", (echo,))]
        if kids not in ([], [target]):
            sys.exit(f"{echo} already leads to {kids}, not {target}; nothing changed.")
        links.append((option_id, at, target, echo))
        if not kids:
            rows.append((target, echo, npc))
        if echo in TAKE_OPTION_LINE:
            _, poj, audio = con.execute(
                "SELECT translation_HAN, translation_POJ, audio_clip FROM option_translations "
                "WHERE option_id = ?", (option_id,)).fetchone()
            lines.append((echo, TAKE_OPTION_LINE[echo], poj, audio))
    return links, rows, lines


def change(path, links, rows, lines):
    con = sqlite3.connect(path)
    with con:
        sql, = con.execute("SELECT sql FROM sqlite_master WHERE name = 'dialogue_nodes'").fetchone()
        if "PRIMARY KEY (node_id, parent_node_id)" not in sql:
            before = con.execute("SELECT COUNT(*) FROM dialogue_nodes").fetchone()[0]
            con.execute("ALTER TABLE dialogue_nodes RENAME TO dialogue_nodes_old")
            con.execute(NEW_TABLE)
            con.execute("INSERT INTO dialogue_nodes (node_id, parent_node_id, npc_id) "
                        "SELECT node_id, parent_node_id, npc_id FROM dialogue_nodes_old")
            con.execute("DROP TABLE dialogue_nodes_old")
            after = con.execute("SELECT COUNT(*) FROM dialogue_nodes").fetchone()[0]
            if before != after:
                raise RuntimeError(f"dialogue_nodes rows {before} -> {after}")
            print(f"dialogue_nodes rebuilt with PRIMARY KEY (node_id, parent_node_id), {after} rows kept")
        for option_id, _, _, echo in links:
            con.execute("UPDATE options SET next_node_id = ? WHERE option_id = ?", (echo, option_id))
        con.executemany("INSERT INTO dialogue_nodes (node_id, parent_node_id, npc_id) VALUES (?, ?, ?)",
                        rows)
        for echo, han, poj, audio in lines:
            con.execute("UPDATE dialogues SET translation_HAN = ?, translation_POJ = ?, audio_clip = ? "
                        "WHERE node_id = ?", (han, poj, audio, echo))
    return con


parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

con = sqlite3.connect(DB)
before_paths, before_ends, before_reached = walk(con)
links, rows, lines = plan(con)
for echo, han, poj, audio in lines:
    old = con.execute("SELECT translation_HAN, translation_POJ, audio_clip FROM dialogues "
                      "WHERE node_id = ?", (echo,)).fetchone()
    lines_old = (echo, old)
con.close()

print(f"{len(links)} options re-routed through their echo line:")
for option_id, at, target, echo in links:
    print(f"  {option_id} @ {at}: -> {echo} -> {target}")
print(f"\n{len(rows)} dialogue_nodes rows added (echo line -> next question):")
for node, parent, npc in rows:
    print(f"  ({node}, parent {parent}, {npc})")
print(f"\n{len(lines)} echo lines take the option's HAN / POJ / audio:")
for echo, han, poj, audio in lines:
    print(f"  {echo}: {lines_old[1]} -> {(han, poj, audio)}")
print()

if args.apply:
    stamp = datetime.datetime.now().strftime("%H%M%S")
    backup = os.path.join(HERE, f"hok_lesson_data.before-{stamp}.db")
    shutil.copy2(DB, backup)
    target_db = DB
else:
    tmpdir = tempfile.mkdtemp()
    target_db = os.path.join(tmpdir, "preview.db")
    shutil.copy2(DB, target_db)

con = change(target_db, links, rows, lines)
after_paths, after_ends, after_reached = walk(con)
con.close()

changed = [r for r in sorted(before_paths)
           if before_paths[r] != after_paths.get(r) or before_ends[r] != after_ends.get(r)]
print("Paths per root (before -> after) where anything changed:")
for root in changed:
    print(f"  {root}: {before_paths[root]} -> {after_paths.get(root)}  "
          f"end nodes same: {before_ends[root] == after_ends.get(root)}")
print(f"  total {sum(before_paths.values())} -> {sum(after_paths.values())}")
print(f"Lines now reached (+{len(after_reached - before_reached)}): "
      f"{sorted(after_reached - before_reached)}")
bad = [r for r in before_paths if before_ends[r] != after_ends.get(r)]
lost = before_reached - after_reached
if bad or lost:
    if args.apply:
        shutil.copy2(backup, DB)
        print(f"Restored {DB} from the backup.")
    sys.exit(f"End nodes changed for {bad} or lines lost {sorted(lost)}; nothing changed.")

if args.apply:
    print(f"\nApplied. Backup: {backup}")
else:
    shutil.rmtree(tmpdir, ignore_errors=True)
    print("\nPreview only (ran on a temporary copy). Run with --apply to write.")
