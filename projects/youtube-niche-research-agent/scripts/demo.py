"""Offline demo runner for youtube-niche-research-agent.

Runs the real scoring, screening, semantic grouping, and styled 4-sheet Excel
report generator against synthetic European YouTube fixtures — no API key and
no live browser session required.
"""
from __future__ import annotations

import sys
import threading
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from report_excel import compute_channel_score, write_excel_report
from search_job import SearchJob, normalize_subniche


def run_demo(output_path: Path | None = None) -> Path:
    job = SearchJob("компьютеры", "", "Испания", lambda *_: None, threading.Event())
    job.queries = [
        "montar ordenador por piezas",
        "comparativa tarjetas gráficas",
        "alternativas ligeras a windows",
    ]

    ch_hardware_a = {
        "channel_key": "uc_demo_hw_a",
        "title": "TallerPC Demo",
        "url": "https://www.youtube.com/channel/UCdemoHardwareA00000001",
        "subscribers": 34200,
        "beats": 3,
        "subniche": "Сборка и модернизация игровых ПК",
        "subniche_key": normalize_subniche("Сборка и модернизация игровых ПК"),
        "source": "главная",
        "proof": {
            "video_id": "demoVidHwA1",
            "title": "Compré un combo X99 económico y probé su rendimiento real",
            "url": "https://www.youtube.com/watch?v=demoVidHwA1",
            "views": 182400,
        },
        "views": [182400, 51200, 40800, 21900, 18400],
        "frequency": {"per_week": 1.4, "text": "1.4 ролика в неделю"},
        "typical_duration_sec": 1140,
        "joined": "Se unió el 14 feb 2026",
        "verified": False,
        "scores": {"thumbnail": 9, "frames": 8, "language": 10},
        "face_on_thumbnail": False,
        "notes": [],
        "primary_status": "Прошёл отбор",
    }
    ch_hardware_a["score"] = compute_channel_score(ch_hardware_a)

    ch_hardware_b = {
        "channel_key": "uc_demo_hw_b",
        "title": "BenchLab España Demo",
        "url": "https://www.youtube.com/channel/UCdemoHardwareB00000002",
        "subscribers": 48900,
        "beats": 2,
        "subniche": "Выбор комплектующих и сборка ПК",
        "subniche_key": normalize_subniche("Выбор комплектующих и сборка ПК"),
        "source": "поиск",
        "proof": {
            "video_id": "demoVidHwB1",
            "title": "AM4 vs AM5: qué plataforma conviene montar este año",
            "url": "https://www.youtube.com/watch?v=demoVidHwB1",
            "views": 146800,
        },
        "views": [146800, 62300, 31000, 27500, 19200],
        "frequency": {"per_week": 1.1, "text": "1.1 ролика в неделю"},
        "typical_duration_sec": 960,
        "joined": "Se unió el 30 mar 2024",
        "verified": False,
        "scores": {"thumbnail": 6, "frames": 8, "language": 10},
        "face_on_thumbnail": True,
        "notes": ["лицо на превью (нежелательно)"],
        "primary_status": "Прошёл отбор",
    }
    ch_hardware_b["score"] = compute_channel_score(ch_hardware_b)

    ch_linux = {
        "channel_key": "uc_demo_os_1",
        "title": "Sistema Ligero Demo",
        "url": "https://www.youtube.com/channel/UCdemoLinuxOS000000003",
        "subscribers": 17600,
        "beats": 2,
        "subniche": "Альтернативные операционные системы",
        "subniche_key": normalize_subniche("Альтернативные операционные системы"),
        "source": "поиск",
        "proof": {
            "video_id": "demoVidOs01",
            "title": "Este sistema usa 1.5 GB de RAM en un portátil antiguo",
            "url": "https://www.youtube.com/watch?v=demoVidOs01",
            "views": 49300,
        },
        "views": [49300, 24100, 14200, 11800, 9900],
        "frequency": {"per_week": 2.0, "text": "2.0 ролика в неделю"},
        "typical_duration_sec": 1320,
        "joined": "Se unió el 10 ene 2025",
        "verified": False,
        "scores": {"thumbnail": 8, "frames": 8, "language": 10},
        "face_on_thumbnail": False,
        "notes": ["подписчиков около 20 тысяч"],
        "primary_status": "Прошёл отбор",
    }
    ch_linux["score"] = compute_channel_score(ch_linux)

    ch_review = {
        "channel_key": "uc_demo_big_1",
        "title": "MegaHardware Demo",
        "url": "https://www.youtube.com/channel/UCdemoBigReview0000004",
        "subscribers": 185000,
        "beats": 1,
        "subniche": "Сборка и модернизация игровых ПК",
        "subniche_key": normalize_subniche("Сборка и модернизация игровых ПК"),
        "source": "поиск",
        "proof": {
            "video_id": "demoVidBig1",
            "title": "Probamos 4 tarjetas gráficas en un servidor local",
            "url": "https://www.youtube.com/watch?v=demoVidBig1",
            "views": 265000,
        },
        "views": [265000, 110000, 95000, 88000, 74000],
        "frequency": {"per_week": 1.3, "text": "1.3 ролика в неделю"},
        "typical_duration_sec": 1020,
        "joined": "Se unió el 23 jul 2021",
        "verified": True,
        "scores": {"thumbnail": 7, "frames": 9, "language": 10},
        "face_on_thumbnail": True,
        "notes": ["больше 100 тысяч подписчиков", "на канале есть галочка", "лицо на превью (нежелательно)"],
        "primary_status": "На проверку вручную",
    }
    ch_review["score"] = compute_channel_score(ch_review)

    ch_visual_reject = {
        "channel_key": "uc_demo_slide",
        "title": "SlidesTech Demo",
        "url": "https://www.youtube.com/channel/UCdemoSlideFail0000005",
        "subscribers": 12400,
        "beats": 2,
        "subniche": "Микроконтроллеры и DIY-электроника",
        "subniche_key": normalize_subniche("Микроконтроллеры и DIY-электроника"),
        "source": "поиск",
        "proof": {
            "video_id": "demoVidSld1",
            "title": "Sensor WiFi sin cámara paso a paso",
            "url": "https://www.youtube.com/watch?v=demoVidSld1",
            "views": 44200,
        },
        "views": [44200, 18900, 9200, 7100, 6400],
        "frequency": {"per_week": 1.6, "text": "1.6 ролика в неделю"},
        "typical_duration_sec": 840,
        "joined": "Se unió el 05 may 2025",
        "verified": False,
        "scores": {"thumbnail": 7, "frames": 4, "language": 10},
        "face_on_thumbnail": False,
        "notes": ["больше трети кадров — картинки или слайды"],
        "primary_status": "Отсеян на визуальной проверке",
    }
    ch_visual_reject["score"] = compute_channel_score(ch_visual_reject)

    out = output_path or (PROJECT_ROOT / "out" / "demo_youtube_niche_report.xlsx")
    payload = {
        "niche": "Компьютеры (демо)",
        "country": "Испания",
        "language_name": "испанский",
        "subniche": "",
        "queries": job.queries,
        "checked_at": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "passed": [ch_hardware_a, ch_hardware_b, ch_linux],
        "primary_passed": [ch_hardware_a, ch_hardware_b, ch_linux, ch_review, ch_visual_reject],
        "confirmed": [{"subniche": "Игровые ПК и комплектующие", "channels": [ch_hardware_a, ch_hardware_b]}],
        "candidates": [ch_linux],
        "review": [ch_review],
        "relaxed_passed": [],
        "rejects": [
            {
                "channel": "LargeMediaPC Demo",
                "url": "https://www.youtube.com/channel/UCdemoReject000000001",
                "subscribers": 510000,
                "max_views": 140000,
                "reason": "ни один из пяти последних роликов не набрал больше просмотров, чем подписчиков (510000)",
            },
            {
                "channel": "TinyChannel Demo",
                "url": "https://www.youtube.com/channel/UCdemoReject000000002",
                "subscribers": 4200,
                "max_views": 1800,
                "reason": "слишком мало подписчиков: 4200",
            },
            {
                "channel": "SlidesTech Demo",
                "url": ch_visual_reject["url"],
                "subscribers": 12400,
                "max_views": 44200,
                "reason": "больше трети кадров — картинки или слайды",
            },
        ],
        "skipped_channels": [],
        "technical_errors": [],
        "unknown_examples": [],
        "stats": {
            "videos_found": 96,
            "videos_kept": 44,
            "unique_channels": 32,
            "channels_checked": 18,
            "ai_judged": 6,
            "numeric_beats": 5,
            "home_opened": True,
        },
        "trace_path": "",
        "incomplete": "",
    }
    write_excel_report(out, payload)
    print(f"Demo Excel report written: {out}")
    print(f"  Final channels: {len(payload['passed'])} | Primary passed: {len(payload['primary_passed'])} | Manual review: {len(payload['review'])}")
    return out


if __name__ == "__main__":
    run_demo()
