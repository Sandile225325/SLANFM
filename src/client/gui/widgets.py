import math
import sys
from tkinter import ttk

import customtkinter as ctk
from customtkinter.windows.widgets.appearance_mode import AppearanceModeTracker
from PIL import Image, ImageDraw

from client.config import DEFAULT_CONFIG
from client.paths import asset_path


class SectionFrame(ctk.CTkFrame):
    def __init__(self, parent, title, **kwargs):
        super().__init__(parent, **kwargs)
        ctk.CTkLabel(self, text=title, anchor="w").pack(fill="x", padx=12, pady=(8, 0))
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="both", expand=True, padx=10, pady=(4, 10))


def theme_value(*path):
    value = ctk.ThemeManager.theme
    for key in path:
        value = value[key]
    return value


def _theme_color(*path):
    color = theme_value(*path)
    mode = 0 if ctk.get_appearance_mode() == "Light" else 1
    return color[mode] if isinstance(color, (list, tuple)) else color


def _hex_rgb(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(channel >> 8 for channel in rgb))


def _shift_color(color, factor):
    channels = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, round(c * factor))) for c in channels))


def apply_accent_colors(config):
    ctk.set_default_color_theme("blue")
    interface = config.get("interface_config")
    defaults = DEFAULT_CONFIG["interface_config"]
    for index, mode in enumerate(("light", "dark")):
        key = f"accent_color_{mode}"
        accent = interface[key]
        default = defaults[key]
        if accent == default:
            continue
        shades = {
            default: accent,
            theme_value("CTkButton", "hover_color")[index]: _shift_color(accent, 0.8),
            theme_value("CTkOptionMenu", "button_hover_color")[index]: _shift_color(accent, 0.6),
        }
        # Меняем акцентные оттенки палитры CTk, сохраняя системное оформление кнопок.
        for widget_theme in ctk.ThemeManager.theme.values():
            for colors in widget_theme.values():
                if isinstance(colors, list):
                    colors[index] = shades.get(colors[index], colors[index])


def apply_dark_titlebar(window):
    """Включает тёмный или светлый заголовок окна Windows по текущей теме CTk.

    Нужно вызывать после transient()/iconbitmap(): они пересоздают стиль окна и сбрасывают атрибут.
    """
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes
        from ctypes import wintypes

        user32, dwmapi = ctypes.windll.user32, ctypes.windll.dwmapi
        user32.GetParent.restype = wintypes.HWND
        user32.GetParent.argtypes = [wintypes.HWND]
        hwnd = user32.GetParent(window.winfo_id()) or window.winfo_id()
        value = ctypes.c_int(1 if ctk.get_appearance_mode() == "Dark" else 0)
        for attribute in (20, 19):
            if dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
        # перерисовка рамки: SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0010 | 0x0020)
    except Exception:
        pass


ICON_REAPPLY_DELAY_MS = 250


def apply_window_icon(window, reapply_after=ICON_REAPPLY_DELAY_MS):
    """Ставит на окно иконку приложения, а не стандартную иконку CustomTkinter.

    CTkToplevel через 200 мс после создания подменяет иконку своей,
    поэтому по умолчанию она выставляется повторно после этого момента.
    """
    def apply():
        try:
            window.iconbitmap(asset_path("icon.ico"))
        except Exception:
            pass
        apply_dark_titlebar(window)

    apply()
    if reapply_after:
        try:
            window.after(reapply_after, apply)
        except Exception:
            pass


def system_color(widget, name, fallback):
    try:
        return _hex_rgb(widget.winfo_rgb(name))
    except Exception:
        return fallback


DARK_BUTTON_FACE = "#3a3a3a"
DARK_BUTTON_TEXT = "#ffffff"
DARK_BUTTON_HOVER = "#4a4a4a"
DARK_BUTTON_BORDER = "#5c5c5c"
DARK_HEADER_ACTIVE = "#4a4a4a"


def _light_button_colors(root):
    """Цвета кнопок светлой темы, как у стандартных кнопок tkinter/ttk."""
    face = system_color(root, "SystemButtonFace", "#f0f0f0")
    text = system_color(root, "SystemButtonText", "#000000")

    brightness = sum(int(face[i:i + 2], 16) for i in (1, 3, 5)) / (3 * 255)
    if brightness < 0.5:
        hover = _shift_color(face, 1.3)
        border = _shift_color(face, 1.7)
    else:
        hover = _shift_color(face, 0.92)
        border = _shift_color(face, 0.7)
    return face, text, hover, border


def system_button_style(root):
    """Цвета кнопок в виде пар (светлая, тёмная): CTk переключает их сам при смене темы."""
    face, text, hover, border = _light_button_colors(root)
    return {
        "fg_color": (face, DARK_BUTTON_FACE),
        "hover_color": (hover, DARK_BUTTON_HOVER),
        "text_color": (text, DARK_BUTTON_TEXT),
        "border_width": 1,
        "border_color": (border, DARK_BUTTON_BORDER),
    }


def _gear_image(color, size=96, teeth=8):
    scale = 4
    px = size * scale
    center = px / 2
    root_radius, tip_radius, hole_radius = px * 0.34, px * 0.47, px * 0.14
    step = 2 * math.pi / teeth

    def point(radius, angle):
        return center + radius * math.cos(angle), center + radius * math.sin(angle)

    outline = []
    for i in range(teeth):
        mid = i * step
        outline += [point(root_radius, mid - step * 0.27), point(tip_radius, mid - step * 0.15),
                    point(tip_radius, mid + step * 0.15), point(root_radius, mid + step * 0.27)]
        for k in range(1, 4):
            outline.append(point(root_radius, mid + step * (0.27 + 0.46 * k / 4)))

    mask = Image.new("L", (px, px), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon(outline, fill=255)
    draw.ellipse((center - hole_radius, center - hole_radius,
                  center + hole_radius, center + hole_radius), fill=0)
    mask = mask.resize((size, size), Image.LANCZOS)

    image = Image.new("RGBA", (size, size), color)
    image.putalpha(mask)
    return image


def gear_icon(root, size=16):
    """Значок шестерёнки, цвет которого совпадает с текстом кнопок в обеих темах."""
    light_text, dark_text = system_button_style(root)["text_color"]
    return ctk.CTkImage(light_image=_gear_image(light_text), dark_image=_gear_image(dark_text),
                        size=(size, size))


class SystemInputDialog(ctk.CTkInputDialog):
    """CTkInputDialog с кнопками, оформленными как в основном окне."""

    def __init__(self, master, **kwargs):
        style = system_button_style(master)
        self._master_window = master
        self._button_border_color = style["border_color"]
        self._button_border_width = style["border_width"]
        super().__init__(
            button_fg_color=style["fg_color"],
            button_hover_color=style["hover_color"],
            button_text_color=style["text_color"],
            **kwargs,
        )
        apply_window_icon(self)

    def _create_widgets(self):
        super()._create_widgets()
        for button in (self._ok_button, self._cancel_button):
            button.configure(border_width=self._button_border_width,
                             border_color=self._button_border_color)
        self._ok_button.configure(text="ОК")
        self._cancel_button.configure(text="Отмена")
        self._center_on_master()

    def _center_on_master(self):
        self.update_idletasks()
        width = self.winfo_width()
        height = self.winfo_height()
        master = self._master_window
        if master is not None and master.winfo_viewable():
            x = master.winfo_rootx() + (master.winfo_width() - width) // 2
            y = master.winfo_rooty() + (master.winfo_height() - height) // 2
        else:
            x = (self.winfo_screenwidth() - width) // 2
            y = (self.winfo_screenheight() - height) // 2
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")


def apply_treeview_style(widget, style_name="SLANFM.Treeview"):
    bg = _theme_color("CTkFrame", "fg_color")
    fg = _theme_color("CTkLabel", "text_color")
    mode = ctk.get_appearance_mode().lower()
    accent = _theme_color("CTkButton", "fg_color")
    default = DEFAULT_CONFIG["interface_config"][f"accent_color_{mode}"]
    selected = _theme_color("CTkButton", "hover_color") if accent == default else accent

    if mode == "light":
        header_bg = system_color(widget, "SystemButtonFace", _theme_color("CTkFrame", "fg_color"))
        header_fg = system_color(widget, "SystemButtonText", fg)
        brightness = sum(int(header_bg[i:i + 2], 16) for i in (1, 3, 5)) / (3 * 255)
        header_active = _shift_color(header_bg, 0.92 if brightness >= 0.5 else 1.3)
        selected_fg = header_fg
    else:
        header_bg = DARK_BUTTON_FACE
        header_fg = DARK_BUTTON_TEXT
        header_active = DARK_HEADER_ACTIVE
        selected_fg = DARK_BUTTON_TEXT

    style = ttk.Style()
    style.theme_use("default")
    style.configure(style_name, background=bg, fieldbackground=bg, foreground=fg,
                    borderwidth=0, rowheight=26)
    style.map(style_name, background=[("selected", selected)], foreground=[("selected", selected_fg)])
    style.configure(f"{style_name}.Heading", background=header_bg, foreground=header_fg,
                    relief="flat", borderwidth=0)
    style.map(f"{style_name}.Heading", background=[("active", header_active)])
    return style_name


def bind_treeview_theme(widget, style_name="SLANFM.Treeview"):
    """Пересобирает стиль таблицы при смене темы ОС (ttk сам её не отслеживает)."""
    AppearanceModeTracker.add(lambda mode: apply_treeview_style(widget, style_name), widget)


_CLIPBOARD_KEYCODES = {65: "<<SelectAll>>", 67: "<<Copy>>", 86: "<<Paste>>", 88: "<<Cut>>"}


def _clipboard_shortcut(event):
    """Ctrl+C/V/X/A по коду клавиши, чтобы горячие клавиши работали в любой раскладке."""
    virtual = _CLIPBOARD_KEYCODES.get(event.keycode)
    if virtual is None:
        return None
    event.widget.event_generate(virtual)
    return "break"


def enable_clipboard(entry):
    entry.bind("<Control-KeyPress>", _clipboard_shortcut)
