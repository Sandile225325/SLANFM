import hashlib
import json
import struct

DEFAULT_PORT = 6666
DEFAULT_CHUNK_SIZE = 64 * 1024
DEFAULT_MAX_FILE_SIZE = 2 * 1024 * 1024 * 1024
DEFAULT_TIMEOUT = 120
DEFAULT_MAX_JSON_SIZE = 1024 * 1024
MAX_INIT_SIZE = 64 * 1024
MAX_RESPONSE_SIZE = 16 * 1024 * 1024

HEADER_FORMAT = ">I"
HEADER_SIZE = 4

RECV_BLOCK_SIZE = 64 * 1024
HASH_BLOCK_SIZE = 64 * 1024

TLS_HANDSHAKE_BYTE = 0x16


class Command:
    HELLO = "hello"
    AUTH = "auth"
    LIST = "list"
    UPLOAD = "upload"
    DOWNLOAD = "download"
    DELETE = "delete"
    INFO = "info"
    PING = "ping"
    DISCONNECT = "disconnect"


class Status:
    SUCCESS = "success"
    ERROR = "error"
    READY = "ready"


class MessageType:
    INIT = "init"


class ProtocolError(ValueError):
    pass


class MessageTooLarge(ProtocolError):
    pass


class InvalidMessage(ProtocolError):
    pass


class InvalidChunk(ProtocolError):
    pass


def ok(**fields):
    return {"status": Status.SUCCESS, **fields}


def error(message, **fields):
    return {"status": Status.ERROR, "message": message, **fields}


def ready(**fields):
    return {"status": Status.READY, **fields}


def recv_exact(sock, length):
    data = bytearray()
    while len(data) < length:
        chunk = sock.recv(min(RECV_BLOCK_SIZE, length - len(data)))
        if not chunk:
            raise ConnectionError("Соединение разорвано")
        data += chunk
    return bytes(data)


def send_message(sock, data):
    payload = json.dumps(data).encode("utf-8")
    sock.sendall(struct.pack(HEADER_FORMAT, len(payload)) + payload)


def recv_message(sock, max_size=DEFAULT_MAX_JSON_SIZE):
    length = recv_chunk_size(sock)
    if length > max_size:
        raise MessageTooLarge("Слишком большое сообщение")
    payload = recv_exact(sock, length)
    try:
        message = json.loads(payload.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise InvalidMessage("Некорректное JSON-сообщение") from exc
    if not isinstance(message, dict):
        raise InvalidMessage("Ожидался JSON-объект")
    return message


def send_chunk(sock, data):
    sock.sendall(struct.pack(HEADER_FORMAT, len(data)))
    sock.sendall(data)


def recv_chunk_size(sock):
    return struct.unpack(HEADER_FORMAT, recv_exact(sock, HEADER_SIZE))[0]


def check_chunk_size(chunk_size, max_chunk_size, remaining):
    if chunk_size == 0:
        raise InvalidChunk("Пустой чанк")
    if chunk_size > max_chunk_size:
        raise InvalidChunk(f"Размер чанка {chunk_size} превышает допустимый {max_chunk_size}")
    if chunk_size > remaining:
        raise InvalidChunk(f"Размер чанка {chunk_size} превышает оставшийся {remaining}")


def compute_hashes(path):
    md5_hash = hashlib.md5()
    sha256_hash = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(HASH_BLOCK_SIZE), b""):
            md5_hash.update(block)
            sha256_hash.update(block)
    return md5_hash.hexdigest(), sha256_hash.hexdigest()
