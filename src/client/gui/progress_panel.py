import queue
import tkinter as tk
from tkinter import messagebox

import customtkinter as ctk

from client.gui.widgets import theme_value


class ProgressPanel:
    POLL_INTERVAL_MS = 100

    def __init__(self, root, config):
        self.root = root
        self._messages = queue.Queue()
        self._answers = queue.Queue()

        self._percent = 0.0
        self.status = tk.StringVar(value="Не подключено")

        frame = ctk.CTkFrame(root, fg_color="transparent")
        frame.pack(fill="x", padx=10, pady=1)
        self._track_color = theme_value("CTkProgressBar", "fg_color")
        self.bar = ctk.CTkProgressBar(frame, mode="determinate")
        self.bar.pack(fill="x", pady=5)
        self.apply_config(config)

        self._poll()

    def apply_config(self, config):
        interface = config.get("interface_config")
        self._fill_color = (interface["progress_color_light"], interface["progress_color_dark"])
        self.bar.configure(height=interface["progress_height"])
        self.set_percent(self._percent)

    def post(self, status=None, percent=None):
        message = {}
        if status is not None:
            message["status"] = status
        if percent is not None:
            message["percent"] = percent
        self._messages.put(message)

    def ask_yes_no(self, title, text):
        self._messages.put({"ask": (title, text)})
        return self._answers.get() == "yes"

    def reset(self, immediate=False):
        if immediate:
            self._set_ready()
        else:
            self.root.after(500, self._delayed_reset)

    def is_idle(self):
        return self._percent == 0

    def set_status(self, text):
        self.status.set(text)

    def set_percent(self, value):
        self._percent = value
        self._apply_percent(max(0.0, min(1.0, value / 100)))

    def _apply_percent(self, ratio):
        # У CTkProgressBar при нуле остаётся закруглённый «хвост» в начале полосы —
        # на нуле красим его в цвет фона, чтобы полоса была полностью пустой.
        self.bar.configure(progress_color=self._track_color if ratio <= 0 else self._fill_color)
        self.bar.set(ratio)

    def _set_ready(self):
        self.set_percent(0)
        self.status.set("Готово")

    def _delayed_reset(self):
        if self.is_idle():
            self._set_ready()

    def _poll(self):
        try:
            while True:
                message = self._messages.get_nowait()
                if "percent" in message:
                    self.set_percent(message["percent"])
                if "status" in message:
                    self.status.set(message["status"])
                if "ask" in message:
                    answer = messagebox.askyesno(*message["ask"])
                    self._answers.put("yes" if answer else "no")
        except queue.Empty:
            pass
        self.root.after(self.POLL_INTERVAL_MS, self._poll)
