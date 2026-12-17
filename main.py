"""פערים: ריצה אחת של כל התהליך. GitHub Actions מריץ את זה פעם בשעה.

שימוש:
  python main.py           ריצה אמיתית (צריך לפחות מפתח אחד, למשל GEMINI_API_KEY)
  python main.py --demo    ריצת ניסיון על נתוני דוגמה, בלי אינטרנט ובלי מפתח
"""
import json
import os
import sys
import time

from pearim import build, cluster, fetch, render

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SITE = os.path.join(HERE, "site")
WINDOW = 24 * 3600  # משווים כתבות מה-24 שעות האחרונות


def load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(obj, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def main(demo=False):
    if demo:
        from pearim import demo as d
        items, errors, llm, cache = d.ITEMS, [], d.fake_llm, {}
    else:
        from pearim.llm import ask_json
        llm = ask_json
        new, errors = fetch.fetch_all(os.path.join(HERE, "feeds.json"),
                                      fetch_full_text=os.environ.get("FETCH_FULL_TEXT") == "1")
        known = {it["id"]: it for it in load(os.path.join(DATA, "items.json"), [])}
        for it in new:
            known.setdefault(it["id"], it)
        items = [it for it in known.values() if it["published"] > time.time() - WINDOW]
        save(os.path.join(DATA, "items.json"), items)
        cache = load(os.path.join(DATA, "stories.json"), {})

    # 1. קיבוץ בקוד: חינם, בלי בינה מלאכותית.
    groups = cluster.group(items)
    # 2. רק סיפורים חדשים או שהצטרפה אליהם כתבה נשלחים לבינה מלאכותית.
    todo = [s for s in groups if s["id"] not in cache]
    checker = llm if os.environ.get("PEARIM_DOUBLE_CHECK") == "1" else None
    fresh, errs = build.extract(todo, llm, checker) if todo else ([], [])
    errors += errs

    live_ids = {s["id"] for s in groups}
    stories = {sid: s for sid, s in cache.items() if sid in live_ids}
    stories.update({s["id"]: s for s in fresh})
    if not demo:
        save(os.path.join(DATA, "stories.json"), stories)

    render.write_site(list(stories.values()), SITE, os.path.join(HERE, "static"))
    dropped = sum(len(s.get("dropped", [])) for s in fresh)
    print(f"{len(items)} כתבות, {len(groups)} סיפורים, {len(todo)} נשלחו לעיבוד, "
          f"{len(stories)} באתר, {dropped} טענות נפסלו באימות")
    if not demo:
        from pearim.llm import LAST_USED
        if LAST_USED:
            print("ענו:", ", ".join(LAST_USED))
    for err in errors:
        print("שגיאה:", err)


if __name__ == "__main__":
    main(demo="--demo" in sys.argv)
