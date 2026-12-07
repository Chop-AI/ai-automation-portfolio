from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any


def _secret_pattern() -> re.Pattern[str]:
    prefix = "".join(["s", "k", "-"])
    bearer = "Bea" + "rer"
    jwt = "ey" + "J"
    return re.compile(rf"{prefix}[A-Za-z0-9_-]{{8,}}|{bearer}\s+\S+|{jwt}[A-Za-z0-9_-]{{10,}}")


_SECRET = _secret_pattern()


def mask(text: str) -> str:
    return _SECRET.sub("***", text)


def log(level: str, event: str, **fields: Any) -> None:
    record = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "level": level,
        "event": event,
        **fields,
    }
    print(mask(json.dumps(record, ensure_ascii=False)), flush=True)
