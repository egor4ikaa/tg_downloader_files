import os
import sys
import asyncio
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from pathlib import Path
from telethon import TelegramClient
from telethon.tl.types import (
    MessageMediaDocument,
    MessageMediaPhoto,
    DocumentAttributeFilename,
    DocumentAttributeAudio,
    DocumentAttributeVideo,
    DocumentAttributeSticker
)
import re
import mimetypes
from datetime import datetime, timedelta
import queue
import traceback as tb

# Проверка и установка tkcalendar
try:
    from tkcalendar import DateEntry
except ImportError:
    print("⚠️  Устанавливаем tkcalendar...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "tkcalendar", "-q"])
    from tkcalendar import DateEntry

class ModernCard(tk.Frame):
    """Кастомная карточка в стиле ИИ-интерфейсов"""
    def __init__(self, parent, title="", color="#8b5cf6", **kwargs):
        super().__init__(parent, bg="#1e293b", **kwargs)

        # Заголовок карточки
        header = tk.Frame(self, bg=color, height=36)
        header.pack(fill="x", padx=1, pady=(1, 0))
        header.pack_propagate(False)

        tk.Label(header,
                text=title,
                bg=color,
                fg="white",
                font=("Segoe UI", 10, "bold"),
                anchor="w").pack(side="left", padx=15)

        # Основное содержимое
        self.content = tk.Frame(self, bg="#1e293b")
        self.content.pack(fill="both", expand=True, padx=15, pady=15)

    def get_content_frame(self):
        return self.content

class ScrollableFrame(tk.Frame):
    """Прокручиваемый фрейм для всего приложения"""
    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)

        # Создаем Canvas и Scrollbar
        self.canvas = tk.Canvas(self, bg=self['bg'], highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)

        # Прокручиваемый фрейм внутри Canvas
        self.scrollable_frame = tk.Frame(self.canvas, bg=self['bg'])

        # Привязываем прокрутку
        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self.canvas_frame = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")

        # Конфигурация Canvas
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        # Размещение
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        # Привязка событий
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.scrollable_frame.bind("<Enter>", self._bind_mousewheel)
        self.scrollable_frame.bind("<Leave>", self._unbind_mousewheel)

    def _on_canvas_configure(self, event):
        """Изменение размера окна Canvas"""
        self.canvas.itemconfig(self.canvas_frame, width=event.width)

    def _bind_mousewheel(self, event):
        """Привязка колесика мыши"""
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, event):
        """Отвязка колесика мыши"""
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event):
        """Обработка колесика мыши"""
        self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")

class TelegramDownloaderApp:
    def __init__(self, root):
        self.root = root
        self.root.title("🤖 Telegram Media Downloader")
        self.root.geometry("1200x800")
        self.root.minsize(1000, 700)
        self.root.configure(bg="#0f172a")

        # Настройка отступов для лучшего внешнего вида
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        # Цветовая схема в стиле ИИ-интерфейсов
        self.colors = {
            'bg_dark': '#0f172a',
            'bg_card': '#1e293b',
            'bg_input': '#334155',
            'bg_hover': '#475569',
            'text_primary': '#f1f5f9',
            'text_secondary': '#cbd5e1',
            'text_disabled': '#64748b',
            'accent_primary': '#7c3aed',
            'accent_secondary': '#8b5cf6',
            'accent_hover': '#a78bfa',
            'success': '#10b981',
            'error': '#ef4444',
            'warning': '#f59e0b',
            'info': '#3b82f6',
            'border': '#475569',
        }

        # Данные
        self.api_id = None
        self.api_hash = None
        self.phone = None
        self.client = None
        self.download_path = str(Path.home() / "Downloads" / "TelegramMedia")
        self.channel_username = None
        self.start_date = None
        self.end_date = None

        # Асинхронная инфраструктура
        self.loop = None
        self.loop_thread = None
        self.log_queue = queue.Queue()
        self.is_downloading = False

        self.setup_async_loop()
        self.create_widgets()
        self.process_log_queue()

    def setup_async_loop(self):
        """Запуск постоянного цикла событий в отдельном потоке"""
        def run_loop():
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.run_forever()

        self.loop_thread = threading.Thread(target=run_loop, daemon=True)
        self.loop_thread.start()
        print("✅ Async loop started")

    def process_log_queue(self):
        """Обработка очереди логов в основном потоке"""
        try:
            while True:
                message, level = self.log_queue.get_nowait()
                self._log_gui(message, level)
        except queue.Empty:
            pass
        self.root.after(50, self.process_log_queue)

    def log(self, message, level="info"):
        self.log_queue.put((message, level))

    def _log_gui(self, message, level="info"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        prefix = {
            "info": "🔵",
            "success": "🟢",
            "warning": "🟠",
            "error": "🔴"
        }.get(level, "⚪")

        self.log_text.config(state=tk.NORMAL)
        self.log_text.insert(tk.END, f"[{timestamp}] {prefix} {message}\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def create_widgets(self):
        # Главный контейнер с прокруткой
        self.main_container = ScrollableFrame(self.root, bg=self.colors['bg_dark'])
        self.main_container.pack(fill="both", expand=True, padx=10, pady=10)

        # Внутренний фрейм для содержимого
        self.content_frame = self.main_container.scrollable_frame

        # Заголовок
        header = tk.Frame(self.content_frame, bg=self.colors['bg_dark'])
        header.pack(fill="x", padx=20, pady=(10, 5))

        tk.Label(header,
                text="🤖 Telegram Media Downloader",
                font=("Segoe UI", 24, "bold"),
                bg=self.colors['bg_dark'],
                fg=self.colors['accent_primary']).pack(anchor="w")

        tk.Label(header,
                text="Безопасное скачивание медиафайлов из каналов с фильтрацией по дате и типу контента",
                font=("Segoe UI", 11),
                bg=self.colors['bg_dark'],
                fg=self.colors['text_secondary']).pack(anchor="w", pady=(2, 0))

        # Карточка авторизации
        auth_card = ModernCard(self.content_frame, title="🔐 Авторизация Telegram", color=self.colors['accent_primary'])
        auth_card.pack(fill="x", padx=20, pady=5)
        content = auth_card.get_content_frame()

        # API ID и Hash
        row1 = tk.Frame(content, bg=self.colors['bg_card'])
        row1.pack(fill="x", pady=3)

        tk.Label(row1, text="API ID:", bg=self.colors['bg_card'],
                fg=self.colors['text_primary'], font=("Segoe UI", 10)).pack(side="left", padx=(0, 10))
        self.api_id_entry = tk.Entry(row1,
                                    bg=self.colors['bg_input'],
                                    fg=self.colors['text_primary'],
                                    insertbackground=self.colors['text_primary'],
                                    font=("Segoe UI", 10),
                                    width=16,
                                    relief="flat")
        self.api_id_entry.pack(side="left", padx=(0, 20))

        tk.Label(row1, text="API Hash:", bg=self.colors['bg_card'],
                fg=self.colors['text_primary'], font=("Segoe UI", 10)).pack(side="left", padx=(0, 10))
        self.api_hash_entry = tk.Entry(row1,
                                      bg=self.colors['bg_input'],
                                      fg=self.colors['text_primary'],
                                      insertbackground=self.colors['text_primary'],
                                      font=("Segoe UI", 10),
                                      width=40,
                                      show="•",
                                      relief="flat")
        self.api_hash_entry.pack(side="left", padx=(0, 20))

        # Номер телефона
        row2 = tk.Frame(content, bg=self.colors['bg_card'])
        row2.pack(fill="x", pady=3)

        tk.Label(row2, text="Номер телефона:", bg=self.colors['bg_card'],
                fg=self.colors['text_primary'], font=("Segoe UI", 10)).pack(side="left", padx=(0, 10))
        self.phone_entry = tk.Entry(row2,
                                   bg=self.colors['bg_input'],
                                   fg=self.colors['text_primary'],
                                   insertbackground=self.colors['text_primary'],
                                   font=("Segoe UI", 10),
                                   width=25,
                                   relief="flat")
        self.phone_entry.pack(side="left", padx=(0, 10))
        tk.Label(row2, text="Пример: +79123456789", bg=self.colors['bg_card'],
                fg=self.colors['text_secondary'], font=("Segoe UI", 9, "italic")).pack(side="left")

        # Кнопка входа
        self.login_btn = tk.Button(content,
                                  text="🚀 Войти в Telegram",
                                  bg=self.colors['accent_primary'],
                                  fg="white",
                                  font=("Segoe UI", 10, "bold"),
                                  relief="flat",
                                  padx=20,
                                  pady=6,
                                  cursor="hand2",
                                  command=self.start_login)
        self.login_btn.pack(side="right", pady=5)
        self.login_btn.bind("<Enter>", lambda e: self.login_btn.config(bg=self.colors['accent_hover']))
        self.login_btn.bind("<Leave>", lambda e: self.login_btn.config(bg=self.colors['accent_primary']))

        # Карточка канала
        channel_card = ModernCard(self.content_frame, title="📡 Канал для скачивания", color=self.colors['info'])
        channel_card.pack(fill="x", padx=20, pady=5)
        content = channel_card.get_content_frame()

        tk.Label(content, text="Ссылка на канал:", bg=self.colors['bg_card'],
                fg=self.colors['text_primary'], font=("Segoe UI", 10)).pack(side="left", padx=(0, 10))
        self.channel_entry = tk.Entry(content,
                                     bg=self.colors['bg_input'],
                                     fg=self.colors['text_primary'],
                                     insertbackground=self.colors['text_primary'],
                                     font=("Segoe UI", 10),
                                     width=50,
                                     relief="flat")
        self.channel_entry.pack(side="left", padx=(0, 10))
        tk.Label(content, text="Пример: jordjiiloops или @jordjiiloops", bg=self.colors['bg_card'],
                fg=self.colors['text_secondary'], font=("Segoe UI", 9, "italic")).pack(side="left")

        # Карточка периода
        period_card = ModernCard(self.content_frame, title="📅 Период скачивания", color=self.colors['warning'])
        period_card.pack(fill="x", padx=20, pady=5)
        content = period_card.get_content_frame()

        period_row = tk.Frame(content, bg=self.colors['bg_card'])
        period_row.pack(fill="x", pady=3)

        tk.Label(period_row, text="Начальная дата:", bg=self.colors['bg_card'],
                fg=self.colors['text_primary'], font=("Segoe UI", 10)).pack(side="left", padx=(0, 10))

        # Календарь для начальной даты
        today = datetime.now()
        self.start_date_entry = DateEntry(period_row,
                                         width=12,
                                         background=self.colors['accent_primary'],
                                         foreground="white",
                                         borderwidth=0,
                                         headersbackground=self.colors['accent_secondary'],
                                         headersforeground="white",
                                         selectbackground=self.colors['accent_hover'],
                                         date_pattern='dd.mm.yyyy',
                                         font=("Segoe UI", 10),
                                         year=today.year,
                                         month=today.month,
                                         day=(today.day - 7))
        self.start_date_entry.pack(side="left", padx=(0, 25))

        tk.Label(period_row, text="Конечная дата:", bg=self.colors['bg_card'],
                fg=self.colors['text_primary'], font=("Segoe UI", 10)).pack(side="left", padx=(0, 10))

        # Календарь для конечной даты
        self.end_date_entry = DateEntry(period_row,
                                       width=12,
                                       background=self.colors['accent_primary'],
                                       foreground="white",
                                       borderwidth=0,
                                       headersbackground=self.colors['accent_secondary'],
                                       headersforeground="white",
                                       selectbackground=self.colors['accent_hover'],
                                       date_pattern='dd.mm.yyyy',
                                       font=("Segoe UI", 10),
                                       year=today.year,
                                       month=today.month,
                                       day=today.day)
        self.end_date_entry.pack(side="left", padx=(0, 15))

        tk.Label(period_row, text="(скачать файлы только в этом диапазоне)", bg=self.colors['bg_card'],
                fg=self.colors['text_secondary'], font=("Segoe UI", 9, "italic")).pack(side="left", padx=(15, 0))

        # Карточка фильтров
        filter_card = ModernCard(self.content_frame, title="📁 Типы файлов", color=self.colors['success'])
        filter_card.pack(fill="x", padx=20, pady=5)
        content = filter_card.get_content_frame()

        self.filters = {
            "photos": tk.BooleanVar(value=True),
            "videos": tk.BooleanVar(value=True),
            "audio": tk.BooleanVar(value=True),
            "documents": tk.BooleanVar(value=True),
            "stickers": tk.BooleanVar(value=False),
            "gifs": tk.BooleanVar(value=True)
        }

        filter_names = {
            "photos": "📷 Фото",
            "videos": "🎬 Видео",
            "audio": "🎵 Музыка/Aудио",
            "documents": "📄 Документы",
            "stickers": "💬 Стикеры",
            "gifs": "🌀 GIF/Анимации"
        }

        filter_grid = tk.Frame(content, bg=self.colors['bg_card'])
        filter_grid.pack(pady=3)

        row, col = 0, 0
        for name, var in self.filters.items():
            chk = tk.Checkbutton(filter_grid,
                                text=filter_names[name],
                                variable=var,
                                bg=self.colors['bg_card'],
                                fg=self.colors['text_primary'],
                                selectcolor=self.colors['bg_input'],
                                activebackground=self.colors['bg_card'],
                                activeforeground=self.colors['text_primary'],
                                font=("Segoe UI", 10),
                                padx=10,
                                pady=3)
            chk.grid(row=row, column=col, sticky="w")
            col += 1
            if col > 2:
                col = 0
                row += 1

        # Карточка пути сохранения
        path_card = ModernCard(self.content_frame, title="💾 Путь сохранения", color="#6366f1")
        path_card.pack(fill="x", padx=20, pady=5)
        content = path_card.get_content_frame()

        path_row = tk.Frame(content, bg=self.colors['bg_card'])
        path_row.pack(fill="x", pady=3)

        self.path_entry = tk.Entry(path_row,
                                  bg=self.colors['bg_input'],
                                  fg=self.colors['text_primary'],
                                  insertbackground=self.colors['text_primary'],
                                  font=("Segoe UI", 10),
                                  relief="flat")
        self.path_entry.insert(0, self.download_path)
        self.path_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))

        select_btn = tk.Button(path_row,
                              text="📂 Выбрать папку",
                              bg=self.colors['bg_card'],
                              fg=self.colors['text_primary'],
                              font=("Segoe UI", 9),
                              relief="flat",
                              padx=12,
                              pady=4,
                              cursor="hand2",
                              command=self.select_download_path)
        select_btn.pack(side="right")
        select_btn.bind("<Enter>", lambda e: select_btn.config(bg=self.colors['bg_hover']))
        select_btn.bind("<Leave>", lambda e: select_btn.config(bg=self.colors['bg_card']))

        # Статус и прогресс
        status_frame = tk.Frame(self.content_frame, bg=self.colors['bg_dark'])
        status_frame.pack(fill="x", padx=20, pady=5)

        self.status_var = tk.StringVar(value="⏳ Ожидание авторизации...")
        self.status_label = tk.Label(status_frame,
                                    textvariable=self.status_var,
                                    bg=self.colors['bg_dark'],
                                    fg=self.colors['text_secondary'],
                                    font=("Segoe UI", 10))
        self.status_label.pack(side="left", fill="x", expand=True)

        self.progress = ttk.Progressbar(status_frame,
                                       mode='indeterminate',
                                       length=180)
        self.progress.pack(side="right", padx=10)

        # Кнопки управления
        control_frame = tk.Frame(self.content_frame, bg=self.colors['bg_dark'])
        control_frame.pack(fill="x", padx=20, pady=5)

        self.download_btn = tk.Button(control_frame,
                                     text="⬇️ Начать скачивание",
                                     bg=self.colors['success'],
                                     fg="white",
                                     font=("Segoe UI", 10, "bold"),
                                     relief="flat",
                                     padx=20,
                                     pady=8,
                                     cursor="hand2",
                                     state="disabled",
                                     command=self.start_download)
        self.download_btn.pack(side="left", padx=(0, 10))
        self.download_btn.bind("<Enter>", lambda e: self.download_btn.config(bg="#0da271") if self.download_btn['state'] != 'disabled' else None)
        self.download_btn.bind("<Leave>", lambda e: self.download_btn.config(bg=self.colors['success']) if self.download_btn['state'] != 'disabled' else None)

        self.cancel_btn = tk.Button(control_frame,
                                   text="⏹️ Отмена",
                                   bg=self.colors['error'],
                                   fg="white",
                                   font=("Segoe UI", 10, "bold"),
                                   relief="flat",
                                   padx=20,
                                   pady=8,
                                   cursor="hand2",
                                   state="disabled",
                                   command=self.cancel_download)
        self.cancel_btn.pack(side="left", padx=(0, 10))
        self.cancel_btn.bind("<Enter>", lambda e: self.cancel_btn.config(bg="#dc2626") if self.cancel_btn['state'] != 'disabled' else None)
        self.cancel_btn.bind("<Leave>", lambda e: self.cancel_btn.config(bg=self.colors['error']) if self.cancel_btn['state'] != 'disabled' else None)

        help_btn = tk.Button(control_frame,
                            text="ℹ️ Помощь",
                            bg=self.colors['bg_card'],
                            fg=self.colors['text_primary'],
                            font=("Segoe UI", 10),
                            relief="flat",
                            padx=18,
                            pady=8,
                            cursor="hand2",
                            command=self.show_help)
        help_btn.pack(side="right", padx=(10, 0))
        help_btn.bind("<Enter>", lambda e: help_btn.config(bg=self.colors['bg_hover']))
        help_btn.bind("<Leave>", lambda e: help_btn.config(bg=self.colors['bg_card']))

        clear_btn = tk.Button(control_frame,
                             text="🗑️ Очистить лог",
                             bg=self.colors['bg_card'],
                             fg=self.colors['text_primary'],
                             font=("Segoe UI", 10),
                             relief="flat",
                             padx=18,
                             pady=8,
                             cursor="hand2",
                             command=self.clear_log)
        clear_btn.pack(side="right", padx=(10, 0))
        clear_btn.bind("<Enter>", lambda e: clear_btn.config(bg=self.colors['bg_hover']))
        clear_btn.bind("<Leave>", lambda e: clear_btn.config(bg=self.colors['bg_card']))

        # Лог
        log_card = ModernCard(self.content_frame, title="📜 Лог операций", color="#4f46e5")
        log_card.pack(fill="both", expand=True, padx=20, pady=5)
        log_card.pack_propagate(False)
        log_card.config(height=250)

        content = log_card.get_content_frame()

        self.log_text = scrolledtext.ScrolledText(content,
                                                 wrap=tk.WORD,
                                                 font=("Consolas", 10),
                                                 bg=self.colors['bg_input'],
                                                 fg=self.colors['text_primary'],
                                                 insertbackground=self.colors['text_primary'],
                                                 selectbackground=self.colors['accent_primary'],
                                                 relief="flat",
                                                 padx=10,
                                                 pady=10,
                                                 borderwidth=0)
        self.log_text.pack(fill="both", expand=True)
        self.log_text.config(state=tk.DISABLED)

        # Footer
        footer = tk.Frame(self.content_frame, bg=self.colors['bg_dark'])
        footer.pack(fill="x", padx=20, pady=(5, 10))

        tk.Label(footer,
                text="💡 Использует официальный Telegram API | Соблюдайте авторские права | Не нарушайте правила каналов",
                bg=self.colors['bg_dark'],
                fg=self.colors['text_secondary'],
                font=("Segoe UI", 8)).pack(anchor="w")

    def select_download_path(self):
        path = filedialog.askdirectory(initialdir=self.download_path)
        if path:
            self.download_path = path
            self.path_entry.delete(0, tk.END)
            self.path_entry.insert(0, path)
            self.log(f"📁 Путь сохранения: {path}", "info")

    def clear_log(self):
        self.log_text.config(state=tk.NORMAL)
        self.log_text.delete("1.0", tk.END)
        self.log_text.config(state=tk.DISABLED)
        self.log("🧹 Лог очищен", "info")

    def show_help(self):
        help_win = tk.Toplevel(self.root)
        help_win.title("ℹ️ Помощь")
        help_win.geometry("650x550")
        help_win.configure(bg=self.colors['bg_card'])
        help_win.transient(self.root)
        help_win.grab_set()

        tk.Label(help_win,
                text="📖 Инструкция по использованию",
                font=("Segoe UI", 18, "bold"),
                bg=self.colors['bg_card'],
                fg=self.colors['accent_primary']).pack(pady=20)

        help_text = """1. 🔐 АВТОРИЗАЦИЯ
   • Получите API ID и API Hash на my.telegram.org
   • Введите номер телефона в формате +79123456789
   • Нажмите "Войти в Telegram" и введите код из приложения

2. 📡 КАНАЛ
   • Укажите имя канала (без @ или с @)
   • Пример: jordjiiloops или @jordjiiloops
   • Работает ТОЛЬКО с каналами, где вы подписаны

3. 📅 ПЕРИОД
   • Выберите начальную и конечную дату
   • Будут скачаны файлы ТОЛЬКО в этом диапазоне
   • По умолчанию: последние 7 дней

4. 📁 ФИЛЬТРЫ
   • Выберите типы файлов для скачивания
   • Стикеры отключены по умолчанию (много файлов)

5. 💾 СОХРАНЕНИЕ
   • Выберите папку для сохранения
   • Файлы автоматически распределятся по подпапкам

⚠️ ВАЖНО
   • Используйте ТОЛЬКО для личных целей
   • Уважайте авторские права создателей контента
   • Не скачивайте из закрытых каналов без разрешения
   • Соблюдайте лимиты Telegram (30 запросов/сек)
"""

        text = tk.Text(help_win,
                      wrap=tk.WORD,
                      font=("Segoe UI", 11),
                      bg=self.colors['bg_input'],
                      fg=self.colors['text_primary'],
                      padx=20,
                      pady=20,
                      relief="flat")
        text.insert("1.0", help_text)
        text.config(state=tk.DISABLED)
        text.pack(fill="both", expand=True, padx=20, pady=10)

        close_btn = tk.Button(help_win,
                             text="Закрыть",
                             bg=self.colors['accent_primary'],
                             fg="white",
                             font=("Segoe UI", 11, "bold"),
                             relief="flat",
                             padx=30,
                             pady=10,
                             command=help_win.destroy)
        close_btn.pack(pady=15)

    def validate_inputs(self):
        # API ID
        self.api_id = self.api_id_entry.get().strip()
        if not self.api_id.isdigit():
            messagebox.showerror("❌ Ошибка", "API ID должен быть числом", parent=self.root)
            return False

        # API Hash
        self.api_hash = self.api_hash_entry.get().strip()
        if len(self.api_hash) < 32:
            messagebox.showerror("❌ Ошибка", "Неверный формат API Hash (должен быть 32+ символа)", parent=self.root)
            return False

        # Телефон
        self.phone = self.phone_entry.get().strip()
        phone_clean = re.sub(r"[^\d+]", "", self.phone)
        if not re.match(r"^\+?[1-9]\d{1,14}$", phone_clean):
            messagebox.showerror("❌ Ошибка", "Неверный формат номера. Пример: +79123456789", parent=self.root)
            return False
        self.phone = phone_clean

        # Канал
        channel_input = self.channel_entry.get().strip()
        if "t.me/" in channel_input:
            channel_input = channel_input.split("t.me/")[-1]
        self.channel_username = channel_input.strip("@")
        if not self.channel_username:
            messagebox.showerror("❌ Ошибка", "Укажите имя канала", parent=self.root)
            return False

        # Период
        try:
            self.start_date = self.start_date_entry.get_date()
            self.end_date = self.end_date_entry.get_date()
            if self.start_date > self.end_date:
                messagebox.showerror("❌ Ошибка", "Начальная дата не может быть позже конечной!", parent=self.root)
                return False

            # Преобразуем в datetime для сравнения
            self.start_datetime = datetime.combine(self.start_date, datetime.min.time())
            self.end_datetime = datetime.combine(self.end_date, datetime.max.time())
        except Exception as e:
            messagebox.showerror("❌ Ошибка", f"Ошибка обработки дат: {str(e)}", parent=self.root)
            return False

        # Путь
        self.download_path = self.path_entry.get().strip()
        if not self.download_path:
            messagebox.showerror("❌ Ошибка", "Укажите путь для сохранения", parent=self.root)
            return False

        os.makedirs(self.download_path, exist_ok=True)
        return True

    def start_login(self):
        if not self.validate_inputs():
            return

        self.log("🚀 Начинаем авторизацию в Telegram...", "info")
        self.login_btn.config(state="disabled", bg=self.colors['bg_hover'])
        self.status_var.set("⏳ Подключение к Telegram...")
        self.progress.start(10)

        def auth_task():
            asyncio.run_coroutine_threadsafe(self.login_telegram(), self.loop)

        threading.Thread(target=auth_task, daemon=True).start()

    async def login_telegram(self):
        try:
            if not self.client or not self.client.is_connected():
                self.client = TelegramClient(
                    'telegram_downloader_session',
                    int(self.api_id),
                    self.api_hash,
                    loop=self.loop
                )
                await self.client.connect()

            if not await self.client.is_user_authorized():
                await self.client.send_code_request(self.phone)
                self.log("📱 Код подтверждения отправлен в Telegram", "info")

                code = await self.ask_code_async()
                if not code:
                    raise Exception("Код не введен")

                try:
                    await self.client.sign_in(self.phone, code)
                except Exception as e:
                    if 'password' in str(e).lower() or 'two-step' in str(e).lower():
                        self.log("🔐 Требуется пароль 2FA", "info")
                        password = await self.ask_password_async()
                        if not password:
                            raise Exception("Пароль не введен")
                        await self.client.sign_in(password=password)
                    else:
                        raise

            self.log("✅ Успешная авторизация!", "success")
            self.root.after(0, lambda: self.login_btn.config(
                text="✅ Авторизован",
                state="normal",
                bg=self.colors['success'],
                fg="white"
            ))
            self.root.after(0, lambda: self.download_btn.config(state="normal"))
            self.root.after(0, lambda: self.status_var.set("✅ Авторизован в Telegram"))
            self.root.after(0, lambda: self.progress.stop())

        except Exception as e:
            error_msg = str(e)
            if "phone number is invalid" in error_msg.lower():
                error_msg = "Неверный номер телефона. Проверьте формат (+7...)"
            elif "api id" in error_msg.lower():
                error_msg = "Неверные API ID/API Hash. Проверьте данные на my.telegram.org"

            self.log(f"❌ Ошибка авторизации: {error_msg}", "error")
            self.root.after(0, lambda: self.login_btn.config(state="normal", bg=self.colors['accent_primary'], text="🚀 Войти в Telegram"))
            self.root.after(0, lambda: self.status_var.set(f"❌ Ошибка: {error_msg[:50]}"))
            self.root.after(0, lambda: self.progress.stop())

    async def ask_code_async(self):
        result = [None]
        def get_code():
            code_win = tk.Toplevel(self.root)
            code_win.title("📱 Код подтверждения")
            code_win.geometry("420x200")
            code_win.configure(bg=self.colors['bg_card'])
            code_win.grab_set()
            code_win.focus_set()

            tk.Label(code_win, text="Введите код из Telegram:",
                    bg=self.colors['bg_card'],
                    fg=self.colors['text_primary'],
                    font=("Segoe UI", 13, "bold")).pack(pady=20)

            code_entry = tk.Entry(code_win,
                                 bg=self.colors['bg_input'],
                                 fg=self.colors['text_primary'],
                                 insertbackground=self.colors['text_primary'],
                                 font=("Segoe UI", 18, "bold"),
                                 justify="center",
                                 width=12,
                                 relief="flat")
            code_entry.pack(pady=10)
            code_entry.focus()

            def submit():
                result[0] = code_entry.get().strip()
                code_win.destroy()

            btn = tk.Button(code_win,
                           text="✅ Подтвердить",
                           bg=self.colors['accent_primary'],
                           fg="white",
                           font=("Segoe UI", 12, "bold"),
                           relief="flat",
                           padx=30,
                           pady=10,
                           command=submit)
            btn.pack(pady=15)
            code_win.bind("<Return>", lambda e: submit())

            self.root.wait_window(code_win)

        self.root.after(0, get_code)
        while result[0] is None:
            await asyncio.sleep(0.1)
        return result[0]

    async def ask_password_async(self):
        result = [None]
        def get_pwd():
            pwd_win = tk.Toplevel(self.root)
            pwd_win.title("🔐 Пароль 2FA")
            pwd_win.geometry("420x200")
            pwd_win.configure(bg=self.colors['bg_card'])
            pwd_win.grab_set()
            pwd_win.focus_set()

            tk.Label(pwd_win, text="Введите пароль двухфакторной аутентификации:",
                    bg=self.colors['bg_card'],
                    fg=self.colors['text_primary'],
                    font=("Segoe UI", 12, "bold"),
                    wraplength=380).pack(pady=15)

            pwd_entry = tk.Entry(pwd_win,
                                bg=self.colors['bg_input'],
                                fg=self.colors['text_primary'],
                                insertbackground=self.colors['text_primary'],
                                font=("Segoe UI", 14),
                                show="•",
                                justify="center",
                                width=25,
                                relief="flat")
            pwd_entry.pack(pady=10)
            pwd_entry.focus()

            def submit():
                result[0] = pwd_entry.get().strip()
                pwd_win.destroy()

            btn = tk.Button(pwd_win,
                           text="✅ Подтвердить",
                           bg=self.colors['accent_primary'],
                           fg="white",
                           font=("Segoe UI", 12, "bold"),
                           relief="flat",
                           padx=30,
                           pady=10,
                           command=submit)
            btn.pack(pady=15)
            pwd_win.bind("<Return>", lambda e: submit())

            self.root.wait_window(pwd_win)

        self.root.after(0, get_pwd)
        while result[0] is None:
            await asyncio.sleep(0.1)
        return result[0]

    def start_download(self):
        if not self.client or not self.client.is_connected():
            messagebox.showerror("❌ Ошибка", "Сначала авторизуйтесь в Telegram", parent=self.root)
            return

        if not self.validate_inputs():
            return

        self.is_downloading = True
        self.download_btn.config(state="disabled", bg=self.colors['bg_hover'])
        self.cancel_btn.config(state="normal")
        self.status_var.set(f"⏳ Сканирование файлов за период {self.start_date.strftime('%d.%m.%Y')} - {self.end_date.strftime('%d.%m.%Y')}...")
        self.progress.start(10)
        self.log(f"📥 Начало скачивания из @{self.channel_username}", "info")
        self.log(f"📅 Период: {self.start_date.strftime('%d.%m.%Y')} - {self.end_date.strftime('%d.%m.%Y')}", "info")

        def download_task():
            asyncio.run_coroutine_threadsafe(self.download_media(), self.loop)

        threading.Thread(target=download_task, daemon=True).start()

    def cancel_download(self):
        self.is_downloading = False
        self.log("⏹️ Отмена скачивания...", "warning")

    async def download_media(self):
        try:
            # Получаем канал
            channel = await self.client.get_entity(self.channel_username)
            channel_title = getattr(channel, 'title', self.channel_username)
            self.log(f"✅ Канал найден: {channel_title}", "success")

            # Создаем папки
            folders = {
                "photos": "Photos",
                "videos": "Videos",
                "audio": "Audio",
                "documents": "Documents",
                "stickers": "Stickers",
                "gifs": "GIFs"
            }

            for folder in folders.values():
                os.makedirs(os.path.join(self.download_path, folder), exist_ok=True)

            # Подсчитываем файлы в периоде
            self.log("🔍 Поиск медиафайлов в указанном периоде...", "info")
            total_in_period = 0
            async for message in self.client.iter_messages(channel, reverse=True):
                if not message.media or not message.date:
                    continue
                msg_date = message.date.replace(tzinfo=None)
                if self.start_datetime <= msg_date <= self.end_datetime:
                    total_in_period += 1

            if total_in_period == 0:
                self.log("⚠️ В указанном периоде не найдено медиафайлов", "warning")
                return

            self.log(f"📊 Найдено {total_in_period} медиафайлов для обработки", "info")

            # Скачивание
            downloaded = 0
            skipped = 0
            processed = 0

            async for message in self.client.iter_messages(channel, reverse=True):
                if not self.is_downloading:
                    break

                if not message.media or not message.date:
                    continue

                msg_date = message.date.replace(tzinfo=None)
                if not (self.start_datetime <= msg_date <= self.end_datetime):
                    continue

                media_type = self.detect_media_type(message.media)
                if not media_type or not self.filters[media_type].get():
                    skipped += 1
                    continue

                try:
                    filename = self.get_filename(message, media_type)
                    folder = folders[media_type]
                    filepath = os.path.join(self.download_path, folder, filename)

                    if os.path.exists(filepath):
                        self.log(f"⏭️ Пропущен: {filename}", "info")
                        skipped += 1
                        processed += 1
                        continue

                    self.root.after(0, lambda f=filename, p=processed:
                                  self.status_var.set(f"⬇️ Скачивание {p+1}/{total_in_period}: {f}"))

                    await self.client.download_media(message.media, file=filepath)
                    downloaded += 1
                    processed += 1
                    self.log(f"✅ {folder}/{filename}", "success")

                    await asyncio.sleep(0.3)

                except Exception as e:
                    self.log(f"⚠️ Ошибка: {str(e)[:60]}", "error")
                    await asyncio.sleep(1)

            # Итоги
            self.log(f"\n{'='*70}", "info")
            self.log(f"✅ СКАЧИВАНИЕ ЗАВЕРШЕНО", "success")
            self.log(f"   Скачано: {downloaded} файлов", "info")
            self.log(f"   Пропущено: {skipped} (уже существуют/не подходят под фильтр)", "info")
            self.log(f"   Период: {self.start_date.strftime('%d.%m.%Y')} - {self.end_date.strftime('%d.%m.%Y')}", "info")
            self.log(f"📁 Файлы сохранены в: {self.download_path}", "info")
            self.log(f"{'='*70}\n", "info")

        except Exception as e:
            self.log(f"❌ Ошибка: {str(e)}", "error")
            self.log(f"Трассировка: {tb.format_exc()[:300]}", "error")
        finally:
            self.is_downloading = False
            self.root.after(0, lambda: self.download_btn.config(state="normal", bg=self.colors['success']))
            self.root.after(0, lambda: self.cancel_btn.config(state="disabled"))
            self.root.after(0, lambda: self.status_var.set("✅ Готово!"))
            self.root.after(0, lambda: self.progress.stop())

    def detect_media_type(self, media):
        if isinstance(media, MessageMediaPhoto):
            return "photos"

        if isinstance(media, MessageMediaDocument):
            doc = media.document

            for attr in doc.attributes:
                if isinstance(attr, DocumentAttributeSticker):
                    return "stickers"
                if isinstance(attr, DocumentAttributeAudio):
                    if getattr(attr, 'voice', False):
                        return None
                    return "audio"
                if isinstance(attr, DocumentAttributeVideo):
                    if getattr(attr, 'gif', False) or (doc.mime_type and 'gif' in doc.mime_type.lower()):
                        return "gifs"
                    return "videos"

            mime = getattr(doc, 'mime_type', '') or ''
            if mime.startswith('image/'):
                return "photos"
            elif mime.startswith('video/'):
                return "videos"
            elif mime.startswith('audio/'):
                return "audio"
            elif 'gif' in mime.lower():
                return "gifs"
            else:
                return "documents"

        return None

    def get_filename(self, message, media_type):
        date_str = message.date.strftime("%Y%m%d_%H%M%S") if message.date else datetime.now().strftime("%Y%m%d_%H%M%S")

        if isinstance(message.media, MessageMediaPhoto):
            return f"{date_str}_photo.jpg"

        if isinstance(message.media, MessageMediaDocument):
            doc = message.media.document
            for attr in doc.attributes:
                if isinstance(attr, DocumentAttributeFilename):
                    name = attr.file_name
                    return re.sub(r'[<>:"/\\|?*]', '_', name)

            mime = getattr(doc, 'mime_type', '') or ''
            ext = mimetypes.guess_extension(mime) or ".bin"
            return f"{date_str}_{media_type}{ext}"

        return f"{date_str}_unknown.bin"

    def on_closing(self):
        if self.client and self.client.is_connected():
            async def disconnect():
                await self.client.disconnect()

            try:
                fut = asyncio.run_coroutine_threadsafe(disconnect(), self.loop)
                fut.result(timeout=3)
            except:
                pass

        if self.loop and not self.loop.is_closed():
            self.loop.call_soon_threadsafe(self.loop.stop)

        self.root.destroy()


if __name__ == "__main__":
    # Исправление для Windows (поддержка прокси)
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    root = tk.Tk()
    root.tk.call('tk', 'scaling', 1.5)  # Улучшенная поддержка HiDPI

    app = TelegramDownloaderApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()