# Тестирование

> _English version: [docs/translations/TESTING-en.md](translations/TESTING-en.md)._

Тесты написаны на стандартном `unittest`. Устанавливать ничего не нужно, хватит Python 3.12 и зависимостей из `requirements.txt`.

## Запуск

Команды выполняются из корня проекта:

```powershell
# все тесты
python -m unittest discover -s tests -t . -v

# один файл
python -m unittest tests.test_protocol_messages

# один класс или один тест
python -m unittest tests.test_storage_and_formatting.StorageTests
python -m unittest tests.test_storage_and_formatting.StorageTests.test_is_safe_path
```

Пакет `tests/__init__.py` сам добавляет `src` в `sys.path`, поэтому `PYTHONPATH` задавать не нужно. Флаг `-t .` обязателен, иначе этот путь не подключится.

## Что покрыто

| Файл                                   | Что проверяет                                                                                                                                                    |
| -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `tests/test_protocol_limits.py`        | Лимиты протокола, имена файлов, скачивание, лимитер авторизации, лимиты сессий и клиентов, таймаут рукопожатия, загрузка секций конфигурации, безопасность логов |
| `tests/test_protocol_messages.py`      | Сборка кадров и JSON-сообщений, неполные чтения из сокета, битый JSON, проверка размера чанка, хеши MD5/SHA-256                                                  |
| `tests/test_storage_and_formatting.py` | Безопасные пути, список файлов, очистка temp, лимит количества файлов и форматирование размеров и дат в GUI                                                      |
| `tests/test_version_check.py`          | Проверка версии клиента на сервере и клиенте, загрузка списка допустимых версий из конфигурации                                                                  |

## Как добавить тест

1. Создайте `tests/test_<тема>.py`. Файл должен начинаться с `test_`, иначе `discover` его не найдёт.
2. Импортируйте модули от корня `src`, например `from protocol.protocol import ok`.
3. Наследуйте класс от `unittest.TestCase`, а методы называйте `test_*`.
4. Для файлов используйте `tempfile.TemporaryDirectory()`, для сокетов `unittest.mock.Mock` или простую заглушку с `recv` и `sendall`. Реальная сеть и настоящие каталоги с данными не нужны.

## Замечания

- Тесты не запускают GUI и не открывают порты. В тестах GUI подгружается только `client.gui.formatting`.
- Проверки имён вроде `aux.txt` зависят от правил самого проекта (`protocol/filenames.py`), а не от ОС. Но на Windows создать файл с таким именем нельзя, поэтому в тестах хранилища такие файлы не создаются.
