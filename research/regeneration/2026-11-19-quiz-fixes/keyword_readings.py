"""
Compare each key word's tooltip reading (the part of words.translation in parentheses)
with the POJ of the line it is attached to (which is what the line's audio says).
Writes keyword_readings.json next to this script.
"""
import json, os, re, sqlite3, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "..", "..", "..", "backend", "database", "hok_lesson_data.db")
sys.stdout.reconfigure(encoding="utf-8")

NOT_A_READING = {"w_l2_006", "w_l2_009", "w_l2_016"}   # English notes in the parentheses
SPELLING_SLIPS = {"w_l1_005"}   # gō͘ kho: the o͘ dot is missing


def syllables(text):
    """Toneless syllables in one spelling: Tâi-lô and POJ both mapped to the same form."""
    s = unicodedata.normalize("NFD", (text or "").lower())
    s = s.replace("o\u0358", "oo").replace("ⁿ", "nn")
    s = "".join(c for c in s if not unicodedata.combining(c))
    out = []
    for syl in re.split(r"[^a-z]+", s):
        if not syl:
            continue
        syl = syl.replace("tsh", "chh").replace("ts", "ch")
        syl = re.sub(r"ua", "oa", syl)
        syl = re.sub(r"ue", "oe", syl)
        syl = re.sub(r"ing$", "eng", syl)
        syl = re.sub(r"ik$", "ek", syl)
        out.append(syl)
    return out


def toned(text):
    s = unicodedata.normalize("NFC", (text or "").lower())
    return [t for t in re.split(r"[\s\-?!.,]+", s) if t]


con = sqlite3.connect(DB)
npc = dict(con.execute("SELECT npc_id, npc_name FROM npcs"))
rows = []
for wid, word, tr, ctx, did, node, eng, han, poj, npc_id in con.execute(
        "SELECT w.word_id, w.word, w.translation, w.conTEXT, w.dialogue_id, d.node_id, d.dialogue, "
        "d.translation_HAN, d.translation_POJ, d.npc_id FROM words w "
        "LEFT JOIN dialogues d ON d.dialogue_id = w.dialogue_id ORDER BY w.word_id"):
    m = re.match(r"(.*?)\((.*)\)\s*$", tr or "")
    en, reading = (m.group(1).strip(), m.group(2).strip()) if m else ((tr or "").strip(), "")
    r, p = syllables(reading), syllables(poj)
    span = next((i for i in range(len(p) - len(r) + 1) if r and p[i:i + len(r)] == r), None)
    if wid in NOT_A_READING:
        verdict = "note"
    elif not reading:
        verdict = "none"
    elif wid in SPELLING_SLIPS:
        verdict = "spelling"
    elif span is not None:
        # same syllables; exact when the spelling with tone marks also matches
        verdict = "match" if " ".join(toned(reading)) in " ".join(toned(poj)) else "spelling"
    else:
        verdict = "different"
    rset = set(r)
    tokens = [(t, bool(syllables(t)) and all(x in rset for x in syllables(t)) and verdict != "note")
              for t in re.split(r"([\s\-?!.,]+)", poj or "") if t]
    rows.append(dict(tokens=tokens, id=wid, lesson=int(wid[3]), vendor=npc.get(npc_id, npc_id), word=word, en=en,
                     reading=reading, context=ctx, node=node, line_en=eng, line_han=han, line_poj=poj,
                     verdict=verdict))

out = os.path.join(HERE, "keyword_readings.json")
json.dump(rows, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
from collections import Counter
print(Counter(r["verdict"] for r in rows))
for r in rows:
    if r["verdict"] in ("match", "spelling", "different"):
        print(r["verdict"], r["id"], r["word"], "|", r["reading"], "||", r["line_poj"])
