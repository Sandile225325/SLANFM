import copy
import json
import math
import os
import re
import shutil
import sys
import tempfile
import threading
from pathlib import Path

from client.paths import CONFIG_FILE

DEFAULT_CONFIG = {
    "connect_config": {"default_port": "6666", "non-tls_timeout": 10, "tls_timeout": 20},
    "values_config": {"chunk_size_range": [1024, 10485760], "timeout_range": [1, 300]},
    "input_save_config": {"ip": "", "port": ""},
    "authentication_config": {"token": ""},
    "paths_config": {"download_dir": "downloads"},
    "status_bar_config": {"status_bar": True, "show_connection": True, "show_rtt": True},
    "ping_config": {"ping_enabled": True, "ping_interval": 5.0},
    "theme_config": {"theme": "system"},
    "interface_config": {"progress_height": 14, "progress_color_light": "#90EE90", "progress_color_dark": "#38955F", "accent_color_light": "#3B8ED0", "accent_color_dark": "#1F6AA5"},
}

THEME_CHOICES = ("system", "light", "dark")

MAX_TIMEOUT = 3600
MAX_CHUNK_SIZE = 1 << 30
MAX_TOKEN_LENGTH = 1024
MAX_HOST_LENGTH = 255
MAX_PATH_LENGTH = 4096
MAX_NUMBER_TEXT = 32

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_HOST_FORBIDDEN = re.compile(r"[\s/\\]")
_INTEGER_TEXT = re.compile(r"[+-]?[0-9]+")
_FLOAT_TEXT = re.compile(r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?")
_PORT_TEXT = re.compile(r"[0-9]{1,5}")
_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


class ConfigError(ValueError):
    def __init__(self, path, message):
        super().__init__(f"{path}: {message}")
        self.path = path
        self.message = message


def _number(low, high, integer=False):
    def coerce(value):
        if isinstance(value, bool):
            raise ValueError("Ожидается число")
        if isinstance(value, str):
            text = value.strip().replace(",", ".")
            if not text:
                raise ValueError("Введите число")
            if len(text) > MAX_NUMBER_TEXT:
                raise ValueError("Слишком длинное число")
            if _INTEGER_TEXT.fullmatch(text):
                value = int(text)
            elif _FLOAT_TEXT.fullmatch(text):
                value = float(text)
            else:
                raise ValueError("Ожидается число")
        if not isinstance(value, (int, float)):
            raise ValueError("Ожидается число")
        if isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError("Ожидается конечное число")
            if value.is_integer():
                value = int(value)
        if integer and not isinstance(value, int):
            raise ValueError("Ожидается целое число")
        if not low <= value <= high:
            raise ValueError(f"Допустимо значение от {low} до {high}")
        return value

    return coerce


def _pair(item):
    def coerce(value):
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise ValueError("Ожидается пара значений (минимум и максимум)")
        low, high = item(value[0]), item(value[1])
        if low > high:
            raise ValueError("Минимум не может быть больше максимума")
        return [low, high]

    return coerce


def _text(max_length, allow_empty=True, forbidden=None):
    def coerce(value):
        if not isinstance(value, str):
            raise ValueError("Ожидается строка")
        text = value.strip()
        if not text and not allow_empty:
            raise ValueError("Значение не может быть пустым")
        if len(text) > max_length:
            raise ValueError(f"Слишком длинное значение (максимум {max_length} символов)")
        if _CONTROL_CHARS.search(text):
            raise ValueError("Недопустимые управляющие символы")
        if forbidden is not None and forbidden.search(text):
            raise ValueError("Недопустимые символы")
        return text

    return coerce


def _port(allow_empty):
    def coerce(value):
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError("Порт — число от 1 до 65535")
        text = str(value).strip()
        if not text:
            if allow_empty:
                return ""
            raise ValueError("Введите порт")
        if not _PORT_TEXT.fullmatch(text) or not 1 <= int(text) <= 65535:
            raise ValueError("Порт — число от 1 до 65535")
        return str(int(text))

    return coerce


def _boolean(value):
    if not isinstance(value, bool):
        raise ValueError("Ожидается значение true/false")
    return value


def _color(value):
    if not isinstance(value, str) or not _HEX_COLOR.fullmatch(value.strip()):
        raise ValueError("Введите цвет в формате #RRGGBB")
    return value.strip().upper()


def _choice(choices):
    def coerce(value):
        if isinstance(value, str) and value.strip().lower() in choices:
            return value.strip().lower()
        raise ValueError("Допустимые значения: " + ", ".join(choices))

    return coerce


class Field:
    def __init__(self, coerce, sort_on_load=False):
        self.coerce = coerce
        self.sort_on_load = sort_on_load


_TIMEOUT = _number(0.1, MAX_TIMEOUT)

FIELDS = {
    "connect_config.default_port": Field(_port(allow_empty=False)),
    "connect_config.non-tls_timeout": Field(_TIMEOUT),
    "connect_config.tls_timeout": Field(_TIMEOUT),
    "values_config.chunk_size_range": Field(_pair(_number(1, MAX_CHUNK_SIZE, integer=True)), sort_on_load=True),
    "values_config.timeout_range": Field(_pair(_number(0.1, 86400)), sort_on_load=True),
    "input_save_config.ip": Field(_text(MAX_HOST_LENGTH, forbidden=_HOST_FORBIDDEN)),
    "input_save_config.port": Field(_port(allow_empty=True)),
    "authentication_config.token": Field(_text(MAX_TOKEN_LENGTH)),
    "paths_config.download_dir": Field(_text(MAX_PATH_LENGTH, allow_empty=False)),
    "status_bar_config.status_bar": Field(_boolean),
    "status_bar_config.show_connection": Field(_boolean),
    "status_bar_config.show_rtt": Field(_boolean),
    "ping_config.ping_enabled": Field(_boolean),
    "ping_config.ping_interval": Field(_number(1, MAX_TIMEOUT)),
    "theme_config.theme": Field(_choice(THEME_CHOICES)),
    "interface_config.progress_height": Field(_number(2, 100, integer=True)),
    "interface_config.progress_color_light": Field(_color),
    "interface_config.progress_color_dark": Field(_color),
    "interface_config.accent_color_light": Field(_color),
    "interface_config.accent_color_dark": Field(_color),
}


def sanitize(raw):
    """Дополняет конфиг значениями по умолчанию и заменяет некорректные значения известных параметров.

    Возвращает (данные, множество путей вида "секция.ключ", значения которых были заменены).
    """
    data = copy.deepcopy(raw)
    invalid = set()
    for section, defaults in DEFAULT_CONFIG.items():
        current = data.get(section)
        if not isinstance(current, dict):
            if section in data:
                invalid.update(f"{section}.{key}" for key in defaults)
            current = data[section] = {}
        for key, default in defaults.items():
            path = f"{section}.{key}"
            if key not in current:
                current[key] = copy.deepcopy(default)
                continue
            current[key] = _coerce_loaded(FIELDS[path], current[key], default, path, invalid)
    return data, invalid


def _coerce_loaded(field, value, default, path, invalid):
    try:
        return field.coerce(value)
    except ValueError:
        pass
    if field.sort_on_load and isinstance(value, (list, tuple)):
        try:
            return field.coerce(sorted(value))
        except (TypeError, ValueError):
            pass
    invalid.add(path)
    return copy.deepcopy(default)


def _set_path(data, key_path, value):
    keys = key_path.split(".")
    current = data
    for key in keys[:-1]:
        if not isinstance(current.get(key), dict):
            current[key] = {}
        current = current[key]
    current[keys[-1]] = value


class ClientConfig:
    def __init__(self, path=CONFIG_FILE):
        self.path = Path(path)
        self.data = copy.deepcopy(DEFAULT_CONFIG)
        self.invalid = set()
        self.load_error = None
        self._lock = threading.RLock()

    def load(self):
        with self._lock:
            self.load_error = None
            raw = {}
            try:
                with open(self.path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if not isinstance(raw, dict):
                    raw = {}
                    self.load_error = ("error", "Некорректный формат конфигурации: ожидался JSON-объект")
            except FileNotFoundError:
                self.load_error = ("warning", f"Файл {self.path} не найден")
            except json.JSONDecodeError:
                self.load_error = ("error", "Некорректный формат JSON файла")
            except Exception as e:
                self.load_error = ("error", f"Ошибка загрузки конфига: {e}")

            self.data, self.invalid = sanitize(raw)
            if self.invalid and self.load_error is None:
                self.load_error = (
                    "warning",
                    "Некорректные значения в конфигурации заменены значениями по умолчанию:\n"
                    + ", ".join(sorted(self.invalid)),
                )
            return self

    def get(self, section, key=None, default=None):
        with self._lock:
            value = self.data.get(section, {})
            if key is None:
                return value
            return value.get(key, default) if isinstance(value, dict) else default

    @property
    def auth_token(self):
        return self.get("authentication_config", "token", "")

    def chunk_size_range(self):
        r = self.get("values_config", "chunk_size_range", [1024, 10485760])
        return min(r), max(r)

    def timeout_range(self):
        r = self.get("values_config", "timeout_range", [1, 300])
        return min(r), max(r)

    def resolve_download_dir(self, value=None):
        if value is None:
            value = self.get("paths_config", "download_dir", "downloads")
        path = Path(value)
        if not path.is_absolute():
            base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path.cwd()
            path = base / path
        return path.resolve()

    def save_values(self, changes):
        """Проверяет и атомарно записывает значения вида {"секция.ключ": значение}.

        Бросает ConfigError при некорректном значении и OSError при ошибке записи.
        """
        clean = {}
        for key_path, value in changes.items():
            field = FIELDS.get(key_path)
            if field is not None:
                try:
                    value = field.coerce(value)
                except ValueError as e:
                    raise ConfigError(key_path, str(e)) from None
            elif not all(key_path.split(".")):
                raise ConfigError(key_path, "Некорректный ключ")
            clean[key_path] = value

        with self._lock:
            base = self._read_base()
            for key_path, value in clean.items():
                _set_path(base, key_path, value)
            self._write(base)
            self.data, self.invalid = sanitize(base)

    def save_value(self, key_path, value):
        try:
            self.save_values({key_path: value})
        except (ValueError, OSError):
            return

    def save_connection_info(self, ip, port, explicit_port=True):
        try:
            self.save_values({
                "input_save_config.ip": str(ip),
                "input_save_config.port": str(port) if explicit_port else "",
            })
        except (ValueError, OSError):
            return

    def _read_base(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                base = json.load(f)
            if isinstance(base, dict):
                return base
        except FileNotFoundError:
            return copy.deepcopy(self.data)
        except Exception:
            pass
        self._backup_corrupt_file()
        return copy.deepcopy(self.data)

    def _backup_corrupt_file(self):
        backup = self.path.with_name(self.path.name + ".bak")
        try:
            if self.path.is_file() and not backup.exists():
                shutil.copy2(self.path, backup)
        except OSError:
            pass

    def _write(self, data):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=self.path.name + ".", suffix=".tmp", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_name, self.path)
        except BaseException:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise
