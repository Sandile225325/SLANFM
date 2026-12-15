import socket
import ssl

from protocol.protocol import (
    MAX_RESPONSE_SIZE,
    InvalidMessage,
    MessageTooLarge,
    recv_exact,
    recv_message,
    send_message,
)


class Connection:
    def __init__(self):
        self.socket = None

    @property
    def is_open(self):
        return self.socket is not None

    def open(self, host, port, timeout, use_tls=False):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(timeout)
        try:
            sock.connect((host, port))
            if use_tls:
                context = ssl.create_default_context()
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
                sock = context.wrap_socket(sock, server_hostname=host)
        except Exception:
            sock.close()
            raise
        self.socket = sock

    def set_timeout(self, timeout):
        if self.socket:
            self.socket.settimeout(timeout)

    def get_timeout(self):
        try:
            return self.socket.gettimeout() if self.socket else None
        except Exception:
            return None

    def close(self):
        sock, self.socket = self.socket, None
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass

    def send(self, command):
        if not self.socket:
            return False
        try:
            send_message(self.socket, command)
            return True
        except Exception:
            self.close()
            return False

    def receive_exact(self, length):
        if not self.socket:
            raise ConnectionError("Соединение потеряно")
        try:
            return recv_exact(self.socket, length)
        except socket.timeout:
            self.close()
            raise
        except ConnectionError:
            self.close()
            raise ConnectionError("Соединение разорвано сервером")
        except OSError as e:
            self.close()
            raise ConnectionError(f"Ошибка сети: {e}") from e

    def receive(self, max_size=MAX_RESPONSE_SIZE):
        if not self.socket:
            return _net_error("Соединение потеряно", "disconnected")
        try:
            return recv_message(self.socket, max_size=max_size)
        except socket.timeout:
            self.close()
            return _net_error("Таймаут при ожидании данных от сервера", "timeout")
        except MessageTooLarge:
            self.close()
            return _net_error("Сервер прислал слишком большое сообщение", "protocol")
        except InvalidMessage:
            self.close()
            return _net_error("Сервер прислал сообщение в несовместимом формате", "protocol")
        except ConnectionError:
            self.close()
            return _net_error("Соединение разорвано сервером", "disconnected")
        except OSError as e:
            self.close()
            return _net_error(f"Ошибка сети: {e}", "disconnected")
        except Exception as e:
            return _net_error(f"Ошибка: {e}", "error")


def _net_error(message, kind):
    return {"status": "error", "message": message, "_error_kind": kind}


def response_error(response):
    if response is None:
        return "Нет ответа от сервера"
    if response.get("_error_kind"):
        return response.get("message", "Ошибка сети")
    return None
