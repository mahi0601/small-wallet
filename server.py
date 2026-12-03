from __future__ import annotations

import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from wallet import Wallet, WalletError


wallet = Wallet(os.environ.get("WALLET_DB", "wallet.db"))


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: dict) -> None:
        encoded = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length) or b"{}")
        except ValueError as exc:
            raise WalletError("request body must be valid JSON") from exc
        if not isinstance(payload, dict):
            raise WalletError("request body must be a JSON object")
        return payload

    def _run(self, action) -> None:
        try:
            self._send(200, action())
        except WalletError as exc:
            self._send(exc.status, {"error": str(exc)})
        except KeyError as exc:
            self._send(400, {"error": f"missing field: {exc.args[0]}"})

    def do_GET(self) -> None:
        match = re.fullmatch(r"/accounts/([^/]+)/balance", urlparse(self.path).path)
        if not match:
            self._send(404, {"error": "not found"})
            return
        self._run(lambda: wallet.balance(match.group(1)))

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/accounts":
            self._run(wallet.create_account)
            return
        match = re.fullmatch(r"/accounts/([^/]+)/deposits", path)
        if match:
            self._run(lambda: wallet.deposit(match.group(1), self._body()["amount_paise"]))
            return
        if path == "/transfers":
            def transfer():
                body = self._body()
                return wallet.transfer(
                    body["from_account_id"],
                    body["to_account_id"],
                    body["amount_paise"],
                    self.headers.get("Idempotency-Key"),
                )
            self._run(transfer)
            return
        self._send(404, {"error": "not found"})

    def log_message(self, fmt: str, *args) -> None:
        print("%s - %s" % (self.address_string(), fmt % args))


if __name__ == "__main__":
    host = os.environ.get("WALLET_HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Wallet API listening at http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
