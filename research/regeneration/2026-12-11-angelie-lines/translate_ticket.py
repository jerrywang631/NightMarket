"""
Translate the fortune ticket sentence Angelie added to the tutorial vendor's
last line (n_a_1796859988379) into POJ, without touching the DB.

The tutorial lines keep a Mandarin translation_HAN (the Translate button shows it
as Mandarin) and POJ translated from it. The rest of the line is unchanged, so
only the new sentence goes through the translator; the whole line is translated
too, to compare. Output: candidates.txt next to this file.

    .venv\\Scripts\\python.exe research/regeneration/2026-12-11-angelie-lines/translate_ticket.py
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "backend")
sys.path.insert(0, BACKEND_DIR)
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from models.hok_translation import HokTranslation  # noqa: E402

FIRST = "好了，你已經準備好在夜市到處聊天了。"
REST = "去四處看看吧！還有更多東西等你發現！"
TICKET = [
    "這張幸運券送給你！它會放在你的背包裡，留著之後用！",
    "送你一張幸運券！會放在你的背包裡，之後用得到！",
]
INPUTS = TICKET + [FIRST + t + REST for t in TICKET]

if __name__ == "__main__":
    model = HokTranslation()
    lines = []
    for han in INPUTS:
        try:
            poj = model.translate(han, "POJ")
        except Exception as e:
            poj = f"(failed: {e})"
        lines.append(f"{han}\n  {poj}\n")
    with open(os.path.join(HERE, "candidates.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("\n".join(lines))
