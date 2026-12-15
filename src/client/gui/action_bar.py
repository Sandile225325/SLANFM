import customtkinter as ctk

from client.gui.widgets import gear_icon, system_button_style


class ActionBar:
    def __init__(self, root, on_refresh, on_upload, on_download, on_delete, on_about, on_settings):
        frame = ctk.CTkFrame(root, fg_color="transparent")
        frame.pack(fill="x", padx=10, pady=5)

        self.refresh_button = self._button(frame, "Обновить список", on_refresh)
        self.upload_button = self._button(frame, "Загрузить на сервер", on_upload)
        self.download_button = self._button(frame, "Скачать с сервера", on_download)
        self.delete_button = self._button(frame, "Удалить с сервера", on_delete)

        self.settings_button = ctk.CTkButton(frame, text="", image=gear_icon(frame), width=32,
                                             command=on_settings, **system_button_style(frame))
        self.settings_button.pack(side="right", padx=5)

        self.about_button = ctk.CTkButton(frame, text="?", width=32, command=on_about, **system_button_style(frame))
        self.about_button.pack(side="right", padx=5)

    @property
    def buttons(self):
        return [self.refresh_button, self.upload_button, self.download_button, self.delete_button]

    @staticmethod
    def _button(parent, text, command):
        button = ctk.CTkButton(parent, text=text, command=command, **system_button_style(parent))
        button.pack(side="left", padx=5)
        return button
