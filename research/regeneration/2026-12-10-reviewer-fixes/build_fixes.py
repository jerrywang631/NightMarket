"""
Turn the reviewer's sheet (review-matched.csv: last two columns are KIP Hanji and
POJ) into fixes.csv: one row per DB line or option whose HAN or POJ changes.

- Each sheet row is matched to its line by the node / option id in its audio name,
  or, for "Same Greeting Audio" and the like, by its English text within the vendor.
- The reviewer's text is used as written, except where CORRECT says otherwise
  (typos, mixed accents, HAN that does not match the POJ, text written for an
  older version of the line). The reason is kept in the note column.
- An option and the echo line it leads to share one recording; when they had the
  same POJ before, a fix to one is copied to the other.

    .venv\\Scripts\\python.exe research/regeneration/2026-12-10-reviewer-fixes/build_fixes.py [--db <file>]

Once applied, the DB already holds the new text, so a rerun finds no changes:
pass --db hok_lesson_data.before-023944.db (the backup apply made) to rebuild
the record of what changed.
"""

import argparse
import csv
import os
import re
import sqlite3
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DB = os.path.join(REPO_DIR, "backend", "database", "hok_lesson_data.db")
SHEET = os.path.join(HERE, "review-matched.csv")
OUT = os.path.join(HERE, "fixes.csv")
HEADER_ROWS = 4
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
_args = argparse.ArgumentParser()
_args.add_argument("--db", default=DB)
DB = _args.parse_args().db

# Accent: the game uses Taiwan's common accent (bé, chē, té, ê, han-chî, gōa-chē);
# the sheet mixes in bóe, chōe, tóe, hê, han-chû, lōa-chōe.
ACCENT = "accent made consistent with the other lines"

# sheet row (line number in review-matched.csv, as the spreadsheet shows it) -> (HAN or None to keep the reviewer's, POJ or None to keep, reason)
CORRECT = {
    18: (None, "Tē lêng khò kà chia sòa--ah! Lí ū-iáⁿ bé-tio̍h lí ê thâu chi̍t hāng tiám-sim--ah!", ACCENT + " (bóe)"),
    21: ("這是白糖粿！", "Che sī pe̍h-thn̂g-kóe!",
         "the item is 白糖粿 (pe̍h-thn̂g-kóe); 菜脯粿 and 菜頭粿 are radish cakes"),
    22: ("怎賣？", "Chóaⁿ bōe?", "short form and bōe, as in the Level 1 quiz (Chóaⁿ bōe?)"),
    23: ("怎賣？", "Chóaⁿ bōe?", "short form and bōe, as in the Level 1 quiz (Chóaⁿ bōe?)"),
    24: (None, "Chi̍t ê gō͘ kho͘, saⁿ ê sǹg lí cha̍p-jī kho͘.", "typo: lícha̍p-jī"),
    30: ("怎賣？", "Chóaⁿ bōe?", "short form and bōe, as in the Level 1 quiz (Chóaⁿ bōe?)"),
    31: ("怎賣？", "Chóaⁿ bōe?", "short form and bōe, as in the Level 1 quiz (Chóaⁿ bōe?)"),
    38: ("怎賣？", "Chóaⁿ bōe?", "short form and bōe, as in the Level 1 quiz (Chóaⁿ bōe?)"),
    39: ("怎賣？", "Chóaⁿ bōe?", "short form and bōe, as in the Level 1 quiz (Chóaⁿ bōe?)"),
    32: (None, "Chi̍t lia̍p gō͘ kho͘, saⁿ lia̍p cha̍p-jī kho͘.", "double space"),
    43: (None, "Thâu-ke lí hó!", "typo: lú"),
    44: (None, "Che gōa-chē chîⁿ?", ACCENT + " (lōa-chōe)"),
    49: (None, "Che gōa-chē chîⁿ?", ACCENT + " (lōa-chōe)"),
    50: (None, "Goân-té sī chi̍t ê chhit kho͘.", ACCENT + " (tóe, hê); stray comma"),
    51: (None, "M̄-koh lí nā bé la̍k lia̍p chi̍t a̍p, ū phah chhit-chiat!", ACCENT + " (bóe); 盒 is a̍p"),
    52: (None, "Hó! Án-ne góa bé chi̍t a̍p la̍k ê.", ACCENT + " (bóe, hê); 盒 is a̍p; án-ne as elsewhere"),
    53: ("來喔！", "Lâi--o͘h!",
         "dropped 生理興旺: that is the player's blessing in the next line, not the vendor's"),
    55: (None, "Beh chhì-chia̍h--bô? Kin-á-ji̍t teh chò hoa̍t-tōng, bé ū khah sio̍k!",
         "punctuation to match the HAN"),
    57: (None, "Hó, góa lâi chhì--khòaⁿ!", "khoàiⁿ is not POJ; 看 is khòaⁿ"),
    58: (None, "Hó, góa lâi chhì--khòaⁿ!", "khoàiⁿ is not POJ; 看 is khòaⁿ"),
    60: ("這是新竹貢丸，是共豬肉摃甲成糊了後捏做丸仔的。",
         "Che sī Sin-tek kòng-oân, sī kā ti-bah kòng kà chiâⁿ kô͘ liáu-āu liap chò oân-á--ê.",
         "the reviewer merged two lines; the name's origin goes to n_l2_v3_name"),
    61: ("貢丸的「貢」，聽講是對台灣話的「摃」來的。",
         "Kòng-oân ê “kòng”, thiaⁿ-kóng sī tùi Tâi-oân-ōe ê “kòng” lâi--ê.",
         "second half of the reviewer's merged row 60"),
    64: ("據講是福建一个孝子，為著伊青盲的老母發明的肉丸。",
         "Kù-kóng sī Hok-kiàn chi̍t ê hàu-chú, ūi-tio̍h i chhiⁿ-mê ê lāu-bú hoat-bêng ê bah-oân.",
         "the reviewer merged two lines; dropped 當然會使 (answers 'can I', not 'is there a story') "
         "and 明代 (not in the English)"),
    65: ("到清代才傳來台灣。", "Kàu Chheng-tāi chiah thoân lâi Tâi-oân.",
         "second half of the reviewer's merged row 64"),
    71: (None, "Lâi! Che lí ê, ah koh sàng lí chi̍t ê!", ACCENT + " (hê)"),
    92: ("蚵仔、雞卵、番薯粉，啊閣有青菜！", "Ô-á, ke-nn̄g, han-chî-hún, ah koh ū chhiⁿ-chhài!",
         ACCENT + " (han-chû); 啊 added to the HAN to match the POJ"),
    93: ("你欲佗一種醬？", None, "HAN said 配…油, the POJ says 醬"),
    94: ("阮遮有招牌醬、哇沙米，佮泰國式的甜辣仔！",
         "Goán chia ū chiau-pâi chiùⁿ, oa-sá-bih, kah Thài-kok-sek ê tiⁿ-loa̍h-á!",
         "阮 (the vendor's stall, not 咱); sauce named as in the player's answer (甜辣仔)"),
    96: (None, "Oa-sá-bih!", "POJ has no w; oa-sá-bih as in the vendor's list"),
    101: (None, "Oa-sá-bih!", "POJ has no w; oa-sá-bih as in the vendor's list"),
    102: (None, "Thâu-ke beh chia̍h siáⁿ?", "typo: siahⁿ"),
    104: (None, "Che bah-oân--lah, Tâi-oân thoân-thóng ê tiám-sim.", "particle --lah; punctuation as the HAN"),
    105: (None, "Lāi-té ū siáⁿ-mih?", "啥物 is siáⁿ-mih, as in the other lines"),
    106: ("內底有豬肉佮筍乾！皮是怙番薯粉佮在來米粉做的。",
         "Lāi-té ū ti-bah kah sún-koaⁿ! Phê sī kō͘ han-chî-hún kah chāi-lâi-bí-hún chò--ê.",
         "HAN said 秫米粉 (glutinous), the POJ and English say 在來米粉; " + ACCENT + " (han-chû)"),
    107: ("聽起來真特別！我欲愛一粒。", None, "stray space in the HAN"),
    108: ("你看！先炊過才閣糋予赤赤！", "Lí khòaⁿ! Seng chhoe--kòe chiah koh chìⁿ hō͘ chhiah-chhiah!",
         "予 / hō͘ (乎 / ho͘ is not the KIP form)"),
    109: (None, "Bah-oân lâi! Lín ta̍uh-ta̍uh-á ēng--haⁿh!", "particle --haⁿh"),
    113: (None, "Lāi-té ū siáⁿ-mih?", ACCENT + " (tóe); 啥物 is siáⁿ-mih"),
    114: (None, "Lāi-té ū bah-sò, hê-á koh ū ló͘-nn̄g!", ACCENT + " (tóe)"),
    115: (None, "Thiaⁿ--khí-lâi chin hó-chia̍h, m̄-koh góa chia̍h kah siuⁿ pá--ah. Pháiⁿ-sè--lah!",
          "particle --lah"),
    116: (None, "Bô iàu-kín! Āu-pái koh lâi!", "Bőa-kín is not POJ; HAN is 無要緊"),
    118: (None, "Chhiáⁿ-mn̄g che sī siáⁿ-mih?", "啥物 is siáⁿ-mih, as in the other lines"),
    121: (None, "Hái-sán oân-choân lóng bô! Kan-taⁿ ū ti-bah, tāu-iû kah phang-liāu.", "typo: tu-bah"),
    124: (None, "Thâu-ke--ah! Lâi--o͘h!", "ooh is Tâi-lô; POJ is --o͘h"),
    126: ("這是台灣牛肉麵！阮的湯𤉙有十二點鐘呢！",
          "Che sī Tâi-oân gû-bah-mī! Goán ê thng kûn ū cha̍p-jī tiám-cheng--neh!",
          "台灣 was in the POJ but not the HAN; possessive 的; particle --neh"),
    127: (None, "Che lāi-té kám ū gû-bah? Góa tùi gû-bah kòe-bín.", "HAN is 這 (che), not chit"),
    130: (None, "Pháiⁿ-sè! Āu-pái koh lâi--o͘h!", "particle --o͘h"),
    140: (None, "Sè-poe--ê!", "--e is --ê"),
    147: ("你欲偌濟冰角？", "Lí beh gōa-chē peng-kak?", "HAN said 偌多; " + ACCENT + " (lōa-chōe)"),
    148: (None, "M̄-bián, liâng--ê tō hó!", "HAN is 就好 (tō hó)"),
    151: ("冰角加較濟咧！", "Peng-kak ke khah chē--leh!",
          "愛落冰角 means 'with ice', not 'extra ice'"),
    153: (None, "Chham hún-îⁿ-á!", "capital letter"),
    164: (None, "Chham sian-chháu!", "仙草 is sian-chháu"),
    170: (None, "Chham sian-chháu!", "仙草 is sian-chháu"),
    165: (None, "Thn̂g-chúi beh ke khah chē á-sī khah chió?", "抑是 is á-sī"),
    166: ("糖水加較濟咧！", "Thn̂g-chúi ke khah chē--leh!",
          "糖水 as the vendor asks it (the reviewer's own wording in row 174)"),
    172: ("糖水加較濟咧！", "Thn̂g-chúi ke khah chē--leh!",
          "糖水 as the vendor asks it (the reviewer's own wording in row 174)"),
    171: ("糖水較少咧！", "Thn̂g-chúi khah chió--leh!",
          "糖水 as the vendor asks it (the reviewer's own wording in row 175)"),
    174: ("加紅豆！", "Ke âng-tāu!", "the line now only says red bean; the syrup part was dropped on 12-03"),
    175: ("加芋仔！", "Ke ō͘-á!", "the line now only says taro; the syrup part was dropped on 12-03"),
    176: (None, "Thâu-ke--ah!", "particle --ah"),
    189: ("糖水毋免！", "Thn̂g-chúi m̄-bián!", "糖水 as the vendor asks it"),
}

# Rows whose line is no longer in the DB.
GONE = {158: "n_l4_v1_size_ask was removed from the bubble tea tree"}


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


con = sqlite3.connect(DB)
lines = {r[0]: dict(npc=r[1], speaker=r[2], english=r[3], han=r[4] or "", poj=r[5] or "", audio=r[6] or "")
         for r in con.execute("SELECT node_id, npc_id, speaker_type, dialogue, translation_HAN, "
                              "translation_POJ, audio_clip FROM dialogues")}
opts = {}
for node, oid, text, nxt, han, poj, audio in con.execute(
        "SELECT o.node_id, o.option_id, o.option_TEXT, o.next_node_id, t.translation_HAN, "
        "t.translation_POJ, t.audio_clip FROM options o "
        "LEFT JOIN option_translations t ON t.option_id = o.option_id"):
    opts[oid] = dict(at=node, english=text.split(" / ")[0].split(" | ")[0].strip(), next=nxt,
                     han=han or "", poj=poj or "", audio=audio or "", npc=lines.get(node, {}).get("npc"))
npc_of = {name: npc for npc, name in con.execute(
    "SELECT npc_id, vendor_name FROM vendors WHERE node_id LIKE 'n_l%'")}


def resolve(row_no, group, r):
    """('node' | 'option', id) for a sheet row, or exits on anything unexpected."""
    npc = npc_of[group.split("·", 1)[1].strip()]
    is_option = "option" in r[1]
    audio = r[5]
    m = re.search(r"option_(o_[a-z0-9_]+)\.wav", audio)
    if m and is_option and opts.get(m.group(1), {}).get("npc") == npc:
        return "option", m.group(1)
    m = re.search(r"(n_l\d_[a-z0-9_]+)\.wav", audio)
    if m and not is_option and m.group(1) in lines:
        return "node", m.group(1)
    # By English text within the vendor
    if is_option:
        hits = [o for o, v in opts.items() if v["npc"] == npc and norm(v["english"]) == norm(r[2])]
        kind = "option"
    else:
        speaker = "PLAYER" if r[1].startswith("Me") else "NPC"
        hits = [n for n, v in lines.items() if v["npc"] == npc and v["speaker"] == speaker
                and norm(v["english"]) == norm(r[2])]
        kind = "node"
    if len(hits) != 1:
        sys.exit(f"row {row_no}: {len(hits)} matches for {group} / {r[2]!r}; nothing written.")
    return kind, hits[0]


with open(SHEET, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.reader(f))

final = {}  # (kind, id) -> dict
group = ""
for row_no, r in enumerate(rows[HEADER_ROWS:], start=HEADER_ROWS + 1):
    r += [""] * (13 - len(r))
    if r[0]:
        group = r[0]
    if not group.startswith("Lesson"):
        continue
    rev_han, rev_poj = r[11].strip(), r[12].strip()
    if row_no in GONE:
        print(f"row {row_no}: skipped, {GONE[row_no]}")
        continue
    if row_no not in CORRECT and not (rev_han or rev_poj):
        continue
    key = resolve(row_no, group, r)
    han, poj, note = CORRECT.get(row_no, (None, None, ""))
    nfc = lambda t: unicodedata.normalize("NFC", t)  # the DB stores NFC; the sheet mixes in NFD
    entry = dict(row=row_no, han=nfc(han or rev_han), poj=nfc(poj or rev_poj),
                 rev_han=rev_han, rev_poj=rev_poj, note=note)
    if key in final and (final[key]["han"], final[key]["poj"]) != (entry["han"], entry["poj"]):
        sys.exit(f"{key} gets two different texts (rows {final[key]['row']} and {row_no}); nothing written.")
    final.setdefault(key, entry)

# An option and its echo line that said the same thing before stay the same.
for oid, o in opts.items():
    echo = o["next"]
    if not o["poj"] or echo not in lines or lines[echo]["poj"] != o["poj"]:
        continue
    a, b = final.get(("option", oid)), final.get(("node", echo))
    if a and not b:
        final[("node", echo)] = dict(a, note=(a["note"] + "; " if a["note"] else "") + f"same line as {oid}")
    elif b and not a:
        final[("option", oid)] = dict(b, note=(b["note"] + "; " if b["note"] else "") + f"same line as {echo}")

out = []
for (kind, i), e in sorted(final.items(), key=lambda kv: (kv[1]["row"], kv[0])):
    cur = lines[i] if kind == "node" else opts[i]
    if (cur["han"], cur["poj"]) == (e["han"], e["poj"]):
        continue
    out.append([e["row"], kind, i, cur["english"], cur["han"], cur["poj"], e["rev_han"], e["rev_poj"],
                e["han"], e["poj"], e["note"]])

with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["sheet row", "kind", "id", "English", "HAN now", "POJ now", "HAN reviewer",
                "POJ reviewer", "HAN new", "POJ new", "note"])
    w.writerows(out)
corrected = sum(1 for r in out if r[10])
print(f"{len(out)} lines change ({sum(r[5] != r[9] for r in out)} with new POJ, so new audio); "
      f"{corrected} differ from the reviewer's text or were copied to a shared line. -> {OUT}")
