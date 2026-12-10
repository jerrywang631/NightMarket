# Baseline before the POJ fix (2026-10-22)

State of the content that production (nightmarket-9bb1.onrender.com) served before the
tokenizer/decode fix. Production serves the committed DB, so the baseline is taken from
commit `b40d52f`, not from the locally edited DB.

| File | Contents |
|---|---|
| `summary.md` | N, f, F, per-rule counts, rule definitions, DB SHA-256 |
| `poj_flags.csv` | One row per lesson line: node_id, npc_id, English, HAN, POJ, flags |

Generated with:

```
python backend/check_poj.py --rev b40d52f --out research/baseline/2026-10-22
```

## Baseline values

| Metric | Value | Notes |
|---|---|---|
| F = f / N | 149 / 153 = 97.4% | Rule-based, form only; a lower bound on real errors |
| X = k / q | 100% | Every quiz request fails: `GET /api/v1/quizzes/level_1` returned 404 on production on 2026-10-15, 2026-10-21 and 2026-10-22, so Unity always fell back to its local question bank |
| Y = m / t | not measured yet | Needs a play-through of every lesson dialogue, counting transitions where a previous sentence carries over |

## After regeneration

Run the same script, unchanged (rules version `2026-10-22`), on the regenerated DB:

```
python backend/check_poj.py --out research/after-fix/<date>
```

Then F' = f' / N with the same N = 153 lesson lines, and D = (F − F') / F. Keep the
after-fix `poj_flags.csv`: P = b / f' and R = b / e need its per-line flags matched by
node_id against reviewer verdicts.
