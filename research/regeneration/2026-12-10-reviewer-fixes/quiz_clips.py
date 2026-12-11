"""
Cut the words each pre/post quiz question asks about out of the lesson audio the
player hears, so quiz and lesson can be compared word for word.

For a line that is only the quiz words (Q1, Q3, Q4) the file is copied whole.
For the rest, the existing lesson recording is force-aligned to its POJ with the
TTS model itself (VITS posterior encoder + monotonic alignment search, the way
VITS aligns text and audio in training), and the span of the quiz words is cut out.
Nothing in backend/ is changed.

    .venv\\Scripts\\python.exe research/regeneration/2026-12-10-reviewer-fixes/quiz_clips.py

Writes quiz-clips/*.wav and quiz-clips/clips.csv next to this script.
"""

import csv
import math
import os
import shutil
import sqlite3
import sys

import numpy as np
import scipy.io.wavfile
import torch
from transformers import AutoTokenizer, VitsModel

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
BACKEND_DIR = os.path.join(REPO_DIR, "backend")
DB = os.path.join(BACKEND_DIR, "database", "hok_lesson_data.db")
OUT_DIR = os.path.join(HERE, "quiz-clips")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# question, quiz content, lesson line, POJ words to cut (None: the whole line), file name
ITEMS = [
    ("Q1", "怎麼賣", "n_l1_v1_howsold", None, "Q1_choann-boe"),
    ("Q2", "過敏", "n_l3_v5_allergen_ask", "kòe-bín", "Q2_koe-bin"),
    ("Q3", "全糖", "n_l4_v3_full_sugar", None, "Q3_choan-thng"),
    ("Q4", "請問這是什麼", "n_l1_v1_whatis", None, "Q4_chhiann-mng-che-si-siann-mih"),
    ("Q5", "你要多少", "n_l4_v1_ice_ask", "Lí beh gōa-chē", "Q5_li-beh-goa-che"),
    ("Q6", "少放", "n_l4_v2_less_syrup", "khah chió", "Q6_khah-chio"),
]
FADE = 0.015  # seconds of fade in/out on a cut, so it does not click


def maximum_path(value):
    """Monotonic alignment search: frame -> token index with the highest total score."""
    frames, tokens = value.shape
    best = np.full((frames, tokens), -np.inf)
    best[0, 0] = value[0, 0]
    for t in range(1, frames):
        best[t, 0] = best[t - 1, 0] + value[t, 0]
        best[t, 1:] = np.maximum(best[t - 1, 1:], best[t - 1, :-1]) + value[t, 1:]
    path, s = np.zeros(frames, dtype=int), tokens - 1
    for t in range(frames - 1, -1, -1):
        path[t] = s
        if s > 0 and (s == t or best[t - 1, s - 1] > best[t - 1, s]):
            s -= 1
    return path


def spectrogram(audio, n_fft, hop):
    y = torch.from_numpy(audio).float().unsqueeze(0)
    pad = (n_fft - hop) // 2
    y = torch.nn.functional.pad(y.unsqueeze(1), (pad, pad), mode="reflect").squeeze(1)
    spec = torch.stft(y, n_fft, hop_length=hop, win_length=n_fft, window=torch.hann_window(n_fft),
                      center=False, normalized=False, onesided=True, return_complex=True)
    return torch.sqrt(spec.real.pow(2) + spec.imag.pow(2) + 1e-6)  # (1, bins, frames)


def char_tokens(tok, text):
    """Index into text of each character token the model reads (the tokenizer drops
    punctuation and characters outside its vocabulary, and puts a blank between chars)."""
    vocab = tok.get_vocab()
    kept = [(i, c.lower()) for i, c in enumerate(text) if c.lower() in vocab]
    while kept and kept[0][1] == " ":
        kept.pop(0)
    while kept and kept[-1][1] == " ":
        kept.pop()
    ids = tok(text).input_ids
    assert tok.convert_ids_to_tokens(ids)[1::2] == [c for _, c in kept], text
    return [i for i, _ in kept], ids


@torch.no_grad()
def align(model, tok, text, audio):
    """Frame (hop-size) range of every input token, from aligning audio to text."""
    positions, ids = char_tokens(tok, text)
    input_ids = torch.tensor([ids])
    mask = torch.ones_like(input_ids)
    enc = model.text_encoder(input_ids=input_ids, padding_mask=mask.unsqueeze(-1).float(), attention_mask=mask)
    m_p = enc.prior_means.transpose(1, 2)            # (1, d, tokens)
    logs_p = enc.prior_log_variances.transpose(1, 2)
    hop = int(np.prod(model.config.upsample_rates))
    spec = spectrogram(audio, (model.config.spectrogram_bins - 1) * 2, hop)
    spec_mask = torch.ones(1, 1, spec.shape[-1])
    _, m_q, _ = model.posterior_encoder(spec, spec_mask)
    z_p = model.flow(m_q, spec_mask, reverse=False)   # (1, d, frames)
    s_p_sq_r = torch.exp(-2 * logs_p)
    neg_cent = (torch.sum(-0.5 * math.log(2 * math.pi) - logs_p, 1, keepdim=True)
                + torch.matmul(-0.5 * (z_p ** 2).transpose(1, 2), s_p_sq_r)
                + torch.matmul(z_p.transpose(1, 2), m_p * s_p_sq_r)
                + torch.sum(-0.5 * (m_p ** 2) * s_p_sq_r, 1, keepdim=True))
    path = maximum_path(neg_cent[0].numpy())         # frame -> token
    spans = {}
    for frame, token in enumerate(path):
        a, b = spans.get(token, (frame, frame))
        spans[token] = (min(a, frame), max(b, frame) + 1)
    return positions, spans, hop


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    con = sqlite3.connect(DB)
    model = VitsModel.from_pretrained("facebook/mms-tts-nan").eval()
    tok = AutoTokenizer.from_pretrained("facebook/mms-tts-nan")
    rows = []
    for q, content, node, words, name in ITEMS:
        poj, clip = con.execute("SELECT translation_POJ, audio_clip FROM dialogues WHERE node_id = ?",
                                (node,)).fetchone()
        src = os.path.join(BACKEND_DIR, clip.lstrip("/"))
        dst = os.path.join(OUT_DIR, name + ".wav")
        rate, audio = scipy.io.wavfile.read(src)
        if words is None:
            shutil.copy2(src, dst)
            rows.append([q, content, poj, poj, os.path.basename(src), "0.00", f"{len(audio) / rate:.2f}"])
            print(f"{q}: whole line {poj!r} <- {os.path.basename(src)}")
            continue
        start_char = poj.lower().find(words.lower())
        if start_char < 0:
            sys.exit(f"{q}: {words!r} is not in {node}'s POJ {poj!r}; nothing more written.")
        end_char = start_char + len(words)
        positions, spans, hop = align(model, tok, poj, audio.astype(np.float32) / 32768)
        inside = [k for k, i in enumerate(positions) if start_char <= i < end_char]
        first, last = 2 * inside[0] + 1, 2 * inside[-1] + 1     # character tokens
        # Cut at the quietest frame between the quiz words and the words around them,
        # so the release of the last syllable stays and the next word stays out.
        hop_rms = np.sqrt(np.mean(np.pad(audio.astype(np.float32), (0, -len(audio) % hop))
                                  .reshape(-1, hop) ** 2, axis=1))
        spoken = [k for k, i in enumerate(positions) if poj[i] not in " -"]
        before = [k for k in spoken if k < inside[0]]
        after = [k for k in spoken if k > inside[-1]]
        lo = spans[2 * before[-1] + 1][1] if before else 0
        hi = spans[2 * after[0] + 1][0] if after else len(hop_rms)
        a0, b0 = spans[first][0], spans[last][1]
        a = lo + int(np.argmin(hop_rms[lo:a0 + 1])) if a0 > lo else a0
        b = b0 + int(np.argmin(hop_rms[b0:hi + 1])) if hi > b0 else b0
        cut = audio[a * hop:min(b * hop, len(audio))].astype(np.float32)
        n = int(FADE * rate)
        ramp = np.linspace(0, 1, n)
        cut[:n] *= ramp
        cut[-n:] *= ramp[::-1]
        scipy.io.wavfile.write(dst, rate, cut.astype(np.int16))
        rows.append([q, content, poj[start_char:end_char], poj, os.path.basename(src),
                     f"{a * hop / rate:.2f}", f"{min(b * hop, len(audio)) / rate:.2f}"])
        # every word's start, so the cut can be checked against the sentence
        word_starts = [(poj[i:].split(" ")[0], spans[2 * k + 1][0] * hop / rate)
                       for k, i in enumerate(positions) if i == 0 or poj[i - 1] == " "]
        print(f"{q}: {poj[start_char:end_char]!r} {a * hop / rate:.2f}-{b * hop / rate:.2f}s "
              f"of {len(audio) / rate:.2f}s in {os.path.basename(src)}")
        print("     word starts: " + ", ".join(f"{w} {t:.2f}" for w, t in word_starts))

    with open(os.path.join(OUT_DIR, "clips.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["題目", "內容", "POJ（截取）", "整句 POJ", "來源音檔", "起（秒）", "迄（秒）"])
        w.writerows(rows)
    print(f"\n{len(rows)} clips -> {OUT_DIR}")


if __name__ == "__main__":
    main()
