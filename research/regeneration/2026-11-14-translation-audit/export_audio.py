"""
Copy every row's audio from the ordered review CSV into one folder, named by the
row's line number in the sheet so a reviewer can match file and row:

    R006_L0_Passerby_n_l0_pb_root.wav
    R012_L0_PineappleCakeVendor_option_o_l0_v1_001.wav

Option rows have no file name in the sheet; their audio comes from the DB
(option_translations). Rows without any audio are listed in the manifest.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-14-translation-audit/export_audio.py <ordered.csv> <out_dir>
"""

import csv
import os
import re
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BACKEND = os.path.join(REPO_DIR, "backend")
DB = os.path.join(BACKEND, "database", "hok_lesson_data.db")
AUDIO = os.path.join(BACKEND, "audio-clips")
HEADER_ROWS = 4
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

src, out_dir = sys.argv[1], sys.argv[2]
if os.path.exists(out_dir) and os.listdir(out_dir):
    sys.exit(f"{out_dir} is not empty; pick a new folder.")
os.makedirs(out_dir, exist_ok=True)

con = sqlite3.connect(DB)
children, options = {}, {}
for node, parent in con.execute("SELECT node_id, parent_node_id FROM dialogue_nodes"):
    children.setdefault(parent, []).append(node)
for node, oid, text, nxt, audio in con.execute(
        "SELECT o.node_id, o.option_id, o.option_TEXT, o.next_node_id, t.audio_clip FROM options o "
        "LEFT JOIN option_translations t ON t.option_id = o.option_id"):
    options.setdefault(node, []).append((oid, text.split(" / ")[0].strip(), nxt, audio or ""))
root_of = {name: node for node, name in con.execute(
    "SELECT node_id, vendor_name FROM vendors WHERE node_id LIKE 'n_l%'")}


def option_audio_by_english(root):
    """english -> (option_id, audio file) for options anywhere in this vendor's tree."""
    found, seen, todo = {}, set(), [root]
    while todo:
        n = todo.pop()
        if not n or n in seen:
            continue
        seen.add(n)
        todo += children.get(n, [])
        for oid, english, nxt, audio in options.get(n, []):
            found.setdefault(english, (oid, os.path.basename(audio.replace("\\", "/"))))
            todo.append(nxt)
    return found


with open(src, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.reader(f))

manifest, group, opt_audio, copied = [], "", {}, 0
for i, r in enumerate(rows[HEADER_ROWS:], start=HEADER_ROWS + 1):
    if r[0]:
        group = r[0]
        opt_audio = option_audio_by_english(root_of[group.split("·", 1)[1].strip()])
    lesson = re.search(r"Lesson (\d+)", group).group(1)
    vendor = re.sub(r"[^A-Za-z]", "", group.split("·", 1)[1])
    is_option = "option" in r[1]
    if is_option:
        oid, wav = opt_audio.get(r[2].strip(), ("", ""))
        label = f"option_{oid}" if oid else "option"
    else:
        wav, label = r[5], os.path.splitext(r[5])[0]
    name, status = "", "no audio"
    if wav and os.path.exists(os.path.join(AUDIO, wav)):
        name = f"R{i:03d}_L{lesson}_{vendor}_{label}.wav"
        shutil.copy2(os.path.join(AUDIO, wav), os.path.join(out_dir, name))
        status, copied = "ok", copied + 1
    elif wav:
        status = f"missing {wav}"
    manifest.append([i, group, r[1], r[2], r[4], wav, name, status])

with open(os.path.join(out_dir, "_manifest.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["sheet row", "conversation", "speaker", "English", "POJ", "source audio", "exported file", "status"])
    w.writerows(manifest)

print(f"{copied} files copied to {out_dir}")
for m in manifest:
    if m[-1] != "ok":
        print(f"  row {m[0]:3} {m[-1]:10} {m[1][:38]:38} {m[3][:50]}")
