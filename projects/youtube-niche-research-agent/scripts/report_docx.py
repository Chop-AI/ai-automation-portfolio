import re
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt


def safe_name(niche):
    cleaned = re.sub(r'[<>:"/\\|?*]', " ", niche).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "Поиск ниши"


def _font(run, size=12, bold=False):
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    run.font.size = Pt(size)
    run.bold = bold


def _p(doc, text, bold=False, size=12):
    paragraph = doc.add_paragraph()
    run = paragraph.add_run(text)
    _font(run, size=size, bold=bold)
    return paragraph


def _minutes(seconds):
    if not seconds:
        return "нет данных"
    return f"{int(round(seconds / 60))} мин"


def write_report(path, payload):
    doc = Document()
    title = doc.add_paragraph()
    run = title.add_run(payload["niche"])
    _font(run, size=20, bold=True)
    _p(doc, f"Страна: {payload['country']}. Язык поиска: {payload['language_name']}.")
    if payload.get("subniche"):
        _p(doc, f"Подниша из запуска: {payload['subniche']}")
    _p(doc, "Запросы: " + "; ".join(payload.get("queries") or []))
    if payload.get("query_notes"):
        _p(doc, "Как собраны запросы: " + payload["query_notes"])
    if payload.get("trace_path"):
        _p(doc, "Пошаговый журнал проверки: " + payload["trace_path"])
    _p(doc, "Проверка: " + payload["checked_at"])
    if payload.get("incomplete"):
        _p(doc, "Проверка не закончена: " + payload["incomplete"], bold=True)
    stats = payload.get("stats") or {}
    _p(
        doc,
        "Выдача: найдено роликов {found}, после отбора {kept}. "
        "Отсеяно по длительности {duration}, по возрасту {age}, без длительности или даты {unknown} "
        "(нет длительности: {no_duration}; нет даты: {no_age}). "
        "Уникальных каналов в очереди: {unique}; проверено каналов: {channels}; повторов пропущено: {duplicates}. "
        "Роликов без ссылки на канал: {missing}.".format(
            found=stats.get("videos_found", 0),
            kept=stats.get("videos_kept", 0),
            duration=stats.get("dropped_duration", 0),
            age=stats.get("dropped_age", 0),
            unknown=stats.get("dropped_unknown", 0),
            no_duration=stats.get("missing_duration", 0),
            no_age=stats.get("missing_age", 0),
            unique=stats.get("unique_channels", stats.get("channels_checked", 0)),
            channels=stats.get("channels_checked", 0),
            duplicates=stats.get("duplicate_channels", 0),
            missing=stats.get("missing_channel", 0),
        ),
    )
    if stats.get("home_opened"):
        _p(doc, "Похожие ролики и главная открывались после короткого просмотра прошедшего ролика.")
    else:
        _p(doc, "Похожие ролики и главная не открывались: не было успешно просмотренного ролика для обучения YouTube.")
    relaxed = payload.get("relaxed_passed") or []
    _p(
        doc,
        f"Строгий отбор: {len(payload['passed'])} каналов. "
        f"Строго подтверждённых подниш: {len(payload['confirmed'])}. "
        f"Смягчённый отбор: {len(relaxed)} каналов. "
        f"На решение человека: {len(payload.get('review') or [])} каналов.",
    )
    _p(doc, "Проверена ограниченная выборка выдачи и каналов. Отсутствие подтверждённой группы в этой выборке не доказывает отсутствие перспективных подниш.")
    _p(
        doc,
        "Воронка после получения пяти точных роликов: решений ИИ {ai} (прошли проверку ИИ: {ai_passed}; "
        "тематика подходит: {niche}; язык подходит: {language}; одна подниша: {subniche}); "
        "прошли числовой критерий (тематический ролик выше подписчиков): {beats}; "
        "дошли до визуальной проверки: {visual_in}; прошли визуальную проверку: {visual_passed}.".format(
            ai=stats.get("ai_judged", 0),
            ai_passed=stats.get("ai_passed", 0),
            niche=stats.get("fits_niche", 0),
            language=stats.get("language_matches", 0),
            subniche=stats.get("one_subniche", 0),
            beats=stats.get("numeric_beats", 0),
            visual_in=stats.get("strict_eligible", 0),
            visual_passed=stats.get("visual_passed", 0),
        ),
    )
    if not payload["passed"] and not relaxed and not payload.get("incomplete"):
        _p(doc, "В проверенной выборке нет каналов, прошедших строгий или смягчённый отбор. " + _main_dropoff_summary(stats, payload.get("rejects") or []))

    doc.add_heading("Строго подтверждённые подниши", level=1)
    if not payload["confirmed"]:
        _p(doc, "Строго подтверждённых подниш в проверенной выборке нет.")
    for group in payload["confirmed"]:
        doc.add_heading(group["subniche"], level=2)
        for channel in group["channels"]:
            _channel_block(doc, channel)

    doc.add_heading("Кандидаты строгого отбора", level=1)
    if not payload["candidates"]:
        _p(doc, "Одиночных кандидатов нет.")
    for channel in payload["candidates"]:
        _channel_block(doc, channel)

    relaxed = payload.get("relaxed_passed") or []
    if payload.get("relaxed_attempted") or relaxed:
        doc.add_heading("Каналы со смешанными поднишами", level=1)
        _p(doc, "Отдельный смягчённый проход: строгие подтверждённые подниши и кандидаты не изменены. Числовые, языковые и визуальные ограничения не смягчались.")
        if not relaxed:
            _p(doc, "Каналов, прошедших смягчённый отбор, нет.")
        for channel in relaxed:
            _channel_block(doc, channel)
            _p(doc, f"Состав пятёрки: {channel.get('core_subniche_videos', 0)} роликов в основной поднише; {channel.get('thematic_videos', 0)} в исходной нише. Просмотры учтены у всех роликов исходной ниши.")

    doc.add_heading("На решение человека", level=1)
    if not payload["review"]:
        _p(doc, "Спорных отклонений нет.")
    for channel in payload["review"]:
        _channel_block(doc, channel)

    unknown = payload.get("unknown_examples") or []
    skipped = payload.get("skipped_channels") or []
    doc.add_heading("Недостаточно данных", level=1)
    if not unknown and not skipped:
        _p(doc, "Пропусков из-за отсутствия обязательных данных нет.")
    if unknown:
        doc.add_heading("Неполные карточки выдачи", level=2)
        _p(doc, "Эти ролики не прошли обязательные фильтры, потому что YouTube не дал программе необходимые данные. Дата и длительность не угадывались.")
        for item in unknown:
            _p(doc, f"{item.get('title')}: нет поля «{item.get('missing')}». Подпись даты: {item.get('published') or 'пусто'}. {item.get('url') or ''}")
    if skipped:
        doc.add_heading("Каналы без обязательных данных", level=2)
        _p(doc, "Это не отказы по методу и не сбой поиска: владелец скрыл данные, необходимые для числовой проверки.")
        for item in skipped:
            _p(doc, f"{item.get('channel')}: {item.get('reason')} ({item.get('url') or ''})")

    doc.add_heading("Отказы", level=1)
    if not payload["rejects"]:
        _p(doc, "Отказов нет.")
    for item in payload["rejects"]:
        line = f"{item['channel']}: {item['reason']}"
        if item.get("url") and item.get("url") != item.get("channel"):
            line += f" ({item['url']})"
        _p(doc, line)

    technical = payload.get("technical_errors") or []
    doc.add_heading("Технические проблемы", level=1)
    if not technical:
        _p(doc, "Технических проблем во время проверки не зафиксировано.")
    for item in technical:
        line = f"{item.get('channel')}: {item.get('reason')}"
        if item.get("url"):
            line += f" ({item['url']})"
        _p(doc, line)

    doc.save(path)
    return path


def _main_dropoff_summary(stats, rejects):
    counts = {
        "small": 0,
        "low_views": 0,
        "wrong_lang": 0,
        "off_niche": 0,
        "mixed": 0,
        "few_videos": 0,
        "visual": 0,
    }
    for item in rejects or []:
        reason = (item.get("reason") or "").lower()
        if "слишком мало подписчиков" in reason:
            counts["small"] += 1
        elif "меньше пяти" in reason:
            counts["few_videos"] += 1
        elif "не относится к заданной нише" in reason:
            counts["off_niche"] += 1
        elif "язык канала не совпадает" in reason:
            counts["wrong_lang"] += 1
        elif "не держит одну поднишу" in reason:
            counts["mixed"] += 1
        elif "не набрал больше просмотров" in reason:
            counts["low_views"] += 1
        elif any(k in reason for k in ("на превью", "слайды", "детский", "визуальная")):
            counts["visual"] += 1
    breakdown = ", ".join(
        f"{label}: {val}"
        for label, val in (
            ("подписчиков <10k", counts["small"]),
            ("меньше 5 роликов", counts["few_videos"]),
            ("просмотры ≤ подписчиков", counts["low_views"]),
            ("чужой язык", counts["wrong_lang"]),
            ("вне ниши", counts["off_niche"]),
            ("нет одной подниши", counts["mixed"]),
            ("визуальный отказ", counts["visual"]),
        )
        if val > 0
    )
    if not stats.get("videos_kept"):
        base = "Основной отсев произошёл на этапе выдачи YouTube (длительность 8–60 мин или возраст до 92 дней)."
    elif not stats.get("ai_judged"):
        base = "Основной отсев произошёл до оценки ИИ (меньше 5 подходящих роликов, меньше 10 000 подписчиков или просмотры не выше подписчиков)."
    elif not stats.get("numeric_beats"):
        base = "Основной отсев произошёл на числовом критерии (ни один тематический ролик не обошёл число подписчиков)."
    elif not stats.get("strict_eligible"):
        base = "Основной отсев произошёл на критериях ИИ (тематика, язык или единая подниша)."
    elif not stats.get("visual_passed"):
        base = "Основной отсев произошёл на визуальной проверке превью, кадров или языка."
    else:
        base = f"Всего зафиксировано отказов по методике: {len(rejects)}."
    if breakdown:
        return f"{base} Распределение отказов: {breakdown}."
    return base


def _channel_block(doc, channel):
    _p(doc, channel.get("title") or channel.get("url"), bold=True)
    _p(doc, f"Канал: {channel.get('url')}")
    _p(doc, f"Подписчики: {channel.get('subscribers')}")
    proof = channel.get("proof") or {}
    _p(doc, f"Доказательство: {proof.get('url')} — {proof.get('views')} просмотров")
    _p(doc, f"Из пяти последних выше подписчиков: {channel.get('beats')}")
    views = channel.get("views") or []
    if views:
        _p(doc, "Просмотры пяти последних: " + ", ".join(str(view) for view in views))
    _p(doc, f"Подниша: {channel.get('subniche')}")
    _p(doc, f"Откуда найден: {channel.get('source')}")
    if channel.get("frequency"):
        _p(doc, "Частота: " + (channel["frequency"].get("text") or "нет данных"))
    if channel.get("last_published"):
        _p(doc, f"Последняя загрузка: {channel.get('last_published')}")
    if channel.get("typical_duration_sec"):
        _p(doc, f"Обычная длительность: {_minutes(channel.get('typical_duration_sec'))}")
    if channel.get("joined"):
        _p(doc, f"Дата канала: {channel.get('joined')}")
    if channel.get("video_count") is not None:
        _p(doc, f"Роликов на канале: {channel.get('video_count')}")
    if channel.get("model_reason"):
        _p(doc, "Обоснование тематики и подниши: " + channel["model_reason"])
    if channel.get("face_in_video") is not None:
        _p(doc, "Лицо внутри ролика: " + ("да" if channel.get("face_in_video") else "нет"))
    if channel.get("editing"):
        _p(doc, "Монтаж: " + channel["editing"])
    if channel.get("thumbnail_text"):
        _p(doc, "Текст на превью: " + channel["thumbnail_text"])
    scores = channel.get("scores") or {}
    if scores:
        _p(
            doc,
            "Справка ИИ: превью {thumbnail}, кадры {frames}, язык {language}.".format(
                thumbnail=scores.get("thumbnail", "нет"),
                frames=scores.get("frames", "нет"),
                language=scores.get("language", "нет"),
            ),
        )
    notes = channel.get("notes") or []
    if notes:
        _p(doc, "Справка: " + "; ".join(notes))
    _p(doc, "")


def report_path(root, niche, country=""):
    folder = Path(root) / "reports"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d")
    base = safe_name(niche)
    if country:
        base = f"{base} {safe_name(country)}"
    path = folder / f"{base} {stamp}.docx"
    if path.exists():
        stamp = datetime.now().strftime("%Y-%m-%d %H%M%S")
        path = folder / f"{base} {stamp}.docx"
    counter = 2
    while path.exists():
        path = folder / f"{base} {stamp} ({counter}).docx"
        counter += 1
    return path
