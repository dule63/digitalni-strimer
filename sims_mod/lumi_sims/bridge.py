"""Veza sa Sims botom (src/sims_bot.py) preko HTTP-a na 127.0.0.1.

Slanje ide iz jedne pozadinske niti, pa igra nikad ne ceka mrezu. Ta nit
ne sme da dira igru - samo salje gotov recnik i pamti odgovor, a glavni tok
igre odgovor preuzima na sledecem tiku.
"""

import json
import queue
import threading
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

from . import log

BOT_URL = "http://127.0.0.1:8770/v1/state"
TIMEOUT_SECONDS = 3


class BotBridge:
    def __init__(self, url=BOT_URL, version="?"):
        self.url = url
        self.version = version
        # Najvise jedno stanje ceka na slanje - ako bot kasni, starije se baca.
        self._outbox = queue.Queue(maxsize=1)
        self._lock = threading.Lock()
        self._reply = None
        self.connected = None  # None = jos nije pokusano
        self.sent = 0
        self.failed = 0
        self.last_ok_at = None
        self.last_error = ""
        self._seq = 0
        self._thread = threading.Thread(target=self._run, name="lumi-bridge", daemon=True)
        self._thread.start()

    def offer(self, state):
        """Predaje stanje za slanje. Ne blokira; ako prethodno jos nije poslato, preskace."""
        self._seq += 1
        payload = {"mod_version": self.version, "seq": self._seq, "state": state}
        try:
            self._outbox.put_nowait(payload)
            return True
        except queue.Full:
            return False

    def take_reply(self):
        """Poslednji odgovor bota (jednom), ili None."""
        with self._lock:
            reply, self._reply = self._reply, None
        return reply

    def _run(self):
        while True:
            payload = self._outbox.get()
            try:
                reply = self._post(payload)
            except Exception as exc:
                self.failed += 1
                self.last_error = str(exc)
                if self.connected is not False:
                    log.info("Sims bot nije dostupan (%s) - pokusavam dalje.", exc)
                self.connected = False
                continue
            self.sent += 1
            self.last_ok_at = time.time()
            if self.connected is not True:
                log.info("Povezan sa Sims botom (%s).", self.url)
            self.connected = True
            with self._lock:
                self._reply = reply

    def _post(self, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = Request(
            self.url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                # Browser ne moze da posalje ovo zaglavlje bez dozvole servera,
                # pa neka web stranica ne moze da se predstavi kao igra.
                "X-Lumi-Sims": "1",
            },
        )
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                raw = response.read().decode("utf-8")
        except URLError as exc:
            raise ConnectionError(getattr(exc, "reason", exc))
        return json.loads(raw) if raw else {}
