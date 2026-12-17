"""חילוץ עובדות ואימות כל טענה מול הטקסט המקורי.

כלל העל: טענה שהקוד לא מוצא את הציטוט שלה בכתבה, לא מוצגת.
"""
import json
import re

BATCH = 6  # כמה סיפורים בבקשה אחת

EXTRACT_PROMPT = """לפניך כמה סיפורי חדשות. בכל סיפור יש כתבות מערוצים ישראליים שונים על אותו אירוע.
לכל סיפור:
1. כתוב כותרת קצרה, עובדתית וניטרלית, בלי שיפוט ובלי מילים טעונות, ובחר מדור. אל תשתמש במילים "טעה", "טעות", "שקר", "סתירה", "תיקן" או "תיקון". כשערוצים מדווחים אחרת, כתוב "גרסה שונה" או "עודכן ב-".
2. בחר עד 4 עובדות מרכזיות שאפשר להשוות בין הכתבות (מספרים, מקום, סיבה, מי אחראי, מה יקרה הלאה).
3. לכל כתבה ולכל עובדה שהכתבה מציינת: ערך קצר, וציטוט מהכתבה שהועתק אות באות, בלי לשנות, להוסיף או להשמיט אף אות.
4. אם כתבה לא מציינת עובדה, אל תחזיר עבורה כלום. אסור לנחש ואסור להשלים.
אם כתבה מסוימת עוסקת באירוע אחר, השמט אותה ("exclude").

החזר JSON בלבד:
{{"stories":[{{"story_id":"...","title":"...","section":"פוליטיקה|ביטחון|כלכלה|חדשות בארץ|עולם|אחר","exclude":["item_id"],"fields":[{{"key":"f1","label":"..."}}],"claims":[{{"item_id":"...","field":"f1","value":"...","quote":"..."}}]}}]}}

הסיפורים:
{stories}"""

CHECK_PROMPT = """בדוק כל זוג: האם הציטוט אומר במפורש את הערך? ענה "yes" רק אם כן, בלי להסיק.
החזר JSON בלבד: {{"results":[{{"i":0,"ok":"yes|no"}}]}}

{pairs}"""

NIQQUD = re.compile(r"[\u0591-\u05C7]")


def norm(s):
    s = NIQQUD.sub("", s or "")
    s = re.sub(r"[\"'״׳“”‘’`]", "", s)
    s = re.sub(r"[‐-―−-]", "-", s)
    return re.sub(r"\s+", " ", s).strip()


def item_text(it):
    return norm(" ".join([it["title"], it["summary"], it.get("text", "")]))


def _stories_for_prompt(stories):
    return json.dumps([{"story_id": s["id"], "items": [
        {"item_id": it["id"], "source": it["source"], "title": it["title"],
         "text": (it["summary"] + " " + it.get("text", ""))[:3000]} for it in s["items"]]}
        for s in stories], ensure_ascii=False)


def extract(stories, llm, checker=None, min_sources=3):
    """שולח את הסיפורים בקבוצות, ומחזיר רק סיפורים שעברו אימות."""
    out, errors = [], []
    for k in range(0, len(stories), BATCH):
        chunk = stories[k:k + BATCH]
        try:
            res = llm(EXTRACT_PROMPT.format(stories=_stories_for_prompt(chunk)))
        except Exception as e:
            errors.append(f"extract: {e}")
            continue
        by_id = {r.get("story_id"): r for r in res.get("stories", [])}
        for s in chunk:
            r = by_id.get(s["id"])
            if not r:
                continue
            excl = set(r.get("exclude", []))
            s = {**s, "items": [it for it in s["items"] if it["id"] not in excl]}
            if len(s["items"]) < min_sources:
                continue
            s["title"] = r.get("title") or s["title"]
            s["section"] = r.get("section") or s["section"]
            out.append(verify(s, r.get("fields", []), r.get("claims", []), checker))
    return out, errors


def verify(story, fields, claims, checker=None):
    items = story["items"]
    by_id = {it["id"]: it for it in items}
    fields = fields[:4]
    field_keys = {f["key"] for f in fields}

    # שלב 1: בדיקת קוד. הציטוט חייב להופיע בכתבה (אחרי השוואת ניקוד, מקפים ומרכאות).
    candidates, dropped = [], []
    for c in claims:
        it = by_id.get(c.get("item_id"))
        q = norm(c.get("quote", ""))
        if not it or c.get("field") not in field_keys or len(q) < 4 or q not in item_text(it):
            dropped.append({**c, "reason": "quote_not_found"})
        else:
            candidates.append(c)

    # שלב 2 (רק אם יש מכסה): מודל נפרד בודק שהציטוט אומר את הערך.
    verified = candidates
    if candidates and checker:
        try:
            pairs = "\n".join(f'{i}. ערך: "{c["value"]}" | ציטוט: "{c["quote"]}"' for i, c in enumerate(candidates))
            ok = {r.get("i"): r.get("ok") == "yes" for r in checker(CHECK_PROMPT.format(pairs=pairs)).get("results", [])}
            verified = [c for i, c in enumerate(candidates) if ok.get(i)]
            dropped += [{**c, "reason": "not_supported"} for i, c in enumerate(candidates) if not ok.get(i)]
        except Exception:
            pass  # אין מכסה לבדיקה השנייה: נשארת בדיקת הקוד

    table = {it["id"]: {} for it in items}
    for c in verified:
        table[c["item_id"]].setdefault(c["field"], c)
    fields = [f for f in fields if any(f["key"] in row for row in table.values())]

    gaps = {}
    for f in fields:
        vals = {norm_value(table[i][f["key"]]["value"]) for i in table if f["key"] in table[i]}
        gaps[f["key"]] = len(vals) > 1

    # מה הובלט בכותרת: בדיקת קוד, הציטוט נמצא בתוך הכותרת.
    in_headline = {i: [k for k, c in row.items() if norm(c["quote"]) in norm(by_id[i]["title"])] for i, row in table.items()}

    story.update(fields=fields, table=table, gaps=gaps, in_headline=in_headline,
                 gap_count=sum(gaps.values()), dropped=dropped)
    return story


def norm_value(v):
    v = norm(v).replace(",", "")
    nums = re.findall(r"\d+(?:\.\d+)?", v)
    if nums:
        n = float(nums[0])
        if "אלף" in v:
            n *= 1000
        if "מיליון" in v:
            n *= 1_000_000
        return f"#{n:g}"
    return v
