import tkinter as tk

import customtkinter as ctk

from client.gui.widgets import SectionFrame, enable_clipboard, system_button_style


class ConnectPanel:
    def __init__(self, root, config, on_connect, on_disconnect):
        self.root = root

        section = SectionFrame(root, "Подключение к серверу")
        section.pack(fill="x", padx=10, pady=5)
        frame = section.body

        ctk.CTkLabel(frame, text="IP сервера:").grid(row=0, column=0, padx=5)
        self.entry = ctk.CTkEntry(frame, width=180)
        self.entry.grid(row=0, column=1, padx=5)
        self.restore_saved_address(config)

        self.connect_button = ctk.CTkButton(frame, text="Подключиться", command=on_connect,
                                            **system_button_style(frame))
        self.connect_button.grid(row=0, column=2, padx=5)

        self.disconnect_button = ctk.CTkButton(frame, text="Отключиться", command=on_disconnect,
                                               **system_button_style(frame))
        self.disconnect_button.grid(row=0, column=3, padx=5)

        enable_clipboard(self.entry)
        self.entry.bind("<Return>", lambda event: on_connect())
        self.entry.bind("<KP_Enter>", lambda event: on_connect())

    @property
    def buttons(self):
        return [self.connect_button, self.disconnect_button]

    def get_address(self):
        return self.entry.get().strip()

    def restore_saved_address(self, config):
        saved = config.get("input_save_config")
        ip = saved.get("ip", "")
        port = saved.get("port", "")
        self.entry.delete(0, tk.END)
        if not ip:
            return
        if port in (None, ""):
            text = ip
        elif ":" in ip:
            text = f"[{ip}]:{port}"
        else:
            text = f"{ip}:{port}"
        self.entry.insert(0, text)
