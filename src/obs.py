"""OBS preko obs-websocket (ugradjen od OBS 28: Tools > WebSocket Server Settings): gasenje strima na kraju.

U .env: OBS_WS_PASSWORD (lozinka iz tog prozora; prazno ako je provera iskljucena) i, po potrebi, OBS_WS_PORT
(podrazumevano 4455). Sve funkcije vracaju razlog neuspeha kao tekst - strim se tada gasi rucno.
"""

import asyncio
import base64
import hashlib
import json
import logging
import os

import websockets

log = logging.getLogger(__name__)

DEFAULT_PORT = 4455
TIMEOUT_SECONDS = 10.0


def _url() -> str:
    port = os.getenv("OBS_WS_PORT", "").strip() or str(DEFAULT_PORT)
    return f"ws://127.0.0.1:{port}"


def auth_string(password: str, salt: str, challenge: str) -> str:
    """Odgovor na izazov iz Hello poruke (obs-websocket 5, odeljak Authentication)."""
    secret = base64.b64encode(hashlib.sha256((password + salt).encode("utf-8")).digest()).decode("ascii")
    return base64.b64encode(hashlib.sha256((secret + challenge).encode("utf-8")).digest()).decode("ascii")


async def request(request_type: str, url: str | None = None, password: str | None = None,
                  timeout: float = TIMEOUT_SECONDS) -> tuple[dict | None, str | None]:
    """Jedan zahtev OBS-u: (responseData, None) ili (None, razlog)."""
    url = url or _url()
    password = os.getenv("OBS_WS_PASSWORD", "") if password is None else password
    try:
        async with asyncio.timeout(timeout):
            async with websockets.connect(url, subprotocols=["obswebsocket.json"]) as ws:
                hello = json.loads(await ws.recv())
                identify = {"rpcVersion": 1}
                challenge = (hello.get("d") or {}).get("authentication")
                if challenge:
                    if not password:
                        return None, "OBS trazi lozinku (OBS_WS_PASSWORD u .env)"
                    identify["authentication"] = auth_string(password, challenge["salt"], challenge["challenge"])
                await ws.send(json.dumps({"op": 1, "d": identify}))
                if json.loads(await ws.recv()).get("op") != 2:
                    return None, "OBS nije prihvatio vezu"
                await ws.send(json.dumps({"op": 6, "d": {"requestType": request_type, "requestId": "lumi"}}))
                while True:
                    message = json.loads(await ws.recv())
                    data = message.get("d") or {}
                    if message.get("op") == 7 and data.get("requestId") == "lumi":
                        status = data.get("requestStatus") or {}
                        if status.get("result"):
                            return data.get("responseData") or {}, None
                        return None, status.get("comment") or f"OBS je odbio (kod {status.get('code')})"
    except TimeoutError:
        return None, "OBS nije odgovorio"
    except websockets.ConnectionClosed as exc:
        return None, "OBS je prekinuo vezu (pogresna lozinka?)" if exc.rcvd and exc.rcvd.code == 4009 else str(exc)
    except (OSError, websockets.WebSocketException) as exc:
        return None, f"nema veze sa OBS-om na {url} - ukljuci Tools > WebSocket Server Settings ({exc.__class__.__name__})"


async def stop_stream(**kwargs) -> str | None:
    """Gasi strim u OBS-u. None = ugasen; inace razlog (strim se tada gasi rucno)."""
    _, error = await request("StopStream", **kwargs)
    return error


async def stream_status(**kwargs) -> tuple[bool | None, str | None]:
    """(da li strim ide, razlog ako OBS nije dostupan) - za preflight."""
    data, error = await request("GetStreamStatus", **kwargs)
    return (None, error) if data is None else (bool(data.get("outputActive")), None)
