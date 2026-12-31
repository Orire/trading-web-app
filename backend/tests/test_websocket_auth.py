import socket
import threading
import time

import socketio
import uvicorn

from app.auth import authenticate_token
from app.main import app
from tests.conftest import TEST_PASSWORD, TEST_USERNAME, login


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def test_socket_helpers_reject_missing_tokens():
    assert authenticate_token(None) is None
    assert authenticate_token("invalid") is None


def test_socket_connection_requires_authentication(client):
    token = login(client, TEST_USERNAME, TEST_PASSWORD)
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started

    try:
        denied = socketio.Client()
        denied_connected = False
        try:
            denied.connect(
                f"http://127.0.0.1:{port}",
                socketio_path="socket.io",
                transports=["polling"],
                wait_timeout=3,
            )
            denied_connected = denied.connected
        except Exception:
            denied_connected = False
        finally:
            if denied.connected:
                denied.disconnect()
        assert denied_connected is False

        allowed = socketio.Client()
        allowed.connect(
            f"http://127.0.0.1:{port}",
            socketio_path="socket.io",
            transports=["polling"],
            auth={"token": token},
            wait_timeout=3,
        )
        assert allowed.connected
        allowed.emit("subscribe", {"room": "signals"})
        allowed.disconnect()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
