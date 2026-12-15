import time

_UNITS = ("B", "KB", "MB", "GB", "TB")


def format_size(size_bytes):
    value = size_bytes
    for unit in _UNITS[:-1]:
        if value < 1024:
            return value, unit
        value //= 1024
    return value, _UNITS[-1]


def format_size_text(size_bytes):
    value, unit = format_size(size_bytes)
    return f"{value} {unit}"


def format_total_size(size_mb):
    if size_mb > 1024:
        return round(size_mb / 1024, 2), "GB"
    return round(size_mb), "MB"


def format_modified(value):
    if isinstance(value, (int, float)):
        try:
            return time.strftime("%d.%m.%Y %H:%M", time.localtime(float(value)))
        except Exception:
            return str(value)
    if isinstance(value, str) and value:
        return value
    return "неизвестно"


def parse_modified(date_str):
    try:
        if date_str and date_str != "неизвестно":
            parts = date_str.split()
            if len(parts) >= 2:
                day, month, year = parts[0].split(".")
                return time.mktime(time.strptime(f"{year}-{month}-{day} {parts[1]}", "%Y-%m-%d %H:%M"))
    except Exception:
        return 0
    return 0
