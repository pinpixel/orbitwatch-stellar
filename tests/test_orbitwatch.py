import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from orbitwatch.agent import build_alerts, write_brief
from orbitwatch.scoring import AccountOrbit, aggregate_payments, network_pulse, orbit_score

NOW = datetime(2026, 12, 14, 16, 0, tzinfo=timezone.utc)


def payment(src, dst, amount, code=None, issuer=None, ts="2026-12-14T15:59:00Z"):
    rec = {"type": "payment", "from": src, "to": dst, "amount": str(amount),
           "created_at": ts, "transaction_hash": "abc123"}
    if code:
        rec.update(asset_type="credit_alphanum4", asset_code=code, asset_issuer=issuer)
    else:
        rec.update(asset_type="native")
    return rec


class TestOrbitScore(unittest.TestCase):
    def test_hot_account_scores_high(self):
        o = AccountOrbit(account="GAAA", sent=50000, received=50000, payments=40,
                         counterparties={f"G{i}" for i in range(9)},
                         assets={"XLM", "USDC"}, last_seen=NOW)
        s = orbit_score(o, success_rate=1.0, now=NOW)
        self.assertGreaterEqual(s["score"], 80)
        self.assertEqual(s["band"], "Inner Orbit")

    def test_idle_account_drifts(self):
        o = AccountOrbit(account="GBBB", sent=1, payments=1,
                         counterparties={"GAAA"}, assets={"XLM"}, last_seen=None)
        s = orbit_score(o, success_rate=0.5, now=NOW)
        self.assertEqual(s["band"], "Drifting")
        self.assertLess(s["score"], 30)

    def test_components_capped(self):
        o = AccountOrbit(account="GCCC", sent=10**12, received=10**12, payments=999,
                         counterparties={f"G{i}" for i in range(500)},
                         assets={f"A{i}" for i in range(50)}, last_seen=NOW)
        c = orbit_score(o, now=NOW)["components"]
        self.assertLessEqual(c["velocity"], 35)
        self.assertLessEqual(c["diversity"], 25)
        self.assertLessEqual(c["reliability"], 25)
        self.assertLessEqual(c["freshness"], 15)


class TestAggregate(unittest.TestCase):
    def test_aggregate_and_alerts(self):
        pays = [
            payment("GAAA", "GBBB", 20000),
            payment("GBBB", "GAAA", 5, code="USDC", issuer="GISSUERXXXX"),
            {"type": "invoke_host_function", "created_at": "2026-12-14T15:59:30Z",
             "transaction_hash": "def456"},
        ]
        scan = aggregate_payments(pays)
        self.assertEqual(scan["payment_records"], 2)
        self.assertEqual(scan["soroban_invokes"], 1)
        self.assertEqual(len(scan["large_payments"]), 1)
        self.assertEqual(scan["assets"][0]["asset"], "XLM")
        pulse = network_pulse(
            [{"sequence": 10, "hash": "h", "closed_at": "2026-12-14T15:59:55Z"},
             {"sequence": 9, "hash": "g", "closed_at": "2026-12-14T15:59:50Z"}],
            [{"successful": True, "operation_count": 1},
             {"successful": False, "operation_count": 2}],
        )
        self.assertEqual(pulse["avg_close_seconds"], 5.0)
        self.assertEqual(pulse["tx_success_rate"], 0.5)
        alerts = build_alerts(scan, pulse)
        kinds = {a["kind"] for a in alerts}
        self.assertIn("large_payment", kinds)
        self.assertIn("failure_spike", kinds)
        self.assertIn("soroban_activity", kinds)
        brief = write_brief("testnet", scan, pulse, alerts)
        self.assertIn("OrbitWatch brief", brief)
        self.assertIn("ledger #10", brief)


if __name__ == "__main__":
    unittest.main()
