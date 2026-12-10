# POJ screening summary

- Generated: 2026-10-25
- Source: working copy backend/database/hok_lesson_data.db
- DB SHA-256: 610349cdd973a925359c44977b2b227f1f5b207e0f2599d244c1f3c9c2f9ecea
- Rules version: 2026-10-22
- Scope: lesson lines (`dialogues.node_id LIKE 'n_l%'`)

| | |
|---|---|
| N (lines) | 153 |
| f (lines with ≥1 flag) | 26 |
| F = f / N | 17.0% |

| Rule | Lines | Definition |
|---|---|---|
| missing | 0 | POJ is empty. |
| mojibake | 0 | Contains C1 control characters or UTF-8 bytes read as Latin-1 (e.g. 'Í\x98' for the dot in o͘, 'Åª' for Ū). |
| no_spaces | 26 | Words run together: a space/hyphen/punctuation-separated segment holds 2+ syllables (2+ vowel groups or 2+ tone marks), or a letter directly follows sentence punctuation (e.g. 'Ē-chhiú!To-siā!'). |
| too_long | 0 | Longer than 4 x the English length + 40 characters (same limit as HokTranslation.validate). |
| untranslated | 0 | Equals the English source once spaces, punctuation and case are removed. |
| han_in_poj | 0 | Contains Han characters. |

Known limitations:

- Rules check form only, not meaning: a well-formed but wrong translation (e.g. 老板好 -> 'Lāu-pô--á hó') is not flagged, so F is a lower bound.
- no_spaces misses joins where two syllables' vowels touch (e.g. 'ê' + 'iah' -> 'êiah').
- N counts every lesson line, including lines with empty POJ (flagged as missing) and WIP or test content inside a lesson tree.
