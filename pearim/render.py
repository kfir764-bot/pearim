"""בניית האתר: קבצי HTML סטטיים במיתוג של פערים."""
import html
import os
import shutil
import time
from datetime import datetime, timezone, timedelta

IL = timezone(timedelta(hours=2))
e = html.escape


def hhmm(ts):
    return datetime.fromtimestamp(ts, IL).strftime("%H:%M")


def page(title, body, rel=""):
    today = datetime.now(IL)
    days = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]
    return f"""<!doctype html>
<html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Secular+One&family=Assistant:wght@400;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{rel}style.css">
</head><body>
<div class="topbar"><div class="wrap"><span>יום {days[today.weekday()]}, {today.strftime('%d.%m.%Y')}</span><span>עודכן לאחרונה ב-{today.strftime('%H:%M')}</span></div></div>
<header><div class="wrap"><a class="logo" href="{rel}index.html">פערים<span class="bars"><i></i><i></i></span></a>
<span class="tag">מי אמר מה. ואיפה זה לא מסתדר.</span></div></header>
<main class="wrap">{body}</main>
<footer><div class="wrap">פערים לא קובע מי צודק. אנחנו מראים מי דיווח מה ומתי, עם קישור לכל כתבה. פערים אינו קשור לכלי התקשורת המוזכרים ואינו ממומן על ידם. מצאתם טעות? <a href="mailto:fix@pearim.co.il">דווחו לנו</a> והתא יוסר לבדיקה.</div></footer>
</body></html>"""


def strip(story):
    cells = []
    for it in story["items"]:
        row = story["table"][it["id"]]
        gap = any(story["gaps"].get(k) for k in row)
        cells.append(f'<span class="{"g" if gap else "a"}"></span>')
    return '<span class="strip">' + "".join(cells) + "</span>"


def gap_text(n, sources):
    g = "כולם מסכימים" if n == 0 else ("פער אחד" if n == 1 else f"{n} פערים")
    return f"{sources} ערוצים, {g}"


def story_page(s):
    fields = s["fields"]
    head = "".join(f"<th>{e(f['label'])}</th>" for f in fields)
    rows = ""
    for it in sorted(s["items"], key=lambda x: x["published"]):
        row = s["table"][it["id"]]
        tds = ""
        for f in fields:
            c = row.get(f["key"])
            if not c:
                tds += '<td class="none">לא צוין</td>'
                continue
            val = e(c["value"])
            if s["gaps"].get(f["key"]):
                val = f'<span class="hl b">{val}</span>'
            if f["key"] in s["in_headline"].get(it["id"], ()):
                val += ' <span class="inh">בכותרת</span>'
            tds += f'<td title="ציטוט: {e(c["quote"])}">{val}</td>'
        rows += (f'<tr><td class="src">{e(it["source"])}</td>'
                 f'<td class="head"><a href="{e(it["url"])}" rel="nofollow noopener" target="_blank">{e(it["title"])}</a></td>'
                 f"<td>{hhmm(it['published'])}</td>{tds}</tr>")
    body = f"""<article>
<p class="meta"><b>{e(s['section'])}</b> {gap_text(s['gap_count'], len(s['items']))}</p>
<h1>{e(s['title'])}</h1>
<div class="tablewrap"><table>
<thead><tr><th rowspan="2">ערוץ</th><th rowspan="2" class="head">הכותרת שנכתבה</th><th rowspan="2">שעה</th><th colspan="{len(fields)}" class="grp">הנתונים שהוצגו</th></tr>
<tr class="sub">{head}</tr></thead><tbody>{rows}</tbody></table></div>
<p class="legend"><span class="hl">סימון ורוד</span> הערך שונה בין הערוצים. כל ערך מבוסס על ציטוט מהכתבה; מעבר עם העכבר מציג אותו.</p>
</article>"""
    return page(s["title"] + " | פערים", body, rel="../")


def index_page(stories):
    stories = sorted(stories, key=lambda s: (-s["gap_count"], -len(s["items"])))
    if not stories:
        return page("פערים", '<p class="empty">עוד אין סיפורים שדווחו בשלושה ערוצים לפחות. הדף מתעדכן אוטומטית.</p>')
    cards = "".join(
        f'<a class="card" href="s/{s["id"]}.html"><span class="sec">{e(s["section"])}</span>'
        f'<span class="t">{e(s["title"])}</span>{strip(s)}<span class="m">{gap_text(s["gap_count"], len(s["items"]))}</span></a>'
        for s in stories)
    top = "".join(
        f'<li><a href="s/{s["id"]}.html">{e(s["title"])}</a><span>{gap_text(s["gap_count"], len(s["items"]))}</span></li>'
        for s in stories[:5] if s["gap_count"])
    body = f"""<div class="cols"><section><h2>הסיפורים של היום</h2><div class="grid">{cards}</div></section>
<aside><h2>הכי שנויים במחלוקת</h2><ol>{top or '<li>היום כל הערוצים מסכימים.</li>'}</ol></aside></div>"""
    return page("פערים | מי אמר מה", body)


def write_site(stories, out_dir, static_dir):
    os.makedirs(os.path.join(out_dir, "s"), exist_ok=True)
    shutil.copy(os.path.join(static_dir, "style.css"), os.path.join(out_dir, "style.css"))
    for s in stories:
        with open(os.path.join(out_dir, "s", s["id"] + ".html"), "w", encoding="utf-8") as f:
            f.write(story_page(s))
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_page(stories))
