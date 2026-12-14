#!/usr/bin/env python3
"""OrbitWatch — Stellar payment & agent radar.

Usage:
  python3 app.py serve [--port 8790]          # dashboard at http://127.0.0.1:8790
  python3 app.py scan [--network testnet]     # agent brief + alerts in terminal
  python3 app.py scan --json                  # machine-readable scan (for AI agents)
  python3 app.py account G... [--network mainnet]
  python3 app.py export report.json [--network testnet]
"""
import argparse
import json
import sys

from orbitwatch.agent import run_scan
from orbitwatch.server import account_report, serve


def main() -> int:
    ap = argparse.ArgumentParser(prog="orbitwatch", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("serve"); p.add_argument("--port", type=int, default=8790); p.add_argument("--host", default="127.0.0.1")
    p = sub.add_parser("scan"); p.add_argument("--network", default="testnet", choices=["testnet", "mainnet"])
    p.add_argument("--limit", type=int, default=100); p.add_argument("--json", action="store_true")
    p = sub.add_parser("account"); p.add_argument("account_id"); p.add_argument("--network", default="testnet", choices=["testnet", "mainnet"])
    p = sub.add_parser("export"); p.add_argument("path"); p.add_argument("--network", default="testnet", choices=["testnet", "mainnet"])

    args = ap.parse_args()
    if args.cmd == "serve":
        serve(args.host, args.port)
    elif args.cmd == "scan":
        result = run_scan(args.network, args.limit)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(result["brief"])
            print("\nTop orbits:")
            for a in result["scan"]["accounts"][:10]:
                print(f"  {a['score']:>5}  {a['band']:<13} {a['short']}  "
                      f"vol={a['volume']:,.2f} pays={a['payments']} peers={a['counterparties']}")
    elif args.cmd == "account":
        print(json.dumps(account_report(args.network, args.account_id), indent=2))
    elif args.cmd == "export":
        result = run_scan(args.network)
        with open(args.path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
        print(f"Wrote {args.path} (ledger #{result['pulse']['latest_ledger']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
