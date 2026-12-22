"""A stand-in for a model server. It checks how the client talks, not what a model answers."""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from typing import Any


@dataclass
class Server:
    """Answers every request with the same reply, and keeps what it was sent."""

    status: int = 200
    message: dict[str, Any] = field(default_factory=lambda: {"content": '{"ok": true}'})
    delay_s: float = 0
    paths: list[str] = field(default_factory=list)
    bodies: list[dict[str, Any]] = field(default_factory=list)
    headers: list[dict[str, str]] = field(default_factory=list)
    # Answered first, one per request: (status, message, response headers).
    queue: list[tuple[int, dict[str, Any], dict[str, str]]] = field(default_factory=list)
    url: str = ""


@contextmanager
def serve() -> Iterator[Server]:
    state = Server()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            state.paths.append(self.path)
            state.bodies.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            state.headers.append(dict(self.headers))
            time.sleep(state.delay_s)
            status, message, extra = (
                state.queue.pop(0) if state.queue else (state.status, state.message, {})
            )
            usage = {"prompt_tokens": 11, "completion_tokens": 7}
            data = json.dumps({"choices": [{"message": message}], "usage": usage}).encode()
            self.send_response(status)
            for name, value in extra.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_: Any) -> None:
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=http.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{http.server_port}/v1"
    yield state
    http.shutdown()
    http.server_close()
