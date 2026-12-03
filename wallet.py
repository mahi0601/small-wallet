from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any


class WalletError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class Wallet:
    def __init__(self, database: str | Path = "wallet.db"):
        self.database = str(database)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 10000")
        return db

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS accounts (
                    id TEXT PRIMARY KEY,
                    balance_paise INTEGER NOT NULL CHECK (balance_paise >= 0)
                );
                CREATE TABLE IF NOT EXISTS idempotency_keys (
                    key TEXT PRIMARY KEY,
                    request_hash TEXT NOT NULL,
                    response_json TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _amount(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise WalletError("amount_paise must be a positive integer")
        return value

    def create_account(self) -> dict[str, Any]:
        account_id = str(uuid.uuid4())
        with self._connect() as db:
            db.execute("INSERT INTO accounts (id, balance_paise) VALUES (?, 0)", (account_id,))
        return {"account_id": account_id, "balance_paise": 0}

    def balance(self, account_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute("SELECT balance_paise FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise WalletError("account not found", 404)
        return {"account_id": account_id, "balance_paise": row["balance_paise"]}

    def deposit(self, account_id: str, amount_paise: Any) -> dict[str, Any]:
        amount = self._amount(amount_paise)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute(
                "UPDATE accounts SET balance_paise = balance_paise + ? WHERE id = ?",
                (amount, account_id),
            )
            if cur.rowcount == 0:
                raise WalletError("account not found", 404)
            row = db.execute("SELECT balance_paise FROM accounts WHERE id = ?", (account_id,)).fetchone()
            return {"account_id": account_id, "balance_paise": row["balance_paise"]}

    def transfer(
        self,
        from_account_id: str,
        to_account_id: str,
        amount_paise: Any,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        amount = self._amount(amount_paise)
        if from_account_id == to_account_id:
            raise WalletError("source and destination accounts must differ")

        request = {
            "from_account_id": from_account_id,
            "to_account_id": to_account_id,
            "amount_paise": amount,
        }
        request_hash = hashlib.sha256(
            json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if idempotency_key:
                previous = db.execute(
                    "SELECT request_hash, response_json FROM idempotency_keys WHERE key = ?",
                    (idempotency_key,),
                ).fetchone()
                if previous:
                    if previous["request_hash"] != request_hash:
                        raise WalletError("idempotency key was already used for a different request", 409)
                    return json.loads(previous["response_json"])

            accounts = db.execute(
                "SELECT id, balance_paise FROM accounts WHERE id IN (?, ?)",
                (from_account_id, to_account_id),
            ).fetchall()
            balances = {row["id"]: row["balance_paise"] for row in accounts}
            if from_account_id not in balances or to_account_id not in balances:
                raise WalletError("account not found", 404)
            if balances[from_account_id] < amount:
                raise WalletError("insufficient funds", 409)

            db.execute(
                "UPDATE accounts SET balance_paise = balance_paise - ? WHERE id = ?",
                (amount, from_account_id),
            )
            db.execute(
                "UPDATE accounts SET balance_paise = balance_paise + ? WHERE id = ?",
                (amount, to_account_id),
            )
            result = {
                "transfer_id": str(uuid.uuid4()),
                "from_account_id": from_account_id,
                "to_account_id": to_account_id,
                "amount_paise": amount,
            }
            if idempotency_key:
                db.execute(
                    "INSERT INTO idempotency_keys (key, request_hash, response_json) VALUES (?, ?, ?)",
                    (idempotency_key, request_hash, json.dumps(result, separators=(",", ":"))),
                )
            return result
