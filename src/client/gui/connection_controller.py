import threading
from tkinter import messagebox

from client.client import NEED_AUTH, FileClient
from client.gui.address import AddressError, parse_address
from client.gui.widgets import SystemInputDialog


class ConnectionController:
    def __init__(self, app):
        self.app = app

    def connect(self):
        app = self.app
        if app.warn_if_busy():
            return

        user_input = app.connect_panel.get_address()
        if not user_input:
            messagebox.showwarning("Внимание", "Введите IP сервера")
            return

        default_port_str = app.config.get("connect_config", "default_port", "6666")
        try:
            default_port = int(default_port_str)
        except ValueError:
            messagebox.showwarning("Внимание", f"Некорректный порт в конфигурации: {default_port_str}")
            return

        app.set_ping_suspended(True)
        app.status_bar.set_rtt(None)
        app.file_list.clear()
        app.progress.reset(immediate=True)
        app.progress.set_status("Не подключено")
        app.status_bar.set_connection("Не подключено")

        try:
            address = parse_address(user_input, default_port)
        except AddressError as e:
            messagebox.showwarning("Внимание", str(e))
            return

        self._drop_client()
        app.ping.reset_backoff()

        app.client = FileClient(address.host, address.port, download_dir=app.download_dir, config=app.config)
        threading.Thread(target=self._connect_worker, args=(address,), daemon=True).start()

    def disconnect(self):
        app = self.app
        if app.warn_if_busy():
            return

        if app.client:
            app.connected = False
            self._drop_client()
            self._show_disconnected()
            app.file_list.reset_totals()
            app.progress.set_percent(0)
            app.ping.reset_backoff()

        app.set_buttons_state("normal", force=True)
        app.set_ping_suspended(False)

    def _drop_client(self):
        app = self.app
        with app.socket_lock:
            if app.client:
                try:
                    app.client.disconnect()
                except Exception:
                    pass
                app.client = None
                app.connected = False

    def _show_disconnected(self):
        app = self.app
        if app.progress.status.get() != "Не подключено":
            app.progress.set_status("Отключено")
        if app.status_bar.connection_value != "Не подключено":
            app.status_bar.set_connection("Отключено")
        app.status_bar.set_rtt(None)
        app.file_list.clear()
        app.ip = None
        app.port = None

    def _on_connected(self, address):
        app = self.app
        where = f"{address.host}:{address.port}"
        app.progress.post(status=f"Подключено к {where}")
        app.show_later(messagebox.showinfo, "Успех", f"Успешно подключено к серверу {where}")
        app.status_bar.set_connection(f"Подключено к {where}")
        app.config.save_connection_info(address.host, address.port, address.explicit_port)
        app.connected = True
        app.ip, app.port = address.host, address.port

    def _report_failure(self, result):
        app = self.app
        if isinstance(result, dict):
            retry = int(result.get("retry_after", 0) or 0)
            message = result.get("error", "Заблокировано")
            if retry:
                app.progress.post(status=f"Заблокировано на {retry} с.")
                if f"{retry} с" not in message:
                    message = f"{message}\nПовторите через {retry} с."
                app.show_later(messagebox.showerror, "Ошибка", message)
            else:
                app.progress.post(status="Ошибка аутентификации")
                app.show_later(messagebox.showerror, "Ошибка", message)
        else:
            app.progress.post(status="Ошибка подключения")
            app.show_later(messagebox.showerror, "Ошибка", result if isinstance(result, str) else "Ошибка подключения")

    def _connect_worker(self, address):
        app = self.app
        app.operation_in_progress = True
        app.connect_operation = True
        app.set_buttons_state("disabled")
        success = False
        need_auth = False
        try:
            app.progress.post(status=f"Подключение к {address.host}:{address.port}...")
            result = app.client.connect()

            if result is True:
                self._on_connected(address)
                success = True
            elif result == NEED_AUTH:
                need_auth = True
                app.progress.post(status="Требуется аутентификация")
                app.root.after(0, lambda: self._ask_token(address))
            else:
                app.client = None
                self._report_failure(result)

        except Exception as e:
            app.progress.post(status=f"Ошибка: {e}")
            app.client = None
            app.show_later(messagebox.showerror, "Ошибка", f"Ошибка: {e}")

        finally:
            app.operation_in_progress = False
            app.connect_operation = False
            app.set_buttons_state("normal")
            if not need_auth:
                app.set_ping_suspended(False)
            if success:
                app.root.after(0, lambda: app.files.refresh(True))

    def _ask_token(self, address):
        app = self.app
        token = SystemInputDialog(
            app.root, title="Аутентификация", text="Введите пароль:",
        ).get_input()
        if token:
            threading.Thread(target=self._auth_worker, args=(token.strip(), address), daemon=True).start()
        else:
            self._cancel_auth()

    def _cancel_auth(self):
        app = self.app
        self._drop_client()
        self._show_disconnected()
        app.operation_in_progress = False
        app.connect_operation = False
        app.set_ping_suspended(False)
        app.set_buttons_state("normal", force=True)
        app.progress.reset(immediate=True)
        app.progress.set_status("Отключено")

    def _auth_worker(self, token, address):
        app = self.app
        app.set_buttons_state("disabled")
        try:
            with app.socket_lock:
                result = app.client.authenticate(token)

            if result is True:
                self._on_connected(address)
                app.root.after(0, lambda: app.files.refresh(True))
            elif isinstance(result, dict):
                self._report_failure(result)
                app.root.after(0, self.disconnect)
            else:
                app.show_later(messagebox.showerror, "Ошибка", "Неверный пароль")
                app.root.after(0, self.disconnect)

        except Exception as e:
            app.progress.post(status=f"Ошибка: {e}")
            app.show_later(messagebox.showerror, "Ошибка", f"Ошибка аутентификации: {e}")
            app.root.after(0, self.disconnect)

        finally:
            app.operation_in_progress = False
            app.connect_operation = False
            app.set_ping_suspended(False)
            app.set_buttons_state("normal")
