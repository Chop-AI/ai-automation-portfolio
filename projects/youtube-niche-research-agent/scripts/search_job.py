import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from envutil import load_settings
from jetapi_client import CancelledRequest, chat_json
from report_excel import compute_channel_score, excel_report_path, write_excel_report
from youtube_session import Cancelled, YouTubeSession
from yt_parse import parse_age_days

ROOT = Path(__file__).resolve().parents[1]
MOSCOW_TZ = ZoneInfo("Europe/Moscow")

LOCAL_MARKERS = {
    "de": re.compile(r"[äöüß]|(\b(der|die|das|und|für|mit|beste|besten|erklärt|empfehlung|serie|serien|anfänger|guide|tipps|anleitung|deutsch|lernen|bauen)\b)", re.I),
    "pl": re.compile(r"[ąćęłńóśźż]|(\b(jak|dla|oraz|najlepsze|polecane|wyjaśnienie|poradnik|podstaw|krok|początkujących)\b)", re.I),
    "fr": re.compile(r"[àâçéèêëîïôùûü]|(\b(les|des|une|pour|avec|meilleur|meilleurs|expliqué|débutant|comment|apprendre|choisir)\b)", re.I),
    "es": re.compile(r"[áéíóúñ¿¡]|(\b(los|las|para|con|mejores|recomendaciones|explicado|como|cómo|principiantes|paso|elegir)\b)", re.I),
}

QUERY_STOPWORDS = {
    # de
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem", "und", "oder", "für", "fur",
    "mit", "von", "vom", "im", "in", "am", "an", "auf", "zu", "zum", "zur", "wie", "was", "ist", "sind",
    "bei", "aus", "über", "uber", "nach", "ohne", "alle", "alles", "deutsch",
    # pl
    "jak", "dla", "oraz", "i", "w", "we", "z", "ze", "na", "do", "od", "po", "o", "czy", "co", "się", "sie",
    "to", "jest", "są", "sa", "bez", "przez", "pod", "nad", "polsku",
    # fr
    "le", "la", "les", "un", "une", "des", "du", "de", "d", "et", "ou", "pour", "avec", "sans", "sur",
    "dans", "en", "au", "aux", "par", "comment", "quoi", "est", "sont", "tout", "tous", "français", "francais",
    # es
    "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del", "y", "o", "para", "por", "con",
    "sin", "en", "al", "como", "cómo", "que", "qué", "es", "son", "todo", "todos", "español", "espanol",
}

GENERIC_QUERY_SHELL = {
    # de
    "beste", "besten", "bester", "neue", "neuen", "neuer", "neu", "neuheiten", "beliebte", "beliebtesten",
    "test", "tests", "vergleich", "vergleiche", "tipps", "tricks", "empfehlung", "empfehlungen", "top",
    "aktuell", "aktuelle", "news", "gameplay", "review", "reviews", "ranking", "highlights", "trends",
    # pl
    "najlepsze", "najlepszy", "najlepszych", "nowości", "nowosci", "nowe", "nowy", "popularne",
    "test", "testy", "recenzja", "recenzje", "porównanie", "porownanie", "porady", "triki", "polecane",
    "polecanych", "top", "hity", "ranking", "aktualności", "aktualnosci", "przegląd", "przeglad",
    # fr
    "meilleur", "meilleurs", "meilleures", "meilleure", "nouveautés", "nouveautes", "nouveau", "nouveaux",
    "nouvelles", "populaires", "astuces", "conseils", "test", "tests", "comparatif", "comparatifs",
    "découverte", "decouverte", "top", "moment", "tendances", "actualités", "actualites", "sélection",
    "selection", "avis", "classement", "styles",
    # es
    "mejores", "mejor", "novedades", "nuevos", "nuevas", "nuevo", "populares", "análisis", "analisis",
    "comparativa", "comparativas", "trucos", "consejos", "recomendados", "recomendaciones", "top",
    "noticias", "tendencias", "ranking", "reseña", "reseñas", "actualidad", "calidad", "precio",
}

ROMAN_NUMERALS = {
    "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6",
    "vii": "7", "viii": "8", "ix": "9", "x": "10",
}

SUBNICHE_NOISE_WORDS = {
    "по", "для", "про", "о", "об", "и", "в", "во", "на", "с", "со", "из", "от", "к", "до",
    "гайд", "гайды", "совет", "советы", "прохождение", "прохождения", "обзор", "обзоры",
    "сравнение", "сравнения", "новость", "новости", "подборка", "подборки", "разбор", "разборы",
    "секрет", "секреты", "фишка", "фишки", "туториал", "туториалы", "урок", "уроки",
    "инструкция", "инструкции", "руководство", "руководства", "тест", "тесты", "мнение",
}


def load_config():
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def load_prompt(name):
    return (ROOT / "prompts" / name).read_text(encoding="utf-8")


def normalize_subniche(name):
    text = (name or "").lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9]+", " ", text)
    raw_words = [word for word in text.split() if word]
    normalized = []
    for index, word in enumerate(raw_words):
        if index > 0 and word in ROMAN_NUMERALS:
            normalized.append(ROMAN_NUMERALS[word])
        else:
            normalized.append(word)
    core = [word for word in normalized if word not in SUBNICHE_NOISE_WORDS]
    chosen = core if core else normalized
    return " ".join(sorted(set(chosen)))


def query_substantive_tokens(query):
    cleaned = re.sub(r"[^\w\s-]", " ", (query or "").lower())
    tokens = []
    for raw in cleaned.split():
        token = raw.strip("-")
        if len(token) < 2:
            continue
        if token in QUERY_STOPWORDS or token in GENERIC_QUERY_SHELL:
            continue
        if token.isdigit() and len(token) == 4 and token.startswith("20"):
            continue
        tokens.append(token)
    return tokens


FOREIGN_SCRIPT_RE = re.compile(r"[\u0400-\u04ff\uac00-\ud7af\u3040-\u30ff\u4e00-\u9fff\u0600-\u06ff]")
ENGLISH_STRONG_RE = re.compile(
    r"\b(the|this|that|what|why|how|you|your|my|we|our|they|is|are|was|were|have|has|will|can|should|about|from|with|into|after|before|never|always|every|really|actually|finally|best|worst|everything|nothing|dead|back|again|only|use)\b",
    re.I,
)
FOREIGN_LATIN_MARKERS = {
    "de": re.compile(r"\b(les|des|une|dans|avec|pour|est|sont|mais|sur|pas|tout|los|las|una|para|por|con|como|que|del|mercado|acabou|morte|como|não|nao|são|iddiali|büyük)\b", re.I),
    "fr": re.compile(r"\b(der|die|das|und|für|nicht|mit|sind|wird|warum|los|las|para|con|cómo|mercado|jak|dla|nie|jest|przez)\b", re.I),
    "es": re.compile(r"\b(der|die|das|und|für|nicht|les|des|une|pour|avec|est|sont|jak|dla|nie|jest)\b", re.I),
    "pl": re.compile(r"\b(der|die|das|und|für|nicht|les|des|une|pour|avec|los|las|para|con)\b", re.I),
}


def title_looks_foreign(title, target_lang):
    text = (title or "").strip()
    if not text:
        return False
    if FOREIGN_SCRIPT_RE.search(text):
        return True
    local_re = LOCAL_MARKERS.get(target_lang)
    has_local = bool(local_re and local_re.search(text))
    foreign_latin = FOREIGN_LATIN_MARKERS.get(target_lang)
    if foreign_latin and len(foreign_latin.findall(text)) >= 2 and not has_local:
        return True
    english_hits = len(ENGLISH_STRONG_RE.findall(text))
    if english_hits >= 3 and not has_local:
        return True
    return False


def title_matches_query(title, query):
    q_tokens = set(query_substantive_tokens(query))
    if not q_tokens:
        return True
    t_low = (title or "").lower()
    t_words = set(re.findall(r"[\w]+", t_low))
    for tok in q_tokens:
        if tok in t_words or (len(tok) >= 4 and tok in t_low):
            return True
    return False


def queries_too_similar(left, right):
    a = set(query_substantive_tokens(left))
    b = set(query_substantive_tokens(right))
    if not a or not b:
        return left.strip().lower() == right.strip().lower()
    union = len(a | b)
    if union == 0:
        return False
    return (len(a & b) / union) >= 0.65


class SearchJob:
    def __init__(self, niche, subniche, country, progress, cancel_event):
        self.niche = niche.strip()
        self.subniche = (subniche or "").strip()
        self.country = country
        self.progress = progress
        self.cancel_event = cancel_event
        self.config = load_config()
        self.market = self.config["markets"][country]
        self.rejects = []
        self.review = []
        self.passed = []
        self.primary_passed = []
        self.relaxed_passed = []
        self.relaxed_attempted = False
        self.seen_channels = set()
        self._seen_search_videos = set()
        self._expanded_proofs = set()
        self.snapshots = {}
        self.video_cache = {}
        self.visual_cache = {}
        self._prefetched_judgements = {}
        self._cache_lock = threading.Lock()
        self.watched_proofs = set()
        self.channel_results = {}
        self.queries = []
        self.query_notes = ""
        self.stats = {
            "videos_found": 0,
            "videos_kept": 0,
            "dropped_duration": 0,
            "dropped_age": 0,
            "dropped_unknown": 0,
            "unique_channels": 0,
            "channels_checked": 0,
            "home_opened": False,
            "missing_channel": 0,
            "missing_duration": 0,
            "missing_age": 0,
            "duplicate_channels": 0,
            "ai_judged": 0,
            "ai_passed": 0,
            "fits_niche": 0,
            "language_matches": 0,
            "one_subniche": 0,
            "numeric_beats": 0,
            "strict_eligible": 0,
            "visual_passed": 0,
        }
        self.incomplete = ""
        self.technical_errors = []
        self.skipped_channels = []
        self.unknown_examples = []
        self.trace_path = None

    def trace(self, event, **data):
        if self.trace_path is None:
            return
        record = {"time": datetime.now().isoformat(timespec="seconds"), "event": event, **data}
        with self.trace_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def say(self, percent, stage, detail):
        self.progress(percent, stage, detail)

    def run(self):
        settings = load_settings()
        if not settings["api_key"]:
            raise RuntimeError("В файле .env нет ключа JetAPI.")
        cache = ROOT / "data" / "cache" / datetime.now().strftime("%Y%m%d_%H%M%S")
        self.trace_path = cache / "trace.jsonl"
        session = YouTubeSession(self.market, self.cancel_event, cache)
        self.trace("start", niche=self.niche, subniche=self.subniche, country=self.country, config=self.config)
        try:
            self.say(4, "Запросы", "Готовлю поисковые запросы и открываю чистое окно YouTube")
            query_box = {}
            def _fetch_queries():
                try:
                    query_box["result"] = self._adapt_queries()
                except Exception as exc:
                    query_box["error"] = exc
            q_thread = threading.Thread(target=_fetch_queries, daemon=True)
            q_thread.start()
            session.start()
            q_thread.join()
            if "error" in query_box:
                raise query_box["error"]
            self.queries, self.query_notes = query_box["result"]
            self.trace("queries", queries=self.queries, notes=self.query_notes)
            found = []
            for index, query in enumerate(self.queries, start=1):
                self.say(12 + index * 4, "Поиск", f"Ищу: {query}")
                found_query = session.search(
                    query,
                    self.config["search"]["results_per_query"],
                    accept=self._video_passes,
                    scroll_passes=self.config["search"]["scroll_passes"],
                )
                for card in found_query:
                    card["query"] = query
                self.trace("search_result", query=query, cards=found_query)
                found.extend(found_query)
            self._recover_search_metadata(session, found)
            candidates = self._filter_search(found)
            self.trace("search_filtered", stats=self.stats, candidates=candidates)
            channels = self._channel_queue(session, candidates)
            self.stats["unique_channels"] = len(channels)
            self.trace("channel_queue", channels=channels, unique_channels=len(channels))
            self._inspect_channels(
                session, channels, "поиск", 30, 62,
                max_new=self.config["search"]["channels_from_search"],
            )
            self._expand_and_home(session, 64, 72, 73, 76)
            if (
                not self._has_confirmed_group()
                and self.config["search"].get("enable_wave2", True)
                and self.config["search"].get("expand_recommendations", True)
                and len(self.passed) < self.config["report"]["channels_max"]
            ):
                wave2_channels = self._run_wave2(session)
                channels.extend(wave2_channels)
                self._expand_and_home(session, 89, 91, 91, 92)
            if not self._has_confirmed_group() and not self.relaxed_attempted:
                self.say(93, "Смешанная тематика", "Проверяю каналы со смешанной тематикой по уже собранным данным")
                self._relaxed_pass(session, channels)
            self.say(97, "Отчёт", "Собираю отчёт")
            path = self._write()
            self.trace("report_written", path=str(path), incomplete=self.incomplete,
                       passed=len(self.passed), review=len(self.review),
                       relaxed=len(self.relaxed_passed), rejects=len(self.rejects),
                       technical_errors=len(self.technical_errors))
            if self.incomplete:
                self.say(99, "Неполный отчёт", f"Часть проверок не выполнена. Отчёт: {path.name}")
            else:
                self.say(100, "Готово", f"Отчёт сохранён: {path.name}")
            return path
        except (Cancelled, CancelledRequest):
            self.incomplete = "поиск остановлен"
            path = self._write()
            self.say(0, "Остановлено", f"Поиск остановлен. Сохранён частичный отчёт: {path.name}")
            return path
        except Exception as exc:
            self.incomplete = self._human_fail(exc)
            self.trace("run_failed", reason=self.incomplete, error_type=type(exc).__name__, error=str(exc))
            self._technical("Запуск", "", self.incomplete)
            path = self._write()
            self.say(99, "Неполный отчёт", f"Проверка оборвалась. Сохранён частичный отчёт: {path.name}")
            return path
        finally:
            session.close()

    def _expand_and_home(self, session, sim_start, sim_end, home_start, home_end):
        watched = [
            item["proof"]["video_id"]
            for item in self.passed
            if item.get("proof")
            and item.get("training_watched")
            and item["proof"]["video_id"] in self.watched_proofs
            and item["proof"]["video_id"] not in self._expanded_proofs
        ]
        if watched and self.config["search"].get("expand_recommendations", True):
            self._restore_if_needed(session)
            self._expand(session, watched, sim_start, sim_end)
            self._expanded_proofs.update(watched[:4])
            self.say(home_start, "Главная", "Открываю главную и смотрю рекомендации")
            self.stats["home_opened"] = True
            home = session.home(self.config["search"]["home_limit"])
            home_items = [item for item in home if self._video_passes(item)]
            home_channels = self._channel_queue(session, home_items)
            self._inspect_channels(
                session, home_channels, "главная", home_start, home_end,
            )
        elif not self.stats.get("home_opened"):
            self.say(home_start, "Главная", "Похожие и главная не открывались: не было успешно просмотренного ролика для обучения YouTube")

    def _wave2_feedback(self):
        parts = []
        wrong_lang = self.stats.get("ai_judged", 0) - self.stats.get("language_matches", 0)
        if wrong_lang >= 3:
            parts.append(
                f"в первой волне {wrong_lang} каналов оказались на чужом/английском языке из-за автоперевода YouTube — "
                f"используй чисто локальные формулировки языка «{self.market['language_name']}» и местный контекст"
            )
        if self.stats.get("numeric_beats", 0) == 0:
            parts.append(
                "в первой волне почти все каналы не обошли число подписчиков по просмотрам — "
                "избегай «уроков/курсов для новичков» и крупных СМИ; предложи совершенно другие живые форматы внутри ниши: "
                "документальные истории, разборы феноменов/произведений/жанров, сравнения, малоизвестные факты, обзоры категорий или необычные эксперименты"
            )
        if not parts:
            parts.append("первая волна не собрала подтверждённую группу из двух каналов одной подниши; предложи другие перспективные углы внутри ниши")
        return "; ".join(parts)

    def _run_wave2(self, session):
        self.say(77, "Вторая волна", "Подбираю дополнительные запросы под другие форматы внутри ниши")
        w2_min = min(2, self.config["search"]["query_count_min"])
        w2_max = min(3, max(w2_min, self.config["search"]["query_count_max"] - 1))
        try:
            wave2_queries, wave2_notes = self._adapt_queries(
                already_tried=list(self.queries),
                extra_feedback=self._wave2_feedback(),
                count_min=w2_min,
                count_max=w2_max,
            )
        except (Cancelled, CancelledRequest):
            raise
        except Exception as exc:
            self.trace("wave2_queries_failed", error=self._short_error(exc))
            return []
        existing_lower = {q.lower() for q in self.queries}
        fresh_queries = [q for q in wave2_queries if q.lower() not in existing_lower]
        if not fresh_queries:
            return []
        self.queries.extend(fresh_queries)
        if wave2_notes:
            self.query_notes = (self.query_notes + " Вторая волна: " + wave2_notes).strip()
        self.trace("wave2_queries", queries=fresh_queries, notes=wave2_notes)
        found = []
        for idx, query in enumerate(fresh_queries, start=1):
            self.say(78 + idx, "Поиск (волна 2)", f"Ищу: {query}")
            found_query = session.search(
                query,
                self.config["search"]["results_per_query"],
                accept=self._video_passes,
                scroll_passes=self.config["search"]["scroll_passes"],
            )
            for card in found_query:
                card["query"] = query
            self.trace("search_result", query=query, wave=2, cards=found_query)
            found.extend(found_query)
        self._recover_search_metadata(session, found)
        candidates = self._filter_search(found, reset=False)
        self.trace("search_filtered", wave=2, stats=self.stats, candidates=candidates)
        wave2_channels = [
            url for url in self._channel_queue(session, candidates)
            if self._channel_key(url) not in self.seen_channels
        ]
        self.stats["unique_channels"] += len(wave2_channels)
        self.trace("channel_queue", wave=2, channels=wave2_channels, unique_channels=self.stats["unique_channels"])
        wave2_limit = max(6, self.config["search"]["channels_from_search"] // 2)
        self._inspect_channels(
            session, wave2_channels, "поиск (волна 2)", 82, 88,
            max_new=wave2_limit,
        )
        return wave2_channels

    def _text_ai_timeout(self):
        return min(50, int(self.config["ai"]["timeout_sec"]))

    def _adapt_queries(self, already_tried=None, extra_feedback="", count_min=None, count_max=None):
        minimum = count_min if count_min is not None else self.config["search"]["query_count_min"]
        maximum = count_max if count_max is not None else self.config["search"]["query_count_max"]
        tried = list(already_tried or [])
        tried_lower = {q.lower() for q in tried}
        last_error = "ИИ вернул меньше нужного числа поисковых запросов."
        feedback = extra_feedback or ""
        fallback_valid = []
        fallback_notes = ""
        for attempt in range(3):
            payload = {
                "niche_ru": self.niche,
                "country": self.country,
                "language_name": self.market["language_name"],
                "subniche_ru": self.subniche,
                "query_count_min": minimum,
                "query_count_max": maximum,
            }
            if tried:
                payload["already_tried"] = tried
            if feedback:
                payload["feedback"] = feedback
            data, _usage = chat_json(
                load_prompt("adapt_query.md"),
                json.dumps(payload, ensure_ascii=False),
                timeout=self._text_ai_timeout(),
                reasoning_effort=self.config["ai"]["reasoning_effort"],
                cancel_event=self.cancel_event,
            )
            queries = []
            seen = set(tried_lower)
            for item in data.get("queries") or []:
                query = re.sub(r"\s+", " ", str(item)).strip()
                key = query.lower()
                if query and key not in seen:
                    seen.add(key)
                    queries.append(query)
            notes = str(data.get("notes") or "").strip()
            lang_valid = [query for query in queries if self._query_matches_language(query)]
            if len(lang_valid) >= len(fallback_valid):
                fallback_valid = lang_valid
                fallback_notes = notes
            specific, rejected_reasons = self._filter_specific_queries(lang_valid, existing_queries=tried)
            self.trace(
                "query_attempt",
                attempt=attempt + 1,
                raw=queries,
                lang_valid=lang_valid,
                specific=specific,
                rejected=rejected_reasons,
            )
            if len(specific) >= minimum:
                return specific[:maximum], notes
            if len(lang_valid) < minimum:
                last_error = "ИИ вернул запросы не на языке страны."
                feedback = (
                    f"Нужно минимум {minimum} новых живых запросов именно на языке «{self.market['language_name']}», "
                    f"без английских обёрток. Предыдущие варианты: {queries}"
                )
            else:
                last_error = "ИИ вернул слишком общие или однотипные поисковые запросы."
                feedback = (
                    "Отклонены слишком общие/журнальные или повторяющиеся запросы: "
                    + "; ".join(rejected_reasons)
                    + ". Дай более конкретные запросы по разным форматам и подтемам внутри ниши."
                )
        if len(fallback_valid) >= minimum:
            return fallback_valid[:maximum], fallback_notes
        raise RuntimeError(last_error)

    def _filter_specific_queries(self, queries, existing_queries=None):
        accepted = []
        rejected = []
        prior = list(existing_queries or [])
        for query in queries:
            tokens = query_substantive_tokens(query)
            if len(tokens) < 2:
                rejected.append(f"«{query}» (слишком общий, без конкретной подтемы или задачи)")
                continue
            if any(queries_too_similar(query, existing) for existing in prior + accepted):
                rejected.append(f"«{query}» (повторяет угол другого запроса)")
                continue
            accepted.append(query)
        return accepted, rejected

    def _query_matches_language(self, query):
        marker = LOCAL_MARKERS.get(self.market["language"])
        if marker and marker.search(query):
            return True
        english_hits = len(re.findall(r"\b(the|and|best|review|reviews|how|what|with|for|top)\b", query, re.I))
        return english_hits < 2

    def _video_passes(self, item):
        duration = item.get("duration_sec")
        age = item.get("age_days")
        search = self.config["search"]
        if duration is None or age is None:
            return False
        if duration < search["min_duration_sec"] or duration > search["max_duration_sec"]:
            return False
        if age > search["max_age_days"]:
            return False
        return True

    def _recover_search_metadata(self, session, videos, max_recover=12):
        recovered = []
        attempted = {}
        search = self.config["search"]
        candidates = []
        for item in videos:
            if len(candidates) >= max_recover:
                break
            duration = item.get("duration_sec")
            age = item.get("age_days")
            if age is not None and age > search["max_age_days"]:
                continue
            if duration is not None and not self._duration_ok(duration):
                continue
            if duration is not None and age is not None:
                continue
            title_low = (item.get("title") or "").lower()
            pub_low = (item.get("published") or "").lower()
            if any(marker in title_low or marker in pub_low for marker in ("en direct", "live", "läuft gerade", "na żywo", "en vivo")):
                continue
            video_id = item.get("video_id")
            if not video_id:
                continue
            candidates.append(item)
        if not candidates:
            return
        unique_ids = list(dict.fromkeys(item["video_id"] for item in candidates))
        if hasattr(session, "video_details_batch"):
            with self._cache_lock:
                missing = [vid for vid in unique_ids if vid not in self.video_cache]
            if missing:
                batch = session.video_details_batch(missing, max_workers=6)
                with self._cache_lock:
                    self.video_cache.update(batch)
        for item in candidates:
            if self.cancel_event.is_set():
                raise Cancelled()
            video_id = item["video_id"]
            duration = item.get("duration_sec")
            age = item.get("age_days")
            if video_id not in attempted:
                try:
                    attempted[video_id] = self._video_details(session, video_id)
                except (Cancelled, CancelledRequest):
                    raise
                except Exception as exc:
                    self.trace("search_recovery_failed", video_id=video_id, error=self._short_error(exc))
                    attempted[video_id] = None
            details = attempted[video_id]
            if not details:
                continue
            if duration is None and details.get("duration_sec") is not None:
                item["duration_sec"] = details["duration_sec"]
            if details.get("views") is not None:
                item["views"] = details["views"]
            if details.get("published"):
                item["published"] = details["published"]
                if age is None:
                    item["age_days"] = parse_age_days(details["published"])
            if not item.get("channel_url") and details.get("channel_id"):
                item["channel_url"] = "https://www.youtube.com/channel/" + details["channel_id"]
            if video_id not in recovered:
                recovered.append(video_id)
        if recovered:
            self.trace("search_metadata_recovered", video_ids=recovered)

    def _filter_search(self, videos, reset=True):
        kept = []
        search = self.config["search"]
        if reset:
            self._seen_search_videos = set()
            self.stats["videos_found"] = 0
            self.stats["videos_kept"] = 0
            self.stats["dropped_duration"] = 0
            self.stats["dropped_age"] = 0
            self.stats["dropped_unknown"] = 0
            self.stats["missing_duration"] = 0
            self.stats["missing_age"] = 0
            self.unknown_examples = []
        seen = self._seen_search_videos
        for item in videos:
            video_id = item.get("video_id")
            if not video_id or video_id in seen:
                continue
            seen.add(video_id)
            self.stats["videos_found"] += 1
            duration = item.get("duration_sec")
            age = item.get("age_days")
            if duration is None or age is None:
                self.stats["dropped_unknown"] += 1
                if duration is None:
                    self.stats["missing_duration"] += 1
                if age is None:
                    self.stats["missing_age"] += 1
                if len(self.unknown_examples) < 12:
                    self.unknown_examples.append({
                        "title": item.get("title") or item.get("video_id") or "",
                        "url": item.get("url") or "",
                        "published": item.get("published") or "",
                        "duration_sec": duration,
                        "missing": ", ".join(filter(None, [
                            "длительность" if duration is None else "",
                            "дата" if age is None else "",
                        ])),
                    })
                continue
            if duration < search["min_duration_sec"] or duration > search["max_duration_sec"]:
                self.stats["dropped_duration"] += 1
                continue
            if age > search["max_age_days"]:
                self.stats["dropped_age"] += 1
                continue
            kept.append(item)
        self.stats["videos_kept"] += len(kept)
        return kept

    def _channel_queue(self, session, videos):
        best_by_key = {}
        order = []
        target_lang = self.market["language"]
        for index, item in enumerate(videos):
            url = item.get("channel_url") or ""
            if not url and item.get("video_id"):
                try:
                    details = self._video_details(session, item["video_id"])
                    if details.get("channel_id"):
                        url = "https://www.youtube.com/channel/" + details["channel_id"]
                except (Cancelled, CancelledRequest):
                    raise
                except Exception:
                    url = ""
            if not url:
                self.stats["missing_channel"] += 1
                self._technical(
                    item.get("channel") or item.get("title") or item.get("video_id"),
                    item.get("url") or "",
                    "у ролика не видно ссылку на канал",
                )
                continue
            key = self._channel_key(url)
            views = item.get("views")
            query = item.get("query") or ""
            title = item.get("title") or ""
            relevant = title_matches_query(title, query) if query else True
            foreign = title_looks_foreign(title, target_lang)
            if key not in best_by_key:
                best_by_key[key] = {
                    "url": url,
                    "views": views,
                    "index": index,
                    "relevant": relevant,
                    "foreign": foreign,
                }
                order.append(key)
            else:
                entry = best_by_key[key]
                entry["relevant"] = entry["relevant"] or relevant
                entry["foreign"] = entry["foreign"] and foreign
                prev = entry["views"]
                if views is not None and (prev is None or views > prev):
                    entry["views"] = views

        soft_min = self.config["channel"]["subs_soft_min"]

        def priority(key):
            entry = best_by_key[key]
            views = entry["views"]
            idx = entry["index"]
            # Сначала релевантные запросу ролики на языке страны, затем остальные.
            # Внутри каждой группы — сначала целевой трафик 10k–500k, затем >500k, без данных, <10k.
            rel_rank = 0 if entry["relevant"] else 1
            lang_rank = 0 if not entry["foreign"] else 1
            if views is not None and soft_min <= views <= 500_000:
                view_tier = (0, -views)
            elif views is not None and views > 500_000:
                view_tier = (1, -views)
            elif views is None:
                view_tier = (2, 0)
            else:
                view_tier = (3, -views)
            return (rel_rank, lang_rank, view_tier[0], view_tier[1], idx)

        ranked_keys = sorted(order, key=priority)
        return [best_by_key[key]["url"] for key in ranked_keys]

    def _channel_key(self, url):
        from urllib.parse import urlsplit

        parts = urlsplit((url or "").strip())
        path = parts.path.rstrip("/").lower()
        if path.startswith("/channel/"):
            return path.split("/")[2]
        if path.startswith("/@"):
            return "/" + path.split("/")[1]
        return path or (url or "").rstrip("/").lower()

    def _technical(self, channel, url, reason):
        self.technical_errors.append({"channel": channel, "url": url, "reason": reason})
        self.incomplete = "есть технические ошибки; часть каналов не проверена"

    def _prefetch_snapshots_batch(self, session, channel_urls, max_workers=6):
        if not hasattr(session, "channel_snapshot_fast"):
            return
        scan = self.config["search"]["channel_scan_videos"]
        todo = []
        with self._cache_lock:
            for url in channel_urls:
                key = self._channel_key(url)
                if key not in self.snapshots and key not in self.seen_channels:
                    todo.append((key, url))
        if not todo:
            return
        workers = min(max_workers, len(todo))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(session.channel_snapshot_fast, url, scan): key for key, url in todo}
            for fut, key in futs.items():
                if self.cancel_event.is_set():
                    break
                try:
                    snap = fut.result()
                    if snap is not None:
                        with self._cache_lock:
                            self.snapshots.setdefault(key, snap)
                except Exception:
                    continue

    def _start_watch_lookahead(self, session, upcoming_urls, source, source_subniche=""):
        """Пока браузер 40 секунд проигрывает ролик, в фоне предзагружаем следующие каналы + 5 роликов + ИИ."""
        if not upcoming_urls or not hasattr(session, "channel_snapshot_fast"):
            return None
        slice_urls = list(upcoming_urls[:8])

        def worker():
            try:
                self._prefetch_snapshots_batch(session, slice_urls, max_workers=6)
                channel_cfg = self.config["channel"]
                soft_min = channel_cfg["subs_soft_min"]
                last_n = channel_cfg["last_videos"]
                for url in slice_urls:
                    if self.cancel_event.is_set():
                        return
                    key = self._channel_key(url)
                    with self._cache_lock:
                        snap = self.snapshots.get(key)
                    if not snap:
                        continue
                    subs = snap.get("subscribers")
                    if subs is None or subs < soft_min:
                        continue
                    snap_videos = snap.get("videos") or []
                    qualifying = self._qualifying_videos(snap_videos)
                    if len(qualifying) >= last_n:
                        fifth_id = qualifying[last_n - 1]["video_id"]
                        cutoff = next((idx + 1 for idx, v in enumerate(snap_videos) if v.get("video_id") == fifth_id), len(snap_videos))
                        check_window = snap_videos[: max(cutoff, 8)]
                        if check_window and all(v.get("views") is not None and v["views"] < subs * 0.7 for v in check_window):
                            continue
                    cand_ids = [v["video_id"] for v in snap_videos[: min(len(snap_videos), 8)] if v.get("video_id")]
                    if hasattr(session, "video_details_batch") and cand_ids:
                        with self._cache_lock:
                            missing = [vid for vid in cand_ids if vid not in self.video_cache]
                        if missing:
                            batch = session.video_details_batch(missing, max_workers=5)
                            with self._cache_lock:
                                self.video_cache.update(batch)
                    details = []
                    with self._cache_lock:
                        for v in snap_videos:
                            if len(details) >= last_n:
                                break
                            item = self.video_cache.get(v.get("video_id"))
                            if not item or item.get("unavailable"):
                                continue
                            if self._duration_ok(item.get("duration_sec")):
                                details.append(item)
                    if len(details) < last_n or any(it.get("views") is None for it in details):
                        continue
                    if not any(it["views"] > subs for it in details):
                        continue
                    judge_key = (
                        snap.get("channel_id") or key,
                        tuple(it["video_id"] for it in details),
                        source_subniche if source == "похожие" else "",
                    )
                    with self._cache_lock:
                        if judge_key in self._prefetched_judgements:
                            continue
                    judged = self._judge_subniche(snap.get("title") or url, details, judge_key[2])
                    self._validate_subniche(judged, details, source == "похожие" and bool(source_subniche))
                    with self._cache_lock:
                        self._prefetched_judgements[judge_key] = judged
            except Exception:
                return

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()
        return thread

    def _inspect_channels(self, session, channel_urls, source, start, end, source_subniche="", max_new=None):
        total = max(1, min(len(channel_urls), max_new) if max_new is not None else len(channel_urls))
        inspected_eligible = 0
        inspected_total = 0
        max_total = (max_new * 2) if max_new is not None else None
        prefetch_cursor = 0
        for index, channel_url in enumerate(channel_urls):
            if self.cancel_event.is_set():
                raise Cancelled()
            if len(self.passed) >= self.config["report"]["channels_max"]:
                return
            if max_new is not None and inspected_eligible >= max_new:
                return
            if max_total is not None and inspected_total >= max_total:
                return
            if index >= prefetch_cursor:
                batch_end = min(len(channel_urls), index + 8)
                self._prefetch_snapshots_batch(session, channel_urls[index:batch_end], max_workers=6)
                prefetch_cursor = batch_end
            self._restore_if_needed(session)
            percent = start + int((end - start) * min(inspected_eligible, total - 1) / total)
            self.say(percent, "Канал", f"Проверяю канал {inspected_eligible + 1} из {total}")
            self._last_fast_sub_reject = False
            self._upcoming_urls = channel_urls[index + 1 : index + 9]
            try:
                added = self._inspect_one(session, channel_url, source, source_subniche)
                inspected_total += added
                if added and not self._last_fast_sub_reject:
                    inspected_eligible += added
            except (Cancelled, CancelledRequest):
                raise Cancelled()
            except Exception as exc:
                inspected_total += 1
                inspected_eligible += 1
                self.trace("channel_failed", channel_url=channel_url, source=source,
                           error_type=type(exc).__name__, error=str(exc))
                self._technical(channel_url, channel_url, "не удалось проверить канал: " + self._short_error(exc))

    def _inspect_one(self, session, channel_url, source, source_subniche=""):
        snap = self._snapshot(session, channel_url)
        channel_key = snap.get("channel_id") or self._channel_key(snap.get("url") or channel_url)
        if channel_key in self.seen_channels:
            self.stats["duplicate_channels"] += 1
            return 0
        self.seen_channels.add(channel_key)
        self.stats["channels_checked"] += 1
        if snap.get("url"):
            self.seen_channels.add(self._channel_key(snap["url"]))
        self.seen_channels.add(self._channel_key(channel_url))
        name = snap.get("title") or channel_url
        self.say_detail(f"Смотрю пять последних роликов: {name}")
        subscribers = snap.get("subscribers")
        videos = self._qualifying_videos(snap.get("videos") or [])
        self.trace("channel_snapshot", channel=name, url=snap.get("url") or channel_url,
                   subscribers=subscribers, verified=snap.get("verified"),
                   videos=snap.get("videos") or [], qualifying_videos=videos)
        evidence = {
            "subscribers": subscribers,
            "views": [],
            "model_reason": "",
        }
        if subscribers is None:
            if len(snap.get("videos") or []) < self.config["channel"]["last_videos"]:
                self._reject(
                    name,
                    snap.get("url") or channel_url,
                    "на канале меньше пяти роликов (и число подписчиков не отображается)",
                    evidence,
                )
            elif snap.get("subscribers_hidden"):
                item = {"channel": name, "url": snap.get("url") or channel_url,
                        "reason": "число подписчиков скрыто владельцем; числовой критерий невозможно проверить"}
                self.skipped_channels.append(item)
                self.trace("channel_unverifiable", **item)
            else:
                self._technical(name, snap.get("url") or channel_url, "не видно число подписчиков")
            return 1
        channel_cfg = self.config["channel"]
        if subscribers < channel_cfg["subs_soft_min"]:
            snap_pool = videos if videos else (snap.get("videos") or [])
            snap_views = [v.get("views") for v in snap_pool[: channel_cfg["last_videos"]] if v.get("views") is not None]
            evidence["views"] = snap_views
            reason = f"слишком мало подписчиков: {subscribers}"
            if any(view > subscribers * 5 for view in snap_views):
                reason += "; возможный перелив трафика"
            self._last_fast_sub_reject = True
            self.trace("channel_rejected", channel=name, reasons=[reason], views=snap_views, fast_sub_reject=True)
            self._reject(name, snap.get("url") or channel_url, reason, evidence)
            return 1
        if not (snap.get("videos") or []):
            if snap.get("channel_id"):
                self._reject(
                    name,
                    snap.get("url") or channel_url,
                    "на вкладке «Видео» нет обычных роликов (только Shorts, стримы или пустая вкладка)",
                    evidence,
                )
            else:
                self._technical(name, snap.get("url") or channel_url, "YouTube не вернул список роликов канала")
            return 1
        snap_videos = snap.get("videos") or []
        if len(videos) >= channel_cfg["last_videos"]:
            fifth_id = videos[channel_cfg["last_videos"] - 1]["video_id"]
            cutoff = next((idx + 1 for idx, v in enumerate(snap_videos) if v.get("video_id") == fifth_id), len(snap_videos))
            check_window = snap_videos[: max(cutoff, 8)]
            if check_window and all(
                v.get("views") is not None and v["views"] < subscribers * 0.7
                for v in check_window
            ):
                snap_views = [v["views"] for v in videos[: channel_cfg["last_videos"]]]
                evidence["views"] = snap_views
                reason = f"ни один из пяти последних роликов не набрал больше просмотров, чем подписчиков ({subscribers})"
                self.trace("channel_rejected", channel=name, reasons=[reason], views=snap_views, fast_views_reject=True)
                self._reject(name, snap.get("url") or channel_url, reason, evidence)
                return 1
        details = []
        scanned_details = []
        snap_all_videos = snap.get("videos") or []
        if hasattr(session, "video_details_batch") and snap_all_videos:
            # Параллельно подгружаем первые кандидаты (обычно 5–7 роликов за ~1.2 сек вместо ~12 сек)
            prefetch_ids = []
            for v in snap_all_videos:
                vid = v.get("video_id")
                if not vid:
                    continue
                d_sec = v.get("duration_sec")
                if d_sec is not None and not self._duration_ok(d_sec):
                    continue
                prefetch_ids.append(vid)
                if len(prefetch_ids) >= self.config["channel"]["last_videos"] + 2:
                    break
            if not prefetch_ids:
                prefetch_ids = [v["video_id"] for v in snap_all_videos[: self.config["channel"]["last_videos"] + 2] if v.get("video_id")]
            with self._cache_lock:
                missing_vids = [vid for vid in prefetch_ids if vid not in self.video_cache]
            if missing_vids:
                batch = session.video_details_batch(missing_vids, max_workers=6)
                with self._cache_lock:
                    self.video_cache.update(batch)
        for video in snap_all_videos:
            if len(details) >= self.config["channel"]["last_videos"]:
                break
            try:
                item = self._video_details(session, video["video_id"])
            except (Cancelled, CancelledRequest):
                raise
            except Exception as exc:
                self.trace("video_details_failed", channel=name, video_id=video["video_id"], error=self._short_error(exc))
                scanned_details.append({"video_id": video["video_id"], "duration_sec": None, "views": None, "published": "", "error": self._short_error(exc)})
                continue
            if item.get("unavailable"):
                self.trace("video_unavailable", channel=name, video_id=video["video_id"], status=item.get("playability_status", ""))
                continue
            scanned_details.append({
                "video_id": item.get("video_id"), "duration_sec": item.get("duration_sec"),
                "views": item.get("views"), "published": item.get("published"),
            })
            if self._duration_ok(item.get("duration_sec")):
                details.append(item)
        self.trace("duration_scan", channel=name, videos=scanned_details,
                   qualifying_ids=[item["video_id"] for item in details])
        if len(details) < self.config["channel"]["last_videos"]:
            missing_duration = any(item.get("duration_sec") is None for item in scanned_details)
            if not missing_duration:
                self._reject(
                    name, snap.get("url") or channel_url,
                    "среди последних роликов меньше пяти подходящих: без Shorts и вне коридора от 8 минут до 1 часа",
                    evidence,
                )
            else:
                self._technical(name, snap.get("url") or channel_url,
                                "не удалось прочитать точную длительность части последних роликов")
            return 1
        evidence["views"] = [item.get("views") for item in details]
        self.trace("video_details", channel=name, videos=[{
            "video_id": item.get("video_id"), "title": item.get("title"),
            "duration_sec": item.get("duration_sec"), "views": item.get("views"),
            "published": item.get("published"), "captions_length": len(item.get("captions") or ""),
        } for item in details])
        if any(item.get("views") is None for item in details):
            self._technical(name, snap.get("url") or channel_url, "не удалось прочитать точные просмотры пяти последних роликов")
            return 1
        if not any(item["views"] > subscribers for item in details):
            reason = f"ни один из пяти последних роликов не набрал больше просмотров, чем подписчиков ({subscribers})"
            self.trace("channel_rejected", channel=name, reasons=[reason], views=evidence["views"], pre_ai_views_reject=True)
            self._reject(name, snap.get("url") or channel_url, reason, evidence)
            return 1
        try:
            judge_key = (
                channel_key,
                tuple(item["video_id"] for item in details),
                source_subniche if source == "похожие" else "",
            )
            with self._cache_lock:
                judged = self._prefetched_judgements.pop(judge_key, None)
            if judged is None:
                judged = self._judge_subniche(name, details, judge_key[2])
                self._validate_subniche(judged, details, source == "похожие" and bool(source_subniche))
        except (Cancelled, CancelledRequest):
            raise
        except Exception as exc:
            self._technical(name, snap.get("url") or channel_url, "проверка подниши не удалась: " + self._short_error(exc))
            return 1
        evidence["model_reason"] = judged.get("reason") or ""
        self.trace("channel_judgement", channel=name, judgement=judged)
        self.stats["ai_judged"] += 1
        for field in ("fits_niche", "language_matches", "one_subniche"):
            if self._yes(judged.get(field)):
                self.stats[field] += 1
        self.channel_results[channel_key] = {
            "snap": snap, "details": details, "judged": judged,
            "source": source, "source_subniche": source_subniche,
        }
        ai_reasons = []
        if not self._yes(judged.get("fits_niche")):
            ai_reasons.append("канал не относится к заданной нише")
        if self.subniche and not self._yes(judged.get("fits_subniche")):
            ai_reasons.append("канал не держит указанную поднишу")
        if not self._yes(judged.get("one_subniche")):
            ai_reasons.append("канал не держит одну поднишу")
        if not self._yes(judged.get("language_matches")):
            ai_reasons.append("язык канала не совпадает со страной")
        if source == "похожие" and source_subniche:
            if not self._yes(judged.get("same_source_subniche")):
                ai_reasons.append("похожий ролик другой подниши")
        if not ai_reasons:
            self.stats["ai_passed"] += 1
        reasons = list(ai_reasons)
        thematic_ids = {
            item.get("video_id")
            for item in judged.get("videos") or []
            if self._yes(item.get("thematic"))
        }
        if not thematic_ids and self._yes(judged.get("fits_niche")):
            reasons.append("ИИ не отметил ни один тематический ролик")
        beats = [
            item for item in details
            if item["video_id"] in thematic_ids
            and item.get("views") is not None
            and item["views"] > subscribers
            and self._duration_ok(item.get("duration_sec"))
        ]
        if not beats:
            reasons.append(
                f"ни один тематический ролик из пяти не набрал больше просмотров, чем подписчиков ({subscribers})"
            )
        else:
            self.stats["numeric_beats"] += 1
        if not reasons:
            self.stats["strict_eligible"] += 1
        if reasons:
            self.trace("channel_rejected", channel=name, reasons=reasons, views=evidence["views"])
            self._reject(name, snap.get("url") or channel_url, "; ".join(reasons), evidence)
            return 1
        proof_card = max(beats, key=lambda video: video["views"])
        proof = next((item for item in details if item["video_id"] == proof_card["video_id"]), None)
        if not proof or not proof.get("title"):
            self._technical(name, snap.get("url") or channel_url, "не удалось открыть ролик-доказательство")
            return 1
        self.say_detail(f"Проверяю превью и кадры: {proof['title']}")
        try:
            self._visual_context = (snap, snap.get("url") or channel_url)
            visual = self._cached_visual(session, proof)
            if visual is None:
                raise RuntimeError("не удалось получить и проверить кадры")
        except (Cancelled, CancelledRequest):
            raise
        except Exception as exc:
            self._technical(name, snap.get("url") or channel_url, "визуальная проверка не удалась: " + self._short_error(exc))
            return 1
        visual_reasons = self._visual_reasons(visual)
        self.trace("visual_judgement", channel=name, proof_video=proof["video_id"], visual=visual,
                   reasons=visual_reasons)
        face_on_thumb = self._yes(visual.get("face_on_thumbnail"))
        base_notes = self._reference_notes(subscribers, details, snap)
        if face_on_thumb:
            base_notes.append("лицо на превью (нежелательно)")
        if visual_reasons:
            self._reject(name, snap.get("url") or channel_url, "; ".join(visual_reasons), evidence)
            self.channel_results[channel_key]["visual_rejected"] = True
            failed_primary = {
                "channel_key": channel_key,
                "title": name,
                "url": snap.get("url") or channel_url,
                "subscribers": subscribers,
                "beats": len(beats),
                "subniche": judged.get("subniche") or "без названия",
                "subniche_key": normalize_subniche(judged.get("subniche") or "без названия"),
                "source": source,
                "proof": proof,
                "notes": base_notes + visual_reasons,
                "views": evidence["views"],
                "typical_duration_sec": self._typical_duration(details),
                "frequency": self._frequency(details),
                "verified": bool(snap.get("verified")),
                "scores": visual.get("scores") or {},
                "face_on_thumbnail": face_on_thumb,
                "face_in_video": visual.get("face_in_video"),
                "primary_status": "Отсеян (визуал)",
            }
            failed_primary["score"] = compute_channel_score(failed_primary)
            self._record_primary(failed_primary)
            return 1
        self.stats["visual_passed"] += 1
        joined = snap.get("joined") or ""
        if not joined and hasattr(session, "channel_joined"):
            joined = session.channel_joined(snap.get("url") or channel_url)
            snap["joined"] = joined
        notes = list(base_notes)
        record = {
            "channel_key": channel_key,
            "title": name,
            "url": snap.get("url") or channel_url,
            "subscribers": subscribers,
            "beats": len(beats),
            "subniche": judged.get("subniche") or "без названия",
            "subniche_key": normalize_subniche(judged.get("subniche") or "без названия"),
            "source": source,
            "proof": proof,
            "notes": notes,
            "videos": details,
            "views": evidence["views"],
            "last_published": (details[0] or {}).get("published") or "",
            "typical_duration_sec": self._typical_duration(details),
            "frequency": self._frequency(details),
            "joined": joined,
            "video_count": snap.get("video_count"),
            "verified": bool(snap.get("verified")),
            "model_reason": judged.get("reason") or "",
            "scores": visual.get("scores") or {},
            "face_on_thumbnail": face_on_thumb,
            "face_in_video": visual.get("face_in_video"),
            "editing": visual.get("editing") or "",
            "thumbnail_text": visual.get("thumbnail_text") or "",
            "training_watched": False,
        }
        record["score"] = compute_channel_score(record)
        if subscribers > channel_cfg["subs_hard_max"] or snap.get("verified"):
            if subscribers > channel_cfg["subs_hard_max"] and "больше 100 тысяч подписчиков" not in record["notes"]:
                record["notes"].append("больше 100 тысяч подписчиков")
            if snap.get("verified") and "на канале есть галочка" not in record["notes"]:
                record["notes"].append("на канале есть галочка")
            record["primary_status"] = "На решение"
            self.review.append(record)
            self._record_primary(record)
            self.trace("channel_review", channel=name, url=record["url"], subscribers=subscribers,
                       subniche=record["subniche"], proof_video=proof["video_id"], notes=record["notes"])
            return 1
        self.say_detail(f"Смотрю ролик {self.config['visual']['watch_seconds']} секунд: {proof['title']}")
        upcoming = getattr(self, "_upcoming_urls", [])
        self._start_watch_lookahead(session, upcoming, source, source_subniche)
        try:
            session.play_seconds(proof["video_id"], self.config["visual"]["watch_seconds"])
            self.watched_proofs.add(proof["video_id"])
            record["training_watched"] = True
            self.trace("training_watched", channel=name, proof_video=proof["video_id"],
                       seconds=self.config["visual"]["watch_seconds"])
        except (Cancelled, CancelledRequest):
            record["primary_status"] = "Финал"
            self.passed.append(record)
            self._record_primary(record)
            record["notes"].append("обучающий просмотр прерван пользователем; рекомендации по ролику не запускались")
            raise
        except Exception as exc:
            err = self._short_error(exc)
            record["training_watched"] = False
            record["notes"].append(f"обучающий просмотр не выполнен ({err}); рекомендации по ролику не запускались")
            self.trace("training_failed", channel=name, proof_video=proof["video_id"], error=err)
            self._technical(
                name,
                record["url"],
                f"обучающий просмотр не выполнен (канал сохранён в результатах): {err}",
            )
        record["primary_status"] = "Финал"
        self.passed.append(record)
        self._record_primary(record)
        self.trace("channel_passed", channel=name, url=record["url"], subscribers=subscribers,
                   subniche=record["subniche"], proof_video=proof["video_id"],
                   training_watched=record["training_watched"], face_on_thumbnail=face_on_thumb, score=record["score"])
        return 1

    def _record_primary(self, record):
        key = str(record.get("channel_key") or "").lower()
        for existing in self.primary_passed:
            if key and str(existing.get("channel_key") or "").lower() == key:
                existing.update(record)
                return
        self.primary_passed.append(dict(record))

    def _group_channels(self, channels, allow_ai=False):
        groups = {}
        labels = {}
        for channel in channels:
            key = channel.get("subniche_key") or normalize_subniche(channel.get("subniche"))
            groups.setdefault(key, []).append(channel)
            labels.setdefault(key, channel.get("subniche") or "без названия")
        if allow_ai and len(groups) >= 2:
            merged = self._semantic_merge_groups(groups, labels)
            if merged is not None:
                return merged
        return [{"key": key, "subniche": labels[key], "channels": items} for key, items in groups.items()]

    def _semantic_merge_groups(self, groups, labels):
        items = []
        for key in groups:
            if not labels.get(key) or labels[key] == "без названия":
                continue
            sample_titles = []
            for ch in groups[key]:
                proof_title = (ch.get("proof") or {}).get("title")
                if proof_title and proof_title not in sample_titles:
                    sample_titles.append(proof_title[:90])
                for vid in (ch.get("videos") or [])[:2]:
                    vt = vid.get("title")
                    if vt and vt not in sample_titles:
                        sample_titles.append(vt[:90])
            items.append({"key": key, "label": labels[key], "sample_titles": sample_titles[:3]})
        if len(items) < 2 or not self.config.get("ai", {}).get("semantic_grouping", True):
            return None
        cache_key = tuple(sorted((item["key"], item["label"], tuple(item["sample_titles"])) for item in items))
        if hasattr(self, "_semantic_group_cache") and cache_key in self._semantic_group_cache:
            cached = self._semantic_group_cache[cache_key]
            if cached is None:
                return None
            return [
                {"key": entry["key"], "subniche": entry["subniche"], "channels": [ch for k in entry["keys"] for ch in groups[k]]}
                for entry in cached
            ]
        try:
            prompt = load_prompt("group_subniches.md")
            payload = {"niche_ru": self.niche, "items": items}
            data, _usage = chat_json(
                prompt,
                json.dumps(payload, ensure_ascii=False),
                timeout=self._text_ai_timeout(),
                reasoning_effort=self.config["ai"]["reasoning_effort"],
                cancel_event=self.cancel_event,
            )
        except (Cancelled, CancelledRequest):
            raise
        except Exception as exc:
            self.trace("subniche_group_fallback", error=self._short_error(exc))
            return None
        raw_groups = data.get("groups")
        if not isinstance(raw_groups, list):
            return None
        expected_keys = {item["key"] for item in items}
        seen_keys = set()
        result = []
        cached_spec = []
        for entry in raw_groups:
            if not isinstance(entry, dict):
                return None
            keys = entry.get("keys")
            canonical = str(entry.get("canonical") or "").strip()
            if not isinstance(keys, list) or not keys:
                return None
            bucket = []
            for key in keys:
                if key not in expected_keys or key in seen_keys:
                    return None
                seen_keys.add(key)
                bucket.extend(groups[key])
            label = canonical or labels[keys[0]]
            group_key = "+".join(sorted(keys))
            result.append({"key": group_key, "subniche": label, "channels": bucket})
            cached_spec.append({"key": group_key, "subniche": label, "keys": list(keys)})
        if seen_keys != expected_keys:
            return None
        for key, bucket in groups.items():
            if key not in expected_keys:
                result.append({"key": key, "subniche": labels[key], "channels": bucket})
                cached_spec.append({"key": key, "subniche": labels[key], "keys": [key]})
        if not hasattr(self, "_semantic_group_cache"):
            self._semantic_group_cache = {}
        self._semantic_group_cache[cache_key] = cached_spec
        self.trace("subniche_groups", groups=[{"subniche": g["subniche"], "count": len(g["channels"])} for g in result])
        return result

    def _has_confirmed_group(self):
        minimum = self.config["report"]["subniche_min_channels"]
        grouped = self._group_channels(self.passed, allow_ai=False)
        if any(len(group["channels"]) >= minimum for group in grouped):
            return True
        if len(grouped) >= 2:
            grouped_ai = self._group_channels(self.passed, allow_ai=True)
            return any(len(group["channels"]) >= minimum for group in grouped_ai)
        return False

    def _relaxed_pass(self, session, search_channels):
        self.relaxed_attempted = True
        ordered_keys = [self._channel_key(url) for url in search_channels]
        ordered_keys.extend(key for key in self.channel_results if key not in ordered_keys)
        for key in dict.fromkeys(ordered_keys):
            if self.cancel_event.is_set():
                raise Cancelled()
            if len(self.relaxed_passed) >= self.config["report"]["channels_max"]:
                break
            saved = self.channel_results.get(key)
            if not saved or saved.get("visual_rejected"):
                continue
            snap = saved["snap"]
            identity = {str(key).lower(), str(snap.get("channel_id") or "").lower(),
                        self._channel_key(snap.get("url") or "")} - {""}
            existing = self.passed + self.review + self.relaxed_passed
            if any(identity & {str(item.get("channel_key") or "").lower(),
                               self._channel_key(item.get("url") or "")}
                   for item in existing):
                continue
            try:
                self._relaxed_candidate(session, key, saved)
            except (Cancelled, CancelledRequest):
                raise
            except Exception as exc:
                self.trace("relaxed_candidate_failed", channel_key=key,
                           error_type=type(exc).__name__, error=str(exc))
                self._technical(snap.get("title") or key, snap.get("url") or "",
                                "проверка смешанного кандидата не удалась: " + self._short_error(exc))

    def _relaxed_candidate(self, session, key, saved):
        minimum_subniche = self.config["report"]["relaxed_subniche_videos"]
        minimum_thematic = self.config["report"]["relaxed_thematic_videos"]
        snap = saved["snap"]
        details = saved["details"]
        judged = saved["judged"]
        self._validate_subniche(judged, details, saved["source"] == "похожие" and bool(saved["source_subniche"]))
        name = snap.get("title") or snap.get("url") or key
        if not self._yes(judged.get("fits_niche")) or not self._yes(judged.get("language_matches")):
            return
        if self.subniche and not self._yes(judged.get("fits_subniche")):
            return
        if saved["source"] == "похожие" and saved["source_subniche"] and not self._yes(judged.get("same_source_subniche")):
            return
        model_ids = {item.get("video_id") for item in judged.get("videos") or []}
        if model_ids != {item["video_id"] for item in details}:
            return
        video_judgements = {item.get("video_id"): item for item in judged.get("videos") or []}
        thematic = [item for item in details if self._yes((video_judgements.get(item["video_id"]) or {}).get("thematic"))]
        thematic_ids = {item["video_id"] for item in thematic}
        subniche_ids = {item.get("video_id") for item in judged.get("videos") or []
                        if self._yes(item.get("core_subniche"))} & thematic_ids
        if len(thematic) < minimum_thematic or len(subniche_ids) < minimum_subniche:
            return
        subscribers = snap.get("subscribers")
        if subscribers is None or subscribers < self.config["channel"]["subs_soft_min"]:
            self.trace("relaxed_numeric_skip", channel=name, subscribers=subscribers)
            return
        if subscribers > self.config["channel"]["subs_hard_max"] or snap.get("verified"):
            return
        beats = [item for item in thematic if item.get("views") is not None and item["views"] > subscribers]
        self.trace("relaxed_beats", channel=name, thematic=len(thematic), core=len(subniche_ids), beats=len(beats))
        if not beats:
            return
        proof = max(beats, key=lambda item: item["views"])
        visual = self._cached_visual(session, proof)
        if visual is None:
            self._technical(name, snap.get("url"), "визуальная проверка смешанного кандидата не удалась")
            return
        reasons = self._visual_reasons(visual)
        self.trace("relaxed_visual", channel=name, proof_video=proof["video_id"], reasons=reasons)
        face_on_thumb = self._yes(visual.get("face_on_thumbnail"))
        if reasons:
            failed_relaxed = {
                "channel_key": key,
                "title": name,
                "url": snap.get("url"),
                "subscribers": subscribers,
                "beats": len(beats),
                "subniche": judged.get("subniche") or "без названия",
                "subniche_key": normalize_subniche(judged.get("subniche") or "без названия"),
                "source": saved["source"],
                "proof": proof,
                "notes": self._reference_notes(subscribers, details, snap)
                + (["лицо на превью (нежелательно)"] if face_on_thumb else [])
                + reasons,
                "views": [item.get("views") for item in details],
                "typical_duration_sec": self._typical_duration(details),
                "frequency": self._frequency(details),
                "verified": bool(snap.get("verified")),
                "scores": visual.get("scores") or {},
                "face_on_thumbnail": face_on_thumb,
                "face_in_video": visual.get("face_in_video"),
                "relaxed": True,
                "primary_status": "Отсеян (визуал)",
            }
            failed_relaxed["score"] = compute_channel_score(failed_relaxed)
            self._record_primary(failed_relaxed)
            return
        self.stats["visual_passed"] += 1
        joined = snap.get("joined") or ""
        if not joined and hasattr(session, "channel_joined"):
            joined = session.channel_joined(snap.get("url") or "")
            snap["joined"] = joined
        training_watched = proof["video_id"] in self.watched_proofs
        training_note = ""
        if not training_watched:
            try:
                session.play_seconds(proof["video_id"], self.config["visual"]["watch_seconds"])
                self.watched_proofs.add(proof["video_id"])
                training_watched = True
            except (Cancelled, CancelledRequest):
                raise
            except Exception as exc:
                err = self._short_error(exc)
                training_note = f"обучающий просмотр не выполнен ({err})"
                self.trace("training_failed", channel=name, proof_video=proof["video_id"], error=err, relaxed=True)
        record = {
            "channel_key": key,
            "title": name, "url": snap.get("url"), "subscribers": subscribers,
            "beats": len(beats), "subniche": judged.get("subniche") or "без названия",
            "subniche_key": normalize_subniche(judged.get("subniche") or "без названия"),
            "source": saved["source"], "proof": proof, "videos": details,
            "views": [item.get("views") for item in details],
            "notes": self._reference_notes(subscribers, details, snap),
            "frequency": self._frequency(details),
            "last_published": (details[0] or {}).get("published") or "",
            "typical_duration_sec": self._typical_duration(details),
            "joined": joined, "video_count": snap.get("video_count"),
            "verified": bool(snap.get("verified")), "model_reason": judged.get("reason") or "",
            "scores": visual.get("scores") or {}, "face_on_thumbnail": face_on_thumb,
            "face_in_video": visual.get("face_in_video"),
            "editing": visual.get("editing") or "", "thumbnail_text": visual.get("thumbnail_text") or "",
            "core_subniche_videos": len(subniche_ids), "thematic_videos": len(thematic),
            "relaxed": True,
            "training_watched": training_watched,
            "primary_status": "Смешанная",
        }
        if face_on_thumb:
            record["notes"].append("лицо на превью (нежелательно)")
        record["notes"].append(f"смягчённый отбор: {len(subniche_ids)} из 5 в основной поднише; {len(thematic)} из 5 в исходной нише")
        if training_note:
            record["notes"].append(training_note)
        record["score"] = compute_channel_score(record)
        self.relaxed_passed.append(record)
        self._record_primary(record)
        self.trace("relaxed_passed", channel=name, core_subniche_videos=len(subniche_ids),
                   thematic_videos=len(thematic), proof_video=proof["video_id"])


    def _qualifying_videos(self, videos):
        chosen = []
        for video in videos:
            duration = video.get("duration_sec")
            if duration is None:
                continue
            if duration < 60:
                continue
            if not self._duration_ok(duration):
                continue
            chosen.append(video)
            if len(chosen) >= self.config["channel"]["last_videos"]:
                break
        return chosen

    def _duration_ok(self, duration):
        if duration is None:
            return False
        search = self.config["search"]
        return search["min_duration_sec"] <= duration <= search["max_duration_sec"]

    def _reference_notes(self, subscribers, details, snap):
        notes = []
        channel_cfg = self.config["channel"]
        if channel_cfg["subs_around_min"] <= subscribers <= channel_cfg["subs_around_max"]:
            notes.append("подписчиков около 20 тысяч")
        elif subscribers < channel_cfg["subs_target_min"]:
            notes.append("подписчиков меньше целевых 30 тысяч")
        if subscribers > channel_cfg["subs_target_max"]:
            notes.append("подписчиков больше целевых 50 тысяч")
        frequency = self._frequency(details)
        if frequency and frequency.get("per_week") is not None and frequency["per_week"] < 0.5:
            notes.append("редкий выход роликов")
        typical = self._typical_duration(details)
        if typical and (typical < 15 * 60 or typical > 25 * 60):
            notes.append("длительность вне ориентира 15–25 минут")
        if snap.get("verified"):
            notes.append("на канале есть галочка")
        return notes

    def _frequency(self, details):
        dates = []
        for item in details:
            raw = (item.get("published") or "")[:10]
            try:
                dates.append(datetime.strptime(raw, "%Y-%m-%d"))
            except ValueError:
                continue
        dates.sort()
        if len(dates) < 2:
            return {"per_week": None, "text": "нет данных"}
        span = (dates[-1] - dates[0]).days
        if span <= 0:
            return {"per_week": None, "text": "ролики вышли в один день"}
        per_week = (len(dates) - 1) * 7 / span
        return {"per_week": round(per_week, 2), "text": f"{per_week:.1f} ролика в неделю"}

    def say_detail(self, detail):
        self.progress(None, None, detail)

    def _reject(self, name, url, reason, evidence=None):
        item = {"channel": name, "url": url, "reason": reason, "short_reason": reason}
        if evidence:
            views = evidence.get("views") or []
            numeric_views = [v for v in views if isinstance(v, (int, float))]
            if numeric_views:
                item["max_views"] = int(max(numeric_views))
            if views:
                item["reason"] += ". Просмотры пяти: " + ", ".join("нет данных" if view is None else str(view) for view in views)
            if evidence.get("subscribers") is not None:
                item["subscribers"] = evidence["subscribers"]
                item["reason"] += f". Подписчики: {evidence['subscribers']}"
            if evidence.get("model_reason"):
                item["reason"] += ". Модель: " + evidence["model_reason"]
        self.rejects.append(item)

    def _short_error(self, exc):
        text = str(exc).splitlines()[0].strip()
        return text[:180] or "неизвестная ошибка"

    def _yes(self, value):
        return value is True or str(value).strip().lower() in {"true", "1", "yes", "да"}

    def _human_fail(self, exc):
        text = str(exc).strip() or "проверка оборвалась"
        lowered = text.lower()
        if any(marker in lowered for marker in ("connection closed", "target closed", "target crashed", "page crashed", "has been closed", "spawn eperm")):
            return "браузер YouTube закрылся во время проверки"
        if "ии не вернул" in lowered or "jetapi" in lowered or "timeout" in lowered or "timed out" in lowered:
            return "ИИ не ответил вовремя"
        return text

    def _snapshot(self, session, channel_url):
        key = self._channel_key(channel_url)
        with self._cache_lock:
            cached = self.snapshots.get(key)
        if cached is not None:
            return cached
        scan = self.config["search"]["channel_scan_videos"]
        snap = session.channel_snapshot(channel_url, scan)
        videos = self._qualifying_videos(snap.get("videos") or [])
        subs = snap.get("subscribers")
        vcount = snap.get("video_count")
        need_retry = (
            (subs is None and not snap.get("subscribers_hidden"))
            or (
                subs is not None
                and subs >= self.config["channel"]["subs_soft_min"]
                and len(videos) < self.config["channel"]["last_videos"]
                and (vcount is None or len(snap.get("videos") or []) < min(scan, vcount))
                and len(snap.get("videos") or []) > 0
            )
        )
        if need_retry:
            snap = session.channel_snapshot(channel_url, scan)
        with self._cache_lock:
            self.snapshots[key] = snap
        return snap

    def _video_details(self, session, video_id):
        with self._cache_lock:
            cached = self.video_cache.get(video_id)
        if cached is not None:
            return cached
        item = session.video_details(video_id)
        with self._cache_lock:
            self.video_cache[video_id] = item
        return item

    def _cached_visual(self, session, proof):
        video_id = proof["video_id"]
        if video_id not in self.visual_cache:
            self.visual_cache[video_id] = self._judge_visual(session, proof)
        return self.visual_cache[video_id]

    def _typical_duration(self, videos):
        values = sorted(video.get("duration_sec") for video in videos if video.get("duration_sec"))
        if not values:
            return None
        return values[len(values) // 2]

    def _visual_reasons(self, visual):
        # Жёсткие отказы: unreadable, slideshow (> 0.33), kids, language_mismatch.
        # face_on_thumbnail — нежелательный признак (не отказ).
        boolean_values = {"true", "false", "1", "0", "yes", "no", "да", "нет"}
        def decision(value):
            return isinstance(value, (bool, int, str)) and str(value).strip().lower() in boolean_values
        gates = ("unreadable", "slideshow", "kids", "language_mismatch")
        if not isinstance(visual, dict) or not (
            decision(visual.get("hard_fail")) or all(decision(visual.get(field)) for field in gates)
        ):
            raise ValueError("ИИ не вернул явное решение визуальной проверки")
        reasons = []
        if self._yes(visual.get("unreadable")):
            reasons.append("превью или кадры не удалось прочитать")
        share = visual.get("slideshow_share")
        if self._yes(visual.get("slideshow")) or (isinstance(share, (int, float)) and share > self.config["visual"]["slideshow_share_max"]):
            reasons.append("больше трети кадров — картинки или слайды")
        if self._yes(visual.get("kids")):
            reasons.append("детский контент")
        if self._yes(visual.get("language_mismatch")):
            reasons.append("язык ролика не совпадает со страной")
        if self._yes(visual.get("hard_fail")) and not reasons:
            # Если ИИ по привычке поставил hard_fail только из-за лица на превью — не отклоняем.
            raw_reasons = [str(r).lower() for r in (visual.get("hard_fail_reasons") or [])]
            face_only = (
                self._yes(visual.get("face_on_thumbnail"))
                and (not raw_reasons or all("face" in r or "лиц" in r for r in raw_reasons))
            )
            if not face_only:
                reasons.append("визуальная проверка не пройдена")
        return reasons

    def _validate_subniche(self, judged, details, require_source=False):
        def boolean(value):
            return isinstance(value, (bool, int, str)) and str(value).strip().lower() in {
                "true", "false", "1", "0", "yes", "no", "да", "нет"
            }
        if not isinstance(judged, dict):
            raise ValueError("ИИ не вернул объект решения по поднише")
        required = ["fits_niche", "one_subniche", "language_matches"]
        if self.subniche:
            required.append("fits_subniche")
        if require_source:
            required.append("same_source_subniche")
        if any(not boolean(judged.get(field)) for field in required):
            raise ValueError("ИИ не вернул явные логические решения по поднише")
        videos = judged.get("videos")
        expected = {item["video_id"] for item in details}
        if (not isinstance(videos, list) or len(videos) != len(details)
                or any(not isinstance(item, dict) or not isinstance(item.get("video_id"), str)
                       for item in videos)):
            raise ValueError("ИИ не вернул ровно одно решение для каждого ролика")
        ids = [item["video_id"] for item in videos]
        if len(set(ids)) != len(ids) or set(ids) != expected:
            raise ValueError("ИИ вернул повторные или неверные идентификаторы роликов")
        if any(not boolean(item.get(field)) for item in videos for field in ("thematic", "core_subniche")):
            raise ValueError("ИИ не вернул явные логические решения по роликам")

    def _judge_subniche(self, channel_title, details, source_subniche=""):
        payload = {
            "niche_ru": self.niche,
            "subniche_ru": self.subniche,
            "source_subniche_ru": source_subniche,
            "country": self.country,
            "language_name": self.market["language_name"],
            "channel_title": channel_title,
            "videos": [
                {
                    "video_id": item["video_id"],
                    "title": item["title"],
                    "description": (item.get("description") or "")[:500],
                    "duration_sec": item.get("duration_sec"),
                    "views": item.get("views"),
                    "published": item.get("published"),
                }
                for item in details
            ],
        }
        data, _usage = chat_json(
            load_prompt("channel_subniche.md"),
            json.dumps(payload, ensure_ascii=False),
            timeout=self._text_ai_timeout(),
            reasoning_effort=self.config["ai"]["reasoning_effort"],
            cancel_event=self.cancel_event,
        )
        return data

    def _judge_visual(self, session, proof):
        snap, channel_url = getattr(self, "_visual_context", (None, ""))
        # Параллельно со снятием 9 кадров в браузере скачиваем превью, субтитры и дату создания канала
        thumb_box = {}
        def _bg_thumb():
            try:
                thumb_box["path"] = session.thumbnail(proof["video_id"])
            except Exception as exc:
                thumb_box["error"] = exc
        def _bg_captions():
            try:
                if hasattr(session, "load_video_captions"):
                    session.load_video_captions(proof, http_only=True)
            except Exception:
                pass
        def _bg_joined():
            try:
                if snap is not None and not snap.get("joined") and channel_url and hasattr(session, "channel_joined_fast"):
                    snap["joined"] = session.channel_joined_fast(channel_url)
            except Exception:
                pass

        t_thumb = threading.Thread(target=_bg_thumb, daemon=True)
        t_caps = threading.Thread(target=_bg_captions, daemon=True)
        t_join = threading.Thread(target=_bg_joined, daemon=True)
        t_thumb.start()
        t_caps.start()
        t_join.start()
        t_thumb.join(timeout=0.3)
        if "error" in thumb_box:
            if isinstance(thumb_box["error"], (Cancelled, CancelledRequest)):
                raise thumb_box["error"]
            return {"unreadable": True, "hard_fail": True}

        frames = session.frames(
            proof["video_id"],
            proof.get("duration_sec") or 0,
            self.config["visual"]["frames_per_segment"],
            self.config["visual"].get("segment_seconds", 70),
        )
        t_thumb.join(timeout=20)
        t_caps.join(timeout=15)
        t_join.join(timeout=10)

        if "error" in thumb_box:
            if isinstance(thumb_box["error"], (Cancelled, CancelledRequest)):
                raise thumb_box["error"]
            return {"unreadable": True, "hard_fail": True}
        thumb_path = thumb_box.get("path")
        if not thumb_path:
            return {"unreadable": True, "hard_fail": True}
        images = [thumb_path]
        expected_frames = self.config["visual"]["frames_per_segment"] * 3
        if len(frames) < expected_frames:
            return {"hard_fail": True, "unreadable": True, "hard_fail_reasons": [f"получено {len(frames)} из {expected_frames} кадров ролика"]}
        images.extend(frames)
        payload = {
            "title": proof.get("title"),
            "caption_or_transcript": proof.get("captions") or "",
            "description": (proof.get("description") or "")[:500],
            "language_name": self.market["language_name"],
        }
        data, _usage = chat_json(
            load_prompt("visual_check.md"),
            json.dumps(payload, ensure_ascii=False),
            image_paths=images,
            timeout=self.config["ai"]["timeout_sec"],
            reasoning_effort=self.config["ai"]["reasoning_effort"],
            cancel_event=self.cancel_event,
        )
        return data

    def _restore_if_needed(self, session):
        if session.training_lost and self.passed:
            self.say_detail("Браузер перезапустился, коротко повторяю просмотр прошедших роликов")
            session.restore_training()

    def _expand(self, session, video_ids, start, end):
        by_id = {item["proof"]["video_id"]: item for item in self.passed if item.get("proof")}
        for video_id in video_ids[:4]:
            if self.cancel_event.is_set():
                raise Cancelled()
            self._restore_if_needed(session)
            self.say(start, "Похожие", "Разбираю похожие ролики")
            source = by_id.get(video_id) or {}
            collected = []
            seen = set()
            for item in session.similar(video_id, self.config["search"]["similar_limit"]):
                if not self._video_passes(item):
                    continue
                url = item.get("channel_url")
                if url and url not in seen:
                    seen.add(url)
                    collected.append(url)
            self._inspect_channels(
                session, collected, "похожие", start, end,
                source_subniche=source.get("subniche") or "",
            )

    def _write(self):
        grouped = self._group_channels(self.passed, allow_ai=len(self.passed) >= 2)
        confirmed = []
        candidates = []
        minimum = self.config["report"]["subniche_min_channels"]
        confirmed_keys = set()
        for group in grouped:
            channels = group["channels"]
            if len(channels) >= minimum:
                confirmed.append({"subniche": group["subniche"], "channels": channels})
                for ch in channels:
                    confirmed_keys.add(str(ch.get("channel_key") or "").lower())
            else:
                candidates.extend(channels)
        for ch in self.primary_passed:
            if str(ch.get("channel_key") or "").lower() in confirmed_keys or ch.get("primary_status") in ("Финал", "Подтверждена", "Кандидат"):
                ch["primary_status"] = "Прошёл отбор"
            elif ch.get("primary_status") == "На решение":
                ch["primary_status"] = "На проверку вручную"
            elif ch.get("primary_status") == "Смешанная":
                ch["primary_status"] = "Смешанная тематика"
            elif ch.get("primary_status") == "Отсеян (визуал)":
                ch["primary_status"] = "Отсеян на визуальной проверке"
        now = datetime.now(MOSCOW_TZ).strftime("%d.%m.%Y %H:%M, Москва")
        path = excel_report_path(ROOT, self.niche, self.country)
        write_excel_report(path, {
            "niche": self.niche,
            "country": self.country,
            "language_name": self.market["language_name"],
            "subniche": self.subniche,
            "queries": self.queries,
            "query_notes": self.query_notes,
            "checked_at": now,
            "passed": self.passed,
            "primary_passed": self.primary_passed,
            "confirmed": confirmed,
            "candidates": candidates,
            "review": self.review,
            "relaxed_passed": self.relaxed_passed,
            "relaxed_attempted": self.relaxed_attempted,
            "rejects": self.rejects,
            "stats": self.stats,
            "unknown_examples": self.unknown_examples,
            "technical_errors": self.technical_errors,
            "skipped_channels": self.skipped_channels,
            "trace_path": str(self.trace_path) if self.trace_path else "",
            "incomplete": self.incomplete,
        })
        return path
