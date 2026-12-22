import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from yt_parse import looks_like_views, parse_age_days, parse_count, parse_duration, parse_video_count

NOW = datetime(2026, 12, 20, tzinfo=timezone.utc)


def check(name, actual, expected):
    if actual != expected:
        raise SystemExit(f"{name}: got {actual!r}, expected {expected!r}")


def main():
    check("jahr", parse_age_days("vor 1 Jahr", NOW), 365)
    check("jahren", parse_age_days("vor 2 Jahren", NOW), 730)
    check("j abbr", parse_age_days("vor 1 J.", NOW), 365)
    check("month upper", parse_age_days("vor 3 Monaten", NOW), 93)
    check("one month", parse_age_days("vor 1 Monat", NOW), 31)
    check("numeric date", parse_age_days("19.12.2026", NOW), 1)
    check("english date", parse_age_days("Dec 19, 2026", NOW), 1)
    check("views are not date", parse_age_days("8,6 M", NOW), None)
    check("millions french", parse_age_days("40 M", NOW), None)
    check("french year", parse_age_days("il y a 1 an", NOW), 365)
    check("spanish year", parse_age_days("hace 2 años", NOW), 730)
    check("polish week", parse_age_days("2 tyg. temu", NOW), 14)
    check("french month abbr", parse_age_days("il y a 1 m.", NOW), 31)
    check("minutes", parse_age_days("il y a 3 min", NOW), 0)
    check("hours", parse_age_days("vor 21 Std.", NOW), 0)
    check("days short", parse_age_days("il y a 2 j", NOW), 2)
    check("spanish days", parse_age_days("hace 6 días", NOW), 6)
    check("spanish month short", parse_age_days("hace 1 m", NOW), 31)
    check("spanish month dot", parse_age_days("hace 2 m.", NOW), 62)
    check("spanish minute", parse_age_days("hace 1 min", NOW), 0)

    check("german subs", parse_count("174.000 Abonnenten"), 174000)
    check("german tsd", parse_count("12,4 Tsd. Abonnenten"), 12400)
    check("german mio", parse_count("1,23 Mio. Abonnenten"), 1230000)
    check("million", parse_count("1,13 Millionen Abonnenten"), 1130000)
    check("spanish mil", parse_count("3,89 mil suscriptores"), 3890)
    check("spanish million", parse_count("1,2 M de suscriptores"), 1200000)
    check("french k", parse_count("12,3 k abonnés"), 12300)
    check("french million", parse_count("1,2 M d'abonnés"), 1200000)
    check("polish tys", parse_count("45,6 tys. subskrybentów"), 45600)
    check("russian tys", parse_count("12,5 тыс. подписчиков"), 12500)
    check("thin space", parse_count("120\u2009000 Abonnenten"), 120000)
    check("bare mil", parse_count("mil visualizaciones"), 1000)
    check("views word", looks_like_views("34 visualizaciones"), True)
    check("plain views", parse_count("34 visualizaciones"), 34)
    check("hidden", parse_count("Aufrufe ausgeblendet"), None)
    check("video count", parse_video_count("42.500 Abonnenten und 79 Videos"), 79)
    check("video count plain", parse_video_count("123 Videos"), 123)
    check("french videos", parse_video_count("13 vidéos"), 13)
    check("polish videos", parse_video_count("234 filmów"), 234)
    check("polish videos k", parse_video_count("1,2 tys. filmów"), 1200)
    check("german videos tsd", parse_video_count("1,5 Tsd. Videos"), 1500)
    check("duration hour", parse_duration("1:00:00"), 3600)
    check("duration short", parse_duration("6:42"), 402)
    print("parser checks passed")


if __name__ == "__main__":
    main()
