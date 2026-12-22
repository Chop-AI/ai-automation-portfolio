import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from search_job import SearchJob
from report_docx import write_report
from youtube_session import YouTubeSession


def job():
    return SearchJob("Смартфон", "", "Испания", lambda *_: None, threading.Event())


def check(condition, message):
    if not condition:
        raise SystemExit(message)


def main():
    item = job()
    check(item._channel_key("https://www.youtube.com/channel/UCabc/?hl=es") == "ucabc", "canonical channel key")
    check(item._channel_key("https://www.youtube.com/@Name/videos") == "/@name", "handle key")

    item._technical("Канал", "https://example.test", "сбой чтения")
    check(bool(item.incomplete), "technical error must make report incomplete")
    check(len(item.technical_errors) == 1, "technical error must not become method rejection")
    check(not item.rejects, "technical errors must stay separate from rejects")

    cards = [
        {"video_id": "a" * 11, "duration_sec": 900, "age_days": 20},
        {"video_id": "b" * 11, "duration_sec": 900, "age_days": None, "published": "hace 1 m"},
        {"video_id": "c" * 11, "duration_sec": None, "age_days": 10},
    ]
    item._filter_search(cards)
    check(item.stats["videos_kept"] == 1, "unknown data must not pass")
    check(item.stats["missing_age"] == 1 and item.stats["missing_duration"] == 1, "separate unknown counters")
    check(len(item.unknown_examples) == 2, "unknown examples retained")

    hidden = job()
    class HiddenSession:
        def channel_snapshot(self, *_args):
            return {"title": "Hidden", "url": "https://example.test/c", "channel_id": "UCabc",
                    "subscribers": None, "subscribers_hidden": True, "videos": [{"video_id": str(i), "duration_sec": 600} for i in range(5)]}
    hidden._inspect_one(HiddenSession(), "https://example.test/c", "поиск")
    check(len(hidden.skipped_channels) == 1 and not hidden.incomplete, "hidden subscribers must not fail whole run")

    class DurationSession:
        def __init__(self, durations, views=30000):
            self.durations = durations
            self.views = views
            self.opened = []
        def video_details(self, video_id):
            self.opened.append(video_id)
            index = int(video_id)
            return {"video_id": video_id, "title": video_id, "duration_sec": self.durations[index],
                    "views": self.views, "published": "2026-12-01", "description": ""}

    durations = [600, 600, 300, 600, 600, 600]
    exact = job()
    exact._snapshot = lambda *_args: {"title": "Exact", "url": "https://example.test/e", "channel_id": "UCexact",
                                      "subscribers": 25000, "videos": [{"video_id": str(i)} for i in range(len(durations))]}
    exact._judge_subniche = lambda *_args: (_ for _ in ()).throw(RuntimeError("stop after exact five"))
    duration_session = DurationSession(durations)
    exact._inspect_one(duration_session, "https://example.test/e", "поиск")
    check(duration_session.opened == ["0", "1", "2", "3", "4", "5"], "scan past short video to exact fifth")
    check(len(exact.technical_errors) == 1 and "stop after exact five" in exact.technical_errors[0]["reason"], "exact five must reach model")

    insufficient = job()
    insufficient._snapshot = lambda *_args: {"title": "Short", "url": "https://example.test/s", "channel_id": "UCshort",
                                            "subscribers": 25000, "videos": [{"video_id": str(i)} for i in range(3)]}
    insufficient._inspect_one(DurationSession([300, 600, 300]), "https://example.test/s", "поиск")
    check(len(insufficient.rejects) == 1 and not insufficient.incomplete, "fewer than five is method rejection")

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "report.docx"
        write_report(path, {
            "niche": "Смартфон", "country": "Испания", "language_name": "испанский",
            "subniche": "", "queries": ["mejores móviles"], "query_notes": "",
            "checked_at": "20.12.2026 20:00, Москва", "passed": [], "confirmed": [],
            "candidates": [], "review": [], "rejects": [], "stats": item.stats,
            "unknown_examples": item.unknown_examples, "technical_errors": item.technical_errors,
            "skipped_channels": [], "incomplete": "",
            "relaxed_attempted": True, "relaxed_passed": [{"title": "Mixed", "url": "https://example.test",
                "subscribers": 100, "beats": 1, "core_subniche_videos": 2, "thematic_videos": 3}],
        })
        check(path.exists() and path.stat().st_size > 1000, "diagnostic DOCX must be written")
        from docx import Document
        text = "\n".join(p.text for p in Document(path).paragraphs)
        check("Каналы со смешанными поднишами" in text and "2 роликов в основной поднише" in text,
              "DOCX must distinguish relaxed channels")
        check("Прошедших каналов нет" not in text, "relaxed result must not be reported as no channels")
        check("не доказывает отсутствие" in text and "Строгий отбор" in text,
              "report separates strict and relaxed and explains sampling limits")
    session = YouTubeSession({"hl": "es", "gl": "ES", "language": "es"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    session.page = type("Page", (), {"content": lambda self: '<script>var ytInitialData = {"videoRenderer": {"videoId": "abc"}};</script>'})()
    check(session.initial_data()["videoRenderer"]["videoId"] == "abc", "initial JSON extraction")

    header_data = {"pageHeaderViewModel": {"metadata": {"contentMetadataViewModel": {
        "metadataRows": [{"metadataParts": [{"accessibilityLabel": "12 200 abonnés"}, {"accessibilityLabel": "13 vidéos"}]},
                         {"content": [{"text": "12 200 abonnés"}, {"text": "13 vidéos"}], "type": "metadataRow"}]
    }}}}
    class HeaderSession(YouTubeSession):
        def __init__(self):
            self.page = None
    header = HeaderSession()._channel_header(header_data)
    check(header["subscribers"] == 12200 and header["video_count"] == 13, "structured channel header")
    list_header_data = {"pageHeaderViewModel": {"metadata": {"contentMetadataViewModel": {
        "metadataRows": [[{"metadataParts": [{"accessibilityLabel": "12 200 abonnés"}, {"accessibilityLabel": "13 vidéos"}]}]]
    }}}}
    check(HeaderSession()._channel_header(list_header_data)["subscribers"] == 12200, "nested metadata rows")

    def saved_channel(core_count, thematic_count):
        mixed = job()
        videos = [{"video_id": str(i), "title": str(i), "duration_sec": 900, "views": 1000,
                   "published": "2026-12-01", "url": f"https://example.test/{i}"} for i in range(5)]
        for video in videos:
            video["views"] = 20000
        judged ={"fits_niche": True, "fits_subniche": True, "same_source_subniche": True,
                  "one_subniche": False, "language_matches": True, "subniche": "обзоры",
                  "videos": [{"video_id": str(i), "thematic": i < thematic_count,
                              "core_subniche": i < core_count} for i in range(5)]}
        mixed.channel_results["@mixed"] = {"snap": {"title": "Mixed", "url": "https://example.test/@mixed",
                                                 "subscribers": 15000}, "details": videos, "judged": judged,
                                                 "source": "поиск", "source_subniche": ""}
        return mixed

    class RelaxedSession:
        def __init__(self):
            self.trained_videos = []
            self.played = []
        def play_seconds(self, video_id, seconds):
            self.played.append((video_id, seconds))
            self.trained_videos.append(video_id)

    mixed = saved_channel(2, 3)
    mixed._cached_visual = lambda *_args: {"hard_fail": False, "scores": {}}
    relaxed_session = RelaxedSession()
    mixed._relaxed_pass(relaxed_session, [])
    check(len(mixed.relaxed_passed) == 1 and not mixed.passed, "two core videos only enter relaxed section")
    check(relaxed_session.played == [("0", 40)], "relaxed proof is played once")
    check(len(mixed.relaxed_passed[0]["proof"]["video_id"]) == 1, "relaxed proof is retained")
    mixed._relaxed_pass(relaxed_session, [])
    check(len(relaxed_session.played) == 1, "cached training is not repeated")
    check(len(mixed.relaxed_passed) == 1, "repeated relaxed pass does not duplicate records")

    too_mixed = saved_channel(1, 5)
    too_mixed._cached_visual = lambda *_args: {"hard_fail": False, "scores": {}}
    too_mixed._relaxed_pass(RelaxedSession(), [])
    check(not too_mixed.relaxed_passed, "one core video is not a relaxed subniche")
    core_mismatch = saved_channel(2, 3)
    core_mismatch.channel_results["@mixed"]["judged"]["videos"][0]["thematic"] = False
    core_mismatch.channel_results["@mixed"]["judged"]["videos"][3]["thematic"] = True
    core_mismatch._cached_visual = lambda *_args: {"hard_fail": False}
    core_mismatch._relaxed_pass(RelaxedSession(), [])
    check(not core_mismatch.relaxed_passed, "core IDs must intersect thematic IDs")

    for section in ("passed", "review"):
        duplicate = saved_channel(2, 3)
        getattr(duplicate, section).append({"url": "https://example.test/@mixed"})
        duplicate._cached_visual = lambda *_args: {"hard_fail": False}
        duplicate._relaxed_pass(RelaxedSession(), ["https://example.test/@mixed"] * 2)
        check(not duplicate.relaxed_passed, "strict and review records must not enter relaxed section")

    broken = saved_channel(2, 3)
    from copy import deepcopy
    next_saved = deepcopy(broken.channel_results["@mixed"])
    next_saved["snap"].update(title="Next", url="https://example.test/@next")
    for v in next_saved["details"]:
        v["video_id"] = "next" + v["video_id"]
    for v in next_saved["judged"]["videos"]:
        v["video_id"] = "next" + v["video_id"]
    broken.channel_results["@next"] = next_saved
    def fail_first(_session, proof):
        if not proof["video_id"].startswith("next"):
            raise RuntimeError("bad candidate")
        return {"hard_fail": False}
    broken._cached_visual = fail_first
    broken._relaxed_pass(RelaxedSession(), [])
    check(len(broken.technical_errors) == 1 and len(broken.relaxed_passed) == 1,
          "one relaxed candidate failure must not abort others")

    from youtube_session import Cancelled
    from jetapi_client import CancelledRequest
    for exception in (Cancelled, CancelledRequest):
        cancelled = saved_channel(2, 3)
        def stop(*_args):
            raise exception("cancelled")
        cancelled._cached_visual = stop
        try:
            cancelled._relaxed_pass(RelaxedSession(), [])
        except exception:
            pass
        else:
            raise SystemExit("relaxed pass must preserve cancellation")
        check(not cancelled.technical_errors, "cancellation is not a technical failure")

    visual = job()
    for malformed in ({}, {"scores": {}}, None, {"hard_fail": "unknown"}):
        try:
            visual._visual_reasons(malformed)
        except ValueError:
            pass
        else:
            raise SystemExit("missing visual decision must not count as success")
    check(visual._visual_reasons({"hard_fail": "false"}) == [], "string false is not truthy failure")
    flags = {field: False for field in ("unreadable", "face_on_thumbnail", "slideshow", "kids", "language_mismatch")}
    check(visual._visual_reasons(flags) == [], "legacy individual flags remain supported")
    # face_on_thumbnail is now undesirable (NOT hard fail), even if LLM sets hard_fail with face-only reason
    check(visual._visual_reasons(dict(flags, face_on_thumbnail=True)) == [], "face_on_thumbnail must NOT be a hard fail")
    check(visual._visual_reasons(dict(flags, face_on_thumbnail=True, hard_fail=True, hard_fail_reasons=["face_on_thumbnail"])) == [],
          "face-only hard_fail from LLM must NOT reject channel")
    for field in ("kids", "language_mismatch", "slideshow"):
        check(visual._visual_reasons(dict(flags, **{field: True})), "hard content gates unchanged")
    check(visual._visual_reasons(dict(flags, slideshow_share=0.34)), "slideshow threshold unchanged")
    check(not visual._visual_reasons(dict(flags, slideshow_share=0.33)), "slideshow boundary unchanged")

    trigger = job()
    trigger.passed = [{"subniche_key": "x"}]
    check(not trigger._has_confirmed_group(), "singleton must trigger relaxed pass")
    trigger.passed.append({"subniche_key": "y"})
    check(not trigger._has_confirmed_group(), "unrelated strict channels do not confirm group")
    trigger.passed.append({"subniche_key": "x"})
    check(trigger._has_confirmed_group(), "matching strict channels confirm group")

    missing = job()
    missing._snapshot = lambda *_args: {"title": "Unknown", "url": "https://example.test/u", "channel_id": "UCu",
                                        "subscribers": 25000, "videos": [{"video_id": str(i)} for i in range(5)]}
    missing._inspect_one(DurationSession([600, None, 600, 600, 600]), "https://example.test/u", "поиск")
    check(missing.incomplete and not missing.rejects, "missing durations are technical")

    for change in ("language", "kids", "slideshow", "subs", "beats"):
        guarded = saved_channel(2, 3)
        saved = guarded.channel_results["@mixed"]
        if change == "language":
            saved["judged"]["language_matches"] = False
        elif change == "subs":
            saved["snap"]["subscribers"] = 9999
        elif change == "beats":
            for video in saved["details"]:
                video["views"] = 15000
        guarded._cached_visual = lambda *_args: {"hard_fail": False, change: True}
        guarded._relaxed_pass(RelaxedSession(), [])
        check(not guarded.relaxed_passed, "relaxed numeric/language/content gates unchanged: " + change)
    from unittest.mock import patch
    import search_job
    runner = job()
    runner._adapt_queries = lambda: (["query"], "")
    runner._recover_search_metadata = lambda *_args: None
    runner._filter_search = lambda *_args: []
    runner._channel_queue = lambda *_args: []
    runner._write = lambda: Path("offline-test.docx")
    runner.config["search"]["expand_recommendations"] = False
    def strict_singleton(*_args, **_kwargs):
        runner.passed.append({"subniche_key": "singleton"})
    runner._inspect_channels = strict_singleton
    attempts = []
    runner._relaxed_pass = lambda *_args: attempts.append(True)
    class OfflineSession:
        def __init__(self, *_args):
            pass
        def start(self):
            pass
        def search(self, *_args, **_kwargs):
            return []
        def close(self):
            pass
    runner.trace = lambda *_args, **_kwargs: None
    with patch.object(search_job, "load_settings", return_value={"api_key": "offline"}), patch.object(search_job, "YouTubeSession", OfflineSession):
        runner.run()
    check(attempts == [True], "run must attempt relaxed pass despite a strict singleton")
    missing_channel = job()
    missing_channel._video_details = lambda *_args: {}
    check(missing_channel._channel_queue(None, [{"video_id": "unknown", "url": "https://example.test/watch"}]) == [],
          "missing channel cannot enter queue")
    check(missing_channel.incomplete and missing_channel.stats["missing_channel"] == 1,
          "missing channel metadata must mark report incomplete")
    check(len(missing_channel.technical_errors) == 1 and not missing_channel.rejects,
          "missing channel metadata is technical, not a method rejection")

    for exception in (Cancelled, CancelledRequest):
        class CancelledThumbnail:
            def thumbnail(self, _video_id):
                raise exception("cancelled thumbnail")
        try:
            job()._judge_visual(CancelledThumbnail(), {"video_id": "cancelled"})
        except exception:
            pass
        else:
            raise SystemExit("thumbnail cancellation must propagate")
    recovery = job()
    recovered_ids = []
    def exact_metadata(_session, video_id):
        recovered_ids.append(video_id)
        return {"duration_sec": 900, "published": "2026-12-20", "channel_id": "UCexact"}
    recovery._video_details = exact_metadata
    recovery_cards = [
        {"video_id": "missing_age", "duration_sec": 900, "age_days": None},
        {"video_id": "missing_age", "duration_sec": 900, "age_days": None},
        {"video_id": "missing_both", "duration_sec": None, "age_days": None},
        {"video_id": "old", "duration_sec": None, "age_days": 1000},
        {"video_id": "short", "duration_sec": 30, "age_days": None},
        {"video_id": "long", "duration_sec": 4000, "age_days": None},
        {"video_id": "complete", "duration_sec": 900, "age_days": 1},
    ]
    recovery._recover_search_metadata(None, recovery_cards)
    check(recovered_ids == ["missing_age", "missing_both"], "recover unique incomplete IDs only")
    check(all(card["age_days"] is not None for card in recovery_cards[:3]), "exact published recovers missing age on duplicates")
    check(recovery_cards[2]["duration_sec"] == 900, "missing duration recovered together with age")
    from copy import deepcopy
    valid = saved_channel(2, 3).channel_results["@mixed"]
    validator = job()
    validator._validate_subniche(valid["judged"], valid["details"])
    for mutation in ("duplicate", "missing_boolean", "bad_boolean", "missing_video_boolean"):
        judged = deepcopy(valid["judged"])
        if mutation == "duplicate":
            judged["videos"].append(deepcopy(judged["videos"][0]))
        elif mutation == "missing_boolean":
            del judged["language_matches"]
        elif mutation == "bad_boolean":
            judged["fits_niche"] = "unknown"
        else:
            del judged["videos"][0]["thematic"]
        try:
            validator._validate_subniche(judged, valid["details"])
        except ValueError:
            pass
        else:
            raise SystemExit("malformed judgement accepted: " + mutation)

    # --- Regression: Defect #1a (_play_seconds_once stall, pause, seek, cancel) ---
    class FakeClock:
        def __init__(self):
            self.t = 0.0
        def __call__(self):
            return self.t
        def advance(self, dt):
            self.t += dt

    class FakeMouse:
        def __init__(self, on_wheel=None):
            self.wheels = 0
            self._on_wheel = on_wheel
        def wheel(self, _dx, _dy):
            self.wheels += 1
            if self._on_wheel:
                self._on_wheel(self.wheels)

    class FakePage:
        def __init__(self, clock, on_wheel=None):
            self.clock = clock
            self.mouse = FakeMouse(on_wheel)
        def wait_for_timeout(self, ms):
            self.clock.advance(ms / 1000.0)
        def wait_for_selector(self, *_args, **_kwargs):
            pass
        def content(self):
            return ""
        def title(self):
            return "Channel - YouTube"

    # 1) Stalled playback must abort at stall_timeout without resetting last_progress
    clk = FakeClock()
    stalled_sess = YouTubeSession({"hl": "de", "gl": "DE", "language": "de"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    stalled_sess.page = FakePage(clk)
    stalled_sess.open = lambda _url: None
    stalled_sess.wait_out_ads = lambda timeout=25: True
    resumes = []
    stalled_sess._ensure_playing = lambda: resumes.append(clk())
    stalled_sess._video_time = lambda: 5.0
    stalled_sess._video_state = lambda: {"time": 5.0, "paused": False, "ended": False, "ad": False, "error": None}
    try:
        stalled_sess._play_seconds_once("vid_stall", 40, clock=clk, stall_timeout=12.0, resume_interval=4.0, max_resumes=3)
    except RuntimeError as exc:
        check("остановился" in str(exc), f"unexpected stall error: {exc}")
        check(11.5 <= clk() <= 13.0, f"stall must fire around 12s, got {clk()}")
        # Initial _ensure_playing at t=0 + resumes at t=4 and t=8, NOT at t=12 (stall checked first!)
        check(len(resumes) == 3, f"expected 1 initial + 2 resumes before stall at 12s, got {resumes}")
    else:
        raise SystemExit("stalled playback must fail quickly")

    # 2) Seek jump + pause must NOT be counted as watched seconds; real playback finishes cleanly
    clk2 = FakeClock()
    play_sess = YouTubeSession({"hl": "de", "gl": "DE", "language": "de"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    play_sess.page = FakePage(clk2)
    play_sess.open = lambda _url: None
    play_sess.wait_out_ads = lambda timeout=25: True
    play_sess._ensure_playing = lambda: None
    states = [
        {"time": 10.0, "paused": False, "ended": False, "ad": False, "error": None},  # seek jump (+10s in 0.5s) -> ignored
        {"time": 10.5, "paused": True, "ended": False, "ad": False, "error": None},   # paused -> ignored
        {"time": 11.0, "paused": False, "ended": False, "ad": False, "error": None},  # +0.5s
        {"time": 11.5, "paused": False, "ended": False, "ad": False, "error": None},  # +0.5s
        {"time": 12.0, "paused": False, "ended": False, "ad": False, "error": None},  # +0.5s
        {"time": 12.5, "paused": False, "ended": False, "ad": False, "error": None},  # +0.5s -> total 2.0s
    ]
    idx = {"i": 0}
    play_sess._video_time = lambda: 0.0
    def next_state():
        s = states[min(idx["i"], len(states) - 1)]
        idx["i"] += 1
        return s
    play_sess._video_state = next_state
    check(play_sess._play_seconds_once("vid_ok", 2.0, clock=clk2) is True, "real playback must succeed")
    check(idx["i"] == 6, f"pause and seek must not count toward watched time, steps={idx['i']}")
    check("vid_ok" in play_sess.trained_videos, "successfully played video recorded as trained")

    # 3) Cancel event stops playback immediately
    cancel_ev = threading.Event()
    clk3 = FakeClock()
    cancel_sess = YouTubeSession({"hl": "de", "gl": "DE", "language": "de"}, cancel_ev, Path(tempfile.gettempdir()) / "niche-test-cache")
    cancel_sess.page = FakePage(clk3)
    cancel_sess.open = lambda _url: None
    cancel_sess.wait_out_ads = lambda timeout=25: True
    cancel_sess._ensure_playing = lambda: cancel_ev.set()
    cancel_sess._video_time = lambda: 0.0
    try:
        cancel_sess._play_seconds_once("vid_cancel", 40, clock=clk3)
    except Cancelled:
        pass
    else:
        raise SystemExit("cancelled playback must raise Cancelled immediately")

    # --- Regression: Defect #1b (training failure preserves passing channel & blocks recommendations) ---
    preserve = job()
    vids5 = [{"video_id": f"v{i}", "title": f"GTA 6 Guide {i}", "description": "desc",
              "duration_sec": 900, "views": 120000 if i == 0 else 15000,
              "published": "2026-12-10", "url": f"https://example.test/v{i}"} for i in range(5)]
    preserve._snapshot = lambda *_args: {
        "title": "Holy13Gaming", "url": "https://www.youtube.com/channel/UCtest123",
        "channel_id": "UCtest123", "subscribers": 100000, "subscribers_hidden": False,
        "verified": False, "videos": [{"video_id": v["video_id"]} for v in vids5],
    }
    preserve._video_details = lambda _s, vid: next(v for v in vids5 if v["video_id"] == vid)
    preserve._judge_subniche = lambda *_args: {
        "fits_niche": True, "fits_subniche": True, "same_source_subniche": True,
        "one_subniche": True, "subniche": "GTA 6", "language_matches": True,
        "reason": "ok", "videos": [{"video_id": v["video_id"], "thematic": True, "core_subniche": True} for v in vids5],
    }
    preserve._cached_visual = lambda *_args: {"hard_fail": False, "scores": {"thumbnail": 8, "frames": 8, "language": 9}}
    class FailingPlaySession:
        def play_seconds(self, *_args):
            raise RuntimeError("поток ролика остановился")
    preserve._inspect_one(FailingPlaySession(), "https://www.youtube.com/@Holy13Gaming", "поиск")
    check(len(preserve.passed) == 1, "passing channel must be preserved even if training playback fails")
    check(preserve.passed[0]["training_watched"] is False, "unwatched channel must not be marked as trained")
    check(not preserve.watched_proofs, "unwatched proof must not enter watched_proofs")
    check(any("обучающий просмотр не выполнен" in note for note in preserve.passed[0]["notes"]), "honest note required")

    # --- Regression: Defect #2 (channel_snapshot & search read live DOM after scroll) ---
    clk_s = FakeClock()
    scroll_stage = {"n": 0}
    scroll_sess = YouTubeSession({"hl": "de", "gl": "DE", "language": "de"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    scroll_sess.page = FakePage(clk_s, on_wheel=lambda n: scroll_stage.__setitem__("n", n))
    scroll_sess.open = lambda _url: None
    scroll_sess._joined_date = lambda _base: "2020-01-01"
    scroll_sess._channel_id_from_page = lambda _html: "UCscroll12345678901234"
    scroll_sess.initial_data = lambda: {
        "pageHeaderViewModel": {"metadata": {"contentMetadataViewModel": {
            "metadataRows": [{"metadataParts": [{"accessibilityLabel": "40.000 Abonnenten"}, {"accessibilityLabel": "50 Videos"}]}]
        }}},
        "contents": {"richItemRenderer": {"content": {"lockupViewModel": {
            "contentId": "aaaaaaaaaaa",
            "metadata": {"lockupMetadataViewModel": {"title": {"content": "Init 1"}}},
        }}}},
    }
    def fake_dom_channel():
        base_cards = [
            {"video_id": "aaaaaaaaaaa", "title": "Init 1", "views": 1000, "published": "vor 1 Tag", "age_days": 1, "duration_sec": 600, "channel_url": "", "url": "https://www.youtube.com/watch?v=aaaaaaaaaaa"},
            {"video_id": "bbbbbbbbbbb", "title": "Init 2", "views": 2000, "published": "vor 2 Tagen", "age_days": 2, "duration_sec": 700, "channel_url": "", "url": "https://www.youtube.com/watch?v=bbbbbbbbbbb"},
        ]
        if scroll_stage["n"] >= 1:
            base_cards.append({"video_id": "ccccccccccc", "title": "Scrolled 3", "views": 3000, "published": "vor 3 Tagen", "age_days": 3, "duration_sec": 800, "channel_url": "", "url": "https://www.youtube.com/watch?v=ccccccccccc"})
        if scroll_stage["n"] >= 2:
            base_cards.append({"video_id": "ddddddddddd", "title": "Scrolled 4", "views": 4000, "published": "vor 4 Tagen", "age_days": 4, "duration_sec": 900, "channel_url": "", "url": "https://www.youtube.com/watch?v=ddddddddddd"})
        return base_cards
    scroll_sess._dom_channel_videos = fake_dom_channel
    snap_scrolled = scroll_sess.channel_snapshot("https://www.youtube.com/@test", scan_limit=4, scroll_passes=5)
    check([v["video_id"] for v in snap_scrolled["videos"]] == ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc", "ddddddddddd"],
          f"channel_snapshot must collect scrolled DOM videos in order, got {[v['video_id'] for v in snap_scrolled['videos']]}")
    check(snap_scrolled["subscribers"] == 40000 and not snap_scrolled["subscribers_hidden"], "structured subscribers preserved")

    # Search scroll must include DOM cards absent from initial_data
    search_stage = {"n": 0}
    search_sess = YouTubeSession({"hl": "de", "gl": "DE", "language": "de"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    search_sess.page = FakePage(clk_s, on_wheel=lambda n: search_stage.__setitem__("n", n))
    search_sess.open = lambda _url: None
    search_sess.initial_data = lambda: {}
    def fake_dom_search():
        cards = [{"video_id": "s1111111111", "title": "S1", "channel": "C1", "channel_url": "https://www.youtube.com/@c1", "views": 5000, "published": "vor 2 Tagen", "age_days": 2, "duration_sec": 600, "url": "https://www.youtube.com/watch?v=s1111111111"}]
        if search_stage["n"] >= 1:
            cards.append({"video_id": "s2222222222", "title": "S2", "channel": "C2", "channel_url": "https://www.youtube.com/@c2", "views": 6000, "published": "vor 3 Tagen", "age_days": 3, "duration_sec": 700, "url": "https://www.youtube.com/watch?v=s2222222222"})
        return cards
    search_sess._dom_video_cards = fake_dom_search
    found_search = search_sess.search("Aufbauspiele Tipps", limit=2, scroll_passes=3)
    check([v["video_id"] for v in found_search] == ["s1111111111", "s2222222222"], "search must keep scrolled DOM cards")

    # --- Regression: Defect #3 (_channel_header DOM unrelated labels & subscribers_hidden) ---
    class DomHeaderPage:
        def evaluate(self, _script):
            return {"present": True, "labels": ["Search", "Subscribe", "Menu"], "verified": False}
        def content(self):
            return ""
    hs = HeaderSession()
    hs.page = DomHeaderPage()
    merged_header = hs._channel_header(header_data)
    check(merged_header["subscribers"] == 12200, "unrelated DOM labels must not mask structured subscribers")
    hidden_header_data = {"pageHeaderViewModel": {"metadata": {"contentMetadataViewModel": {
        "metadataRows": [{"metadataParts": [{"text": "@varietefr"}, {"accessibilityLabel": "13 vidéos"}]}]
    }}}}
    hs_hidden = HeaderSession()
    h_hidden = hs_hidden._channel_header(hidden_header_data)
    check(h_hidden["subscribers"] is None and h_hidden["header_parsed"] and not h_hidden["has_subscriber_field"],
          "genuinely hidden subscribers detected accurately")
    broken_sub_data = {"pageHeaderViewModel": {"metadata": {"contentMetadataViewModel": {
        "metadataRows": [{"metadataParts": [{"accessibilityLabel": "unparseable Abonnenten"}, {"accessibilityLabel": "13 Videos"}]}]
    }}}}
    h_broken = HeaderSession()._channel_header(broken_sub_data)
    check(h_broken["subscribers"] is None and h_broken["has_subscriber_field"],
          "unparseable subscriber label must NOT be treated as hidden by owner")
    empty_header = HeaderSession()._channel_header({})
    check(not empty_header["header_parsed"], "empty header must NOT be treated as hidden by owner")

    # --- Regression: Defect #4 (query specificity, diversity, and retry feedback) ---
    de_job = SearchJob("игры", "", "Германия", lambda *_: None, threading.Event())
    generic_ok, generic_rej = de_job._filter_specific_queries([
        "neue Videospiele",
        "Videospiele im Test",
        "Spiele Tipps und Tricks",
        "die besten Videospiele",
        "Aufbauspiele Tipps für Anfänger",
        "Aufbauspiele Tipps für Anfänger Guide",
        "Indie Rollenspiele Geheimtipps Deutsch",
    ])
    check(generic_ok == ["Aufbauspiele Tipps für Anfänger", "Indie Rollenspiele Geheimtipps Deutsch"],
          f"specificity/diversity filter mismatch: {generic_ok} / {generic_rej}")

    calls = []
    def fake_chat_json(_prompt, user_text, **_kwargs):
        calls.append(user_text)
        if len(calls) == 1:
            return {"queries": ["neue Videospiele", "Videospiele im Test"], "notes": "broad"}, {}
        return {"queries": ["Aufbauspiele Tipps für Anfänger", "Survival Basis bauen Anleitung"], "notes": "specific"}, {}
    with patch.object(search_job, "chat_json", side_effect=fake_chat_json):
        adapted, _notes = de_job._adapt_queries()
    check(len(calls) == 2 and "feedback" in calls[1], "generic queries must trigger feedback retry")
    check(adapted == ["Aufbauspiele Tipps für Anfänger", "Survival Basis bauen Anleitung"], f"adapted={adapted}")

    # --- Regression: Defect #5 (subniche normalization & semantic grouping) ---
    from search_job import normalize_subniche
    check(normalize_subniche("Гайды по GTA 6") == normalize_subniche("Советы по GTA VI") == normalize_subniche("Прохождение GTA 6"),
          "equivalent GTA 6 subniche labels must normalize identically")
    check(normalize_subniche("GTA 6") != normalize_subniche("Minecraft"), "distinct subniches must stay separate")

    sem_job = SearchJob("игры", "", "Германия", lambda *_: None, threading.Event())
    sem_job.passed = [
        {"title": "C1", "subniche": "Строительство баз в выживалках", "subniche_key": normalize_subniche("Строительство баз в выживалках")},
        {"title": "C2", "subniche": "Выживание и постройка базы", "subniche_key": normalize_subniche("Выживание и постройка базы")},
    ]
    def fake_group_ai(_prompt, user_text, **_kwargs):
        payload = __import__("json").loads(user_text)
        keys = [it["key"] for it in payload["items"]]
        return {"groups": [{"canonical": "Выживание и строительство баз", "keys": keys}]}, {}
    with patch.object(search_job, "chat_json", side_effect=fake_group_ai):
        check(sem_job._has_confirmed_group(), "semantic grouping should confirm equivalent specializations")

    # --- Regression: Page crashed triggers resilient recovery ---
    from youtube_session import browser_died
    check(browser_died(RuntimeError("Page.goto: Page crashed")), "Page crashed must be recognized by browser_died")
    crash_sess = YouTubeSession({"hl": "de", "gl": "DE", "language": "de"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    created_pages = []
    class FakeContext:
        def new_page(self):
            p = FakePage(FakeClock())
            created_pages.append(p)
            return p
    class CrashingPage:
        def close(self):
            pass
    crash_sess.context = FakeContext()
    crash_sess.page = CrashingPage()
    crash_calls = {"n": 0}
    def flaky_open(_url):
        crash_calls["n"] += 1
        if crash_calls["n"] == 1:
            raise RuntimeError("Page.goto: Page crashed")
    crash_sess.open = flaky_open
    crash_sess.player_response = lambda: {"videoDetails": {"videoId": "ok123456789", "title": "T", "viewCount": "100", "lengthSeconds": "600"}}
    crash_sess._caption_text = lambda _p: ""
    recovered_vid = crash_sess.video_details("ok123456789")
    check(recovered_vid["video_id"] == "ok123456789" and len(created_pages) == 1 and not crash_sess.training_lost,
          "Page crashed must recover via new_page without losing context/training")

    # --- Regression: single unavailable video does not crash whole channel ---
    unavail_job = job()
    unavail_job._snapshot = lambda *_args: {
        "title": "SkipBad", "url": "https://example.test/sb", "channel_id": "UCsb",
        "subscribers": 25000, "subscribers_hidden": False,
        "videos": [{"video_id": str(i)} for i in range(6)],
    }
    unavail_job._judge_subniche = lambda *_args: {
        "fits_niche": True, "fits_subniche": True, "same_source_subniche": True,
        "one_subniche": True, "subniche": "тест", "language_matches": True,
        "reason": "ok", "videos": [{"video_id": str(i), "thematic": True, "core_subniche": True} for i in (0, 2, 3, 4, 5)],
    }
    class UnavailSession:
        def video_details(self, video_id):
            if video_id == "1":
                return {"video_id": "1", "unavailable": True, "playability_status": "UNPLAYABLE"}
            return {"video_id": video_id, "title": video_id, "duration_sec": 600, "views": 100, "published": "2026-12-01", "description": ""}
    unavail_job._inspect_one(UnavailSession(), "https://example.test/sb", "поиск")
    check(not unavail_job.technical_errors and len(unavail_job.rejects) == 1,
          "single unavailable video should be skipped to collect 5 valid videos without technical error")

    # --- Regression: _channel_queue prioritizes 10k-500k views first without dropping low-view channels ---
    prio_job = job()
    ranked = prio_job._channel_queue(None, [
        {"video_id": "a", "channel_url": "https://www.youtube.com/@tiny", "views": 40},
        {"video_id": "b", "channel_url": "https://www.youtube.com/@mega", "views": 2000000},
        {"video_id": "c", "channel_url": "https://www.youtube.com/@mid1", "views": 35000},
        {"video_id": "d", "channel_url": "https://www.youtube.com/@mid2", "views": 120000},
        {"video_id": "e", "channel_url": "https://www.youtube.com/@noviews", "views": None},
    ])
    check(ranked == [
        "https://www.youtube.com/@mid2",
        "https://www.youtube.com/@mid1",
        "https://www.youtube.com/@mega",
        "https://www.youtube.com/@noviews",
        "https://www.youtube.com/@tiny",
    ], f"unexpected queue priority order: {ranked}")

    # --- Regression: fast <10k rejection skips watch-page calls and still flags traffic spillover ---
    fast_job = job()
    fast_job._snapshot = lambda *_args: {
        "title": "TinySpill", "url": "https://example.test/tiny", "channel_id": "UCtiny",
        "subscribers": 1000, "subscribers_hidden": False,
        "videos": [{"video_id": f"t{i}", "duration_sec": 700, "views": 9000 if i == 0 else 200} for i in range(5)],
    }
    opened_fast = []
    class NoWatchSession:
        def video_details(self, vid):
            opened_fast.append(vid)
            raise AssertionError("video_details must not be called for <10k subscriber channels")
    fast_job._inspect_one(NoWatchSession(), "https://example.test/tiny", "поиск")
    check(not opened_fast and len(fast_job.rejects) == 1, "fast <10k rejection must skip watch pages")
    check("возможный перелив трафика" in fast_job.rejects[0]["reason"], "spillover note preserved on fast <10k rejection")

    # --- Regression: fast views<0.7*subs rejection skips watch pages; borderline >=0.7*subs still checks exact ---
    low_v_job = job()
    low_v_job._snapshot = lambda *_args: {
        "title": "DeadBig", "url": "https://example.test/deadbig", "channel_id": "UCdeadbig",
        "subscribers": 100000, "subscribers_hidden": False,
        "videos": [{"video_id": f"d{i}", "duration_sec": 700, "views": 5000 + i * 100} for i in range(8)],
    }
    low_v_job._inspect_one(NoWatchSession(), "https://example.test/deadbig", "поиск")
    check(not opened_fast and len(low_v_job.rejects) == 1 and "не набрал больше просмотров" in low_v_job.rejects[0]["reason"],
          "channels far below 0.7*subs must fast-reject without opening watch pages")

    border_job = job()
    border_opened = []
    border_job._snapshot = lambda *_args: {
        "title": "Borderline", "url": "https://example.test/border", "channel_id": "UCborder",
        "subscribers": 100000, "subscribers_hidden": False,
        "videos": [{"video_id": f"b{i}", "duration_sec": 700, "views": 75000 if i == 2 else 5000} for i in range(6)],
    }
    class BorderSession:
        def video_details(self, vid):
            border_opened.append(vid)
            return {"video_id": vid, "title": vid, "duration_sec": 700, "views": 75000 if vid == "b2" else 5000, "published": "2026-12-01", "description": ""}
    border_job._judge_subniche = lambda *_args: {
        "fits_niche": True, "fits_subniche": True, "same_source_subniche": True,
        "one_subniche": True, "subniche": "тест", "language_matches": True, "reason": "ok",
        "videos": [{"video_id": f"b{i}", "thematic": True, "core_subniche": True} for i in range(5)],
    }
    border_job._inspect_one(BorderSession(), "https://example.test/border", "поиск")
    check(len(border_opened) == 5, "borderline >=0.7*subs channel must still open exact 5 watch pages")
    check(len(border_job.rejects) == 1 and border_job.stats["ai_judged"] == 0,
          "exact views <= subscribers must reject before wasting AI call")

    # --- Regression: Wave 2 avoids already_tried queries and accumulates search stats ---
    w2_job = SearchJob("музыка", "", "Франция", lambda *_: None, threading.Event())
    w2_job.queries = ["histoire du rap français"]
    w2_job._filter_search([{"video_id": "w1aaaaaaaaa", "duration_sec": 700, "age_days": 5}], reset=True)
    w2_seen_payload = []
    def fake_w2_chat(_prompt, user_text, **_kwargs):
        w2_seen_payload.append(__import__("json").loads(user_text))
        return {"queries": ["histoire du rap français", "documentaire musique électro française", "analyse bandes originales cinéma"], "notes": "новые форматы"}, {}
    class Wave2Session:
        def search(self, q, *_args, **_kwargs):
            return [{"video_id": "w2bbbbbbbbb", "duration_sec": 800, "age_days": 10, "views": 50000, "channel_url": "https://www.youtube.com/@frdoc"}]
    w2_inspected = []
    w2_job._inspect_channels = lambda _s, urls, *_args, **_kwargs: w2_inspected.extend(urls)
    with patch.object(search_job, "chat_json", side_effect=fake_w2_chat):
        w2_channels = w2_job._run_wave2(Wave2Session())
    check(w2_seen_payload and "already_tried" in w2_seen_payload[0], "Wave 2 must pass already_tried to AI")
    check(len(w2_job.queries) == 3 and "documentaire musique électro française" in w2_job.queries, f"Wave 2 queries={w2_job.queries}")
    check(w2_job.stats["videos_found"] == 2 and w2_job.stats["videos_kept"] == 2, "Wave 2 must accumulate search stats")
    check(w2_channels == ["https://www.youtube.com/@frdoc"] and w2_inspected == w2_channels, "Wave 2 must inspect unseen channels")

    # --- Regression: _initial_search_cards skips shelfRenderer ("For you" / off-topic shelves) ---
    shelf_sess = YouTubeSession({"hl": "de", "gl": "DE", "language": "de"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    shelf_sess.initial_data = lambda: {
        "contents": {"itemSectionRenderer": {"contents": [
            {"videoRenderer": {"videoId": "cs2real1111", "title": {"simpleText": "CS2 Update Deutsch"}}},
            {"shelfRenderer": {"content": {"verticalListRenderer": {"items": [
                {"videoRenderer": {"videoId": "deerhunt222", "title": {"simpleText": "Deer Hunting in Europe"}}}
            ]}}}},
        ]}}
    }
    direct_cards = shelf_sess._initial_search_cards()
    check([c["video_id"] for c in direct_cards] == ["cs2real1111"],
          f"shelfRenderer off-topic cards must be excluded from search results: {direct_cards}")

    # --- Regression: _channel_queue prioritizes on-topic target-language cards over foreign/off-topic viral cards ---
    from search_job import title_looks_foreign, title_matches_query
    check(title_looks_foreign("КОМУ СЕЙЧАС НУЖНЫ СКИНЫ КС2?", "de"), "Cyrillic on DE is foreign")
    check(title_looks_foreign("Is It Finally Safe To Buy CS2 Skins Again?", "de"), "pure English on DE is foreign")
    check(not title_looks_foreign("Das NEUE CS2 Update für Anfänger erklärt", "de"), "German title is not foreign")
    check(title_matches_query("Counter-Strike 2 Tipps für Anfänger", "Counter-Strike 2 Tipps"), "matching title")
    check(not title_matches_query("Der Nvidia-Skandal ist schlimmer", "Counter-Strike 2 Tipps"), "off-topic title")

    de_q = SearchJob("кс2", "", "Германия", lambda *_: None, threading.Event())
    ranked_de = de_q._channel_queue(None, [
        {"video_id": "off1", "channel_url": "https://www.youtube.com/@deer", "title": "Deer Hunting", "query": "Counter-Strike 2 Tipps", "views": 300000},
        {"video_id": "for1", "channel_url": "https://www.youtube.com/@ru", "title": "КОМУ НУЖНЫ СКИНЫ CS2?", "query": "CS2 Skins kaufen", "views": 200000},
        {"video_id": "ok1", "channel_url": "https://www.youtube.com/@decs2", "title": "CS2 Skins kaufen Tipps deutsch", "query": "CS2 Skins kaufen", "views": 25000},
    ])
    check(ranked_de[0] == "https://www.youtube.com/@decs2", f"relevant native channel must rank first: {ranked_de}")
    check(ranked_de[-1] == "https://www.youtube.com/@deer", f"off-topic channel must rank last: {ranked_de}")

    # --- Regression: fast HTTP video_details and channel_snapshot avoid browser navigation ---
    fast_http_sess = YouTubeSession({"hl": "de", "gl": "DE", "language": "de"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    browser_opens = []
    fast_http_sess.open = lambda url: browser_opens.append(url)
    fast_http_sess._fetch_html = lambda url: (
        '<script>var ytInitialPlayerResponse = {"videoDetails":{"videoId":"fastvid1234","title":"Fast","shortDescription":"Desc","viewCount":"55000","lengthSeconds":"900","author":"Author","channelId":"UCfast123456789012345678"},"microformat":{"playerMicroformatRenderer":{"publishDate":"2026-12-15"}}};</script>'
        if "watch?v=" in url else
        '<title>FastChan - YouTube</title><script>var ytInitialData = {"pageHeaderViewModel":{"metadata":{"contentMetadataViewModel":{"metadataRows":[{"metadataParts":[{"accessibilityLabel":"25.000 Abonnenten"},{"accessibilityLabel":"1 Videos"}]}]}}},"contents":{"richItemRenderer":{"content":{"videoRenderer":{"videoId":"fastvid1234","title":{"simpleText":"Fast"},"viewCountText":{"simpleText":"55.000 Aufrufe"},"lengthText":{"simpleText":"15:00"},"publishedTimeText":{"simpleText":"vor 2 Tagen"}}}}}};</script>"channelId":"UCfast123456789012345678"'
    )
    fast_vd = fast_http_sess.video_details("fastvid1234")
    check(fast_vd["views"] == 55000 and fast_vd["duration_sec"] == 900 and not browser_opens,
          "fast HTTP video_details must not open browser tab")
    fast_snap = fast_http_sess.channel_snapshot("https://www.youtube.com/@fastchan", scan_limit=20)
    check(fast_snap["subscribers"] == 25000 and len(fast_snap["videos"]) == 1 and not browser_opens and fast_snap["joined"] == "",
          f"fast HTTP channel_snapshot must skip browser and /about: {fast_snap}")

    # --- Regression: <10k or Shorts-only channel with empty /videos tab is method reject, not technical error ---
    shorts_only = job()
    shorts_only._snapshot = lambda *_args: {
        "title": "computadorasylaptops", "url": "https://www.youtube.com/channel/UCkvJ8iLKVuS_BGqcVkaGhXA",
        "channel_id": "UCkvJ8iLKVuS_BGqcVkaGhXA", "subscribers": 963, "subscribers_hidden": False, "videos": [],
    }
    shorts_only._inspect_one(NoWatchSession(), "https://www.youtube.com/@computadorasylaptops", "поиск")
    check(not shorts_only.technical_errors and not shorts_only.incomplete and len(shorts_only.rejects) == 1,
          "963-sub Shorts-only channel must be normal rejection, not incomplete report")

    # --- Regression: Excel report (.xlsx) with confirmed subniches, primary vs final, score & face badge ---
    from openpyxl import load_workbook
    from report_excel import compute_channel_score, write_excel_report
    sample_ch1 = {
        "channel_key": "uc1", "title": "CleanFaceless", "url": "https://www.youtube.com/channel/UC1",
        "subscribers": 35000, "beats": 3, "subniche": "Linux и свободное ПО", "source": "поиск",
        "proof": {"url": "https://www.youtube.com/watch?v=vid1", "views": 120000, "title": "Linux Guide"},
        "views": [120000, 45000, 38000, 12000, 9000], "frequency": {"per_week": 1.5, "text": "1.5 ролика в неделю"},
        "typical_duration_sec": 1200, "joined": "2026-02-14", "scores": {"thumbnail": 9, "frames": 8, "language": 10},
        "face_on_thumbnail": False, "notes": [], "primary_status": "Подтверждена",
    }
    sample_ch2 = dict(sample_ch1, channel_key="uc2", title="WithFaceHost", url="https://www.youtube.com/channel/UC2",
                      face_on_thumbnail=True, notes=["лицо на превью (нежелательно)"])
    s1 = compute_channel_score(sample_ch1)
    s2 = compute_channel_score(sample_ch2)
    check(s1 > s2 and round(s1 - s2, 1) == 1.5, f"face_on_thumbnail should reduce score by 1.5: {s1} vs {s2}")
    sample_ch1["score"] = s1
    sample_ch2["score"] = s2
    sample_failed_vis = dict(sample_ch1, channel_key="uc3", title="SlideChan", primary_status="Отсеян (визуал)",
                             notes=["больше трети кадров — картинки или слайды"])
    with tempfile.TemporaryDirectory() as folder:
        xlsx_path = Path(folder) / "report.xlsx"
        write_excel_report(xlsx_path, {
            "niche": "Компьютеры", "country": "Испания", "language_name": "испанский", "subniche": "",
            "queries": ["Linux para ordenadores antiguos"], "checked_at": "21.12.2026 23:10, Москва",
            "passed": [sample_ch1, sample_ch2],
            "primary_passed": [sample_ch1, sample_ch2, sample_failed_vis],
            "confirmed": [{"subniche": "Linux и свободное ПО", "channels": [sample_ch1, sample_ch2]}],
            "candidates": [], "review": [], "relaxed_passed": [], "rejects": [
                {"channel": "TinyChan", "url": "https://www.youtube.com/@tiny", "subscribers": 900, "max_views": 400, "reason": "слишком мало подписчиков: 900"}
            ], "skipped_channels": [], "technical_errors": [], "stats": {"videos_found": 50, "videos_kept": 20, "channels_checked": 10, "ai_judged": 4, "numeric_beats": 3, "home_opened": True},
            "trace_path": "data/cache/test/trace.jsonl", "incomplete": "",
        })
        check(xlsx_path.exists() and xlsx_path.stat().st_size > 5000, "xlsx report must be written")
        wb = load_workbook(xlsx_path)
        check(wb.sheetnames == ["Сводка", "Финальный отбор", "Первичный отбор", "Отклонённые и ошибки"], f"sheets={wb.sheetnames}")
        # Проверяем, что нигде в книге нет вводящей в заблуждение фразы «Подтверждённые подниши» / «Подтверждена»
        all_text = " ".join(
            str(wb[s].cell(r, c).value or "")
            for s in wb.sheetnames
            for r in range(1, wb[s].max_row + 1)
            for c in range(1, wb[s].max_column + 1)
        )
        check("подтвержд" not in all_text.lower(), f"misleading 'подтвержд*' wording must not appear in Excel report")
        ws_fin = wb["Финальный отбор"]
        fin_vals = [ws_fin.cell(r, 1).value for r in range(1, ws_fin.max_row + 1)]
        check(any("Подниша: Linux и свободное ПО" in str(v or "") for v in fin_vals), f"subniche banner required: {fin_vals}")
        face_vals = [ws_fin.cell(r, 8).value for r in range(1, ws_fin.max_row + 1)]
        check("Нет" in face_vals and "Есть (−1.5)" in face_vals, f"face badges missing: {face_vals}")
        links = [ws_fin.cell(r, 3).hyperlink.target for r in range(2, ws_fin.max_row + 1) if ws_fin.cell(r, 3).hyperlink]
        check("https://www.youtube.com/channel/UC1" in links, "clickable channel hyperlinks required")
        proof_cells = [ws_fin.cell(r, 5) for r in range(2, ws_fin.max_row + 1) if ws_fin.cell(r, 5).hyperlink]
        check(any(c.value == 120000 and c.hyperlink.target == "https://www.youtube.com/watch?v=vid1" for c in proof_cells),
              "proof views cell must be numeric AND clickable hyperlink")
        check(not ws_fin.auto_filter.ref, "grouped Final sheet must not have auto_filter over merged banners")
        ws_pri = wb["Первичный отбор"]
        pri_statuses = [ws_pri.cell(r, 1).value for r in range(2, ws_pri.max_row + 1)]
        check("Отсеян на визуальной проверке" in pri_statuses and "Прошёл отбор" in pri_statuses, f"primary sheet statuses={pri_statuses}")
        check(bool(ws_pri.auto_filter.ref), "flat Primary sheet must have auto_filter")
        from report_excel import format_joined_date
        check(format_joined_date("Se unió el 24 abr 2012") == "24.04.2012", "ES date formatting")
        check(format_joined_date("Am 14.07.2026 beigetreten") == "14.07.2026", "DE date formatting")
        check(format_joined_date("Rejoint le 10 mars 2022") == "10.03.2022", "FR date formatting")
        check(format_joined_date("Dołączył 1 paź 2023") == "01.10.2023", "PL date formatting")

    # --- Regression: speedups (parallel video_details_batch, instant wait_out_ads, zero-reload play_seconds + cached similar) ---
    sp_sess = YouTubeSession({"hl": "es", "gl": "ES", "language": "es"}, threading.Event(), Path(tempfile.gettempdir()) / "niche-test-cache")
    sp_sess._http_get_text = lambda url, timeout=14: (
        '<script>var ytInitialPlayerResponse = {"videoDetails":{"videoId":"' + url.split("v=")[1].split("&")[0]
        + '","title":"T","shortDescription":"D","viewCount":"42000","lengthSeconds":"900","author":"A","channelId":"UC1234567890123456789012"},"microformat":{"playerMicroformatRenderer":{"publishDate":"2026-12-15"}}};</script>'
    )
    batch_res = sp_sess.video_details_batch(["vid00000001", "vid00000002", "vid00000003"])
    check(len(batch_res) == 3 and all(batch_res[k]["views"] == 42000 for k in batch_res), f"video_details_batch failed: {batch_res}")
    sp_sess._cached_similar["vid00000001"] = [{"video_id": f"sim0000000{i}"} for i in range(5)]
    sp_opened = []
    sp_sess.open = lambda url: sp_opened.append(url)
    got_sim = sp_sess.similar("vid00000001", 4)
    check(len(got_sim) == 4 and not sp_opened, "similar() must reuse cached sidebar without re-opening watch page")

    print("logic checks passed")


if __name__ == "__main__":
    main()
