import unicodedata

MAX_FILENAME_BYTES = 255

_ALLOWED_PUNCTUATION = frozenset(" ._-()[]")
_RESERVED_NAMES = frozenset(
    ["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"]
    + [f"COM{i}" for i in "123456789¹²³"]
    + [f"LPT{i}" for i in "123456789¹²³"]
)


def is_valid_filename(name):
    if not isinstance(name, str) or not 1 <= len(name) <= MAX_FILENAME_BYTES:
        return False

    try:
        if len(name.encode("utf-8")) > MAX_FILENAME_BYTES:
            return False
    except UnicodeEncodeError:
        return False

    if name != name.strip() or name.endswith("."):
        return False
    if name.startswith(".") and name.lower().endswith(".slanfm.part"):
        return False

    for ch in name:
        if ch not in _ALLOWED_PUNCTUATION and unicodedata.category(ch)[0] not in "LMN":
            return False

    stem = name.split(".", 1)[0].rstrip(" ").upper()
    return stem not in _RESERVED_NAMES
