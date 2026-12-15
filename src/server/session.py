import logging
import socket
import time

from protocol.protocol import (
    Command,
    InvalidChunk,
    InvalidMessage,
    MessageTooLarge,
    MessageType,
    error,
    ok,
    recv_message,
    send_message,
)
from server.network import close_quietly, negotiate_tls


class _DeadlineSocket:
    """Proxy that limits every receive to the remaining handshake budget."""

    def __init__(self, sock, deadline):
        self._sock = sock
        self._deadline = deadline

    def __getattr__(self, name):
        return getattr(self._sock, name)

    def recv(self, size, *args):
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise socket.timeout("Таймаут аутентификации")
        self._sock.settimeout(remaining)
        return self._sock.recv(size, *args)


class ClientSession:
    def __init__(self, sock, address, ssl_context, config, limiter, handler, counter, auth_counter):
        self.sock = sock
        self.address = address
        self.ssl_context = ssl_context
        self.is_tls = False
        self.config = config
        self.limiter = limiter
        self.handler = handler
        self.counter = counter
        self.auth_counter = auth_counter
        self.ip = address[0]
        self.peer = f"{address[0]}:{address[1]}"

    def run(self):
        connected = False
        counted = False
        pending = False
        auth_required = bool(self.config.auth_token)
        try:
            if auth_required:
                pending = self.auth_counter.try_acquire()
                if not pending:
                    self._send_quietly({
                        "type": MessageType.INIT,
                        **error("Сервер перегружен: слишком много одновременных попыток входа. Попробуйте позже"),
                    })
                    logging.warning(
                        f"Клиент {self.peer} отклонён: достигнут лимит сессий аутентификации "
                        f"({self.auth_counter.count}/{self.config.max_pending_sessions})"
                    )
                    return

            if not self._negotiate_tls():
                return

            if self.config.tls_enabled and not self.is_tls:
                send_message(self.sock, self._init_message(tls_required=True))
                logging.warning(f"Клиент {self.peer} отклонён: требуется TLS-соединение")
                return

            if not auth_required:
                counted = self.counter.try_acquire()
                if not counted:
                    self._reject_limit_reached()
                    return

            handshake = _DeadlineSocket(self.sock, time.monotonic() + self.config.handshake_timeout)
            send_message(self.sock, self._init_message(tls_required=False))

            if not self._check_client_version(handshake):
                return

            if auth_required:
                if not self._authenticate(handshake):
                    return
                counted = self.counter.try_acquire()
                if not counted:
                    self._send_quietly(
                        error("Сервер перегружен: достигнут лимит клиентов", max_clients=self.config.clients_limit)
                    )
                    logging.warning(
                        f"Клиент {self.peer} отклонён: достигнут лимит клиентов "
                        f"({self.counter.count}/{self.config.clients_limit})"
                    )
                    return
                self.auth_counter.release()
                pending = False
                send_message(self.sock, ok(message="Аутентификация успешна"))
                logging.info(f"Клиент {self.peer} успешно подключён и аутентифицирован")
            else:
                logging.info(f"Клиент {self.peer} подключён")
            connected = True

            self.sock.settimeout(None)
            self._command_loop()

        except socket.timeout:
            logging.warning(f"Таймаут аутентификации с {self.peer}")
        except ConnectionError:
            pass
        except Exception as e:
            logging.error(f"Ошибка с клиентом {self.peer}: {e}", exc_info=True)
        finally:
            close_quietly(self.sock)
            if pending:
                self.auth_counter.release()
            if counted:
                self.counter.release()
            if connected:
                logging.info(f"Клиент {self.peer} отключён")

    def _negotiate_tls(self):
        context = self.ssl_context if self.config.tls_enabled else None
        result = negotiate_tls(self.sock, context, self.peer, self.config.timeout)
        if result is None:
            return False
        self.sock, self.is_tls = result
        return True

    def _init_message(self, tls_required):
        cfg = self.config
        return {
            "type": MessageType.INIT,
            "chunk_size": cfg.chunk_size,
            "max_file_size": cfg.max_file_size,
            "timeout": cfg.timeout,
            "auth_required": bool(cfg.auth_token),
            "tls_required": tls_required,
            "version_check": bool(cfg.allowed_client_versions),
        }

    def _reject_limit_reached(self):
        logging.warning(
            f"Клиент {self.peer} отклонён: достигнут лимит "
            f"({self.counter.count}/{self.config.clients_limit})"
        )
        self._send_quietly({
            "type": MessageType.INIT,
            **error("Сервер перегружен: достигнут лимит клиентов", max_clients=self.config.clients_limit),
        })

    def _send_quietly(self, data):
        try:
            send_message(self.sock, data)
        except Exception:
            pass

    def _check_client_version(self, sock=None):
        if sock is None:
            sock = self.sock
        allowed = self.config.allowed_client_versions
        if not allowed:
            return True

        try:
            command = recv_message(sock, max_size=self.config.max_json_size)
        except MessageTooLarge:
            self._send_quietly(error("Слишком большое сообщение"))
            return False
        except InvalidMessage:
            self._send_quietly(error("Несовместимый формат сообщения"))
            return False

        version = command.get("version")
        if command.get("command") != Command.HELLO or not isinstance(version, str) or not version.strip():
            self._reject_client_version(None)
            return False

        version = version.strip()
        if version not in allowed:
            self._reject_client_version(version)
            return False

        send_message(self.sock, ok(message="Версия клиента поддерживается"))
        return True

    def _reject_client_version(self, version):
        allowed = self.config.allowed_client_versions
        shown = version or "не определена"
        message = (
            f"Версия клиента ({shown}) не поддерживается сервером. "
            f"Допустимые версии: {', '.join(allowed)}. Обновите клиент."
        )
        self._send_quietly(error(message, allowed_versions=allowed))
        logging.warning(f"Клиент {self.peer} отклонён: версия {shown}, допустимые версии: {', '.join(allowed)}")

    def _authenticate(self, sock=None):
        if sock is None:
            sock = self.sock
        cfg = self.config

        problem = None
        command = None
        try:
            command = recv_message(sock, max_size=cfg.max_json_size)
        except MessageTooLarge:
            problem = "Слишком большое сообщение"
        except InvalidMessage:
            problem = "Несовместимый формат сообщения"

        token = None
        if not problem:
            if command.get("command") != Command.AUTH:
                problem = "Требуется аутентификация"
            elif not isinstance(command.get("token", ""), str):
                problem = "Некорректный формат пароля"
            else:
                token = command.get("token", "")

        attempt = self.limiter.verify(self.ip, token)
        if not attempt.allowed:
            self._send_quietly(error("Слишком много попыток аутентификации.", retry_after=attempt.retry_after))
            logging.warning(f"Аутентификация с {self.ip} отклонена: блокировка, осталось {attempt.retry_after}с")
            return False

        if problem:
            self._auth_fail(problem)
            self._log_lockouts(attempt)
            return False

        if not attempt.authenticated:
            self._reject_bad_token(attempt)
            return False

        return True

    def _auth_fail(self, message):
        self._send_quietly(error(message))
        return False

    def _reject_bad_token(self, attempt):
        if self.config.auth_failure_delay > 0:
            time.sleep(self.config.auth_failure_delay)

        if attempt.lockout:
            response = error(
                f"Слишком много неверных попыток. Блокировка на {attempt.lockout} с.",
                retry_after=attempt.lockout,
            )
        else:
            message = "Неверный пароль"
            if self.config.auth_rate_limit_enabled and attempt.attempts_left > 0:
                message += f". Осталось попыток: {attempt.attempts_left}"
            response = error(message)
        self._send_quietly(response)

        logging.warning(f"Неудачная аутентификация с {self.ip}")
        self._log_lockouts(attempt)

    def _log_lockouts(self, attempt):
        for message in attempt.lockout_messages:
            logging.warning(message)

    def _command_loop(self):
        timeout = self.config.timeout
        while True:
            try:
                command = recv_message(self.sock, max_size=self.config.max_json_size)
                cmd = command.get("command")

                if cmd == Command.DISCONNECT:
                    break

                action = self._dispatch_table().get(cmd)
                if action is None:
                    send_message(self.sock, error("Сервер не поддерживает эту команду"))
                    continue

                self.sock.settimeout(timeout)
                action(command)
                self.sock.settimeout(None)
            except InvalidMessage:
                logging.error(f"Ошибка декодирования JSON от {self.peer}")
                self._send_quietly(error("Несовместимый формат сообщения"))
                break
            except MessageTooLarge:
                logging.warning(f"Клиент {self.peer} отправил слишком большое сообщение")
                self._send_quietly(error("Слишком большое сообщение"))
                break
            except InvalidChunk as e:
                logging.warning(f"Клиент {self.peer} нарушил протокол передачи файла: {e}")
                self._send_quietly(error("Файл повреждён при передаче"))
                break
            except socket.timeout:
                logging.warning(f"Таймаут при работе с {self.peer}")
                break
            except ConnectionError:
                break
            except Exception as e:
                logging.error(f"Ошибка с клиентом {self.peer}: {e}", exc_info=True)
                self._send_quietly(error("Внутренняя ошибка сервера"))
                break

    def _dispatch_table(self):
        h = self.handler
        s = self.sock
        return {
            Command.LIST: lambda cmd: h.handle_list(s),
            Command.UPLOAD: lambda cmd: h.handle_upload(s, cmd),
            Command.DOWNLOAD: lambda cmd: h.handle_download(s, cmd),
            Command.DELETE: lambda cmd: h.handle_delete(s, cmd),
            Command.INFO: lambda cmd: h.handle_info(s),
            Command.PING: lambda cmd: h.handle_ping(s, self.ip),
        }
