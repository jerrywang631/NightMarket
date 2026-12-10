"""
Fix content errors in the Unity quiz banks (Level 1-4 Questions.asset).
POJ and audio are not touched. Edits keep Unity's YAML layout: each changed
value is rewritten as one double-quoted line with \\uXXXX escapes.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-19-quiz-fixes/fix_quiz_content.py          # preview
    .venv\\Scripts\\python.exe research/regeneration/2026-11-19-quiz-fixes/fix_quiz_content.py --apply

Afterwards run backend/import_unity_quizzes.py to copy the banks to backend/quizzes.
"""

import argparse
import os
import sys

import yaml

UNITY = r"C:\Users\16367\Documents\GitHub\LinguaQuestGame"
CONTENT = os.path.join(UNITY, "Assets", "Hokkien", "LessonContent")
sys.stdout.reconfigure(encoding="utf-8")

# (file, question number from 1, field, choice index or None, new value)
EDITS = [
    # Level 1 Q3: festival name in the question vs explanation; grammar
    ("Level 1", 3, "question", None,
     "Which of the following is traditionally offered as a worship food on the Qixi (Seven Sisters) Festival?"),
    ("Level 1", 3, "choiceExplanations", 3,
     "Fried sweet rice cake (白糖粿) is fried sticky rice dough served with ground peanuts or sesame. "
     "It is a worship food for 七娘妈 (the Seven Star Lady), the goddess who protects couples and "
     "children under the age of sixteen. She is also known as 织女, the weaver girl from Chinese "
     "mythology who fell in love with the cowherd 牛郎. Because they broke the laws of heaven, they "
     "were separated by the Milky Way and may only meet on the seventh day of the seventh lunar month. "
     "This day is celebrated as 七夕节 (the Qixi or Seven Sisters Festival), now also known as "
     "Chinese Valentine's Day."),
    # Level 2 Q1: 新竹肉丸 -> 新竹贡丸
    ("Level 2", 1, "question", None, "What is the origin of Hsinchu Pork Ball (新竹贡丸)?"),
    ("Level 2", 1, "choiceExplanations", 0,
     "Hsinchu Pork Ball (新竹贡丸) is a meat ball made by beating pork into a paste and shaping it "
     "into balls. It is said to have been created during the Ming dynasty by a devoted son for his "
     "blind mother, to help her eat pork more easily. It originated in Fujian (part of the Minnan "
     "region) and was brought to Taiwan during the Qing dynasty. Hsinchu is the most famous producer "
     "of pork balls in Taiwan."),
    # Level 2 Q2/Q3: stray trailing spaces; one choice in traditional characters
    ("Level 2", 2, "choices", 0, "打三折"),
    ("Level 2", 2, "choices", 2, "打七折"),
    ("Level 2", 3, "choices", 2, "我们已经是这边最便宜的了。"),
    ("Level 2", 3, "choices", 3, "给你打八折"),
    # Level 3 Q1: explanation named the dish wrong at the start; chicken -> minced pork
    ("Level 3", 1, "question", None, "Why is 担仔面 also called 度小月担仔面?"),
    ("Level 3", 1, "choiceExplanations", 2,
     "担仔面 (Danzai noodles) are noodles in a pork and shrimp-head broth, topped with shrimp, minced "
     "pork, egg and bean sprouts. They are also known as 度小月担仔面, which translates to "
     "\u201cnoodles on a carrying pole to get through the small months\u201d. Months with frequent "
     "typhoons are called \u201c小月\u201d (small months). During these months it was hard to go out to "
     "sea, so fishermen carried noodles on poles and sold them for a living. The noodles helped them "
     "get through the small months, which gave 度小月担仔面 its name."),
    # Level 3 Q3: no explanations at all
    ("Level 3", 3, "choiceExplanations", 0,
     "肉圆 (bah-oân) is a translucent dumpling made of sweet potato starch and rice flour, "
     "filled with pork, bamboo shoots and mushrooms. It is steamed or deep-fried and served with a "
     "sweet and savory sauce."),
    ("Level 3", 3, "choiceExplanations", 1,
     "This describes 担仔面 (Danzai noodles) from the first question, not 肉圆."),
    ("Level 3", 3, "choiceExplanations", 2,
     "This describes pork ball soup (贡丸汤), not 肉圆."),
    ("Level 3", 3, "choiceExplanations", 3,
     "肉圆 is not made from wheat flour. Its chewy, translucent skin comes from starch and rice flour."),
    # Level 4 Q1: "toufu"; 冰沙 means smoothie; trailing space
    ("Level 4", 1, "choices", 1, "豆花 - tofu pudding"),
    ("Level 4", 1, "choices", 2, "剉冰 - shaved ice"),
    ("Level 4", 1, "choiceExplanations", 0,
     "Pineapple cake (凤梨酥) is a Taiwanese pastry with pineapple and winter melon filling inside a "
     "pastry shell. It is a dessert."),
    ("Level 4", 1, "choiceExplanations", 1,
     "Tofu pudding (豆花) is a soft, sweet tofu dessert served in syrup."),
    ("Level 4", 1, "choiceExplanations", 2,
     "Shaved ice (剉冰) is a dessert of finely shaved ice with brown sugar syrup, often topped with "
     "taro, red bean or mung bean."),
    ("Level 4", 1, "choiceExplanations", 3,
     "Chicken wing rice roll (鸡翅包饭) is a savory dish of sticky rice stuffed into "
     "chicken wings, not a dessert."),
]


def yaml_quote(text):
    out = []
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ord(ch) < 0x20 or ord(ch) > 0x7E:
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def indent_of(line):
    return len(line) - len(line.lstrip(" "))


def block_end(lines, start):
    """A scalar's continuation lines are indented 6+ spaces."""
    end = start + 1
    while end < len(lines) and lines[end].strip() and indent_of(lines[end]) >= 6:
        end += 1
    return end


def find_value(lines, question_no, field, index):
    starts = [i for i, l in enumerate(lines) if l.startswith("  - question:")]
    q_start = starts[question_no - 1]
    q_end = starts[question_no] if question_no < len(starts) else len(lines)
    if field == "question":
        return q_start, block_end(lines, q_start), "  - question: "
    key = next(i for i in range(q_start, q_end) if lines[i] == f"    {field}:")
    items = [i for i in range(key + 1, q_end) if lines[i].startswith("    - ") or lines[i] == "    -"]
    # stop at the next key of this question
    next_key = next((i for i in range(key + 1, q_end) if indent_of(lines[i]) == 4 and not lines[i].lstrip().startswith("-")), q_end)
    items = [i for i in items if i < next_key]
    start = items[index]
    return start, block_end(lines, start), "    - "


def load_bank(text):
    body = "\n".join(l for l in text.splitlines() if not l.startswith(("%", "---")))
    return yaml.safe_load(body)["MonoBehaviour"]["questions"]


parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()

by_file = {}
for edit in EDITS:
    by_file.setdefault(edit[0], []).append(edit[1:])

for level, edits in by_file.items():
    path = os.path.join(CONTENT, f"{level} Questions.asset")
    with open(path, encoding="utf-8", newline="") as f:
        raw = f.read()
    newline = "\r\n" if "\r\n" in raw else "\n"
    lines = raw.split(newline)
    before = load_bank(raw)

    # apply bottom-up so earlier line numbers stay valid
    located = [(find_value(lines, q, field, idx), q, field, idx, value) for q, field, idx, value in edits]
    for (start, end, prefix), q, field, idx, value in sorted(located, key=lambda x: -x[0][0]):
        lines[start:end] = [prefix + yaml_quote(value)]

    new_raw = newline.join(lines)
    after = load_bank(new_raw)

    print(f"===== {level}")
    for q, field, idx, value in edits:
        old = before[q - 1][field] if idx is None else before[q - 1][field][idx]
        new = after[q - 1][field] if idx is None else after[q - 1][field][idx]
        assert new == value, (level, q, field, idx, new)
        print(f"Q{q} {field}{'' if idx is None else f'[{idx}]'}:\n  - {old!r}\n  + {new!r}")
    # nothing else in the bank may change
    for qi, (b, a) in enumerate(zip(before, after), 1):
        for key in b:
            if all(not (q == qi and field == key) for q, field, _, _ in edits):
                assert b[key] == a[key], (level, qi, key)
    assert len(before) == len(after)

    if args.apply:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(new_raw)

print("\nWritten." if args.apply else "\nPreview only. Add --apply to write the assets.")
