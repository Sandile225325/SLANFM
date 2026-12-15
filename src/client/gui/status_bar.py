import tkinter as tk
import customtkinter as ctk


class StatusBar:
    def __init__(self, root, config):
        self.connection_value = "Не подключено"
        self.rtt_value = None
        self.rtt_hidden = False

        self.var = tk.StringVar()
        self.label = ctk.CTkLabel(
            root, textvariable=self.var, anchor="w",
            fg_color=("gray85", "gray20"), corner_radius=0, padx=10,
        )
        self._packed = False
        self.apply_config(config)

    def apply_config(self, config):
        cfg = config.get("status_bar_config")
        self.show_connection = bool(cfg.get("show_connection", True))
        self.show_rtt = bool(cfg.get("show_rtt", True))
        self.enabled = bool(cfg.get("status_bar", True)) and (self.show_connection or self.show_rtt)

        if self.enabled and not self._packed:
            self.label.pack(side="bottom", fill="x")
            self._packed = True
        elif not self.enabled and self._packed:
            self.label.pack_forget()
            self._packed = False
        self.render()

    def set_connection(self, value):
        self.connection_value = value
        self.render()

    def set_rtt(self, value):
        if self.rtt_hidden and value is not None:
            return
        self.rtt_value = value
        self.render()

    def hide_rtt(self, hidden):
        self.rtt_hidden = hidden
        self.render()

    def render(self):
        parts = []
        if self.show_connection and self.connection_value:
            parts.append(str(self.connection_value))
        if self.show_rtt and self.rtt_value and not self.rtt_hidden:
            parts.append(f"Пинг: {self.rtt_value}")
        self.var.set("; ".join(parts))
