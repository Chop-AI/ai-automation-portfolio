import re
from datetime import datetime, timezone


MONTHS = {
    "de": {"jan": 1, "feb": 2, "mär": 3, "märz": 3, "apr": 4, "mai": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dez": 12},
    "pl": {"sty": 1, "lut": 2, "mar": 3, "kwi": 4, "maj": 5, "cze": 6, "lip": 7, "sie": 8, "wrz": 9, "paź": 10, "paz": 10, "lis": 11, "gru": 12},
    "fr": {"janv": 1, "févr": 2, "fevr": 2, "mars": 3, "avr": 4, "mai": 5, "juin": 6, "juil": 7, "août": 8, "aout": 8, "sept": 9, "oct": 10, "nov": 11, "déc": 12, "dec": 12},
    "es": {"ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6, "jul": 7, "ago": 8, "sept": 9, "sep": 9, "oct": 10, "nov": 11, "dic": 12},
    "en": {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12},
}

# Год и месяц стоят раньше коротких единиц: иначе «Jahr» читается как день.
RELATIVE = [
    (re.compile(r"(\d+)\s*(sekunde|sekunden|second|seconds|sekund|segundo|segundos|seconde|secondes)\b", re.I), 1 / 86400),
    (re.compile(r"(\d+)\s*(minute|minutes|minuten|minuta|minuty|minut|minuto|minutos|min\.?)\b", re.I), 1 / 1440),
    (re.compile(r"(\d+)\s*(stunde|stunden|std\.?|hour|hours|godzin|godz\.?|hora|horas|heure|heures)\b", re.I), 1 / 24),
    (re.compile(r"(\d+)\s*h\b", re.I), 1 / 24),
    (re.compile(r"(\d+)\s*(woche|wochen|week|weeks|tydzień|tygodnie|tygodni|tyg\.?|semana|semanas|semaine|semaines|sem\.?)\b", re.I), 7),
    # Верхняя граница месяца: «3 месяца» на YouTube может быть почти 4 месяцами.
    (re.compile(r"(\d+)\s*(?:monat|monate|monaten|month|months|miesiąc|miesiące|miesięcy|mies\.?|mes|meses|mois|m)\b", re.I), 31),
    (re.compile(r"(\d+)\s*m\.", re.I), 31),
    (re.compile(r"(\d+)\s*(jahr|jahre|jahren|year|years|rok|roku|lata|lat|año|años|an|ans)\b", re.I), 365),
    (re.compile(r"(\d+)\s*j\.", re.I), 365),
    (re.compile(r"(\d+)\s*(tag|tage|tagen|day|days|dzień|dni|días|dia|dias|jour|jours)\b", re.I), 1),
    (re.compile(r"(\d+)\s*[jd]\b", re.I), 1),
]


ZERO_VIEWS = re.compile(
    r"aucune vue|no views?|keine aufrufe|brak wyświet|sin vistas|sin visualizaciones|нет просмотр",
    re.I,
)
MILLION_UNIT = re.compile(
    r"^(millions?|millones|millionen|millón|millon|milionów|miliony|miliona|milion|mln|mio\.|mio|млн|m)(?:\b|(?=\s|$))",
    re.I,
)
THOUSAND_UNIT = re.compile(
    r"^(mille|mil|k|тыс\.|тыс|tysięcy|tysiące|tysiąca|tysiąc|tysiecy|tysiace|tysiaca|tysiac|tys\.|tys|tsd\.|tsd|thousand)(?:\b|(?=\s|$))",
    re.I,
)
BARE_THOUSAND = re.compile(
    r"^(mille|mil|tys\.|tys|tsd\.|tsd|тыс\.|тыс)(?:\b|(?=\s|$))",
    re.I,
)
VIDEO_COUNT = re.compile(
    r"(\d[\d\s\u00a0\u202f\u2009.,]*(?:\s*(?:k|mil|mille|tys\.|tys|tsd\.|tsd|тыс\.|тыс|mln|mio\.|mio|m)(?=\s))?)\s*(videos|video|vidéos|vidéo|vídeos|vídeo|wideo|filme|filmy|filmów|filmow|film|роликов|ролика|видео)\b",
    re.I,
)
VIEW_WORDS = re.compile(
    r"aufruf|views?|wyświet|vues?|vista|visualizaci|visualizaç|просмотр",
    re.I,
)


def parse_count(text):
    if text is None:
        return None
    raw = str(text).replace("\xa0", " ").replace("\u202f", " ").replace("\u2009", " ").strip()
    if not raw:
        return None
    if ZERO_VIEWS.search(raw):
        return 0
    if BARE_THOUSAND.search(raw) and not re.search(r"\d", raw):
        return 1000
    match = re.search(r"\d+(?: \d{3})*(?:[.,]\d+)?|\d[\d.,]*", raw)
    if not match:
        return None
    token = match.group(0).replace(" ", "")
    unit = raw[match.end():].lstrip(" .")
    multiplier = 1
    if MILLION_UNIT.search(unit):
        multiplier = 1_000_000
    elif THOUSAND_UNIT.search(unit):
        multiplier = 1_000
    if multiplier != 1:
        token = token.replace(",", ".")
        try:
            return int(round(float(token) * multiplier))
        except ValueError:
            return None
    if token.count(".") > 1 or (token.count(".") == 1 and len(token.split(".")[-1]) == 3 and "," not in token):
        token = token.replace(".", "")
    elif token.count(",") > 1 or (token.count(",") == 1 and len(token.split(",")[-1]) == 3 and "." not in token):
        token = token.replace(",", "")
    else:
        token = token.replace(",", ".")
    try:
        return int(float(token))
    except ValueError:
        return None


def parse_video_count(text):
    if not text:
        return None
    raw = str(text).replace("\xa0", " ").replace("\u202f", " ").replace("\u2009", " ")
    match = VIDEO_COUNT.search(raw)
    if not match:
        return None
    return parse_count(match.group(1))


def looks_like_views(text):
    return bool(text and VIEW_WORDS.search(str(text)))


def parse_duration(text):
    if not text:
        return None
    raw = str(text).strip()
    if re.fullmatch(r"\d{1,2}:\d{2}(?::\d{2})?", raw):
        parts = [int(part) for part in raw.split(":")]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    return None


def _month_number(token):
    month_token = token.strip(".").lower()
    for table in MONTHS.values():
        for key, value in table.items():
            if month_token.startswith(key):
                return value
    return None


def _days_since(year, month, day, now):
    try:
        published = datetime(year, month, day, tzinfo=timezone.utc)
    except ValueError:
        return None
    return max(0, (now - published).days)


def parse_age_days(text, now=None):
    if not text:
        return None
    raw = str(text).replace("\xa0", " ").replace("\u202f", " ").replace("\u2009", " ").strip().lower()
    now = now or datetime.now(timezone.utc)
    relative_context = bool(re.search(r"\b(vor|ago|temu|hace|il y a)\b", raw))
    if not relative_context:
        # «8,6 M» в карточке YouTube обычно означает миллионы просмотров,
        # а не восемь месяцев. Короткие единицы без контекста датой не считаем.
        if not re.search(r"\b(gestern|yesterday|wczoraj|ayer|hier)\b", raw) and not re.search(r"\d{4}", raw):
            return None
    if any(word in raw for word in ["stream", "premiere", "live", "gerade", "сейчас"]):
        if "vor" in raw or "ago" in raw or "temu" in raw or "hace" in raw or "il y a" in raw:
            pass
        elif "live" in raw or "premiere" in raw:
            return 0
    for pattern, days in RELATIVE:
        match = pattern.search(raw)
        if match:
            return int(float(match.group(1)) * days)
    if re.search(r"\b(gestern|yesterday|wczoraj|ayer|hier)\b", raw):
        return 1
    iso = re.search(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if iso:
        return _days_since(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)), now)
    numeric = re.search(r"\b(\d{1,2})[.\-/](\d{1,2})[.\-/](\d{4})\b", raw)
    if numeric:
        return _days_since(int(numeric.group(3)), int(numeric.group(2)), int(numeric.group(1)), now)
    absolute = re.search(r"(\d{1,2})[.\-/ ]\s*([a-zäöüéû\.]+)\.?\s*(\d{4})", raw)
    if absolute:
        month = _month_number(absolute.group(2))
        if month:
            return _days_since(int(absolute.group(3)), month, int(absolute.group(1)), now)
    english = re.search(r"\b([a-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})\b", raw)
    if english:
        month = _month_number(english.group(1))
        if month:
            return _days_since(int(english.group(3)), month, int(english.group(2)), now)
    return None


def walk(node, key, out):
    if isinstance(node, dict):
        if key in node:
            out.append(node[key])
        for value in node.values():
            walk(value, key, out)
    elif isinstance(node, list):
        for item in node:
            walk(item, key, out)


def text_of(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if "simpleText" in value:
            return value["simpleText"]
        if "content" in value and isinstance(value["content"], str):
            return value["content"]
        runs = value.get("runs")
        if isinstance(runs, list):
            return "".join(item.get("text", "") for item in runs)
    return ""


def extract_json_object(html, marker):
    start = html.find(marker)
    if start < 0:
        return None
    brace = html.find("{", start)
    if brace < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for index in range(brace, len(html)):
        char = html[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return html[brace:index + 1]
    return None
