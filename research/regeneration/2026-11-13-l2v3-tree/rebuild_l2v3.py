"""
Rebuild the Hsinchu Pork Ball (l2_v3) dialogue tree.

    greet -> bogo
      [What is this?]          -> explain -> name
          [Is there a story?]      -> story(like) -> story2
              [Why Hsinchu?]           -> hsinchu(order)
                  [I will take one.] *item -> complete
          [Can I try some?]        -> taste
      [Yes, I will try some!]  -> try -> taste
          [It's delicious! I will take one.] *item -> complete

Steps (run from the repo root):
    1. preview      .venv\\Scripts\\python.exe research/regeneration/2026-11-13-l2v3-tree/rebuild_l2v3.py
    2. translate    ... rebuild_l2v3.py --translate   (writes translations.json; DB untouched)
    3. apply        ... rebuild_l2v3.py --apply       (reads translations.json, TTS, writes DB)

Edit translations.json by hand between 2 and 3 to override a POJ. The DB and every
wav that gets overwritten are backed up to before-<time>/ first.
"""

import argparse
import datetime
import json
import os
import shutil
import sqlite3
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BACKEND_DIR = os.path.join(REPO_DIR, "backend")
DB = os.path.join(BACKEND_DIR, "database", "hok_lesson_data.db")
AUDIO_DIR = os.path.join(BACKEND_DIR, "audio-clips")
TRANSLATIONS = os.path.join(HERE, "translations.json")
MAX_CHARS = 75  # NPC.maxDialogueChars in Unity
ITEM = '{"item_id": "i_010", "quantity": 2}'

# Lines whose text changes or that are new: node_id -> (dialogue_id, English, Mandarin source)
LINES = {
    "n_l2_v3_explain": ("d_l2_v3_007", "This is Hsinchu pork ball, made from pork beaten into a paste.",
                        "这是新竹贡丸，用猪肉捶成肉泥做的。"),
    "n_l2_v3_name": ("d_l2_v3_008", 'The name comes from the Hokkien word 摃 (kòng), "to beat".',
                     "名字来自台语的“摃”，就是捶打的意思。"),
    "n_l2_v3_like": ("d_l2_v3_004", "It is said a devoted son in Fujian made it for his blind mother.",
                     "据说是福建一位孝子为盲眼的母亲做的。"),
    "n_l2_v3_story2": ("d_l2_v3_009", "It was brought to Taiwan during the Qing dynasty.",
                       "清代传到了台湾。"),
    "n_l2_v3_order": ("d_l2_v3_005", "Because Hsinchu pork balls are the most famous in Taiwan!",
                      "因为新竹的贡丸最出名！"),
    "n_l2_v3_taste": ("d_l2_v3_010", "Here, have a taste!", "来，尝尝看！"),
}
NEW_NODES = {"n_l2_v3_name", "n_l2_v3_story2", "n_l2_v3_taste"}

# node_id -> parent (only nodes whose parent changes or that are new)
PARENTS = {
    "n_l2_v3_name": "n_l2_v3_explain",
    "n_l2_v3_like": "n_l2_v3_name",
    "n_l2_v3_story2": "n_l2_v3_like",
    "n_l2_v3_order": "n_l2_v3_story2",
    "n_l2_v3_taste": "n_l2_v3_try",
}

# option_id -> (on node, next node, text, event_id or None, Hokkien from: "translate" or a node_id)
OPTIONS = {
    "o_l2_v3_001": ("n_l2_v3_bogo", "n_l2_v3_try", "Yes, I will try some! / 好，我试一点！", None, "n_l2_v3_try"),
    "o_l2_v3_003": ("n_l2_v3_bogo", "n_l2_v3_explain", "What is this? / 这是什么？", None, "translate"),
    "o_l2_v3_004": ("n_l2_v3_name", "n_l2_v3_like", "Is there a story behind it? / 这背后有故事吗？", None, "translate"),
    "o_1783715242014": ("n_l2_v3_name", "n_l2_v3_taste", "Can I try some please? / 请问我可以试一点吗？", None, "translate"),
    "o_l2_v3_002": ("n_l2_v3_story2", "n_l2_v3_order",
                    "That's such a moving story. Why is Hsinchu in the name? / 太感人了。为什么叫新竹贡丸？", None, "translate"),
    "o_1783715620822": ("n_l2_v3_order", "n_l2_v3_complete", "I will take one. / 我要一份。", "e_l2_003", "translate"),
    "o_l2_v3_005": ("n_l2_v3_taste", "n_l2_v3_complete", "It's delicious! I will take one. / 好好吃！我要一份。",
                    "e_l2_009", "translate"),
}
NEW_OPTIONS = {"o_l2_v3_004", "o_l2_v3_005"}
WORD = ("w_l2_011", "d_l2_v3_007", "Hsinchu pork ball / Hsinchu pork balls")

parser = argparse.ArgumentParser()
parser.add_argument("--translate", action="store_true")
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def visible_len(text):
    return sum(1 for ch in text or "" if not unicodedata.combining(ch))


def zh(option_text):
    return option_text.split(" / ", 1)[1]


con = sqlite3.connect(DB)
npc_id = con.execute("SELECT npc_id FROM dialogue_nodes WHERE node_id = 'n_l2_v3_greet'").fetchone()[0]
already = [n for n in NEW_NODES if con.execute("SELECT 1 FROM dialogue_nodes WHERE node_id = ?", (n,)).fetchone()]
if already:
    sys.exit(f"{already} already exist; the tree was already rebuilt.")

print("New / changed lines:")
for node, (_, en, src) in LINES.items():
    print(f"  {node:18} {'NEW ' if node in NEW_NODES else '    '}{en}\n  {'':22}{src}")
print("\nOptions:")
for oid, (on, nxt, text, ev, src) in OPTIONS.items():
    print(f"  {oid:17} on {on:17} -> {nxt:18} {'*item ' if ev else ''}{text}")

if not args.translate and not args.apply:
    print("\nPreview only. Next: --translate")
    sys.exit(0)

# ---- translate ---------------------------------------------------------------
if args.translate:
    sys.path.insert(0, BACKEND_DIR)
    from models.hok_translation import HokTranslation  # noqa: E402
    from models.zh_convert import to_traditional  # noqa: E402
    translator = HokTranslation()
    out = {}
    jobs = [(n, src) for n, (_, _, src) in LINES.items()]
    jobs += [(o, zh(t)) for o, (_, _, t, _, s) in OPTIONS.items() if s == "translate"]
    for key, han in jobs:
        try:
            poj = translator.translate(to_traditional(han), "POJ")
        except Exception as e:
            poj = f"ERROR {type(e).__name__}: {e}"
        out[key] = {"han": han, "poj": poj}
    with open(TRANSLATIONS, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("\nTranslations:")
    for key, v in out.items():
        n = visible_len(v["poj"])
        flag = "  <-- ERROR" if v["poj"].startswith("ERROR") else (f"  <-- over {MAX_CHARS}" if n > MAX_CHARS else "")
        print(f"  {key:18} {v['han']}\n  {'':18} {v['poj']}  ({n}){flag}")
    print(f"\nSaved {TRANSLATIONS}. Check it, then --apply.")
    sys.exit(0)

# ---- apply -------------------------------------------------------------------
if not os.path.exists(TRANSLATIONS):
    sys.exit("Run --translate first.")
with open(TRANSLATIONS, encoding="utf-8") as f:
    tr = json.load(f)
bad = [k for k, v in tr.items() if v["poj"].startswith("ERROR") or not v["poj"].strip()]
if bad:
    sys.exit(f"Fix these in translations.json first: {bad}")

audio_jobs = [(n, tr[n]["poj"]) for n in LINES]
audio_jobs += [(o, tr[o]["poj"]) for o, (*_, s) in OPTIONS.items() if s == "translate"]

backup_dir = os.path.join(HERE, f"before-{datetime.datetime.now():%H%M%S}")
os.makedirs(backup_dir)
shutil.copy2(DB, os.path.join(backup_dir, "hok_lesson_data.db"))
for name, _ in audio_jobs:
    wav = os.path.join(AUDIO_DIR, f"{name}.wav")
    if os.path.exists(wav):
        shutil.copy2(wav, backup_dir)
print(f"\nBackup: {backup_dir}\nLoading TTS model...")

sys.path.insert(0, BACKEND_DIR)
from models.hok_tts import HokTTS  # noqa: E402
tts = HokTTS()
try:
    for name, poj in audio_jobs:
        tts.generate_tts(name, poj)
except Exception as e:
    for f in os.listdir(backup_dir):
        if f.endswith(".wav"):
            shutil.copy2(os.path.join(backup_dir, f), os.path.join(AUDIO_DIR, f))
    sys.exit(f"TTS failed on {name}, DB not changed and old audio restored: {type(e).__name__}: {e}")

with con:
    for node, (did, en, src) in LINES.items():
        poj, audio = tr[node]["poj"], f"audio-clips/{node}.wav"
        if node in NEW_NODES:
            con.execute("INSERT INTO dialogues (node_id, dialogue_id, dialogue, translation_HAN, translation_POJ, "
                        "audio_clip, npc_id, speaker_type) VALUES (?, ?, ?, ?, ?, ?, ?, 'NPC')",
                        (node, did, en, src, poj, audio, npc_id))
        else:
            con.execute("UPDATE dialogues SET dialogue = ?, translation_HAN = ?, translation_POJ = ?, "
                        "audio_clip = ?, speaker_type = 'NPC' WHERE node_id = ?", (en, src, poj, audio, node))
    for node, parent in PARENTS.items():
        if node in NEW_NODES:
            con.execute("INSERT INTO dialogue_nodes (node_id, parent_node_id, npc_id) VALUES (?, ?, ?)",
                        (node, parent, npc_id))
        else:
            con.execute("UPDATE dialogue_nodes SET parent_node_id = ? WHERE node_id = ?", (parent, node))

    con.execute("DELETE FROM events WHERE option_id = 'o_l2_v3_002'")  # item moves to the buy options
    for oid, (on, nxt, text, ev, src) in OPTIONS.items():
        if oid in NEW_OPTIONS:
            con.execute("INSERT INTO options (node_id, option_id, option_TEXT, next_node_id, feedback_type) "
                        "VALUES (?, ?, ?, ?, 'positive')", (on, oid, text, nxt))
        else:
            con.execute("UPDATE options SET node_id = ?, next_node_id = ?, option_TEXT = ? WHERE option_id = ?",
                        (on, nxt, text, oid))
        if ev:
            con.execute("DELETE FROM events WHERE event_id = ?", (ev,))
            con.execute("INSERT INTO events (option_id, event_id, event_type, metadata) "
                        "VALUES (?, ?, 'ADD_TO_INVENTORY', ?)", (oid, ev, ITEM))
        if src == "translate":
            line = (zh(text), tr[oid]["poj"], f"audio-clips/{oid}.wav")
        else:
            line = con.execute("SELECT translation_HAN, translation_POJ, audio_clip FROM dialogues "
                               "WHERE node_id = ?", (src,)).fetchone()
        con.execute("DELETE FROM option_translations WHERE option_id = ?", (oid,))
        con.execute("INSERT INTO option_translations (option_id, translation_HAN, translation_POJ, audio_clip) "
                    "VALUES (?, ?, ?, ?)", (oid, *line))

    word_id, dialogue_id, translation = WORD
    old = con.execute("SELECT translation FROM words WHERE word_id = ?", (word_id,)).fetchone()[0]
    reading = old[old.index("("):] if "(" in old else ""
    con.execute("UPDATE words SET dialogue_id = ?, translation = ? WHERE word_id = ?",
                (dialogue_id, f"{translation} {reading}".strip(), word_id))

print(f"\nDone: {len(LINES)} lines, {len(OPTIONS)} options, {len(audio_jobs)} audio clips.")
