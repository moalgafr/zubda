"""Starting and stopping the app from a terminal, the way start.bat and run.sh do."""

import signal
import socket

import pytest
from zubda.__main__ import main
from zubda.config import get_settings


@pytest.fixture(autouse=True)
def own_data(monkeypatch, tmp_path):
    monkeypatch.setenv("ZUBDA_DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def free_port(host="127.0.0.1"):
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    with socket.create_server((host, 0), family=family) as s:
        return s.getsockname()[1]


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_opens_the_browser_when_ready_and_stops_without_a_fuss(host, monkeypatch, capsys):
    try:
        port = free_port(host)
    except OSError:
        pytest.skip(f"this computer has no {host}")
    opened = []

    def browser(url):
        opened.append(url)
        signal.raise_signal(signal.SIGINT)  # as if someone pressed Ctrl+C

    monkeypatch.setattr("webbrowser.open", browser)
    assert main(["serve", "--host", host, "--port", str(port), "--open"]) == 0
    assert opened == [f"http://localhost:{port}"]
    assert f"Zubda is running at http://localhost:{port}" in capsys.readouterr().out


def test_a_taken_port_is_explained(capsys):
    with socket.create_server(("127.0.0.1", 0)) as other:
        port = other.getsockname()[1]
        assert main(["serve", "--port", str(port)]) == 1
    said = capsys.readouterr().err
    assert f"Port {port} is taken" in said
    assert "ZUBDA_PORT" in said


def test_a_start_that_fails_is_reported(monkeypatch):
    """start.bat keeps its window open on an error, so that the reason can be read."""

    def broken():
        raise RuntimeError("no database")

    monkeypatch.setattr("zubda.api.create_app", broken)
    with pytest.raises((RuntimeError, SystemExit)) as e:
        main(["serve", "--port", str(free_port())])
    assert getattr(e.value, "code", 1) != 0
