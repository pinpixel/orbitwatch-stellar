"""Read-only Horizon client for Stellar testnet/mainnet. No keys, no secrets."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

NETWORKS = {
    "testnet": "https://horizon-testnet.stellar.org",
    "mainnet": "https://horizon.stellar.org",
}
EXPLORERS = {
    "testnet": "https://stellar.expert/explorer/testnet",
    "mainnet": "https://stellar.expert/explorer/public",
}


class HorizonError(RuntimeError):
    pass


class HorizonClient:
    def __init__(self, network: str = "testnet", timeout: float = 20.0):
        if network not in NETWORKS:
            raise ValueError(f"unknown network {network!r}; use testnet or mainnet")
        self.network = network
        self.base = NETWORKS[network]
        self.timeout = timeout

    def explorer_tx(self, tx_hash: str) -> str:
        return f"{EXPLORERS[self.network]}/tx/{tx_hash}"

    def explorer_account(self, account: str) -> str:
        return f"{EXPLORERS[self.network]}/account/{account}"

    def get(self, path: str, params: dict | None = None, retries: int = 3) -> dict:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        last: Exception | None = None
        for attempt in range(retries):
            try:
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "OrbitWatch/1.0 (+https://stellar.org)", "Accept": "application/json"},
                )
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    raise HorizonError(f"not found: {path}") from exc
                last = exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last = exc
            time.sleep(0.6 * (attempt + 1))
        raise HorizonError(f"Horizon request failed for {path}: {last}")

    @staticmethod
    def _records(payload: dict) -> list[dict]:
        return payload.get("_embedded", {}).get("records", [])

    def latest_ledgers(self, limit: int = 20) -> list[dict]:
        return self._records(self.get("/ledgers", {"order": "desc", "limit": limit}))

    def latest_payments(self, limit: int = 100) -> list[dict]:
        return self._records(self.get("/payments", {"order": "desc", "limit": limit}))

    def latest_transactions(self, limit: int = 100) -> list[dict]:
        return self._records(self.get("/transactions", {"order": "desc", "limit": limit}))

    def account(self, account_id: str) -> dict:
        return self.get(f"/accounts/{urllib.parse.quote(account_id)}")

    def account_payments(self, account_id: str, limit: int = 100) -> list[dict]:
        path = f"/accounts/{urllib.parse.quote(account_id)}/payments"
        return self._records(self.get(path, {"order": "desc", "limit": limit}))

    def account_transactions(self, account_id: str, limit: int = 100) -> list[dict]:
        path = f"/accounts/{urllib.parse.quote(account_id)}/transactions"
        return self._records(self.get(path, {"order": "desc", "limit": limit}))

    def assets(self, asset_code: str, limit: int = 20) -> list[dict]:
        return self._records(self.get("/assets", {"asset_code": asset_code, "limit": limit}))

    def fee_stats(self) -> dict:
        return self.get("/fee_stats")
