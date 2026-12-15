# Testing

> _Русская версия: [docs/TESTING.md](../TESTING.md)._

The tests are written with the standard `unittest` module. Nothing needs to be installed beyond Python 3.12 and the dependencies from `requirements.txt`.

## Running

Run the commands from the project root:

```powershell
# all tests
python -m unittest discover -s tests -t . -v

# a single file
python -m unittest tests.test_protocol_messages

# a single class or a single test
python -m unittest tests.test_storage_and_formatting.StorageTests
python -m unittest tests.test_storage_and_formatting.StorageTests.test_is_safe_path
```

The `tests/__init__.py` package adds `src` to `sys.path`, so you do not need to set `PYTHONPATH`. The `-t .` flag is required; otherwise that path is not added.

## What is covered

| File                                   | What it checks                                                                                                                                            |
| -------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `tests/test_protocol_limits.py`        | Protocol limits, filenames, downloads, the auth rate limiter, session and client limits, the handshake deadline, sectioned config loading, and log safety |
| `tests/test_protocol_messages.py`      | Frame and JSON message assembly, partial socket reads, malformed JSON, chunk size validation, MD5/SHA-256 hashes                                          |
| `tests/test_storage_and_formatting.py` | Safe paths, file listing, temp cleanup, the file quantity limit, and size/date formatting in the GUI                                                      |
| `tests/test_version_check.py`          | Client version check on the server and client, and loading of the allowed version list from the configuration                                             |

## How to add a test

1. Create `tests/test_<topic>.py`. The filename must start with `test_`, otherwise `discover` will not find it.
2. Import modules relative to the `src` root, for example `from protocol.protocol import ok`.
3. Subclass `unittest.TestCase` and name test methods `test_*`.
4. Use `tempfile.TemporaryDirectory()` for files and `unittest.mock.Mock` or a simple stub with `recv` and `sendall` for sockets. No real network or real data directories are needed.

## Notes

- The tests do not start the GUI and do not open ports. Only `client.gui.formatting` is imported from the GUI tests.
- Checks for names such as `aux.txt` follow the project's own rules (`protocol/filenames.py`), not the OS. However, Windows cannot create a file with that name, so the storage tests do not create such files.
