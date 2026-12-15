import logging

LOG_FORMAT = "%(asctime)s - %(levelname)s - %(message)s"


def escape_log_text(text):
    if text.isprintable():
        return text
    return "".join(
        ch if ch.isprintable() else ch.encode("unicode_escape").decode("ascii")
        for ch in text
    )


class SafeFormatter(logging.Formatter):
    def format(self, record):
        return escape_log_text(super().format(record))


def setup_logging(level=logging.INFO):
    handler = logging.StreamHandler()
    handler.setFormatter(SafeFormatter(LOG_FORMAT))
    logging.basicConfig(level=level, handlers=[handler])
