from dataclasses import dataclass


class AddressError(ValueError):
    pass


@dataclass
class Address:
    host: str
    port: int
    explicit_port: bool


def parse_address(user_input, default_port):
    host = user_input
    port = default_port
    explicit_port = False

    if user_input.startswith("["):
        end = user_input.find("]")
        if end == -1:
            raise AddressError("Некорректный адрес. Формат: [IPv6]:порт")

        host = user_input[1:end]
        rest = user_input[end + 1:]

        if rest.startswith(":"):
            port_str = rest[1:].strip()
            if not port_str:
                raise AddressError("После ':' укажите порт")
            port = _parse_port(port_str)
            explicit_port = True
        elif rest:
            raise AddressError("Некорректный адрес. Формат: [IPv6]:порт")

    elif user_input.count(":") == 1:
        host_part, port_str = user_input.rsplit(":", 1)
        if not host_part or not port_str:
            raise AddressError("Некорректный адрес. Формат: IP:порт")
        port = _parse_port(port_str)
        host = host_part
        explicit_port = True

    if not (1 <= port <= 65535):
        raise AddressError("Порт должен быть в диапазоне 1..65535")

    return Address(host, port, explicit_port)


def _parse_port(port_str):
    try:
        return int(port_str)
    except ValueError:
        raise AddressError(f"Некорректный порт: {port_str}")
