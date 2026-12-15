import json
import logging
from pathlib import Path

from protocol.protocol import (
    DEFAULT_CHUNK_SIZE,
    DEFAULT_MAX_FILE_SIZE,
    DEFAULT_MAX_JSON_SIZE,
    DEFAULT_PORT,
    DEFAULT_TIMEOUT,
)
from server.paths import CONFIG_FILE


class ServerConfig:
    def __init__(self, host="0.0.0.0", port=DEFAULT_PORT, upload_dir="server_files"):
        self.host = host
        self.port = port
        self.upload_dir = Path(upload_dir)
        self.max_file_size = DEFAULT_MAX_FILE_SIZE
        self.chunk_size = DEFAULT_CHUNK_SIZE
        self.timeout = DEFAULT_TIMEOUT
        self.max_json_size = DEFAULT_MAX_JSON_SIZE
        self.can_clients_delete_files = True
        self.max_files_quantity_enabled = False
        self.max_files_quantity = 100
        self.allowed_client_versions = []

        self.auth_token = None
        self.handshake_timeout = 120
        self.max_pending_sessions = 10
        self.tls_enabled = False
        self.cert_file = None
        self.key_file = None

        self.auth_rate_limit_enabled = True
        self.auth_max_attempts = 5
        self.auth_window = 300
        self.auth_lockout = 900
        self.auth_failure_delay = 0.3
        self.auth_global_max_attempts = 50
        self.auth_global_window = 300

        self.ping_rate_limit_enabled = True
        self.ping_rate_limit_max = 20
        self.ping_rate_limit_window = 10.0
        self.ping_min_interval = 0.1

        self.progress_log_value = 10
        self.progress_log_unit = "mb"

        self.clients_limit = 100
        self.clients_limit_enabled = False

    @property
    def temp_dir(self):
        return self.upload_dir / ".tmp"

    def load(self, config_path=CONFIG_FILE):
        try:
            config_file = Path(config_path)
            if not config_file.is_file():
                logging.warning(f"Файл конфигурации {config_file} не найден. Используются значения по умолчанию.")
                return

            with open(config_file, "r", encoding="utf-8") as f:
                config = json.load(f)

            if any(key in config for key in ("host", "port", "upload_dir", "auth_token", "tls_enabled")):
                logging.warning(
                    "Обнаружен устаревший формат server_config.json: параметры вне секций игнорируются. "
                    "Используйте формат с разделами."
                )

            auth = self._section(config, "authentication_config")
            self._load_network(self._section(config, "network_config"))
            self._load_upload_dir(self._section(config, "paths_config"))
            self._load_limits(self._section(config, "transfer_config"))
            self._load_files(self._section(config, "files_config"))
            self._load_authentication(auth)
            self._load_tls(self._section(config, "tls_config"))
            self._load_auth_rate_limit(auth)
            self._load_ping_rate_limit(self._section(config, "ping_config"))
            self._load_progress_log(self._section(config, "progress_config"))
            self._load_clients_limit(self._section(config, "clients_config"))
            self._load_client_versions(self._section(config, "versions_config"))

            logging.info(f"Конфигурация загружена из {config_path}")

        except json.JSONDecodeError as e:
            logging.error(f"Ошибка парсинга JSON в конфигурации {config_path}: {e}")
        except Exception as e:
            logging.error(f"Ошибка загрузки конфигурации: {e}")

    @staticmethod
    def _section(config, name):
        section = config.get(name)
        if section is None:
            return {}
        if isinstance(section, dict):
            return section
        logging.warning(f"Некорректная секция {name} в конфиге. Используются значения по умолчанию")
        return {}

    def _set(self, config, key, attr, validator):
        if key not in config:
            return
        value = config[key]
        if validator(value):
            setattr(self, attr, value)
        else:
            logging.warning(f"Некорректный {key} в конфиге: {value}. Используется значение {getattr(self, attr)}")

    def _set_float(self, config, key, attr, validator):
        if key not in config:
            return
        value = config[key]
        if isinstance(value, (int, float)) and not isinstance(value, bool) and validator(value):
            setattr(self, attr, float(value))
        else:
            logging.warning(f"Некорректный {key} в конфиге: {value}. Используется значение {getattr(self, attr)}")

    @staticmethod
    def _is_positive_int(value):
        return isinstance(value, int) and not isinstance(value, bool) and value > 0

    def _load_network(self, config):
        self._set(config, "host", "host", lambda v: isinstance(v, str) and v.strip() != "")
        self._set(config, "port", "port", lambda v: isinstance(v, int) and 1 <= v <= 65535)

    def _load_upload_dir(self, config):
        if "upload_dir" not in config:
            return
        base_dir = Path.cwd()
        try:
            configured_path = Path(config["upload_dir"])
            if not configured_path.is_absolute():
                configured_path = base_dir / configured_path
            resolved_path = configured_path.resolve()
            if base_dir.resolve() in resolved_path.parents or resolved_path == base_dir.resolve():
                self.upload_dir = resolved_path
            else:
                logging.error(f"Ошибка при настройке загрузочной папки. Используется {self.upload_dir}")
        except Exception:
            logging.error(f"Ошибка при настройке загрузочной папки. Используется {self.upload_dir}")

    def _load_limits(self, config):
        self._set(config, "max_file_size", "max_file_size", self._is_positive_int)
        self._set(config, "chunk_size", "chunk_size", self._is_positive_int)
        self._set(config, "timeout", "timeout", self._is_positive_int)
        self._set(config, "max_json_size", "max_json_size",
                  lambda v: isinstance(v, int) and 1024 <= v <= 64 * 1024 * 1024)

    def _load_files(self, config):
        self._set(config, "can_clients_delete_files", "can_clients_delete_files",
                  lambda v: isinstance(v, bool))
        self._set(config, "max_files_quantity_enabled", "max_files_quantity_enabled",
                  lambda v: isinstance(v, bool))
        self._set(config, "max_files_quantity", "max_files_quantity", self._is_positive_int)

    def _load_authentication(self, config):
        if "auth_token" in config:
            auth_token = config["auth_token"]
            if isinstance(auth_token, str):
                self.auth_token = auth_token.strip() or None
            else:
                logging.warning("Некорректный auth_token в конфиге. Аутентификация для клиентов не требуется")
        self._set(config, "handshake_timeout", "handshake_timeout", self._is_positive_int)
        self._set(config, "max_pending_sessions", "max_pending_sessions", self._is_positive_int)

    def _load_tls(self, config):
        self._set(config, "tls_enabled", "tls_enabled", lambda v: isinstance(v, bool))
        if self.tls_enabled:
            self._set(config, "cert_file", "cert_file", lambda v: isinstance(v, str))
            self._set(config, "key_file", "key_file", lambda v: isinstance(v, str))

    def _load_auth_rate_limit(self, config):
        self._set(config, "auth_rate_limit_enabled", "auth_rate_limit_enabled", lambda v: isinstance(v, bool))
        self._set(config, "auth_rate_limit_max_attempts", "auth_max_attempts", self._is_positive_int)
        self._set(config, "auth_rate_limit_window", "auth_window", self._is_positive_int)
        self._set(config, "auth_rate_limit_lockout", "auth_lockout", self._is_positive_int)
        self._set(config, "auth_rate_limit_global_max_attempts", "auth_global_max_attempts", self._is_positive_int)
        self._set(config, "auth_rate_limit_global_window", "auth_global_window", self._is_positive_int)
        self._set_float(config, "auth_rate_limit_failure_delay", "auth_failure_delay", lambda v: 0 <= v <= 10)

    def _load_ping_rate_limit(self, config):
        self._set(config, "ping_rate_limit_enabled", "ping_rate_limit_enabled", lambda v: isinstance(v, bool))
        self._set(config, "ping_rate_limit_max", "ping_rate_limit_max", self._is_positive_int)
        if "ping_rate_limit_window" in config:
            value = config["ping_rate_limit_window"]
            if self._is_positive_int(value):
                self.ping_rate_limit_window = float(value)
            else:
                logging.warning(
                    f"Некорректный ping_rate_limit_window: {value}. "
                    f"Используется значение {self.ping_rate_limit_window}"
                )
        self._set_float(config, "ping_min_interval", "ping_min_interval", lambda v: v >= 0.01)

    def _load_progress_log(self, config):
        if "progress_log_unit" in config:
            unit = config["progress_log_unit"]
            if isinstance(unit, str) and unit.strip().lower() in ("mb", "мб", "percent", "%"):
                self.progress_log_unit = "percent" if unit.strip().lower() in ("percent", "%") else "mb"
            else:
                logging.warning(
                    f"Некорректный progress_log_unit в конфиге: {unit}. "
                    f"Используется значение {self.progress_log_unit}"
                )

        if "progress_log_value" not in config:
            return

        value = config["progress_log_value"]
        is_percent = self.progress_log_unit == "percent"
        valid = isinstance(value, (int, float)) and value > 0 and not (is_percent and value > 100)

        if valid:
            self.progress_log_value = value
        elif is_percent:
            self.progress_log_value = 20
            logging.warning(f"Некорректный progress_log_value в конфиге: {value}. Используется значение 20")
        else:
            logging.warning(
                f"Некорректный progress_log_value в конфиге: {value}. "
                f"Используется значение {self.progress_log_value}"
            )

        if not is_percent and self.progress_log_value < 1:
            self.progress_log_value = 1
            logging.warning(f"Некорректный progress_log_value в конфиге: {value}. Используется значение 1")
        if is_percent and self.progress_log_value < 0.0001:
            self.progress_log_value = 0.0001
            logging.warning(f"Некорректный progress_log_value в конфиге: {value}. Используется значение 0.0001")

    def _load_clients_limit(self, config):
        self._set(config, "clients_limit_enabled", "clients_limit_enabled", lambda v: isinstance(v, bool))
        self._set(config, "clients_limit", "clients_limit", self._is_positive_int)

    def _load_client_versions(self, config):
        if "allowed_client_versions" not in config:
            return

        value = config["allowed_client_versions"]
        if isinstance(value, list) and all(isinstance(item, str) and item.strip() for item in value):
            self.allowed_client_versions = [item.strip() for item in value]
        else:
            logging.warning(
                f"Некорректный allowed_client_versions в конфиге: {value}. "
                "Проверка версий клиентов отключена"
            )
