import time
from pathlib import Path

from protocol.filenames import is_valid_filename
from protocol.protocol import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_MAX_FILE_SIZE,
    DEFAULT_TIMEOUT,
    MAX_INIT_SIZE,
    Command,
    MessageType,
    Status,
)
from client.config import ClientConfig
from client.connection import Connection, response_error
from client.transfer import FileTransfer
from client.version import CLIENT_VERSION

NEED_AUTH = "need_auth"


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


class FileClient:
    PING_MIN_INTERVAL = 0.5

    def __init__(self, server_host=None, server_port=None, download_dir=None, config=None):
        self.server_host = server_host
        self.server_port = server_port
        self.download_dir = Path(download_dir) if download_dir else None
        self.config = config or ClientConfig().load()

        self.conn = Connection()
        self.transfer = FileTransfer(self)

        self.chunk_size = DEFAULT_CHUNK_SIZE
        self.max_file_size = DEFAULT_MAX_FILE_SIZE
        self.timeout = DEFAULT_TIMEOUT
        self.auth_token = self.config.auth_token
        self.tls_enabled = False
        self.last_ping_call = 0.0

    def connect(self):
        try:
            init_response, error = self._open_and_read_init()
            if error:
                return error

            error = self._apply_server_limits(init_response)
            if error:
                return error

            error = self._check_server_version(init_response)
            if error:
                return error

            if init_response.get("auth_required", False):
                if not self.auth_token:
                    return NEED_AUTH
                return self._authenticate_with_saved_token()

            return True

        except Exception as e:
            return f"Ошибка подключения: {e}"

    def _open_and_read_init(self):
        connect_cfg = self.config.get("connect_config")
        host, port = self.server_host, self.server_port

        probe = Connection()
        probe.open(host, port, connect_cfg.get("non-tls_timeout", 2.5))
        init_response = probe.receive(max_size=MAX_INIT_SIZE)

        if init_response.get("_error_kind"):
            probe.close()
            reason = init_response.get("message", "неизвестная ошибка")
            return None, f"Не удалось установить соединение с сервером: {reason}"

        if init_response.get("type") == MessageType.INIT and init_response.get("status") == Status.ERROR:
            probe.close()
            msg = init_response.get("message", "сервер отклонил подключение")
            if init_response.get("max_clients"):
                msg += f" (максимум: {init_response['max_clients']})"
            return None, f"Не удалось установить соединение с сервером: {msg}"

        if init_response.get("type") == MessageType.INIT and not init_response.get("tls_required"):
            self.conn = probe
            self.tls_enabled = False
            return init_response, None

        probe.close()
        tls_conn = Connection()
        tls_conn.open(host, port, connect_cfg.get("tls_timeout", 5), use_tls=True)
        init_response = tls_conn.receive(max_size=MAX_INIT_SIZE)
        if init_response.get("type") != MessageType.INIT:
            tls_conn.close()
            reason = init_response.get("message", "неизвестная ошибка")
            return None, f"Не удалось установить соединение с сервером: {reason}"

        self.conn = tls_conn
        self.tls_enabled = True
        return init_response, None

    def _apply_server_limits(self, init_response):
        chunk_min, chunk_max = self.config.chunk_size_range()
        timeout_min, timeout_max = self.config.timeout_range()

        chunk_size = init_response.get("chunk_size")
        timeout = init_response.get("timeout")
        max_file_size = init_response.get("max_file_size")

        if (type(chunk_size) is not int or type(max_file_size) is not int
                or max_file_size < 0 or not _is_number(timeout)):
            self.conn.close()
            return "Сервер прислал некорректные параметры соединения"
        if not (chunk_min <= chunk_size <= chunk_max):
            self.conn.close()
            return "Сервер использует неподдерживаемый размер блока данных"
        if not (timeout_min <= timeout <= timeout_max):
            self.conn.close()
            return "Сервер использует неподдерживаемый таймаут соединения"

        self.chunk_size = chunk_size
        self.max_file_size = max_file_size
        self.timeout = timeout
        self.conn.set_timeout(timeout)
        return None

    def _check_server_version(self, init_response):
        if not init_response.get("version_check"):
            return None

        if not self.send_command({"command": Command.HELLO, "version": CLIENT_VERSION}):
            return "Не удалось отправить версию клиента"

        response = self.receive_response()
        err = response_error(response)
        if err:
            self.force_close()
            return f"Не удалось проверить версию клиента: {err}"
        if response.get("status") != Status.SUCCESS:
            self.force_close()
            return response.get("message", "Версия клиента не поддерживается сервером")
        return None

    def _authenticate_with_saved_token(self):
        if not self.send_command({"command": Command.AUTH, "token": self.auth_token}):
            self.force_close()
            return "Не удалось отправить данные аутентификации"

        response = self.receive_response()
        if response.get("_error_kind"):
            self.force_close()
            reason = response.get("message", "сетевая ошибка")
            return f"Ошибка аутентификации: {reason}"

        if response.get("status") != Status.SUCCESS:
            retry = int(response.get("retry_after", 0) or 0)
            self.force_close()
            message = response.get("message", "неверный токен")
            if retry:
                return {"error": message, "retry_after": retry}
            return f"Ошибка аутентификации: {message}"
        return True

    def authenticate(self, token):
        if not self.send_command({"command": Command.AUTH, "token": token}):
            return {"error": "Не удалось отправить данные аутентификации", "retry_after": 0}

        response = self.receive_response()
        if response is None:
            return {"error": "Соединение прервано сервером (возможно, блокировка)", "retry_after": 0}
        if response.get("status") == Status.SUCCESS:
            return True
        retry = int(response.get("retry_after", 0) or 0)
        return {"error": response.get("message", "Неверный пароль"), "retry_after": retry}

    def disconnect(self):
        if self.conn.is_open:
            self.conn.send({"command": Command.DISCONNECT})
            self.conn.close()

    def force_close(self):
        self.conn.close()

    def send_command(self, command):
        return self.conn.send(command)

    def receive_response(self):
        return self.conn.receive()

    def list_files(self):
        self.send_command({"command": Command.LIST})
        return self.receive_response()

    def get_server_info(self):
        self.send_command({"command": Command.INFO})
        return self.receive_response()

    def upload_file(self, filepath, progress_callback=None):
        return self.transfer.upload(filepath, progress_callback)

    def download_file(self, filename, save_path=None, progress_callback=None):
        return self.transfer.download(filename, save_path, progress_callback)

    def delete_file(self, filename):
        if not is_valid_filename(filename):
            return "Недопустимое имя файла"
        if not self.send_command({"command": Command.DELETE, "filename": filename}):
            return "Соединение потеряно перед удалением"

        response = self.receive_response()
        err = response_error(response)
        if err:
            return err
        if response.get("status") == Status.SUCCESS:
            return True
        return response.get("message", "Неизвестная ошибка")

    def ping(self):
        if not self.conn.is_open:
            return {"error": "Нет соединения"}

        now = time.time()
        if now - self.last_ping_call < self.PING_MIN_INTERVAL:
            return {
                "error": "Слишком частый пинг",
                "retry_after": self.PING_MIN_INTERVAL - (now - self.last_ping_call),
            }
        self.last_ping_call = now

        old_timeout = self.conn.get_timeout()
        ping_timeout = min(2.0, float(self.timeout)) if self.timeout else 2.0

        try:
            self.conn.set_timeout(ping_timeout)

            t0 = time.time()
            if not self.send_command({"command": Command.PING}):
                return {"error": "Не удалось отправить ping"}
            response = self.receive_response()
            rtt = time.time() - t0

            err = response_error(response)
            if err:
                return {"error": err}
            if response.get("status") != Status.SUCCESS:
                return {
                    "error": response.get("message", "Ошибка ping"),
                    "retry_after": response.get("retry_after", 0),
                }
            return {"rtt": rtt}
        except Exception as e:
            return {"error": str(e)}
        finally:
            if old_timeout is not None:
                self.conn.set_timeout(old_timeout)
