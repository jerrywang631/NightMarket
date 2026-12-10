"""
Translate candidate HAN texts to POJ without touching the DB, to pick the HAN
for a line before regenerating it.

    .venv\\Scripts\\python.exe research/regeneration/2026-11-11-greetings/try_han.py 你欲食啥物？ 欲買啥？
"""

import os
import sys
import time

REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, os.path.join(REPO_DIR, "backend"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from models.hok_translation import HokTranslation  # noqa: E402
from models.zh_convert import to_traditional  # noqa: E402

candidates = sys.argv[1:]
if not candidates:
    sys.exit("Pass one or more HAN candidates.")

translator = HokTranslation()
results = []
for han in candidates:
    t0 = time.time()
    try:
        poj = translator.translate(to_traditional(han), "POJ")
    except Exception as e:
        poj = f"ERROR {type(e).__name__}: {e}"
    results.append((han, poj, time.time() - t0))

print("\n=== Results ===")
for han, poj, s in results:
    print(f"{han}  ->  {poj}   ({s:.0f}s)")
