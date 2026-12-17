"""קיבוץ כתבות לסיפורים בקוד בלבד, לפי מילים משותפות. בלי בינה מלאכותית ובלי עלות."""
import hashlib
import re

NIQQUD = re.compile(r"[\u0591-\u05C7]")
WORD = re.compile(r"[\u05D0-\u05EAa-zA-Z0-9]+")
PREFIXES = "והבלמשכ"
STOP = set("""של את על עם זה זו גם לא כי אם או אך הוא היא הם הן אני אנחנו יש אין היה היו
יהיה כל עוד רק אחרי לפני בין תוך אל מה מי כך כמו אבל בו בה לו לה להם שלו שלה שלהם
אחד אחת שני שתי היום אתמול מחר הלילה הבוקר יותר פחות מאוד כבר עכשיו נגד דרך כדי""".split())

MIN_SHARED = 3        # לפחות 3 מילים משותפות
MIN_OVERLAP = 0.3     # ולפחות 30% מהמילים של הכתבה הקצרה
MAX_HOURS = 18        # כתבות בהפרש של עד 18 שעות


def tokens(text):
    out = set()
    for w in WORD.findall(NIQQUD.sub("", text or "")):
        if len(w) > 3 and w[0] in PREFIXES:
            w = w[1:]
            if len(w) > 3 and w[0] == "ה":  # "וה", "בה", "שה"
                w = w[1:]
        if len(w) >= 2 and w not in STOP:
            out.add(w)
    return out


def group(items, min_sources=3):
    toks = [tokens(it["title"] + " " + it["summary"][:250]) for it in items]
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            if a["source"] == b["source"] or abs(a["published"] - b["published"]) > MAX_HOURS * 3600:
                continue
            shared = len(toks[i] & toks[j])
            small = min(len(toks[i]), len(toks[j])) or 1
            if shared >= MIN_SHARED and shared / small >= MIN_OVERLAP:
                parent[find(i)] = find(j)

    groups = {}
    for i, it in enumerate(items):
        groups.setdefault(find(i), []).append(it)

    stories = []
    for members in groups.values():
        per_source = {}
        for it in sorted(members, key=lambda x: x["published"]):
            per_source.setdefault(it["source"], it)  # כתבה אחת לכל ערוץ: הראשונה
        if len(per_source) < min_sources:
            continue
        members = sorted(per_source.values(), key=lambda x: x["published"])
        sid = hashlib.sha1("|".join(sorted(i["id"] for i in members)).encode()).hexdigest()[:10]
        stories.append({"id": sid, "items": members, "title": members[0]["title"], "section": "חדשות"})
    return stories
