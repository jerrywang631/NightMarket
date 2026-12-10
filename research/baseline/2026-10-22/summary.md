# POJ screening summary

- Generated: 2026-10-22
- Source: git b40d52f:backend/database/hok_lesson_data.db
- DB SHA-256: 61df7a82d1e98c58a564c7cabff85e514a556233ab63bc8125dbb0b66556692c
- Rules version: 2026-10-22
- Scope: lesson lines (`dialogues.node_id LIKE 'n_l%'`)

| | |
|---|---|
| N (lines) | 153 |
| f (lines with ≥1 flag) | 149 |
| F = f / N | 97.4% |

| Rule | Lines | Definition |
|---|---|---|
| missing | 8 | POJ is empty. |
| mojibake | 48 | Contains C1 control characters or UTF-8 bytes read as Latin-1 (e.g. 'Í\x98' for the dot in o͘, 'Åª' for Ū). |
| no_spaces | 140 | Words run together: a space/hyphen/punctuation-separated segment holds 2+ syllables (2+ vowel groups or 2+ tone marks), or a letter directly follows sentence punctuation (e.g. 'Ē-chhiú!To-siā!'). |
| too_long | 19 | Longer than 4 x the English length + 40 characters (same limit as HokTranslation.validate). |
| untranslated | 5 | Equals the English source once spaces, punctuation and case are removed. |
| han_in_poj | 9 | Contains Han characters. |

Known limitations:

- Rules check form only, not meaning: a well-formed but wrong translation (e.g. 老板好 -> 'Lāu-pô--á hó') is not flagged, so F is a lower bound.
- no_spaces misses joins where two syllables' vowels touch (e.g. 'ê' + 'iah' -> 'êiah').
- N counts every lesson line, including lines with empty POJ (flagged as missing) and WIP or test content inside a lesson tree.
