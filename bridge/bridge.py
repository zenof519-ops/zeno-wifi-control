#!/usr/bin/env python3
"""Zeno WiFi Control local bridge — read-only MiFi integration.

The service listens only on 127.0.0.1. Router credentials stay in RAM and are
cleared when the process exits or /api/logout is called. No block/unblock
commands are implemented in this version.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock
from typing import Any

HOST = "127.0.0.1"
PORT = 8765
ROUTER = "http://192.168.1.1"
ALLOWED_ORIGINS = {
    "https://zenof519-ops.github.io",
    "http://127.0.0.1:8765",
    "http://localhost:8765",
}

_state_lock = Lock()
_credentials: dict[str, str] | None = None


def _json_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


def _as_list(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]
    if isinstance(value, dict):
        if all(isinstance(v, dict) for v in value.values()):
            return list(value.values())
        return [value]
    return []


def _find_key(value: Any, wanted: str) -> Any:
    if isinstance(value, dict):
        if wanted in value:
            return value[wanted]
        for child in value.values():
            found = _find_key(child, wanted)
            if found is not None:
                return found
    elif isinstance(value, list):
        for child in value:
            found = _find_key(child, wanted)
            if found is not None:
                return found
    return None


def _router_data(username: str, password: str) -> dict[str, Any]:
    """Read the MiFi device-management JSON using HTTP Digest authentication."""
    password_manager = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    password_manager.add_password(None, ROUTER, username, password)
    digest = urllib.request.HTTPDigestAuthHandler(password_manager)
    opener = urllib.request.build_opener(digest)
    stamp = str(int(time.time() * 1000))
    query = urllib.parse.urlencode({
        "method": "get",
        "module": "duster",
        "file": "json_device_management_info" + stamp,
    })
    request = urllib.request.Request(
        ROUTER + "/xml_action.cgi?" + query,
        headers={"Accept": "application/json", "X-Requested-With": "XMLHttpRequest"},
        method="GET",
    )
    with opener.open(request, timeout=10) as response:
        raw = response.read(2_000_000).decode("utf-8", errors="replace").strip()

    # Some embedded interfaces prefix JSON responses with an anti-hijacking token.
    for prefix in (")]}'", "while(1);", "for(;;);"):
        if raw.startswith(prefix):
            raw = raw[len(prefix):].lstrip(" \r\n;")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Le MiFi a répondu, mais son contenu n'est pas un JSON reconnu.") from exc

    clients = _find_key(payload, "client_list")
    known = _find_key(payload, "known_devices_list")
    if clients is None and known is None:
        raise RuntimeError("Réponse reçue, mais les listes d'appareils attendues sont absentes.")
    return {
        "client_list": _as_list(clients),
        "known_devices_list": _as_list(known),
        "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "ZenoWiFiBridge/0.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        # Do not log request bodies or credentials.
        print("%s - %s" % (self.address_string(), fmt % args))

    def _cors(self) -> None:
        origin = self.headers.get("Origin")
        if origin in ALLOWED_ORIGINS:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def _send(self, status: int, data: Any) -> None:
        body = _json_bytes(data)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        return origin is None or origin in ALLOWED_ORIGINS

    def _read_body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length < 0 or length > 8192:
            raise ValueError("Requête trop volumineuse.")
        raw = self.rfile.read(length)
        value = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(value, dict):
            raise ValueError("Format de requête invalide.")
        return value

    def do_OPTIONS(self) -> None:
        if not self._origin_allowed():
            self._send(403, {"ok": False, "error": "Origine non autorisée."})
            return
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        if not self._origin_allowed():
            self._send(403, {"ok": False, "error": "Origine non autorisée."})
            return
        if self.path == "/api/health":
            with _state_lock:
                ready = _credentials is not None
            self._send(200, {"ok": True, "service": "Zeno WiFi Bridge", "authenticated": ready})
            return
        if self.path == "/api/devices":
            with _state_lock:
                creds = dict(_credentials) if _credentials else None
            if not creds:
                self._send(401, {"ok": False, "error": "Connecte-toi d'abord au MiFi depuis le tableau de bord."})
                return
            try:
                data = _router_data(creds["username"], creds["password"])
                self._send(200, {"ok": True, **data})
            except Exception as exc:
                self._send(502, {"ok": False, "error": str(exc)})
            return
        if self.path == "/":
            self._send(200, {
                "service": "Zeno WiFi Bridge",
                "version": "0.1",
                "endpoints": ["/api/health", "/api/connect", "/api/devices", "/api/logout"],
                "mode": "read-only",
            })
            return
        self._send(404, {"ok": False, "error": "Route inconnue."})

    def do_POST(self) -> None:
        global _credentials
        if not self._origin_allowed():
            self._send(403, {"ok": False, "error": "Origine non autorisée."})
            return
        if self.path == "/api/logout":
            with _state_lock:
                _credentials = None
            self._send(200, {"ok": True, "authenticated": False})
            return
        if self.path != "/api/connect":
            self._send(404, {"ok": False, "error": "Route inconnue."})
            return
        try:
            body = self._read_body()
            username = str(body.get("username", "")).strip()
            password = str(body.get("password", ""))
            if not username or not password:
                self._send(400, {"ok": False, "error": "Nom d'utilisateur et mot de passe requis."})
                return
            # Validate first; keep credentials only after a successful router response.
            data = _router_data(username, password)
            with _state_lock:
                _credentials = {"username": username, "password": password}
            self._send(200, {"ok": True, **data})
        except json.JSONDecodeError:
            self._send(400, {"ok": False, "error": "JSON invalide."})
        except Exception as exc:
            self._send(502, {"ok": False, "error": str(exc)})


def main() -> None:
    print("Zeno WiFi Bridge — lecture seule")
    print("Ouvre Zeno WiFi Control sur ce même PC, puis connecte-toi au MiFi.")
    print("Service local : http://127.0.0.1:%d" % PORT)
    print("Les identifiants restent en mémoire et sont effacés à l'arrêt.")
    print("Aucune commande Bloquer/Activer n'est exposée.")
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêt du service.")
    finally:
        with _state_lock:
            global _credentials
            _credentials = None
        server.server_close()


if __name__ == "__main__":
    main()
