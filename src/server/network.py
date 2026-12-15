import logging
import socket
import ssl
import sys
from pathlib import Path

from protocol.protocol import TLS_HANDSHAKE_BYTE
from server.paths import config_path

TLS_PEEK_TIMEOUT = 1.0
TLS_HANDSHAKE_TIMEOUT = 10.0


def enable_keepalive(sock, idle=60, interval=10, count=3):
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    except OSError:
        return

    if sys.platform.startswith("win"):
        try:
            sock.ioctl(socket.SIO_KEEPALIVE_VALS, (1, idle * 1000, interval * 1000))
        except (AttributeError, OSError):
            pass
        return

    keepidle = getattr(socket, "TCP_KEEPIDLE", None)
    if keepidle is None:
        keepidle = getattr(socket, "TCP_KEEPALIVE", None)
    keepintvl = getattr(socket, "TCP_KEEPINTVL", None)
    keepcnt = getattr(socket, "TCP_KEEPCNT", None)

    for opt, value in ((keepidle, idle), (keepintvl, interval), (keepcnt, count)):
        if opt is None:
            continue
        try:
            sock.setsockopt(socket.IPPROTO_TCP, opt, value)
        except OSError:
            pass


def create_ssl_context(cert_file, key_file):
    try:
        cert_path = Path(cert_file)
        key_path = Path(key_file)
        if not cert_path.is_file() or not key_path.is_file():
            cert_path = config_path(cert_file)
            key_path = config_path(key_file)

        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert_path, key_path)
        return context
    except Exception as e:
        logging.error(f"Ошибка загрузки TLS сертификата: {e}")
        raise


def negotiate_tls(client_socket, ssl_context, peer, timeout):
    if ssl_context is None:
        client_socket.settimeout(timeout)
        return client_socket, False

    try:
        client_socket.settimeout(TLS_PEEK_TIMEOUT)
        first_byte = client_socket.recv(1, socket.MSG_PEEK)
    except socket.timeout:
        first_byte = b""
        logging.warning(f"Клиент {peer}: таймаут ожидания TLS ClientHello")
    except OSError as e:
        logging.warning(f"Клиент {peer}: ошибка при проверке TLS: {e}")
        close_quietly(client_socket)
        return None

    if not (first_byte and first_byte[0] == TLS_HANDSHAKE_BYTE):
        client_socket.settimeout(timeout)
        return client_socket, False

    try:
        client_socket.settimeout(min(timeout, TLS_HANDSHAKE_TIMEOUT))
        tls_socket = ssl_context.wrap_socket(client_socket, server_side=True)
        tls_socket.settimeout(timeout)
        return tls_socket, True
    except (ssl.SSLError, OSError) as e:
        logging.warning(f"TLS-рукопожатие с {peer} не удалось: {e}")
        close_quietly(client_socket)
        return None


def is_port_available(host, port):
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as test_sock:
            test_sock.bind((host, port))
        return True
    except OSError:
        logging.warning(f"Порт {port} недоступен.")
        return False


def close_quietly(sock):
    try:
        sock.close()
    except Exception:
        pass
