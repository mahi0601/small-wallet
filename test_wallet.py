import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from wallet import Wallet, WalletError


class WalletTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.wallet = Wallet(Path(self.temp_dir.name) / "wallet.db")
        self.source = self.wallet.create_account()["account_id"]
        self.destination = self.wallet.create_account()["account_id"]
        self.wallet.deposit(self.source, 1000)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_transfer_moves_funds(self):
        transfer = self.wallet.transfer(self.source, self.destination, 350)
        self.assertEqual(transfer["amount_paise"], 350)
        self.assertEqual(self.wallet.balance(self.source)["balance_paise"], 650)
        self.assertEqual(self.wallet.balance(self.destination)["balance_paise"], 350)

    def test_transfer_refuses_insufficient_funds_without_changing_balances(self):
        with self.assertRaisesRegex(WalletError, "insufficient funds"):
            self.wallet.transfer(self.source, self.destination, 1001)
        self.assertEqual(self.wallet.balance(self.source)["balance_paise"], 1000)
        self.assertEqual(self.wallet.balance(self.destination)["balance_paise"], 0)

    def test_idempotency_key_applies_transfer_once(self):
        first = self.wallet.transfer(self.source, self.destination, 250, "request-1")
        second = self.wallet.transfer(self.source, self.destination, 250, "request-1")
        self.assertEqual(first, second)
        self.assertEqual(self.wallet.balance(self.source)["balance_paise"], 750)

    def test_concurrent_transfers_do_not_overdraw_or_create_money(self):
        ids = [self.wallet.create_account()["account_id"] for _ in range(8)]
        # Eight requests compete for a balance that covers only five of them.
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(
                lambda dest: self._try_transfer(self.source, dest, 200), ids
            ))
        accepted = sum(results)
        total = sum(self.wallet.balance(account_id)["balance_paise"] for account_id in [self.source, *ids])
        self.assertEqual(total, 1000)
        self.assertEqual(accepted, 5)
        self.assertEqual(self.wallet.balance(self.source)["balance_paise"], 0)

    def _try_transfer(self, source, destination, amount):
        try:
            self.wallet.transfer(source, destination, amount)
            return 1
        except WalletError:
            return 0


if __name__ == "__main__":
    unittest.main()
