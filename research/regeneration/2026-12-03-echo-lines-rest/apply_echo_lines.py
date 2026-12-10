"""
Route the 26 player answers that still skip their echo line through one, like
the bubble tea, tofu pudding and shaved ice choices (../2026-11-26-echo-lines).

- 16 answers get a new echo line (L0 pineapple cake, L1 how many, L2 Hsinchu
  meatballs, L3 "Which sauce do you have?").
- 10 answers lead to the echo line that already exists for them (L3 sauces,
  L4 tofu pudding toppings, L4 shaved ice syrup). The red bean / taro lines
  also named the syrup ("Red bean please and add more syrup."); they now say
  what the option says.
- Each echo line gets the POJ from candidates.csv and new TTS audio, unless
  KEEP says to keep the POJ and audio already in the DB, or OVERRIDE gives a
  POJ from variants.csv (other wordings, for lines the first run got wrong).
- HOLD answers (wasabi, Thai sweet chili) are left alone: no wording gave a
  usable POJ.
- The option points at its echo line; the echo line's one child is the
  option's old target, so Unity shows it with the Continue button.

Preview:  .venv\\Scripts\\python.exe research/regeneration/2026-12-03-echo-lines-rest/apply_echo_lines.py
Apply:    .venv\\Scripts\\python.exe research/regeneration/2026-12-03-echo-lines-rest/apply_echo_lines.py --apply
"""

import argparse
import csv
import datetime
import os
import shutil
import sqlite3
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BACKEND_DIR = os.path.join(REPO_DIR, "backend")
DB = os.path.join(BACKEND_DIR, "database", "hok_lesson_data.db")

from translate_candidates import ECHO  # noqa: E402

# option_id -> "option" (use the option's POJ + audio) or "echo" (keep the echo
# line's POJ + audio). Everything else uses the new POJ and new audio.
KEEP = {
    # The option's POJ reads better than this run's (kòng-oân, not ko-oân;
    # chin hó-chia̍h / chi̍t hūn, not hó-hó chia̍h / chi̍t tè).
    "o_l2_v3_002": "option",
    "o_l2_v3_005": "option",
    # Same POJ as the echo line already has: keep its audio.
    "o_l4_v2_004": "echo",
    "o_l4_v3_005": "echo",
    "o_l4_v3_006": "echo",
}

# option_id -> (HAN, POJ) from variants.csv, where the first wording came out
# wrong (chhò͘ = vinegar, hô͘-sîn = housefly, phòng-siau = unrelated). New audio.
# 花生 keeps its HAN: the POJ came from 土豆, which reads "potato" to many players.
OVERRIDE = {
    "o_l3_v1_002": ("原味的照烧酱！", "Goân-bī ê chiò-sio-chiùⁿ!"),
    "o_l4_v2_003": ("加花生！", "ka thô͘-tāu!"),
    "o_l4_v3_004": ("不要糖水！", "Thn̂g-chúi mài--lah!"),
}

# No wording gave a usable POJ (wasabi, Thai sweet chili sauce). These answers
# stay as they are until a reviewer supplies the POJ.
HOLD = {"o_l3_v1_003", "o_l3_v1_004"}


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
        if node in on_path:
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


def read_candidates():
    with open(os.path.join(HERE, "candidates.csv"), encoding="utf-8-sig") as f:
        rows = {r["option_id"]: r for r in csv.DictReader(f)}
    missing = [o for o in ECHO if o not in HOLD and o not in KEEP and o not in OVERRIDE
               and (o not in rows or rows[o]["status"] != "ok")]
    if missing:
        sys.exit(f"No usable POJ in candidates.csv for {missing}; nothing changed.")
    return rows


def plan(con, cands):
    """One entry per option: what to write. Exits without changes on anything unexpected."""
    next_id = {}
    steps = []
    for option_id, (echo, english, han) in ECHO.items():
        if option_id in HOLD:
            continue
        row = con.execute("SELECT node_id, next_node_id FROM options WHERE option_id = ?",
                          (option_id,)).fetchone()
        if not row:
            sys.exit(f"{option_id} not found; nothing changed.")
        at, target = row
        if target == echo:
            continue  # already applied
        exists = con.execute("SELECT translation_POJ, audio_clip FROM dialogues WHERE node_id = ?",
                             (echo,)).fetchone()
        kids = [r[0] for r in con.execute(
            "SELECT node_id FROM dialogue_nodes WHERE parent_node_id = ?", (echo,))]
        if exists:
            if con.execute("SELECT COUNT(*) FROM options WHERE node_id = ?", (echo,)).fetchone()[0]:
                sys.exit(f"{echo} has options of its own; nothing changed.")
            if kids not in ([], [target]):
                sys.exit(f"{echo} already leads to {kids}, not {target}; nothing changed.")
            npc, = con.execute("SELECT npc_id FROM dialogue_nodes WHERE node_id = ?", (echo,)).fetchone()
            dialogue_id = None
        else:
            if kids or con.execute("SELECT COUNT(*) FROM dialogue_nodes WHERE node_id = ?",
                                   (echo,)).fetchone()[0]:
                sys.exit(f"{echo} is in dialogue_nodes but has no line; nothing changed.")
            npc, = con.execute("SELECT npc_id FROM dialogue_nodes WHERE node_id = ?", (at,)).fetchone()
            tree = "d_" + "_".join(echo.split("_")[1:3]) + "_"
            if tree not in next_id:
                last = con.execute("SELECT MAX(dialogue_id) FROM dialogues WHERE dialogue_id LIKE ?",
                                   (tree + "___",)).fetchone()[0]
                next_id[tree] = int(last[len(tree):]) + 1 if last else 1
            dialogue_id = f"{tree}{next_id[tree]:03d}"
            next_id[tree] += 1

        keep = KEEP.get(option_id)
        if option_id in OVERRIDE:
            han, poj = OVERRIDE[option_id]
            audio = None  # audio made by TTS on --apply
        elif keep == "option":
            poj, audio = con.execute("SELECT translation_POJ, audio_clip FROM option_translations "
                                     "WHERE option_id = ?", (option_id,)).fetchone()
        elif keep == "echo":
            if not exists:
                sys.exit(f"{option_id}: KEEP 'echo' but {echo} is new; nothing changed.")
            poj, audio = exists
        else:
            poj, audio = cands[option_id]["poj_new"], None  # audio made by TTS on --apply
        steps.append(dict(option_id=option_id, at=at, target=target, echo=echo, npc=npc,
                          new=not exists, dialogue_id=dialogue_id, english=english, han=han,
                          poj=poj, audio=audio, add_child=not kids))
    return steps


def change(path, steps):
    con = sqlite3.connect(path)
    with con:
        for s in steps:
            audio = s["audio"] or f"audio-clips/{s['echo']}.wav"
            if s["new"]:
                con.execute("INSERT INTO dialogue_nodes (node_id, parent_node_id, npc_id) VALUES (?, ?, ?)",
                            (s["echo"], s["at"], s["npc"]))
                con.execute("INSERT INTO dialogues (node_id, dialogue_id, dialogue, translation_HAN, "
                            "translation_POJ, audio_clip, npc_id, speaker_type) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, 'PLAYER')",
                            (s["echo"], s["dialogue_id"], s["english"], s["han"], s["poj"], audio, s["npc"]))
            else:
                con.execute("UPDATE dialogues SET dialogue = ?, translation_HAN = ?, translation_POJ = ?, "
                            "audio_clip = ? WHERE node_id = ?",
                            (s["english"], s["han"], s["poj"], audio, s["echo"]))
            if s["add_child"]:
                con.execute("INSERT INTO dialogue_nodes (node_id, parent_node_id, npc_id) VALUES (?, ?, ?)",
                            (s["target"], s["echo"], s["npc"]))
            con.execute("UPDATE options SET next_node_id = ? WHERE option_id = ?", (s["echo"], s["option_id"]))
    return con


def check(before, con):
    before_paths, before_ends, before_reached = before
    after_paths, after_ends, after_reached = walk(con)
    changed = [r for r in sorted(before_paths)
               if before_paths[r] != after_paths.get(r) or before_ends[r] != after_ends.get(r)]
    for root in changed:
        print(f"  {root}: paths {before_paths[root]} -> {after_paths.get(root)}, "
              f"end nodes same: {before_ends[root] == after_ends.get(root)}")
    print(f"  total paths {sum(before_paths.values())} -> {sum(after_paths.values())}")
    print(f"  lines now reached (+{len(after_reached - before_reached)}): "
          f"{sorted(after_reached - before_reached)}")
    bad = [r for r in before_paths if before_ends[r] != after_ends.get(r)]
    lost = sorted(before_reached - after_reached)
    return bad, lost


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    con = sqlite3.connect(DB)
    before = walk(con)
    steps = plan(con, read_candidates())
    for s in steps:
        old = con.execute("SELECT dialogue, translation_POJ, audio_clip FROM dialogues WHERE node_id = ?",
                          (s["echo"],)).fetchone()
        print(f"{s['option_id']} @ {s['at']}: -> {s['echo']} -> {s['target']}"
              f"{'  (new line ' + s['dialogue_id'] + ')' if s['new'] else ''}")
        if old:
            print(f"    was: {old}")
        print(f"    now: {s['english']} | {s['han']} | {s['poj']} | {s['audio'] or 'new TTS'}")
    con.close()
    if not steps:
        sys.exit("Nothing to do.")

    # Always try it on a copy first.
    tmpdir = tempfile.mkdtemp()
    preview = os.path.join(tmpdir, "preview.db")
    shutil.copy2(DB, preview)
    print("\nOn a copy of the DB:")
    con = change(preview, steps)
    bad, lost = check(before, con)
    con.close()
    shutil.rmtree(tmpdir, ignore_errors=True)
    if bad or lost:
        sys.exit(f"End nodes changed for {bad} or lines lost {lost}; nothing changed.")
    if not args.apply:
        print("\nPreview only. Run with --apply to write.")
        sys.exit(0)

    stamp = datetime.datetime.now().strftime("%H%M%S")
    backup = os.path.join(HERE, f"hok_lesson_data.before-{stamp}.db")
    shutil.copy2(DB, backup)

    sys.path.insert(0, BACKEND_DIR)
    from models.hok_tts import HokTTS  # noqa: E402
    tts = HokTTS()
    for s in steps:
        if s["audio"] is None:
            tts.generate_tts(s["echo"], s["poj"])  # writes backend/audio-clips/<echo>.wav

    con = change(DB, steps)
    print("\nOn the DB:")
    bad, lost = check(before, con)
    con.close()
    if bad or lost:
        shutil.copy2(backup, DB)
        sys.exit(f"End nodes changed for {bad} or lines lost {lost}; restored the DB from {backup}.")
    print(f"\nApplied {len(steps)} answers. Backup: {backup}")
