import re
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


FONT_NAME = "Segoe UI"

# Спокойная современная палитра без визуального шума
FILL_BANNER = PatternFill("solid", fgColor="1E293B")      # Глубокий графит
FILL_HEADER = PatternFill("solid", fgColor="334155")      # Спокойный сланец
FILL_SUBHEADER = PatternFill("solid", fgColor="F1F5F9")   # Светлый серый

FILL_GROUP_MULTI = PatternFill("solid", fgColor="DCFCE7")    # Мягкий зелёный (2+ канала в поднише)
FILL_GROUP_SINGLE = PatternFill("solid", fgColor="F1F5F9")   # Светлый серо-голубой (одиночные)
FILL_GROUP_MANUAL = PatternFill("solid", fgColor="F3E8FF")   # Мягкий лавандовый (крупные / вручную)
FILL_GROUP_MIXED = PatternFill("solid", fgColor="FEF3C7")    # Мягкий кремово-жёлтый (смешанные)

FILL_ZEBRA = PatternFill("solid", fgColor="F8FAFC")
FILL_WHITE = PatternFill("solid", fgColor="FFFFFF")

FILL_SCORE_HIGH = PatternFill("solid", fgColor="DCFCE7")
FILL_SCORE_MID = PatternFill("solid", fgColor="FEF3C7")
FILL_SCORE_LOW = PatternFill("solid", fgColor="FEE2E2")

FILL_WARN = PatternFill("solid", fgColor="FEF3C7")
FILL_OK_SOFT = PatternFill("solid", fgColor="ECFDF5")
FILL_ERR_SOFT = PatternFill("solid", fgColor="FEE2E2")
FILL_INFO_SOFT = PatternFill("solid", fgColor="EFF6FF")

FONT_BANNER = Font(name=FONT_NAME, size=14, bold=True, color="FFFFFF")
FONT_BANNER_SUB = Font(name=FONT_NAME, size=9.5, color="CBD5E1")
FONT_HEADER = Font(name=FONT_NAME, size=9.5, bold=True, color="FFFFFF")

FONT_GROUP_MULTI = Font(name=FONT_NAME, size=10.5, bold=True, color="166534")
FONT_GROUP_SINGLE = Font(name=FONT_NAME, size=10.5, bold=True, color="334155")
FONT_GROUP_MANUAL = Font(name=FONT_NAME, size=10.5, bold=True, color="6B21A8")
FONT_GROUP_MIXED = Font(name=FONT_NAME, size=10.5, bold=True, color="92400E")

FONT_BOLD = Font(name=FONT_NAME, size=9.5, bold=True, color="0F172A")
FONT_NORMAL = Font(name=FONT_NAME, size=9.5, color="1E293B")
FONT_MUTED = Font(name=FONT_NAME, size=9, color="64748B")
FONT_LINK = Font(name=FONT_NAME, size=9.5, color="1D4ED8", underline="single")
FONT_LINK_BOLD = Font(name=FONT_NAME, size=9.5, bold=True, color="1D4ED8", underline="single")

FONT_GREEN = Font(name=FONT_NAME, size=9.5, bold=True, color="166534")
FONT_AMBER = Font(name=FONT_NAME, size=9.5, bold=True, color="92400E")
FONT_RED = Font(name=FONT_NAME, size=9.5, bold=True, color="991B1B")
FONT_BLUE = Font(name=FONT_NAME, size=9.5, bold=True, color="1E40AF")
FONT_PURPLE = Font(name=FONT_NAME, size=9.5, bold=True, color="6B21A8")

GRID_SIDE = Side(style="thin", color="E2E8F0")
ACCENT_SIDE = Side(style="medium", color="94A3B8")
BORDER_CELL = Border(left=GRID_SIDE, right=GRID_SIDE, top=GRID_SIDE, bottom=GRID_SIDE)
BORDER_GROUP = Border(left=GRID_SIDE, right=GRID_SIDE, top=ACCENT_SIDE, bottom=GRID_SIDE)

ALIGN_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
ALIGN_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_RIGHT = Alignment(horizontal="right", vertical="center", wrap_text=False)

MONTH_MAP = {
    # en / es / fr / de / pl / ru (abbreviated and full stems)
    "jan": 1, "ene": 1, "janv": 1, "sty": 1, "янв": 1,
    "feb": 2, "fev": 2, "fév": 2, "lut": 2, "фев": 2,
    "mar": 3, "mär": 3, "mrz": 3, "mars": 3, "мар": 3,
    "apr": 4, "abr": 4, "avr": 4, "kwi": 4, "апр": 4,
    "may": 5, "mai": 5, "maj": 5, "май": 5, "мая": 5,
    "jun": 6, "juin": 6, "cze": 6, "июн": 6,
    "jul": 7, "juil": 7, "lip": 7, "июл": 7,
    "aug": 8, "ago": 8, "aoû": 8, "aou": 8, "sie": 8, "авг": 8,
    "sep": 9, "sept": 9, "wrz": 9, "сен": 9,
    "oct": 10, "okt": 10, "paź": 10, "paz": 10, "окт": 10,
    "nov": 11, "lis": 11, "ноя": 11,
    "dec": 12, "dic": 12, "déc": 12, "dez": 12, "gru": 12, "дек": 12,
}


def safe_name(niche):
    cleaned = re.sub(r'[<>:"/\\|?*]', " ", niche or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "Поиск ниши"


def excel_report_path(root, niche, country=""):
    folder = Path(root) / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d")
    base = safe_name(niche)
    if country:
        base = f"{base} {safe_name(country)}"
    path = folder / f"{base} {stamp}.xlsx"
    if path.exists():
        stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
        path = folder / f"{base} {stamp}.xlsx"
    counter = 2
    while path.exists():
        path = folder / f"{base} {stamp} ({counter}).xlsx"
        counter += 1
    return path


def compute_channel_score(channel):
    """Прозрачная оценка 1.0–10.0 по реальным метрикам и оценкам ИИ."""
    subs = channel.get("subscribers") or 0
    proof = channel.get("proof") or {}
    proof_views = proof.get("views") or max((v for v in (channel.get("views") or []) if v is not None), default=0)
    beats = int(channel.get("beats") or 0)
    ratio = (proof_views / subs) if subs > 0 else 0.0

    # 1. Превышение просмотров над подписчиками (до 3.0)
    if beats >= 3 or ratio >= 3.0:
        viral_pts = 3.0
    elif beats == 2 or ratio >= 2.0:
        viral_pts = 2.4
    elif beats >= 1 or ratio > 1.0:
        viral_pts = 1.7
    else:
        viral_pts = 0.5

    # 2. Размер канала (ориентир 25–60 тыс., хорошо 15–100 тыс., до 2.0)
    if 25_000 <= subs <= 60_000:
        size_pts = 2.0
    elif 15_000 <= subs < 25_000 or 60_000 < subs <= 100_000:
        size_pts = 1.6
    elif 10_000 <= subs < 15_000:
        size_pts = 1.2
    else:
        size_pts = 0.8

    # 3. Частота и длительность (до 2.0)
    freq_val = (channel.get("frequency") or {}).get("per_week")
    if freq_val is not None and freq_val >= 1.0:
        freq_pts = 1.0
    elif freq_val is not None and freq_val >= 0.5:
        freq_pts = 0.6
    else:
        freq_pts = 0.3

    dur = channel.get("typical_duration_sec") or 0
    if 15 * 60 <= dur <= 25 * 60:
        dur_pts = 1.0
    elif 10 * 60 <= dur <= 35 * 60:
        dur_pts = 0.7
    else:
        dur_pts = 0.4

    # 4. Оценки ИИ по превью, кадрам и языку (до 3.0)
    scores = channel.get("scores") or {}
    ai_vals = [scores.get(k) for k in ("thumbnail", "frames", "language") if isinstance(scores.get(k), (int, float))]
    ai_pts = (sum(ai_vals) / (len(ai_vals) * 10.0)) * 3.0 if ai_vals else 1.8

    total = viral_pts + size_pts + freq_pts + dur_pts + ai_pts
    # Лицо ведущего на превью — нежелательно (-1.5 балла, не отказ)
    if channel.get("face_on_thumbnail"):
        total -= 1.5
    if channel.get("verified") or subs > 100_000:
        total -= 0.7
    if channel.get("relaxed"):
        total -= 0.5
    return round(max(1.0, min(10.0, total)), 1)


def format_joined_date(raw):
    text = (raw or "").strip()
    if not text:
        return "—"
    m_iso = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m_iso:
        return f"{m_iso.group(3)}.{m_iso.group(2)}.{m_iso.group(1)}"
    m_dot = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", text)
    if m_dot:
        return f"{int(m_dot.group(1)):02d}.{int(m_dot.group(2)):02d}.{m_dot.group(3)}"
    # Ищем день, слово-месяц и год в любом порядке (ES/DE/FR/PL/EN/RU)
    m_year = re.search(r"\b(20\d{2}|19\d{2})\b", text)
    if not m_year:
        return text
    year = m_year.group(1)
    rest = text[: m_year.start()] + " " + text[m_year.end() :]
    month = None
    for token in re.findall(r"[a-zA-Zäöüßéèêëàâçôùûüáíóúñąćęłńóśźżа-яА-ЯёЁ]+", rest.lower()):
        for stem, num in MONTH_MAP.items():
            if token.startswith(stem):
                month = num
                break
        if month:
            break
    m_day = re.search(r"\b(\d{1,2})\b", rest)
    if month and m_day:
        return f"{int(m_day.group(1)):02d}.{month:02d}.{year}"
    if month:
        return f"{month:02d}.{year}"
    return year


def _minutes_text(seconds):
    if not seconds:
        return "—"
    return f"{int(round(seconds / 60))} мин"


def _freq_text(freq):
    if not isinstance(freq, dict):
        return "—"
    per_week = freq.get("per_week")
    if per_week is not None:
        return f"{per_week:.1f} в неделю"
    return freq.get("text") or "—"


def _source_text(source):
    mapping = {
        "поиск": "Поиск",
        "поиск (волна 2)": "Поиск (волна 2)",
        "похожие": "Похожие ролики",
        "главная": "Главная YouTube",
    }
    return mapping.get((source or "").lower(), source or "—")


def _human_notes(channel):
    bits = []
    for note in channel.get("notes") or []:
        low = note.lower()
        if "лицо на превью" in low:
            # Уже вынесено в отдельный столбец «Лицо на превью»
            continue
        clean = (
            note.replace("подписчиков около 20 тысяч", "Около 20 тыс. подписчиков")
            .replace("подписчиков меньше целевых 30 тысяч", "Меньше 30 тыс. подписчиков")
            .replace("подписчиков больше целевых 50 тысяч", "Больше 50 тыс. подписчиков")
            .replace("длительность вне ориентира 15–25 минут", "Длительность вне 15–25 минут")
            .replace("редкий выход роликов", "Редкий выход роликов")
            .replace("на канале есть галочка", "Есть галочка верификации")
            .replace("больше 100 тысяч подписчиков", "Больше 100 тыс. подписчиков")
        )
        if clean:
            clean = clean[0].upper() + clean[1:]
        if clean and clean not in bits:
            bits.append(clean)
    return "; ".join(bits[:4]) or "Без замечаний"


def _reject_reason_label(reason):
    low = (reason or "").lower()
    if "слишком мало подписчиков" in low:
        return "Меньше 10 тыс. подписчиков"
    if "меньше пяти" in low or "нет обычных роликов" in low:
        return "Меньше 5 подходящих роликов"
    if "не относится к заданной нише" in low:
        return "Другая тема"
    if "язык канала не совпадает" in low or "язык ролика не совпадает" in low:
        return "Другой язык"
    if "не держит одну поднишу" in low:
        return "Разные темы на канале"
    if "слайды" in low or "картинки" in low:
        return "Слайд-шоу больше 33%"
    if "детский" in low:
        return "Детский контент"
    if "не набрал больше просмотров" in low:
        return "Просмотры ниже подписчиков"
    if "визуальн" in low or "не удалось прочитать" in low:
        return "Не удалось проверить кадры"
    return "Не прошёл отбор"


def _apply_score_style(cell, score):
    cell.number_format = "0.0"
    cell.alignment = ALIGN_CENTER
    if score is None:
        cell.value = "—"
        cell.font = FONT_MUTED
        return
    cell.value = float(score)
    if score >= 7.5:
        cell.fill = FILL_SCORE_HIGH
        cell.font = FONT_GREEN
    elif score >= 5.5:
        cell.fill = FILL_SCORE_MID
        cell.font = FONT_AMBER
    else:
        cell.fill = FILL_SCORE_LOW
        cell.font = FONT_RED


def _apply_outcome_style(cell, status):
    cell.value = status
    cell.alignment = ALIGN_CENTER
    low = (status or "").lower()
    if "прошёл" in low:
        cell.fill = FILL_OK_SOFT
        cell.font = FONT_GREEN
    elif "вручную" in low or "решение" in low:
        cell.fill = FILL_GROUP_MANUAL
        cell.font = FONT_PURPLE
    elif "смешан" in low:
        cell.fill = FILL_WARN
        cell.font = FONT_AMBER
    elif "отсеян" in low or "ошиб" in low or "сбой" in low:
        cell.fill = FILL_ERR_SOFT
        cell.font = FONT_RED
    else:
        cell.fill = FILL_SUBHEADER
        cell.font = FONT_NORMAL


def _apply_face_style(cell, face_flag):
    cell.alignment = ALIGN_CENTER
    if face_flag is True:
        cell.value = "Есть (−1.5)"
        cell.fill = FILL_WARN
        cell.font = FONT_AMBER
    elif face_flag is False:
        cell.value = "Нет"
        cell.font = FONT_GREEN
    else:
        cell.value = "—"
        cell.font = FONT_MUTED


def _set_hyperlink(cell, text, url, bold=False):
    cell.value = text or url or "—"
    if url and str(url).startswith("http"):
        cell.hyperlink = str(url)
        cell.font = FONT_LINK_BOLD if bold else FONT_LINK
    else:
        cell.font = FONT_BOLD if bold else FONT_NORMAL


def _style_header_row(ws, row_idx, titles):
    ws.row_dimensions[row_idx].height = 30
    for col_idx, title in enumerate(titles, start=1):
        cell = ws.cell(row=row_idx, column=col_idx, value=title)
        cell.fill = FILL_HEADER
        cell.font = FONT_HEADER
        cell.alignment = ALIGN_CENTER
        cell.border = BORDER_CELL


def _set_col_widths(ws, widths):
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width


def _configure_print(ws):
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0


def _write_group_banner(ws, row_idx, ncols, text, fill, font):
    ws.merge_cells(start_row=row_idx, start_column=1, end_row=row_idx, end_column=ncols)
    ws.row_dimensions[row_idx].height = 28
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = fill
        cell.border = BORDER_GROUP
    lead = ws.cell(row=row_idx, column=1, value=text)
    lead.font = font
    lead.alignment = Alignment(horizontal="left", vertical="center", indent=1)


def _write_channel_row(ws, row_idx, channel, include_outcome=False, outcome_label="", zebra=False):
    notes_text = _human_notes(channel)
    ws.row_dimensions[row_idx].height = 36 if len(notes_text) > 55 else 28
    row_fill = FILL_ZEBRA if zebra else FILL_WHITE

    subs = channel.get("subscribers") or 0
    proof = channel.get("proof") or {}
    proof_views = proof.get("views")
    if proof_views is None:
        proof_views = max((v for v in (channel.get("views") or []) if v is not None), default=None)
    ratio = (proof_views / subs) if (subs and proof_views is not None) else None
    score = channel.get("score")
    if score is None:
        score = compute_channel_score(channel)
    beats = channel.get("beats")
    beats_text = f"{beats} из 5" if beats is not None else "—"

    offset = 1 if include_outcome else 0
    ncols = 13 + offset
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = row_fill
        cell.border = BORDER_CELL
        cell.font = FONT_NORMAL

    if include_outcome:
        _apply_outcome_style(ws.cell(row=row_idx, column=1), outcome_label)

    # 1. Подниша
    c_sub = ws.cell(row=row_idx, column=1 + offset, value=channel.get("subniche") or "—")
    c_sub.font = FONT_BOLD
    c_sub.alignment = ALIGN_LEFT

    # 2. Оценка
    _apply_score_style(ws.cell(row=row_idx, column=2 + offset), score)

    # 3. Канал (кликабельная ссылка)
    c_ch = ws.cell(row=row_idx, column=3 + offset)
    _set_hyperlink(c_ch, channel.get("title") or channel.get("url"), channel.get("url"), bold=True)
    c_ch.alignment = ALIGN_LEFT

    # 4. Подписчики
    c_subs = ws.cell(row=row_idx, column=4 + offset, value=subs if subs else None)
    c_subs.number_format = "#,##0"
    c_subs.alignment = ALIGN_RIGHT

    # 5. Просмотры ролика (число + кликабельная ссылка на лучший ролик)
    c_proof = ws.cell(row=row_idx, column=5 + offset)
    if proof_views is not None:
        c_proof.value = int(proof_views)
        c_proof.number_format = "#,##0"
        if proof.get("url") and str(proof["url"]).startswith("http"):
            c_proof.hyperlink = str(proof["url"])
            c_proof.font = FONT_LINK
        else:
            c_proof.font = FONT_NORMAL
    else:
        _set_hyperlink(c_proof, "Открыть ролик", proof.get("url"))
    c_proof.alignment = ALIGN_RIGHT

    # 6. Во сколько раз выше подписчиков
    c_ratio = ws.cell(row=row_idx, column=6 + offset, value=round(ratio, 1) if ratio is not None else None)
    c_ratio.number_format = '0.0"×"'
    c_ratio.alignment = ALIGN_CENTER
    if ratio is not None and ratio >= 2.0:
        c_ratio.font = FONT_GREEN

    # 7. Удачных роликов из 5
    c_beats = ws.cell(row=row_idx, column=7 + offset, value=beats_text)
    c_beats.alignment = ALIGN_CENTER

    # 8. Лицо на превью
    _apply_face_style(ws.cell(row=row_idx, column=8 + offset), channel.get("face_on_thumbnail"))

    # 9. Частота выхода
    c_freq = ws.cell(row=row_idx, column=9 + offset, value=_freq_text(channel.get("frequency")))
    c_freq.alignment = ALIGN_CENTER

    # 10. Длительность
    c_dur = ws.cell(row=row_idx, column=10 + offset, value=_minutes_text(channel.get("typical_duration_sec")))
    c_dur.alignment = ALIGN_CENTER

    # 11. Создан
    c_joined = ws.cell(row=row_idx, column=11 + offset, value=format_joined_date(channel.get("joined")))
    c_joined.alignment = ALIGN_CENTER
    c_joined.font = FONT_MUTED

    # 12. Источник
    c_src = ws.cell(row=row_idx, column=12 + offset, value=_source_text(channel.get("source")))
    c_src.alignment = ALIGN_CENTER
    c_src.font = FONT_MUTED

    # 13. Комментарий
    c_notes = ws.cell(row=row_idx, column=13 + offset, value=notes_text)
    c_notes.alignment = ALIGN_LEFT
    c_notes.font = FONT_MUTED


def _build_summary_sheet(wb, payload):
    ws = wb.active
    ws.title = "Сводка"
    ws.views.sheetView[0].showGridLines = True

    # Шапка-баннер (6 столбцов A..F)
    ws.merge_cells("A1:F1")
    ws.row_dimensions[1].height = 36
    for c in range(1, 7):
        ws.cell(row=1, column=c).fill = FILL_BANNER
    title_cell = ws.cell(
        row=1,
        column=1,
        value=f"Анализ YouTube-ниши: {payload['niche']} — {payload['country']} ({payload['language_name']})",
    )
    title_cell.font = FONT_BANNER
    title_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)

    ws.merge_cells("A2:F2")
    ws.row_dimensions[2].height = 22
    for c in range(1, 7):
        ws.cell(row=2, column=c).fill = FILL_BANNER
    sub_parts = [f"Дата проверки: {payload['checked_at']}"]
    if payload.get("subniche"):
        sub_parts.append(f"Заданная подниша: {payload['subniche']}")
    if payload.get("incomplete"):
        sub_parts.append(f"Внимание: {payload['incomplete']}")
    else:
        sub_parts.append("Статус: завершено без ошибок")
    sub_cell = ws.cell(row=2, column=1, value="   |   ".join(sub_parts))
    sub_cell.font = FONT_BANNER_SUB
    sub_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)

    stats = payload.get("stats") or {}
    multi_groups = payload.get("confirmed") or []
    candidates = payload.get("candidates") or []
    passed = payload.get("passed") or []
    primary = payload.get("primary_passed") or []
    review = payload.get("review") or []
    relaxed = payload.get("relaxed_passed") or []
    tech = payload.get("technical_errors") or []

    total_directions = len(multi_groups) + len(candidates)

    # 6 чистых KPI-карточек (без аббревиатур!)
    kpis = [
        ("Прошли финальный отбор", len(passed), FILL_OK_SOFT if passed else FILL_SUBHEADER, FONT_GREEN if passed else FONT_BOLD),
        ("Прошли первичный отбор", len(primary), FILL_INFO_SOFT if primary else FILL_SUBHEADER, FONT_BLUE if primary else FONT_BOLD),
        ("Найдено направлений", total_directions, FILL_OK_SOFT if total_directions else FILL_SUBHEADER, FONT_GREEN if total_directions else FONT_BOLD),
        ("На проверку вручную", len(review) + len(relaxed), FILL_GROUP_MANUAL if (review or relaxed) else FILL_SUBHEADER, FONT_PURPLE if (review or relaxed) else FONT_BOLD),
        ("Проверено каналов", stats.get("channels_checked", 0), FILL_SUBHEADER, FONT_BOLD),
        ("Технических ошибок", len(tech), FILL_ERR_SOFT if tech else FILL_OK_SOFT, FONT_RED if tech else FONT_GREEN),
    ]
    ws.row_dimensions[4].height = 24
    ws.row_dimensions[5].height = 30
    for idx, (label, val, fill, font) in enumerate(kpis, start=1):
        c_lbl = ws.cell(row=4, column=idx, value=label)
        c_lbl.fill = FILL_SUBHEADER
        c_lbl.font = Font(name=FONT_NAME, size=9, bold=True, color="475569")
        c_lbl.alignment = ALIGN_CENTER
        c_lbl.border = BORDER_CELL

        c_val = ws.cell(row=5, column=idx, value=val)
        c_val.fill = fill
        c_val.font = Font(name=FONT_NAME, size=14, bold=True, color=font.color)
        c_val.alignment = ALIGN_CENTER
        c_val.number_format = "#,##0"
        c_val.border = BORDER_CELL

    # Таблица 1: Найденные направления (подниши)
    row = 7
    _write_group_banner(ws, row, 6, "Найденные направления (подниши)", FILL_GROUP_MULTI, FONT_GROUP_MULTI)
    row += 1
    _style_header_row(
        ws,
        row,
        ["Направление (подниша)", "Каналов", "Средняя оценка", "Лучшие просмотры", "Пример канала", "Лучший ролик"],
    )
    row += 1

    direction_rows = []
    for grp in multi_groups:
        chans = grp["channels"]
        scores = [ch.get("score") or compute_channel_score(ch) for ch in chans]
        best = max(chans, key=lambda ch: ((ch.get("proof") or {}).get("views") or 0))
        direction_rows.append((grp["subniche"], len(chans), round(sum(scores) / len(scores), 1), best, False))
    for ch in candidates:
        direction_rows.append((ch.get("subniche") or "—", 1, ch.get("score") or compute_channel_score(ch), ch, False))
    for ch in review:
        direction_rows.append((f"{ch.get('subniche') or '—'} (крупный канал)", 1, ch.get("score") or compute_channel_score(ch), ch, True))
    for ch in relaxed:
        direction_rows.append((f"{ch.get('subniche') or '—'} (смешанная тематика)", 1, ch.get("score") or compute_channel_score(ch), ch, True))

    direction_rows.sort(key=lambda item: (item[4], -item[1], -item[2]))

    if not direction_rows:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        cell = ws.cell(
            row=row,
            column=1,
            value="В этой выборке ни один канал не прошёл финальный отбор. Подробности — на листах «Первичный отбор» и «Отклонённые и ошибки».",
        )
        cell.font = FONT_MUTED
        cell.alignment = ALIGN_LEFT
        ws.row_dimensions[row].height = 26
        row += 1
    else:
        for idx, (name, cnt, avg_score, best, _secondary) in enumerate(direction_rows):
            ws.row_dimensions[row].height = 26
            rfill = FILL_ZEBRA if idx % 2 else FILL_WHITE
            for c in range(1, 7):
                ws.cell(row=row, column=c).fill = rfill
                ws.cell(row=row, column=c).border = BORDER_CELL
            c_name = ws.cell(row=row, column=1, value=name)
            c_name.font = FONT_BOLD
            c_name.alignment = ALIGN_LEFT
            c_cnt = ws.cell(row=row, column=2, value=cnt)
            c_cnt.alignment = ALIGN_CENTER
            c_cnt.font = FONT_GREEN if cnt >= 2 else FONT_NORMAL
            _apply_score_style(ws.cell(row=row, column=3), avg_score)
            proof = best.get("proof") or {}
            c_mv = ws.cell(row=row, column=4, value=proof.get("views"))
            c_mv.number_format = "#,##0"
            c_mv.alignment = ALIGN_RIGHT
            c_mv.font = FONT_NORMAL
            c_best = ws.cell(row=row, column=5)
            _set_hyperlink(c_best, best.get("title") or "—", best.get("url"), bold=True)
            c_best.alignment = ALIGN_LEFT
            c_pv = ws.cell(row=row, column=6)
            _set_hyperlink(c_pv, (proof.get("title") or "Открыть ролик")[:48], proof.get("url"))
            c_pv.alignment = ALIGN_LEFT
            row += 1

    # Таблица 2: Воронка и запросы
    row += 1
    _write_group_banner(ws, row, 6, "Воронка проверки и поисковые запросы", FILL_GROUP_SINGLE, FONT_GROUP_SINGLE)
    row += 1
    _style_header_row(ws, row, ["Этап проверки", "Количество", "", "Поисковые запросы", "", ""])
    ws.merge_cells(start_row=row, start_column=4, end_row=row, end_column=6)
    row += 1

    funnel = [
        ("Найдено роликов в выдаче", stats.get("videos_found", 0)),
        ("Подходящих по длительности (8–60 мин) и возрасту (до 3 мес.)", stats.get("videos_kept", 0)),
        ("Уникальных каналов в очереди", stats.get("unique_channels", stats.get("channels_checked", 0))),
        ("Проверено каналов", stats.get("channels_checked", 0)),
        ("Оценено нейросетью по 5 роликам", stats.get("ai_judged", 0)),
        ("Просмотры выше числа подписчиков", stats.get("numeric_beats", 0)),
        ("Прошли первичный отбор", len(primary)),
        ("Прошли финальный отбор", len(passed)),
        ("Изучались похожие ролики и главная страница", "Да" if stats.get("home_opened") else "Нет"),
    ]
    queries = payload.get("queries") or []
    max_rows = max(len(funnel), len(queries) + 1)
    for i in range(max_rows):
        ws.row_dimensions[row].height = 24
        if i < len(funnel):
            c1 = ws.cell(row=row, column=1, value=funnel[i][0])
            c1.font = FONT_NORMAL
            c1.alignment = ALIGN_LEFT
            c1.border = BORDER_CELL
            c2 = ws.cell(row=row, column=2, value=funnel[i][1])
            c2.font = FONT_BOLD
            c2.alignment = ALIGN_CENTER
            if isinstance(funnel[i][1], int):
                c2.number_format = "#,##0"
            c2.border = BORDER_CELL
        if i < len(queries):
            ws.merge_cells(start_row=row, start_column=4, end_row=row, end_column=6)
            cq = ws.cell(row=row, column=4, value=f"{i + 1}. {queries[i]}")
            cq.font = FONT_NORMAL
            cq.alignment = ALIGN_LEFT
            for c in range(4, 7):
                ws.cell(row=row, column=c).border = BORDER_CELL
        elif i == len(queries) and payload.get("trace_path"):
            ws.merge_cells(start_row=row, start_column=4, end_row=row, end_column=6)
            ct = ws.cell(row=row, column=4, value=f"Технический журнал: {Path(payload['trace_path']).parent.name}\\trace.jsonl")
            ct.font = FONT_MUTED
            ct.alignment = ALIGN_LEFT
        row += 1

    row += 1
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
    ws.row_dimensions[row].height = 28
    leg = ws.cell(
        row=row,
        column=1,
        value=(
            "Пояснение: оценка выставляется от 1 до 10 (зелёный — 7.5 и выше, жёлтый — 5.5–7.4, красный — ниже 5.5). "
            "Лицо ведущего на превью снижает оценку на 1.5 балла, но не исключает канал. "
            "Названия каналов и просмотры роликов — это кликабельные ссылки."
        ),
    )
    leg.font = FONT_MUTED
    leg.alignment = ALIGN_LEFT

    _set_col_widths(ws, [38, 16, 18, 22, 28, 42])
    _configure_print(ws)


FINAL_HEADERS = [
    "Подниша",
    "Оценка",
    "Канал",
    "Подписчики",
    "Просмотры ролика",
    "Во сколько раз выше",
    "Удачных из 5",
    "Лицо на превью",
    "Частота выхода",
    "Длительность",
    "Создан",
    "Источник",
    "Комментарий",
]
FINAL_WIDTHS = [32, 10, 26, 14, 18, 16, 14, 16, 16, 13, 13, 17, 38]


def _build_final_sheet(wb, payload):
    ws = wb.create_sheet("Финальный отбор")
    ws.views.sheetView[0].showGridLines = True
    _style_header_row(ws, 1, FINAL_HEADERS)
    ws.freeze_panes = "A2"

    row = 2
    multi_groups = payload.get("confirmed") or []
    candidates = payload.get("candidates") or []
    review = payload.get("review") or []
    relaxed = payload.get("relaxed_passed") or []
    ncols = len(FINAL_HEADERS)

    def add_spacer():
        nonlocal row
        if row > 2:
            ws.row_dimensions[row].height = 10
            row += 1

    if multi_groups:
        for grp in sorted(multi_groups, key=lambda g: -len(g["channels"])):
            add_spacer()
            chans = sorted(grp["channels"], key=lambda ch: -(ch.get("score") or compute_channel_score(ch)))
            _write_group_banner(
                ws,
                row,
                ncols,
                f"Подниша: {grp['subniche']} ({len(chans)} канала)" if 2 <= len(chans) <= 4 else f"Подниша: {grp['subniche']} ({len(chans)} каналов)",
                FILL_GROUP_MULTI,
                FONT_GROUP_MULTI,
            )
            row += 1
            for idx, ch in enumerate(chans):
                _write_channel_row(ws, row, ch, include_outcome=False, zebra=bool(idx % 2))
                row += 1

    if candidates:
        add_spacer()
        _write_group_banner(
            ws,
            row,
            ncols,
            f"Отдельные перспективные каналы (по 1 каналу в поднише — всего {len(candidates)})",
            FILL_GROUP_SINGLE,
            FONT_GROUP_SINGLE,
        )
        row += 1
        for idx, ch in enumerate(sorted(candidates, key=lambda c: -(c.get("score") or compute_channel_score(c)))):
            _write_channel_row(ws, row, ch, include_outcome=False, zebra=bool(idx % 2))
            row += 1

    if review:
        add_spacer()
        _write_group_banner(
            ws,
            row,
            ncols,
            f"Крупные каналы — на проверку вручную (больше 100 тыс. подписчиков или галочка: {len(review)})",
            FILL_GROUP_MANUAL,
            FONT_GROUP_MANUAL,
        )
        row += 1
        for idx, ch in enumerate(sorted(review, key=lambda c: -(c.get("score") or compute_channel_score(c)))):
            _write_channel_row(ws, row, ch, include_outcome=False, zebra=bool(idx % 2))
            row += 1

    if relaxed:
        add_spacer()
        _write_group_banner(
            ws,
            row,
            ncols,
            f"Каналы со смешанной тематикой ({len(relaxed)})",
            FILL_GROUP_MIXED,
            FONT_GROUP_MIXED,
        )
        row += 1
        for idx, ch in enumerate(sorted(relaxed, key=lambda c: -(c.get("score") or compute_channel_score(c)))):
            _write_channel_row(ws, row, ch, include_outcome=False, zebra=bool(idx % 2))
            row += 1

    if row == 2:
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
        cell = ws.cell(
            row=2,
            column=1,
            value="Нет каналов, прошедших финальный отбор. Проверьте листы «Первичный отбор» и «Отклонённые и ошибки».",
        )
        cell.font = FONT_MUTED
        cell.alignment = ALIGN_LEFT
        ws.row_dimensions[2].height = 28

    _set_col_widths(ws, FINAL_WIDTHS)
    _configure_print(ws)


def _normalize_primary_outcome(raw):
    low = (raw or "").lower()
    if not low or "финал" in low or "подтвержд" in low or "кандидат" in low or "прошёл" in low:
        return "Прошёл отбор"
    if "вручную" in low or "решение" in low:
        return "На проверку вручную"
    if "смешан" in low:
        return "Смешанная тематика"
    if "отсеян" in low or "визуал" in low:
        return "Отсеян на визуальной проверке"
    return raw


def _build_primary_sheet(wb, payload):
    ws = wb.create_sheet("Первичный отбор")
    ws.views.sheetView[0].showGridLines = True
    headers = ["Итог отбора"] + list(FINAL_HEADERS)
    widths = [24] + list(FINAL_WIDTHS)
    _style_header_row(ws, 1, headers)
    ws.freeze_panes = "A2"

    primary = list(payload.get("primary_passed") or [])
    if not primary:
        for ch in payload.get("passed") or []:
            primary.append(dict(ch, primary_status="Прошёл отбор"))
        for ch in payload.get("review") or []:
            primary.append(dict(ch, primary_status="На проверку вручную"))
        for ch in payload.get("relaxed_passed") or []:
            primary.append(dict(ch, primary_status="Смешанная тематика"))

    row = 2
    if not primary:
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(headers))
        cell = ws.cell(
            row=2,
            column=1,
            value="Нет каналов, прошедших первичный отбор (от 10 тыс. подписчиков, 5 роликов, нужная тема/язык и просмотры выше подписчиков).",
        )
        cell.font = FONT_MUTED
        cell.alignment = ALIGN_LEFT
        ws.row_dimensions[2].height = 28
    else:
        status_rank = {
            "Прошёл отбор": 0,
            "На проверку вручную": 1,
            "Смешанная тематика": 2,
            "Отсеян на визуальной проверке": 3,
        }
        ordered = sorted(
            primary,
            key=lambda c: (
                status_rank.get(_normalize_primary_outcome(c.get("primary_status")), 2),
                -(c.get("score") or compute_channel_score(c)),
            ),
        )
        for idx, ch in enumerate(ordered):
            outcome = _normalize_primary_outcome(ch.get("primary_status"))
            _write_channel_row(ws, row, ch, include_outcome=True, outcome_label=outcome, zebra=bool(idx % 2))
            row += 1
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{row - 1}"

    _set_col_widths(ws, widths)
    _configure_print(ws)


def _build_rejects_sheet(wb, payload):
    ws = wb.create_sheet("Отклонённые и ошибки")
    ws.views.sheetView[0].showGridLines = True
    headers = ["Категория", "Канал или ролик", "Подписчики", "Максимум просмотров", "Главная причина", "Подробности"]
    _style_header_row(ws, 1, headers)
    ws.freeze_panes = "A2"

    row = 2
    rows_written = 0

    for item in payload.get("technical_errors") or []:
        ws.row_dimensions[row].height = 24
        for c in range(1, 7):
            ws.cell(row=row, column=c).border = BORDER_CELL
            ws.cell(row=row, column=c).fill = FILL_ERR_SOFT
        _apply_outcome_style(ws.cell(row=row, column=1), "Ошибка")
        _set_hyperlink(ws.cell(row=row, column=2), item.get("channel") or "—", item.get("url"))
        ws.cell(row=row, column=2).alignment = ALIGN_LEFT
        c5 = ws.cell(row=row, column=5, value="Техническая ошибка")
        c5.font = FONT_RED
        c5.alignment = ALIGN_CENTER
        c6 = ws.cell(row=row, column=6, value=(item.get("reason") or "")[:140])
        c6.alignment = ALIGN_LEFT
        c6.font = FONT_NORMAL
        row += 1
        rows_written += 1

    for item in payload.get("skipped_channels") or []:
        ws.row_dimensions[row].height = 24
        for c in range(1, 7):
            ws.cell(row=row, column=c).border = BORDER_CELL
            ws.cell(row=row, column=c).fill = FILL_SUBHEADER
        ws.cell(row=row, column=1, value="Нет данных").alignment = ALIGN_CENTER
        ws.cell(row=row, column=1).font = FONT_MUTED
        _set_hyperlink(ws.cell(row=row, column=2), item.get("channel") or "—", item.get("url"))
        ws.cell(row=row, column=2).alignment = ALIGN_LEFT
        ws.cell(row=row, column=5, value="Подписчики скрыты").alignment = ALIGN_CENTER
        ws.cell(row=row, column=5).font = FONT_MUTED
        ws.cell(row=row, column=6, value=(item.get("reason") or "")[:140]).alignment = ALIGN_LEFT
        row += 1
        rows_written += 1

    for idx, item in enumerate(payload.get("rejects") or []):
        ws.row_dimensions[row].height = 24
        rfill = FILL_ZEBRA if idx % 2 else FILL_WHITE
        for c in range(1, 7):
            ws.cell(row=row, column=c).border = BORDER_CELL
            ws.cell(row=row, column=c).fill = rfill
            ws.cell(row=row, column=c).font = FONT_NORMAL
        c1 = ws.cell(row=row, column=1, value="Отклонён")
        c1.alignment = ALIGN_CENTER
        c1.font = FONT_MUTED
        _set_hyperlink(ws.cell(row=row, column=2), item.get("channel") or "—", item.get("url"))
        ws.cell(row=row, column=2).alignment = ALIGN_LEFT

        subs = item.get("subscribers")
        c_s = ws.cell(row=row, column=3, value=subs if subs is not None else None)
        c_s.number_format = "#,##0"
        c_s.alignment = ALIGN_RIGHT

        mv = item.get("max_views")
        c_v = ws.cell(row=row, column=4, value=mv if mv is not None else None)
        c_v.number_format = "#,##0"
        c_v.alignment = ALIGN_RIGHT

        tag = item.get("tag") or _reject_reason_label(item.get("reason"))
        c_tag = ws.cell(row=row, column=5, value=tag)
        c_tag.alignment = ALIGN_CENTER
        c_tag.font = FONT_BOLD

        short_reason = (item.get("short_reason") or item.get("reason") or "").split(". Просмотры пяти:")[0][:140]
        c_det = ws.cell(row=row, column=6, value=short_reason)
        c_det.alignment = ALIGN_LEFT
        c_det.font = FONT_MUTED
        row += 1
        rows_written += 1

    for item in payload.get("unknown_examples") or []:
        ws.row_dimensions[row].height = 24
        for c in range(1, 7):
            ws.cell(row=row, column=c).border = BORDER_CELL
            ws.cell(row=row, column=c).fill = FILL_SUBHEADER
        c1 = ws.cell(row=row, column=1, value="Пропущен")
        c1.alignment = ALIGN_CENTER
        c1.font = FONT_MUTED
        _set_hyperlink(ws.cell(row=row, column=2), (item.get("title") or "—")[:50], item.get("url"))
        ws.cell(row=row, column=2).alignment = ALIGN_LEFT
        c5 = ws.cell(row=row, column=5, value=f"Нет данных: {item.get('missing') or 'карточка'}")
        c5.alignment = ALIGN_CENTER
        c5.font = FONT_MUTED
        c6 = ws.cell(row=row, column=6, value=f"Опубликовано: {item.get('published') or 'не указано'}")
        c6.alignment = ALIGN_LEFT
        c6.font = FONT_MUTED
        row += 1
        rows_written += 1

    if rows_written == 0:
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=6)
        ws.cell(row=2, column=1, value="Отклонённых каналов и технических ошибок нет.").font = FONT_MUTED
    else:
        ws.auto_filter.ref = f"A1:F{row - 1}"

    _set_col_widths(ws, [16, 32, 15, 20, 28, 52])
    _configure_print(ws)


def write_excel_report(path, payload):
    wb = Workbook()
    _build_summary_sheet(wb, payload)
    _build_final_sheet(wb, payload)
    _build_primary_sheet(wb, payload)
    _build_rejects_sheet(wb, payload)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
