import threading
from tkinter import messagebox

import customtkinter as ctk
from PIL import Image, ImageTk

from client.config import ClientConfig
from client.gui.about import show_about
from client.gui.action_bar import ActionBar
from client.gui.connect_panel import ConnectPanel
from client.gui.connection_controller import ConnectionController
from client.gui.file_list import FileListView
from client.gui.file_operations import FileOperations
from client.gui.ping_monitor import PingMonitor
from client.gui.progress_panel import ProgressPanel
from client.gui.settings import SettingsWindow
from client.gui.status_bar import StatusBar
from client.gui.widgets import apply_accent_colors, apply_treeview_style
from client.paths import asset_path
from client.version import CLIENT_VERSION

VERSION = CLIENT_VERSION


class FileManagerGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("SLANFM")
        self.root.geometry("850x600")
        self.root.minsize(800, 550)

        self.config = ClientConfig().load()
        if self.config.load_error:
            kind, text = self.config.load_error
            show = messagebox.showwarning if kind == "warning" else messagebox.showerror
            show("Внимание" if kind == "warning" else "Ошибка", text)

        apply_accent_colors(self.config)
        self.apply_theme()
        self.settings_window = None

        self.client = None
        self.connected = False
        self.ip = None
        self.port = None
        self.operation_in_progress = False
        self.connect_operation = False
        self.socket_lock = threading.Lock()

        self.download_dir = self.config.resolve_download_dir()
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.cleanup_stale_parts()

        self._build_widgets()
        self._set_icon()

        self.ping = PingMonitor(
            self.config,
            get_client=lambda: self.client,
            socket_lock=self.socket_lock,
            is_connected=lambda: self.connected,
            on_result=lambda label: self.root.after(0, lambda: self.status_bar.set_rtt(label)),
        )
        self.ping.start()

        self.connection = ConnectionController(self)
        self.files = FileOperations(self)

        self.set_buttons_state("normal", force=True)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _build_widgets(self):
        self.connect_panel = ConnectPanel(
            self.root, self.config,
            on_connect=lambda: self.connection.connect(),
            on_disconnect=lambda: self.connection.disconnect(),
        )
        self.file_list = FileListView(
            self.root,
            on_select=lambda event: self.progress.reset(immediate=True),
        )
        self.action_bar = ActionBar(
            self.root,
            on_refresh=lambda: self.files.refresh(),
            on_upload=lambda: self.files.upload(),
            on_download=lambda: self.files.download(),
            on_delete=lambda: self.files.delete(),
            on_about=self.show_about,
            on_settings=self.show_settings,
        )
        self.progress = ProgressPanel(self.root, self.config)
        self.status_bar = StatusBar(self.root, self.config)

    def _set_icon(self):
        # CTk подставляет собственную иконку, если iconbitmap не был вызван
        try:
            self.root.iconbitmap(asset_path("icon.ico"))
            return
        except Exception:
            pass
        try:
            photo = ImageTk.PhotoImage(Image.open(asset_path("icon.png")))
            self.root.iconphoto(True, photo)
        except Exception:
            pass

    @property
    def all_buttons(self):
        return self.action_bar.buttons + self.connect_panel.buttons

    def set_buttons_state(self, state, force=False):
        if not force and self.operation_in_progress and state == "normal":
            return
        try:
            for button in self.all_buttons:
                button.configure(state=state)
        except Exception as e:
            self.show_later(messagebox.showwarning, "Предупреждение", str(e))

    def set_ping_suspended(self, suspended):
        self.ping.suspended = suspended
        self.status_bar.hide_rtt(suspended)

    def show_later(self, dialog, title, text):
        try:
            self.root.after(0, lambda: dialog(title, text))
        except Exception:
            pass

    def warn_if_busy(self):
        if self.operation_in_progress:
            messagebox.showwarning("Внимание", "Дождитесь завершения текущей операции")
            return True
        return False

    def require_client(self):
        if not self.client:
            messagebox.showwarning("Предупреждение", "Сначала подключитесь к серверу")
            return False
        return True

    def cleanup_stale_parts(self):
        try:
            for f in self.download_dir.glob(".*.slanfm.part"):
                if f.is_file():
                    try:
                        f.unlink()
                    except OSError:
                        pass
        except OSError:
            pass

    def show_about(self):
        if self.connected:
            self.file_list.refresh()
        show_about(
            VERSION, self.download_dir, self.config,
            self.client if self.connected else None,
            self.ip, self.port,
            self.file_list.total_number, self.file_list.total_size_mb,
        )

    def apply_theme(self):
        ctk.set_appearance_mode(self.config.get("theme_config", "theme", "system"))

    def show_settings(self):
        window = self.settings_window
        try:
            if window is not None and window.winfo_exists():
                window.lift()
                window.focus_force()
                return
        except Exception:
            pass
        self.settings_window = SettingsWindow(
            self.root, self.config, self.apply_settings,
            is_busy=lambda: self.operation_in_progress,
        )

    def apply_settings(self, changed):
        sections = {path.split(".", 1)[0] for path in changed}

        if "interface_config" in sections:
            apply_accent_colors(self.config)
            apply_treeview_style(self.file_list.tree)
            self.progress.apply_config(self.config)
        if "theme_config" in sections:
            self.apply_theme()
        if "status_bar_config" in sections:
            self.status_bar.apply_config(self.config)
        if sections & {"ping_config", "status_bar_config"}:
            self.ping.apply_config(self.config)
            self.ping.reset_backoff()
            if not self.ping.enabled:
                self.status_bar.set_rtt(None)
        if "paths_config" in sections:
            self.download_dir = self.config.resolve_download_dir()
            self.download_dir.mkdir(parents=True, exist_ok=True)
            if self.client:
                self.client.download_dir = self.download_dir
            self.cleanup_stale_parts()
        if "input_save_config" in sections:
            self.connect_panel.restore_saved_address(self.config)

    def on_close(self):
        if self.operation_in_progress and not self.connect_operation:
            if not messagebox.askyesno(
                "Подтверждение закрытия",
                "Идёт передача файла.\nПрервать операцию и закрыть программу?"
            ):
                return

        self.ping.stop()
        self.connected = False

        if self.client:
            try:
                self.client.force_close()
            except Exception:
                pass
            self.client = None

        try:
            self.root.destroy()
        except Exception:
            pass


def main():
    ctk.set_appearance_mode("system")
    ctk.set_default_color_theme("blue")
    root = ctk.CTk()
    FileManagerGUI(root)
    root.mainloop()
