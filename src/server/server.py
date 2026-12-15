import logging
import socket
import threading

from protocol.protocol import DEFAULT_PORT
from server.auth import AuthRateLimiter, AuthSessionCounter
from server.config import ServerConfig
from server.handlers import CommandHandler
from server.logsafe import setup_logging
from server.network import close_quietly, create_ssl_context, enable_keepalive, is_port_available
from server.paths import CONFIG_FILE
from server.ping import PingHandler
from server.progress import ProgressLogger
from server.session import ClientSession
from server.storage import FileStorage

setup_logging()


class ClientCounter:
    def __init__(self, config):
        self.config = config
        self.count = 0
        self.lock = threading.Lock()

    def try_acquire(self):
        with self.lock:
            if self.config.clients_limit_enabled and self.count >= self.config.clients_limit:
                return False
            self.count += 1
            return True

    def release(self):
        with self.lock:
            self.count -= 1


class FileServer:
    def __init__(self, host="0.0.0.0", port=DEFAULT_PORT, upload_dir="server_files",
                 config_path=CONFIG_FILE):
        self.config = ServerConfig(host, port, upload_dir)
        if config_path:
            self.config.load(config_path)

        self.ssl_context = None
        if self.config.tls_enabled:
            try:
                self.ssl_context = create_ssl_context(self.config.cert_file, self.config.key_file)
            except Exception:
                self.config.tls_enabled = False
                raise

        self.storage = FileStorage(self.config)
        self.limiter = AuthRateLimiter(self.config)
        self.counter = ClientCounter(self.config)
        self.auth_counter = AuthSessionCounter(self.config)
        self.handler = CommandHandler(
            self.config, self.storage, ProgressLogger(self.config), PingHandler(self.config)
        )
        self.server = None

    def start(self):
        cfg = self.config
        if not is_port_available(cfg.host, cfg.port):
            logging.error(f"Порт {cfg.port} уже занят!")
            input("Нажмите enter для выхода...")
            return

        self.storage.cleanup_temp_dir()

        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind((cfg.host, cfg.port))
        self.server.listen(5)

        self._log_startup_info()

        try:
            while True:
                try:
                    client_socket, address = self.server.accept()
                except OSError as e:
                    logging.error(f"Ошибка accept: {e}")
                    continue
                self._accept_client(client_socket, address)
        except KeyboardInterrupt:
            logging.info("Остановка сервера...")
        finally:
            if self.server:
                self.server.close()

    def _log_startup_info(self):
        cfg = self.config
        auth_required = "включена" if cfg.auth_token else "не требуется"
        tls = "включён, сертификат и ключ загружены" if cfg.tls_enabled else "выключен"
        token_rate_limit = "включена" if cfg.auth_token and cfg.auth_rate_limit_enabled else "выключена"
        ping_rate_limit = "включена" if cfg.ping_rate_limit_enabled else "выключена"
        progress_unit = "%" if cfg.progress_log_unit == "percent" else "МБ"
        clients_limit = f"включено (максимум: {cfg.clients_limit})" if cfg.clients_limit_enabled else "выключено"
        delete_files = "разрешено" if cfg.can_clients_delete_files else "запрещено"
        files_limit = f"включено (максимум: {cfg.max_files_quantity})" if cfg.max_files_quantity_enabled else "выключено"
        version_check = f"включена (допустимые версии: {', '.join(cfg.allowed_client_versions)})" if cfg.allowed_client_versions else "выключена"
        logging.info(f"Сервер запущен на {cfg.host}:{cfg.port}")
        logging.info(f"Директория для серверных файлов: {cfg.upload_dir.absolute()}")
        logging.info(f"Удаление файлов клиентами {delete_files}")
        logging.info(f"Ограничение количества файлов на сервере {files_limit}")
        logging.info(f"Аутентификация для пользователей {auth_required}")
        logging.info(f"TLS {tls}")
        logging.info(f"Проверка версии клиента {version_check}")
        logging.info(f"Защита от брутфорса {token_rate_limit}")
        logging.info(f"Ping-защита {ping_rate_limit}")
        logging.info(f"Логирование прогресса: каждые {cfg.progress_log_value} {progress_unit}")
        logging.info(f"Ограничение количества клиентов {clients_limit}")

    def _accept_client(self, client_socket, address):
        enable_keepalive(client_socket)

        try:
            client_socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            close_quietly(client_socket)
            return

        peer = f"{address[0]}:{address[1]}"
        session = ClientSession(
            client_socket, address, self.ssl_context,
            self.config, self.limiter, self.handler, self.counter, self.auth_counter,
        )
        try:
            threading.Thread(target=session.run, daemon=True).start()
        except Exception as e:
            logging.error(f"Не удалось запустить обработчик для {peer}: {e}")
            close_quietly(client_socket)


def main():
    FileServer().start()
