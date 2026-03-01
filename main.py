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
from telethon.errors import ChannelPrivateError, ChatAdminRequiredError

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
        self.root.title("🤖 Telegram Media Downloader Pro")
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

        # Состояния загрузки
        self.is_downloading = False
        self.is_paused = False
        self.current_download_task = None
        self.download_queue = asyncio.Queue()
        self.processed_count = 0
        self.total_to_download = 0

        # Асинхронная инфраструктура
        self.loop = None
        self.loop_thread = None
        self.log_queue = queue.Queue()
        self.pause_event = asyncio.Event()
        self.pause_event.set()  # Изначально не на паузе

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
                text="🤖 Telegram Media Downloader Pro",
                font=("Segoe UI", 24, "bold"),
                bg=self.colors['bg_dark'],
                fg=self.colors['accent_primary']).pack(anchor="w")

        tk.Label(header,
                text="Скачивание медиа из публичных и приватных каналов с контролем загрузки",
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

        tk.Label(content, text="ID канала или ссылка:", bg=self.colors['bg_card'],
                fg=self.colors['text_primary'], font=("Segoe UI", 10)).pack(side="left", padx=(0, 10))
        self.channel_entry = tk.Entry(content,
                                     bg=self.colors['bg_input'],
                                     fg=self.colors['text_primary'],
                                     insertbackground=self.colors['text_primary'],
                                     font=("Segoe UI", 10),
                                     width=50,
                                     relief="flat")
        self.channel_entry.pack(side="left", padx=(0, 10))

        # Тип канала
        self.channel_type_var = tk.StringVar(value="public")
        channel_type_frame = tk.Frame(content, bg=self.colors['bg_card'])
        channel_type_frame.pack(side="left", padx=(10, 0))

        tk.Radiobutton(channel_type_frame, text="Публичный", variable=self.channel_type_var,
                      value="public", bg=self.colors['bg_card'], fg=self.colors['text_primary'],
                      font=("Segoe UI", 9)).pack(side="left", padx=(0, 10))
        tk.Radiobutton(channel_type_frame, text="Приватный", variable=self.channel_type_var,
                      value="private", bg=self.colors['bg_card'], fg=self.colors['text_primary'],
                      font=("Segoe UI", 9)).pack(side="left")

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

        # Прогресс бар с процентом
        self.progress_frame = tk.Frame(status_frame, bg=self.colors['bg_dark'])
        self.progress_frame.pack(side="right", padx=10)

        self.progress_var = tk.StringVar(value="0%")
        self.progress_label = tk.Label(self.progress_frame, textvariable=self.progress_var,
                                      bg=self.colors['bg_dark'], fg=self.colors['text_secondary'],
                                      font=("Segoe UI", 10))
        self.progress_label.pack(side="right", padx=(5, 0))

        self.progress = ttk.Progressbar(self.progress_frame,
                                       mode='determinate',
                                       length=200)
        self.progress.pack(side="right")

        # Кнопки управления
        control_frame = tk.Frame(self.content_frame, bg=self.colors['bg_dark'])
        control_frame.pack(fill="x", padx=20, pady=5)

        # Кнопка скачивания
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

        # Кнопка паузы
        self.pause_btn = tk.Button(control_frame,
                                  text="⏸️ Пауза",
                                  bg=self.colors['warning'],
                                  fg="white",
                                  font=("Segoe UI", 10, "bold"),
                                  relief="flat",
                                  padx=20,
                                  pady=8,
                                  cursor="hand2",
                                  state="disabled",
                                  command=self.toggle_pause)
        self.pause_btn.pack(side="left", padx=(0, 10))
        self.pause_btn.bind("<Enter>", lambda e: self.pause_btn.config(bg="#d97706") if self.pause_btn['state'] != 'disabled' else None)
        self.pause_btn.bind("<Leave>", lambda e: self.pause_btn.config(bg=self.colors['warning']) if self.pause_btn['state'] != 'disabled' else None)

        # Кнопка отмены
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

        # Справа - кнопки помощи и очистки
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
                text="💡 Поддержка приватных каналов | Управление загрузкой (пауза/возобновление) | Автоматическое распределение файлов",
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
        help_win.title("ℹ️ Помощь - Pro версия")
        help_win.geometry("700x600")
        help_win.configure(bg=self.colors['bg_card'])
        help_win.transient(self.root)
        help_win.grab_set()

        tk.Label(help_win,
                text="📖 Инструкция по использованию (Pro версия)",
                font=("Segoe UI", 18, "bold"),
                bg=self.colors['bg_card'],
                fg=self.colors['accent_primary']).pack(pady=20)

        help_text = """🎯 НОВЫЕ ВОЗМОЖНОСТИ:

1. ⏸️ УПРАВЛЕНИЕ ЗАГРУЗКОЙ
   • Кнопка "Пауза" - временно останавливает загрузку
   • Кнопка "Отмена" - полностью прерывает процесс
   • Можно возобновить загрузку после паузы

2. 🔒 ПРИВАТНЫЕ КАНАЛЫ
   • Выберите тип канала: "Публичный" или "Приватный"
   • Для приватных каналов укажите:
     - Числовой ID (например: -1001234567890)
     - Или пригласительную ссылку (t.me/+invite_code)
   • Вы должны быть участником приватного канала

3. 📊 ПРОГРЕСС ЗАГРУЗКИ
   • Отображается процент выполнения
   • Показывает текущий файл и общий прогресс

⚙️ ОСНОВНЫЕ ШАГИ:

1. 🔐 АВТОРИЗАЦИЯ
   • Получите API ID и API Hash на my.telegram.org
   • Введите номер телефона в формате +79123456789
   • Нажмите "Войти в Telegram" и введите код

2. 📡 КАНАЛ
   • Укажите имя канала (публичный) или ID (приватный)
   • Выберите тип канала
   • Примеры:
     - Публичный: jordjiiloops или @jordjiiloops
     - Приватный: -1001234567890 или t.me/+AbCdEfGhIjKl

3. 📅 ПЕРИОД
   • Выберите начальную и конечную дату
   • Будут скачаны файлы ТОЛЬКО в этом диапазоне

4. 📁 ФИЛЬТРЫ
   • Выберите типы файлов для скачивания
   • Можно комбинировать разные типы

5. 💾 СОХРАНЕНИЕ
   • Выберите папку для сохранения
   • Файлы автоматически распределятся по подпапкам

⚠️ ВАЖНЫЕ ЗАМЕЧАНИЯ:
   • Для приватных каналов нужны права доступа
   • Уважайте авторские права
   • Не скачивайте из закрытых каналов без разрешения
   • Соблюдайте лимиты Telegram API
"""

        text = tk.Text(help_win,
                      wrap=tk.WORD,
                      font=("Segoe UI", 10),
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
        if not channel_input:
            messagebox.showerror("❌ Ошибка", "Укажите ID или имя канала", parent=self.root)
            return False

        self.channel_type = self.channel_type_var.get()

        if self.channel_type == "public":
            # Публичный канал
            if "t.me/" in channel_input:
                channel_input = channel_input.split("t.me/")[-1]
            self.channel_username = channel_input.strip("@")
            if not self.channel_username:
                messagebox.showerror("❌ Ошибка", "Укажите имя канала", parent=self.root)
                return False
        else:
            # Приватный канал
            self.channel_username = channel_input.strip()
            if not self.channel_username:
                messagebox.showerror("❌ Ошибка", "Укажите ID приватного канала", parent=self.root)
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
        self.is_paused = False
        self.processed_count = 0
        self.total_to_download = 0

        self.download_btn.config(state="disabled", bg=self.colors['bg_hover'])
        self.pause_btn.config(state="normal")
        self.cancel_btn.config(state="normal")
        self.status_var.set(f"⏳ Сканирование файлов за период {self.start_date.strftime('%d.%m.%Y')} - {self.end_date.strftime('%d.%m.%Y')}...")
        self.progress.config(value=0)
        self.progress_var.set("0%")

        self.log(f"📥 Начало скачивания из {'приватного' if self.channel_type == 'private' else 'публичного'} канала", "info")
        self.log(f"📅 Период: {self.start_date.strftime('%d.%m.%Y')} - {self.end_date.strftime('%d.%m.%Y')}", "info")

        def download_task():
            asyncio.run_coroutine_threadsafe(self.download_media(), self.loop)

        threading.Thread(target=download_task, daemon=True).start()

    def toggle_pause(self):
        """Переключение состояния паузы"""
        if not self.is_downloading:
            return

        if self.is_paused:
            # Возобновляем загрузку
            self.is_paused = False
            self.pause_event.set()
            self.pause_btn.config(text="⏸️ Пауза", bg=self.colors['warning'])
            self.status_var.set("▶️ Загрузка возобновлена")
            self.log("▶️ Загрузка возобновлена", "info")
        else:
            # Ставим на паузу
            self.is_paused = True
            self.pause_event.clear()
            self.pause_btn.config(text="▶️ Возобновить", bg=self.colors['success'])
            self.status_var.set("⏸️ Загрузка приостановлена")
            self.log("⏸️ Загрузка приостановлена", "warning")

    def cancel_download(self):
        """Полная отмена загрузки"""
        self.is_downloading = False
        self.is_paused = False
        self.pause_event.set()  # Разблокируем, если была пауза
        self.log("⏹️ Отмена скачивания...", "warning")
        self.root.after(0, self.reset_ui_state)

    def reset_ui_state(self):
        """Сброс состояния UI после отмены или завершения"""
        self.download_btn.config(state="normal", bg=self.colors['success'])
        self.pause_btn.config(state="disabled", bg=self.colors['warning'], text="⏸️ Пауза")
        self.cancel_btn.config(state="disabled")
        self.status_var.set("✅ Готово к новой загрузке")
        self.progress.stop()
        self.progress.config(value=0)
        self.progress_var.set("0%")

    async def get_channel_entity(self, channel_input, is_private=False):
        """Получение entity канала с обработкой приватных каналов"""
        try:
            if is_private:
                # Для приватных каналов пробуем разные форматы
                try:
                    # Пробуем как числовой ID
                    if channel_input.startswith('-100'):
                        channel_id = int(channel_input)
                        return await self.client.get_entity(channel_id)
                    # Пробуем как пригласительную ссылку
                    elif 't.me/+' in channel_input:
                        # Извлекаем invite hash
                        invite_hash = channel_input.split('t.me/+')[-1].strip()
                        # Получаем канал по инвайт-ссылке
                        return await self.client.get_entity(f'https://t.me/+{invite_hash}')
                    else:
                        # Пробуем как обычный entity
                        return await self.client.get_entity(channel_input)
                except (ValueError, ChannelPrivateError) as e:
                    raise Exception(f"Не удалось получить доступ к приватному каналу. Убедитесь, что:\n"
                                  f"1. Вы являетесь участником канала\n"
                                  f"2. ID канала указан верно\n"
                                  f"3. Канал не удален\n"
                                  f"Ошибка: {str(e)}")
            else:
                # Для публичных каналов
                return await self.client.get_entity(channel_input)

        except Exception as e:
            raise Exception(f"Ошибка получения канала: {str(e)}")

    async def download_media(self):
        try:
            # Получаем канал
            channel = await self.get_channel_entity(self.channel_username, self.channel_type == "private")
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
            valid_messages = []

            async for message in self.client.iter_messages(channel, reverse=True):
                if not self.is_downloading:
                    break

                if not message.media or not message.date:
                    continue

                msg_date = message.date.replace(tzinfo=None)
                if self.start_datetime <= msg_date <= self.end_datetime:
                    media_type = self.detect_media_type(message.media)
                    if media_type and self.filters[media_type].get():
                        valid_messages.append((message, media_type))
                        total_in_period += 1

            if total_in_period == 0:
                self.log("⚠️ В указанном периоде не найдено подходящих медиафайлов", "warning")
                self.root.after(0, self.reset_ui_state)
                return

            self.total_to_download = total_in_period
            self.log(f"📊 Найдено {total_in_period} медиафайлов для обработки", "info")

            # Обновляем прогресс бар
            self.root.after(0, lambda: self.progress.config(maximum=total_in_period))

            # Скачивание
            downloaded = 0
            skipped = 0
            self.processed_count = 0

            for i, (message, media_type) in enumerate(valid_messages):
                if not self.is_downloading:
                    break

                # Проверяем паузу
                await self.pause_event.wait()
                if self.is_paused:
                    while self.is_paused and self.is_downloading:
                        await asyncio.sleep(0.5)
                        await self.pause_event.wait()

                if not self.is_downloading:
                    break

                try:
                    filename = self.get_filename(message, media_type)
                    folder = folders[media_type]
                    filepath = os.path.join(self.download_path, folder, filename)

                    if os.path.exists(filepath):
                        self.log(f"⏭️ Пропущен: {filename} (уже существует)", "info")
                        skipped += 1
                        self.processed_count += 1
                        self.update_progress()
                        continue

                    self.root.after(0, lambda f=filename, p=self.processed_count:
                                  self.status_var.set(f"⬇️ Скачивание {p+1}/{total_in_period}: {f}"))

                    # Скачиваем файл
                    await self.client.download_media(message.media, file=filepath)
                    downloaded += 1
                    self.processed_count += 1
                    self.update_progress()
                    self.log(f"✅ {folder}/{filename} ({downloaded}/{total_in_period})", "success")

                    # Небольшая задержка между загрузками
                    await asyncio.sleep(0.5)

                except Exception as e:
                    error_msg = str(e)
                    self.log(f"⚠️ Ошибка загрузки: {error_msg[:80]}", "error")
                    await asyncio.sleep(1)

            # Итоги
            self.log(f"\n{'='*70}", "info")
            self.log(f"✅ СКАЧИВАНИЕ ЗАВЕРШЕНО", "success")
            self.log(f"   Скачано: {downloaded} файлов", "info")
            self.log(f"   Пропущено: {skipped} (уже существуют/ошибки)", "info")
            self.log(f"   Период: {self.start_date.strftime('%d.%m.%Y')} - {self.end_date.strftime('%d.%m.%Y')}", "info")
            self.log(f"📁 Файлы сохранены в: {self.download_path}", "info")
            self.log(f"{'='*70}\n", "info")

        except ChannelPrivateError:
            self.log("❌ Не удалось получить доступ к каналу. Возможно:", "error")
            self.log("   • Канал является приватным и у вас нет доступа", "error")
            self.log("   • Вы не являетесь участником канала", "error")
            self.log("   • Для приватных каналов используйте их ID или пригласительную ссылку", "error")
        except ChatAdminRequiredError:
            self.log("❌ Требуются права администратора для доступа к этому каналу", "error")
        except Exception as e:
            self.log(f"❌ Ошибка: {str(e)}", "error")
            self.log(f"Трассировка: {tb.format_exc()[:300]}", "error")
        finally:
            self.is_downloading = False
            self.is_paused = False
            self.root.after(0, self.reset_ui_state)

    def update_progress(self):
        """Обновление прогресс бара и процента"""
        if self.total_to_download > 0:
            progress_percent = (self.processed_count / self.total_to_download) * 100
            self.progress['value'] = self.processed_count
            self.progress_var.set(f"{int(progress_percent)}%")
        else:
            self.progress_var.set("0%")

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
        # Устанавливаем флаги для остановки
        self.is_downloading = False
        self.is_paused = False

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