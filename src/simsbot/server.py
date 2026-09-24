"""HTTP server koji prima stanje iz igre.

Mod salje POST /v1/state iz svoje pozadinske niti. Server radi u sopstvenoj
niti (stdlib), pa ga Python 3.7 u igri moze zvati obicnim urllib-om.
Slusa samo na 127.0.0.1.
"""

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

log = logging.getLogger(__name__)

MAX_BODY_BYTES = 256 * 1024

# Prima payload iz igre, vraca odgovor koji ide nazad u igru.
StateHandler = Callable[[dict], dict]


def _make_handler(on_state: StateHandler) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = "LumiSimsBot/1"

        def do_GET(self) -> None:
            if self.path == "/v1/health":
                self._send(200, {"ok": True, "name": "lumi-sims-bot"})
            else:
                self._send(404, {"ok": False, "error": "nepoznata putanja"})

        def do_POST(self) -> None:
            if self.path != "/v1/state":
                self._send(404, {"ok": False, "error": "nepoznata putanja"})
                return
            # Web stranica iz browsera ne moze da posalje ovo zaglavlje bez
            # dozvole servera, pa ne moze da se predstavi kao igra.
            if self.headers.get("X-Lumi-Sims") != "1" or not (
                self.headers.get("Content-Type", "").startswith("application/json")
            ):
                self._send(403, {"ok": False, "error": "samo za LUMI Sims mod"})
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY_BYTES:
                self._send(413, {"ok": False, "error": "neispravna velicina"})
                return

            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("ocekivan JSON objekat")
            except ValueError as exc:
                self._send(400, {"ok": False, "error": f"neispravan JSON: {exc}"})
                return

            try:
                reply = on_state(payload)
            except Exception:
                log.exception("Greska pri obradi stanja iz igre.")
                self._send(500, {"ok": False, "error": "greska u botu"})
                return
            self._send(200, reply)

        def _send(self, status: int, body: dict) -> None:
            raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            log.debug("%s - %s", self.address_string(), format % args)

    return Handler


class StateServer:
    def __init__(self, port: int, on_state: StateHandler) -> None:
        self.port = port
        self._httpd = ThreadingHTTPServer(("127.0.0.1", port), _make_handler(on_state))
        self._thread = threading.Thread(
            target=self._httpd.serve_forever, name="sims-state-server", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
