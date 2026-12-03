# Small Wallet API

A small HTTP wallet service using Python's standard library and SQLite. Balances are integer paise, and each transfer runs in one SQLite write transaction.

## Run

```sh
python3 server.py
```

The server listens on `http://127.0.0.1:8000`. It creates `wallet.db` in the current directory. Set `WALLET_DB` to choose another database path, or `PORT` to change the port.

## API

- `POST /accounts` creates an account.
- `POST /accounts/{account_id}/deposits` with `{"amount_paise": 500}` deposits paise.
- `POST /transfers` with `{"from_account_id":"…","to_account_id":"…","amount_paise":200}` transfers funds. An optional `Idempotency-Key` header makes successful retries return the original result.
- `GET /accounts/{account_id}/balance` reads the current balance.

Amounts must be positive integer paise. A transfer with insufficient funds returns HTTP 409 and changes neither account. Unknown accounts return 404.

## Check

```sh
python3 -m unittest -v
```

The tests cover a successful transfer, a refused transfer, idempotent retry, and concurrent transfers from a shared balance.

## With more time

I would add request-level HTTP integration tests and account authentication before exposing this service beyond a local take-home.
