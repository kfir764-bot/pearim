"""קריאות לבינה מלאכותית, עם מעבר אוטומטי בין ספקים.

הסדר נקבע ב-PEARIM_PROVIDERS (ברירת מחדל: gemini,groq,openrouter,claude).
ספק בלי מפתח מדולג. ספק שנכשל (למשל המכסה נגמרה) מעביר לבא בתור.
"""
import json
import os
import re
import urllib.request

LAST_USED = []  # לדוח: איזה ספק ענה בכל בקשה


def _post(url, body, headers, timeout=180):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _parse(text):
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no JSON in model reply")
    return json.loads(m.group(0))


def gemini(prompt):
    model = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
    data = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                 {"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"responseMimeType": "application/json", "temperature": 0}},
                 {"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])


def _openai_style(url, key_env, model_env):
    def call(prompt):
        model = os.environ.get(model_env)
        if not model:
            raise KeyError(model_env)
        data = _post(url, {"model": model, "temperature": 0,
                           "messages": [{"role": "user", "content": prompt}]},
                     {"authorization": "Bearer " + os.environ[key_env]})
        return data["choices"][0]["message"]["content"]
    return call


def claude(prompt):
    data = _post("https://api.anthropic.com/v1/messages",
                 {"model": os.environ.get("CLAUDE_MODEL") or "claude-sonnet-5-5", "max_tokens": 8000,
                  "messages": [{"role": "user", "content": prompt}]},
                 {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
    return "".join(b.get("text", "") for b in data["content"])


PROVIDERS = {
    "gemini": ("GEMINI_API_KEY", gemini),
    "groq": ("GROQ_API_KEY", _openai_style("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", "GROQ_MODEL")),
    "openrouter": ("OPENROUTER_API_KEY", _openai_style("https://openrouter.ai/api/v1/chat/completions", "OPENROUTER_API_KEY", "OPENROUTER_MODEL")),
    "claude": ("ANTHROPIC_API_KEY", claude),
}


def ask_json(prompt):
    order = os.environ.get("PEARIM_PROVIDERS", "gemini,groq,openrouter,claude").split(",")
    errors = []
    for name in (n.strip() for n in order):
        key_env, fn = PROVIDERS.get(name, (None, None))
        if not fn or not os.environ.get(key_env):
            continue
        try:
            result = _parse(fn(prompt))
            LAST_USED.append(name)
            return result
        except Exception as e:  # מכסה נגמרה, תקלה, או תשובה לא תקינה: עוברים לבא
            errors.append(f"{name}: {e}")
    raise RuntimeError("כל הספקים נכשלו: " + " | ".join(errors) if errors else "לא הוגדר אף מפתח")
