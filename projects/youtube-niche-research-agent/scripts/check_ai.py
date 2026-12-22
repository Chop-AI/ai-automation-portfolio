import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from envutil import load_settings
from jetapi_client import chat



def main():
    settings = load_settings()
    print(f"Модель: {settings['model']}")
    print(f"Адрес: {settings['base_url']}")
    if not settings["api_key"]:
        print("Ключ пустой. Откройте F:\\PROJECTS\\Automatization\\.env и вставьте ключ в JETAPI_API_KEY.")
        return 2
    text, usage = chat(
        [{"role": "user", "content": "Ответь одним словом: OK"}],
        timeout=60,
        reasoning_effort="low",
    )
    print("Ответ модели:", text.strip())
    if usage:
        print("Токены:", usage)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
