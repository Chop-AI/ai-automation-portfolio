import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from search_job import SearchJob, load_config


def _load_countries():
    try:
        markets = load_config().get("markets") or {}
        if markets:
            return list(markets.keys())
    except Exception:
        pass
    return ["Германия", "Польша", "Франция", "Испания"]


COUNTRIES = _load_countries()

BG = "#F3EFE6"
INK = "#1C2421"
MUTED = "#5E675F"
CARD = "#FFFCF7"
LINE = "#D9D0C1"
GREEN = "#1F7A4D"
GREEN_DARK = "#17633E"
RED = "#B42318"
RED_DARK = "#8E1C13"


def human_error(exc):
    text = str(exc).strip() or "Поиск остановился."
    lowered = text.lower()
    markers = (
        "connection closed",
        "target closed",
        "target crashed",
        "page crashed",
        "browser has been closed",
        "has been closed",
        "spawn eperm",
    )
    if any(marker in lowered for marker in markers):
        return "Браузер YouTube закрылся во время работы. Нажмите «Старт» ещё раз."
    if "ии не вернул" in lowered or "jetapi" in lowered or "timed out" in lowered or "timeout" in lowered:
        return "ИИ не ответил вовремя. Проверьте интернет и нажмите «Старт» ещё раз."
    return text


class NicheApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Поиск ниши")
        self.root.configure(bg=BG)
        self.root.minsize(820, 560)
        self.root.geometry("860x600")
        self.events = queue.Queue()
        self.cancel_event = threading.Event()
        self.worker = None
        self.running = False
        self.country = tk.StringVar(value="")
        self.report_path = None
        self._build()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(120, self._drain)

    def _build(self):
        title_font = tkfont.Font(family="Segoe UI", size=22, weight="bold")
        label_font = tkfont.Font(family="Segoe UI", size=11)
        body_font = tkfont.Font(family="Segoe UI", size=12)
        button_font = tkfont.Font(family="Segoe UI", size=13, weight="bold")

        header = tk.Frame(self.root, bg=INK)
        header.pack(fill="x")
        tk.Label(header, text="Поиск ниши", fg="#F7F3EA", bg=INK, font=title_font, anchor="w").pack(fill="x", padx=28, pady=(18, 2))
        tk.Label(
            header,
            text="Одна ниша, одна страна. После старта окно остаётся открытым и показывает текущий этап.",
            fg="#C9D0C8",
            bg=INK,
            font=label_font,
            anchor="w",
        ).pack(fill="x", padx=28, pady=(0, 16))

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=28, pady=22)

        fields = tk.Frame(body, bg=BG)
        fields.pack(fill="x")
        fields.columnconfigure(0, weight=1)
        fields.columnconfigure(1, weight=1)

        self.niche = self._field(fields, "Ниша на русском", 0)
        self.subniche = self._field(fields, "Подниша, если известна", 1)

        tk.Label(body, text="Страна", fg=INK, bg=BG, font=label_font, anchor="w").pack(fill="x", pady=(18, 8))
        self.country_row = tk.Frame(body, bg=BG)
        self.country_row.pack(fill="x")
        self.country_buttons = []
        for name in COUNTRIES:
            button = tk.Button(
                self.country_row,
                text=name,
                font=body_font,
                relief="flat",
                bd=0,
                padx=16,
                pady=8,
                cursor="hand2",
                takefocus=0,
                command=lambda value=name: self.choose_country(value),
            )
            button.pack(side="left", padx=(0, 8))
            self.country_buttons.append(button)
        self._paint_countries()

        action = tk.Frame(body, bg=BG)
        action.pack(fill="x", pady=(22, 0))
        action.columnconfigure(0, weight=1)

        self.status = tk.Frame(action, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        self.status.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.stage_label = tk.Label(self.status, text="Этап: ожидание", fg=INK, bg=CARD, font=tkfont.Font(family="Segoe UI", size=13, weight="bold"), anchor="w")
        self.stage_label.pack(fill="x", padx=16, pady=(14, 2))
        self.detail_label = tk.Label(
            self.status,
            text="Укажите нишу и страну, затем нажмите «Старт».",
            fg=MUTED,
            bg=CARD,
            font=body_font,
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self.detail_label.pack(fill="x", padx=16, pady=(0, 14))

        self.start_button = tk.Button(
            action,
            text="Старт",
            font=button_font,
            fg="white",
            bg=GREEN,
            activebackground=GREEN_DARK,
            activeforeground="white",
            relief="flat",
            bd=0,
            width=12,
            cursor="hand2",
            command=self.on_start_or_stop,
        )
        self.start_button.grid(row=0, column=1, sticky="ns")

        self.open_button = tk.Button(
            body,
            text="Открыть отчёт",
            font=label_font,
            fg=INK,
            bg=CARD,
            relief="flat",
            bd=0,
            padx=12,
            pady=6,
            cursor="hand2",
            command=self.open_report,
            state="disabled",
        )
        self.open_button.pack(anchor="w", pady=(14, 0))

        bottom = tk.Frame(self.root, bg=BG)
        bottom.pack(fill="x", padx=28, pady=(0, 18))
        self.percent_label = tk.Label(bottom, text="0%", fg=MUTED, bg=BG, font=label_font, width=5, anchor="e")
        self.percent_label.pack(side="right")
        self.bar = tk.Canvas(bottom, height=16, bg="#E4DDD0", highlightthickness=0)
        self.bar.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.bar_fill = self.bar.create_rectangle(0, 0, 0, 16, fill=GREEN, width=0)
        self.bar.bind("<Configure>", lambda _event: self._draw_bar(self.current_percent))
        self.current_percent = 0

    def _field(self, parent, caption, column):
        box = tk.Frame(parent, bg=BG)
        box.grid(row=0, column=column, sticky="ew", padx=(0, 12) if column == 0 else (12, 0))
        tk.Label(box, text=caption, fg=INK, bg=BG, font=tkfont.Font(family="Segoe UI", size=11), anchor="w").pack(fill="x")
        entry = tk.Entry(box, font=tkfont.Font(family="Segoe UI", size=13), relief="flat", bg=CARD, fg=INK, insertbackground=INK)
        entry.pack(fill="x", ipady=8, pady=(6, 0))
        entry.configure(highlightthickness=1, highlightbackground=LINE, highlightcolor=GREEN)
        return entry

    def choose_country(self, name):
        if self.running:
            return
        self.country.set(name)
        self._paint_countries()

    def _paint_countries(self):
        selected = self.country.get()
        for button in self.country_buttons:
            active = button.cget("text") == selected
            button.configure(
                bg=INK if active else CARD,
                fg="white" if active else INK,
                activebackground=INK if active else "#E7E0D4",
                activeforeground="white" if active else INK,
                highlightthickness=1,
                highlightbackground=INK if active else LINE,
            )

    def on_start_or_stop(self):
        if self.running:
            self.stop_search()
            return
        niche = self.niche.get().strip()
        country = self.country.get().strip()
        if not niche:
            self._set_status("Ожидание", "Введите нишу на русском языке.")
            return
        if not country:
            self._set_status("Ожидание", "Выберите страну: Германия, Польша, Франция или Испания.")
            return
        self.start_search(niche, self.subniche.get().strip(), country)

    def start_search(self, niche, subniche, country):
        self.running = True
        self.report_path = None
        self.cancel_event = threading.Event()
        self._lock_inputs(True)
        self.start_button.configure(text="Стоп", bg=RED, activebackground=RED_DARK, state="normal")
        self.open_button.configure(state="disabled")
        self._set_status("Старт", "Запускаю поиск")
        self._set_percent(1)
        self.worker = threading.Thread(target=self._run_job, args=(niche, subniche, country), daemon=True)
        self.worker.start()

    def stop_search(self):
        self.cancel_event.set()
        self.start_button.configure(state="disabled")
        self._set_status("Остановка", "Останавливаю поиск")

    def _run_job(self, niche, subniche, country):
        def progress(percent, stage, detail):
            self.events.put(("progress", percent, stage, detail))

        try:
            job = SearchJob(niche, subniche, country, progress, self.cancel_event)
            path = job.run()
            if self.cancel_event.is_set() and path is None:
                self.events.put(("stopped",))
            elif self.cancel_event.is_set() and path:
                self.events.put(("stopped", str(path)))
            else:
                self.events.put(("done", str(path) if path else "", job.incomplete))
        except Exception as exc:
            self.events.put(("error", human_error(exc)))

    def _drain(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "progress":
                    _kind, percent, stage, detail = event
                    if stage:
                        self.stage_label.configure(text=f"Этап: {stage}")
                    if detail:
                        self.detail_label.configure(text=detail)
                    if percent is not None:
                        self._set_percent(percent)
                elif kind == "done":
                    self.report_path = event[1]
                    incomplete = event[2] if len(event) > 2 else ""
                    if incomplete and self.report_path:
                        self._finish("Неполный отчёт", f"Проверка оборвалась. Частичный отчёт: {Path(self.report_path).name}")
                        self._set_percent(99)
                    else:
                        self._finish("Готово", f"Поиск закончен. Отчёт: {Path(self.report_path).name}" if self.report_path else "Поиск закончен.")
                    if self.report_path:
                        self.open_button.configure(state="normal")
                        if not incomplete:
                            self._set_percent(100)
                elif kind == "stopped":
                    self.report_path = event[1] if len(event) > 1 else None
                    detail = "Поиск остановлен. Можно изменить поля и запустить снова."
                    if self.report_path:
                        detail = f"Поиск остановлен. Частичный отчёт: {Path(self.report_path).name}"
                        self.open_button.configure(state="normal")
                    self._finish("Остановлено", detail)
                elif kind == "error":
                    self._finish("Ошибка", event[1])
        except queue.Empty:
            pass
        self.root.after(120, self._drain)

    def _finish(self, stage, detail):
        self.running = False
        self._lock_inputs(False)
        self.start_button.configure(text="Старт", bg=GREEN, activebackground=GREEN_DARK, state="normal")
        self._set_status(stage, detail)

    def _lock_inputs(self, locked):
        state = "disabled" if locked else "normal"
        self.niche.configure(state=state)
        self.subniche.configure(state=state)
        for button in self.country_buttons:
            button.configure(state=state, cursor="" if locked else "hand2")
        if locked:
            self.open_button.configure(state="disabled")

    def _set_status(self, stage, detail):
        self.stage_label.configure(text=f"Этап: {stage}")
        self.detail_label.configure(text=detail)

    def _set_percent(self, percent):
        self.current_percent = max(0, min(100, int(percent)))
        self.percent_label.configure(text=f"{self.current_percent}%")
        self._draw_bar(self.current_percent)

    def _draw_bar(self, percent):
        width = max(1, self.bar.winfo_width())
        self.bar.coords(self.bar_fill, 0, 0, width * percent / 100, 16)

    def open_report(self):
        if self.report_path and not self.running:
            import os
            os.startfile(self.report_path)

    def on_close(self):
        self.cancel_event.set()
        self.root.destroy()


def main():
    root = tk.Tk()
    NicheApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
