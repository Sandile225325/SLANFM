import os
import tkinter as tk
from dataclasses import dataclass
from tkinter import filedialog, messagebox

import customtkinter as ctk
from customtkinter.windows.widgets.appearance_mode import AppearanceModeTracker

from client.config import DEFAULT_CONFIG, FIELDS, THEME_CHOICES, ConfigError
from client.gui.widgets import (apply_dark_titlebar, apply_window_icon, enable_clipboard as _enable_clipboard,
                                system_button_style, theme_value)

WINDOW_SIZE = "680x470"
WINDOW_MIN_SIZE = (560, 400)
HINT_WRAP = 300

HINT_COLOR = ("gray35", "gray65")
ERROR_COLOR = ("#b3261e", "#ff8a80")
WHITE = ("#ffffff", "#ffffff")

SECTION_TITLES = {
    "connect_config": "Подключение",
    "values_config": "Допустимые значения",
    "input_save_config": "Сохранённый ввод",
    "authentication_config": "Аутентификация",
    "paths_config": "Пути",
    "status_bar_config": "Строка состояния",
    "ping_config": "Пинг",
    "theme_config": "Тема",
    "interface_config": "Интерфейс",
}

THEME_LABELS = {"system": "Системная", "light": "Светлая", "dark": "Тёмная"}


@dataclass(frozen=True)
class Setting:
    path: str
    title: str
    hint: str
    kind: str
    options: tuple = ()

    @property
    def section(self):
        return self.path.split(".", 1)[0]


SETTINGS = (
    Setting("connect_config.default_port", "Порт по умолчанию",
            "Используется, если в поле подключения указан только IP. От 1 до 65535", "text"),
    Setting("connect_config.non-tls_timeout", "Таймаут без TLS, с",
            "Таймаут подключения к серверу без шифрования", "text"),
    Setting("connect_config.tls_timeout", "Таймаут с TLS, с",
            "Таймаут подключения к серверу с шифрованием", "text"),
    Setting("values_config.chunk_size_range", "Размер чанка, байт",
            "Допустимый диапазон. Если сервер предложит значение вне диапазона, клиент не подключится", "range"),
    Setting("values_config.timeout_range", "Таймаут сервера, с",
            "Допустимый диапазон. Если сервер предложит значение вне диапазона, клиент не подключится", "range"),
    Setting("input_save_config.ip", "Последний IP-адрес",
            "Подставляется в поле подключения при запуске", "text"),
    Setting("input_save_config.port", "Последний порт",
            "Может быть пустым — тогда используется порт по умолчанию", "text"),
    Setting("authentication_config.token", "Токен",
            "Оставьте пустым, чтобы вводить пароль при каждом подключении", "secret"),
    Setting("paths_config.download_dir", "Папка для скачивания",
            "Абсолютный путь или путь относительно папки программы", "path"),
    Setting("status_bar_config.status_bar", "Строка состояния",
            "Показывать строку состояния внизу окна", "bool"),
    Setting("status_bar_config.show_connection", "Статус подключения",
            "Показывать статус подключения в строке состояния", "bool"),
    Setting("status_bar_config.show_rtt", "Ping (RTT)",
            "Показывать время отклика в строке состояния", "bool"),
    Setting("ping_config.ping_enabled", "Периодический пинг",
            "Работает только при включённом показе ping в строке состояния", "bool"),
    Setting("ping_config.ping_interval", "Интервал пинга, с",
            "Интервал между запросами, не меньше 1 секунды", "text"),
    Setting("theme_config.theme", "Тема оформления",
            "Системная следует настройкам системы", "choice",
            tuple((value, THEME_LABELS[value]) for value in THEME_CHOICES)),
    Setting("interface_config.progress_height", "Высота полосы прогресса",
            "В пикселях", "text"),
    Setting("interface_config.progress_color_light", "Прогресс: светлая тема",
            "Цвет заполнения (#RRGGBB)", "text"),
    Setting("interface_config.progress_color_dark", "Прогресс: тёмная тема",
            "Цвет заполнения (#RRGGBB)", "text"),
    Setting("interface_config.accent_color_light", "Выделение: светлая тема",
            "Акцентный цвет (#RRGGBB)", "text"),
    Setting("interface_config.accent_color_dark", "Выделение: тёмная тема",
            "Акцентный цвет (#RRGGBB)", "text"),
)

def _field_default(path):
    section, key = path.split(".", 1)
    return DEFAULT_CONFIG[section][key]


class SectionBar(ctk.CTkFrame):
    """Горизонтальная прокручиваемая панель выбора раздела."""

    SCROLL_STEP = 40

    def __init__(self, master, titles, on_select):
        super().__init__(master, fg_color="transparent")
        self._on_select = on_select
        self._buttons = {}
        self._active = None

        self._bg = theme_value("CTkToplevel", "fg_color")
        self._canvas = tk.Canvas(self, highlightthickness=0, bd=0, xscrollincrement=1)
        self._scrollbar = ctk.CTkScrollbar(self, orientation="horizontal", height=12,
                                           command=self._canvas.xview)
        self._canvas.configure(xscrollcommand=self._scrollbar.set)
        self._inner = ctk.CTkFrame(self._canvas, fg_color=self._bg, corner_radius=0)
        self._window = self._canvas.create_window(0, 0, window=self._inner, anchor="nw")

        self._canvas.pack(fill="x")
        self._scrollbar.pack(fill="x", pady=(2, 0))

        for key, title in titles.items():
            button = ctk.CTkButton(self._inner, text=title, width=60, height=30,
                                   command=lambda k=key: self._on_select(k),
                                   **system_button_style(self._inner))
            button.pack(side="left", padx=(0, 6), pady=2)
            self._buttons[key] = button

        self._inner.bind("<Configure>", self._on_inner_configure)
        self._bind_wheel(self._canvas)
        self._bind_wheel(self._inner)
        for button in self._buttons.values():
            self._bind_wheel(button)

        self._tracker_callback = self._apply_background
        AppearanceModeTracker.add(self._tracker_callback)
        self._apply_background()

    def destroy(self):
        AppearanceModeTracker.remove(self._tracker_callback)
        super().destroy()

    def _apply_background(self, mode=None):
        try:
            index = 0 if ctk.get_appearance_mode() == "Light" else 1
            self._canvas.configure(bg=self._bg[index])
        except tk.TclError:
            pass

    def _on_inner_configure(self, event=None):
        self._canvas.configure(scrollregion=self._canvas.bbox("all"),
                               height=self._inner.winfo_reqheight())

    def _bind_wheel(self, widget):
        widget.bind("<MouseWheel>", self._on_wheel, add="+")

    def _on_wheel(self, event):
        if self._canvas.xview() == (0.0, 1.0):
            return
        self._canvas.xview_scroll(-self.SCROLL_STEP if event.delta > 0 else self.SCROLL_STEP, "units")

    def select(self, key):
        accent = tuple(theme_value("CTkButton", "fg_color"))
        accent_hover = tuple(theme_value("CTkButton", "hover_color"))
        for name, button in self._buttons.items():
            if name == key:
                button.configure(fg_color=accent, hover_color=accent_hover,
                                 text_color=WHITE, border_color=accent)
            else:
                button.configure(**system_button_style(self._inner))
        self._active = key
        self.after_idle(lambda: self._see(self._buttons[key]))

    def _see(self, button):
        try:
            total = self._inner.winfo_reqwidth()
            view = self._canvas.winfo_width()
            if total <= view:
                return
            left = button.winfo_x()
            right = left + button.winfo_width()
            first = self._canvas.xview()[0] * total
            if left < first:
                self._canvas.xview_moveto(max(0.0, (left - 6) / total))
            elif right > first + view:
                self._canvas.xview_moveto(min(1.0, (right + 6 - view) / total))
        except tk.TclError:
            pass


class _Control:
    """Элемент ввода одного параметра: get() возвращает «сырое» значение, проверяется config.FIELDS."""

    def __init__(self, parent):
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")

    def get(self):
        raise NotImplementedError

    def set(self, value):
        raise NotImplementedError

    def bind_submit(self, callback):
        pass


def _text_of(value):
    return "" if value is None else str(value)


class EntryControl(_Control):
    def __init__(self, parent, secret=False, width=200):
        super().__init__(parent)
        self.entry = ctk.CTkEntry(self.frame, width=width, show="•" if secret else "")
        self.entry.pack(side="left")
        _enable_clipboard(self.entry)
        if secret:
            self._reveal = tk.BooleanVar(value=False)
            ctk.CTkCheckBox(self.frame, text="Показать", variable=self._reveal, width=20,
                            checkbox_width=18, checkbox_height=18,
                            command=self._toggle_secret).pack(side="left", padx=(10, 0))

    def _toggle_secret(self):
        self.entry.configure(show="" if self._reveal.get() else "•")

    def get(self):
        return self.entry.get()

    def set(self, value):
        self.entry.delete(0, tk.END)
        self.entry.insert(0, _text_of(value))

    def bind_submit(self, callback):
        self.entry.bind("<Return>", lambda event: callback())
        self.entry.bind("<KP_Enter>", lambda event: callback())


class PathControl(EntryControl):
    def __init__(self, parent, window):
        super().__init__(parent, width=240)
        self._window = window
        ctk.CTkButton(self.frame, text="Обзор…", width=70, command=self._browse,
                      **system_button_style(self.frame)).pack(side="left", padx=(8, 0))

    def _browse(self):
        current = self.entry.get().strip()
        try:
            initial = str(self._window.resolve_dir(current)) if current else None
        except (OSError, ValueError):
            initial = None
        chosen = filedialog.askdirectory(parent=self._window, initialdir=initial,
                                         title="Папка для скачивания", mustexist=False)
        if chosen:
            self.set(os.path.normpath(chosen))


class BoolControl(_Control):
    def __init__(self, parent):
        super().__init__(parent)
        self._var = tk.BooleanVar(value=False)
        self.switch = ctk.CTkSwitch(self.frame, text="", variable=self._var, width=46)
        self.switch.pack(side="left")

    def get(self):
        return bool(self._var.get())

    def set(self, value):
        self._var.set(bool(value))


class ChoiceControl(_Control):
    def __init__(self, parent, options):
        super().__init__(parent)
        self._by_label = {label: value for value, label in options}
        self._by_value = {value: label for value, label in options}
        self._var = tk.StringVar()
        style = system_button_style(self.frame)
        self.menu = ctk.CTkOptionMenu(
            self.frame, values=[label for _, label in options], variable=self._var, width=200,
            fg_color=style["fg_color"], button_color=style["border_color"],
            button_hover_color=style["hover_color"], text_color=style["text_color"],
            dropdown_fg_color=style["fg_color"], dropdown_hover_color=style["hover_color"],
            dropdown_text_color=style["text_color"],
        )
        self.menu.pack(side="left")

    def get(self):
        return self._by_label.get(self._var.get(), "")

    def set(self, value):
        self._var.set(self._by_value.get(value, next(iter(self._by_label))))


class RangeControl(_Control):
    def __init__(self, parent):
        super().__init__(parent)
        self.low = ctk.CTkEntry(self.frame, width=90)
        self.high = ctk.CTkEntry(self.frame, width=90)
        ctk.CTkLabel(self.frame, text="от").pack(side="left", padx=(0, 4))
        self.low.pack(side="left")
        ctk.CTkLabel(self.frame, text="до").pack(side="left", padx=(10, 4))
        self.high.pack(side="left")
        _enable_clipboard(self.low)
        _enable_clipboard(self.high)

    def get(self):
        return [self.low.get(), self.high.get()]

    def set(self, value):
        low, high = value if isinstance(value, (list, tuple)) and len(value) == 2 else ("", "")
        for entry, item in ((self.low, low), (self.high, high)):
            entry.delete(0, tk.END)
            entry.insert(0, _text_of(item))

    def bind_submit(self, callback):
        for entry in (self.low, self.high):
            entry.bind("<Return>", lambda event: callback())
            entry.bind("<KP_Enter>", lambda event: callback())


class SettingRow:
    def __init__(self, parent, window, setting):
        self.setting = setting
        self.frame = ctk.CTkFrame(parent, fg_color="transparent")
        self.frame.grid_columnconfigure(0, weight=1)

        text = ctk.CTkFrame(self.frame, fg_color="transparent")
        text.grid(row=0, column=0, sticky="w", padx=(0, 12))
        ctk.CTkLabel(text, text=setting.title, anchor="w", justify="left").pack(anchor="w")
        ctk.CTkLabel(text, text=setting.hint, anchor="w", justify="left", wraplength=HINT_WRAP,
                     text_color=HINT_COLOR, font=ctk.CTkFont(size=11)).pack(anchor="w")

        self.control = self._make_control(window)
        self.control.frame.grid(row=0, column=1, sticky="e")
        self.control.bind_submit(window.save)

        self.error = ctk.CTkLabel(self.frame, text="", anchor="e", justify="right",
                                  text_color=ERROR_COLOR, wraplength=2 * HINT_WRAP)
        self.error.grid(row=1, column=0, columnspan=2, sticky="e")
        self.error.grid_remove()

    def _make_control(self, window):
        kind = self.setting.kind
        if kind == "bool":
            return BoolControl(self.frame)
        if kind == "choice":
            return ChoiceControl(self.frame, self.setting.options)
        if kind == "range":
            return RangeControl(self.frame)
        if kind == "secret":
            return EntryControl(self.frame, secret=True)
        if kind == "path":
            return PathControl(self.frame, window)
        return EntryControl(self.frame)

    def show_error(self, message):
        if message:
            self.error.configure(text=message)
            self.error.grid()
        else:
            self.error.grid_remove()


class SettingsWindow(ctk.CTkToplevel):
    def __init__(self, master, config, on_saved, is_busy=lambda: False):
        super().__init__(master)
        self.config = config
        self._on_saved = on_saved
        self._is_busy = is_busy
        self._rows = {}
        self._frames = {}
        self._current = None

        self.title("Настройки")
        self.geometry(self._centered_geometry(master))
        self.minsize(*WINDOW_MIN_SIZE)
        self.transient(master)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._bar = SectionBar(self, SECTION_TITLES, self.select_section)
        self._bar.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 6))

        self._content = ctk.CTkFrame(self)
        self._content.grid(row=1, column=0, sticky="nsew", padx=14, pady=6)
        self._build_sections()

        self._build_buttons()
        self.load_values()
        self.select_section(next(iter(SECTION_TITLES)))

        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.bind("<Escape>", lambda event: self.destroy())
        self.after(150, self._present, master)
        apply_window_icon(self)

    def _build_sections(self):
        for key in SECTION_TITLES:
            if key == "interface_config":
                frame = ctk.CTkScrollableFrame(self._content, fg_color=self._content.cget("fg_color"))
            else:
                frame = ctk.CTkFrame(self._content, fg_color="transparent")
            frame.grid_columnconfigure(0, weight=1)
            self._frames[key] = frame

        counts = {}
        for setting in SETTINGS:
            frame = self._frames[setting.section]
            row = SettingRow(frame, self, setting)
            index = counts.get(setting.section, 0)
            counts[setting.section] = index + 1
            row.frame.grid(row=index, column=0, sticky="ew", padx=14, pady=(12 if index == 0 else 6, 0))
            self._rows[setting.path] = row

    def _build_buttons(self):
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.grid(row=2, column=0, sticky="ew", padx=14, pady=(6, 12))
        style = system_button_style(bar)

        ctk.CTkButton(bar, text="По умолчанию", command=self.reset_section, **style).pack(side="left")
        ctk.CTkButton(bar, text="Сохранить", command=self.save, **style).pack(side="right")
        ctk.CTkButton(bar, text="Отмена", command=self.destroy, **style).pack(side="right", padx=(0, 8))

    def _centered_geometry(self, master):
        width, height = (int(part) for part in WINDOW_SIZE.split("x"))
        try:
            scale = self._get_window_scaling()
            real_width, real_height = round(width * scale), round(height * scale)
            screen_width, screen_height = self.winfo_screenwidth(), self.winfo_screenheight()
            if master.winfo_viewable():
                # geometry() задаёт положение внешней рамки, а центрируется клиентская область
                frame_x = max(0, master.winfo_rootx() - master.winfo_x())
                frame_y = max(0, master.winfo_rooty() - master.winfo_y())
                center_x = master.winfo_rootx() + master.winfo_width() // 2
                center_y = master.winfo_rooty() + master.winfo_height() // 2
            else:
                frame_x = frame_y = 0
                center_x, center_y = screen_width // 2, screen_height // 2
            x = center_x - real_width // 2 - frame_x
            y = center_y - real_height // 2 - frame_y
            x = max(0, min(x, screen_width - real_width - 2 * frame_x))
            y = max(0, min(y, screen_height - real_height - frame_x - frame_y))
            return f"{width}x{height}+{x}+{y}"
        except tk.TclError:
            return WINDOW_SIZE

    def _present(self, master):
        try:
            apply_dark_titlebar(self)
            self.lift()
            self.focus_force()
            self.grab_set()
        except tk.TclError:
            pass

    def resolve_dir(self, value):
        return self.config.resolve_download_dir(value)

    def load_values(self):
        for path, row in self._rows.items():
            section, key = path.split(".", 1)
            row.control.set(self.config.get(section, key, _field_default(path)))
            row.show_error(None)

    def select_section(self, key):
        if self._current is not None:
            self._frames[self._current].pack_forget()
        self._frames[key].pack(fill="both", expand=True)
        self._current = key
        self._bar.select(key)

    def reset_section(self):
        for path, row in self._rows.items():
            if row.setting.section == self._current:
                row.control.set(_field_default(path))
                row.show_error(None)

    def _current_value(self, path):
        section, key = path.split(".", 1)
        return self.config.get(section, key, _field_default(path))

    def _collect(self):
        changes, errors = {}, {}
        for path, row in self._rows.items():
            row.show_error(None)
            try:
                value = FIELDS[path].coerce(row.control.get())
            except ValueError as e:
                errors[path] = str(e)
                continue
            if value != self._current_value(path) or path in self.config.invalid:
                changes[path] = value

        if "paths_config.download_dir" in changes:
            problem = self._check_download_dir(changes["paths_config.download_dir"])
            if problem:
                errors["paths_config.download_dir"] = problem
        return changes, errors

    def _check_download_dir(self, value):
        if self._is_busy():
            return "Нельзя менять папку во время передачи файла"
        try:
            path = self.config.resolve_download_dir(value)
            if path.exists() and not path.is_dir():
                return "Указанный путь не является папкой"
            path.mkdir(parents=True, exist_ok=True)
        except (OSError, ValueError) as e:
            return f"Не удалось использовать папку: {e}"
        return None

    def _show_errors(self, errors):
        for path, message in errors.items():
            self._rows[path].show_error(message)
        first = next(path for path in self._rows if path in errors)
        self.select_section(self._rows[first].setting.section)

    def save(self):
        changes, errors = self._collect()
        if errors:
            self._show_errors(errors)
            return
        if not changes:
            self.destroy()
            return

        try:
            self.config.save_values(changes)
        except ConfigError as e:
            if e.path in self._rows:
                self._show_errors({e.path: e.message})
            else:
                messagebox.showerror("Ошибка", str(e), parent=self)
            return
        except OSError as e:
            messagebox.showerror("Ошибка", f"Не удалось сохранить настройки:\n{e}", parent=self)
            return

        self.destroy()
        self._on_saved(set(changes))
