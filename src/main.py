from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path

from .engine import Simulation
from .storage import load_json, read_jsonl, write_json


def main() -> int:
    parser = argparse.ArgumentParser(description="CS-082-PS-050 subscription delivery simulator")
    parser.add_argument("--data", type=Path, default=Path("data"), help="directory containing initial.json and commands.jsonl")
    parser.add_argument("--output", type=Path, default=Path("output"), help="report output directory")
    parser.add_argument("--start-date", required=True, type=date.fromisoformat)
    parser.add_argument("--end-date", required=True, type=date.fromisoformat)
    args = parser.parse_args()
    if args.end_date < args.start_date:
        parser.error("--end-date must be on or after --start-date")
    initial = load_json(args.data / "initial.json", {})
    commands = read_jsonl(args.data / "commands.jsonl")
    try:
        result = Simulation(initial, commands, args.start_date, args.end_date).run()
    except (ValueError, KeyError) as exc:
        parser.error(str(exc))
    write_json(args.output / "reports.json", result)
    for customer_id, statement in result["wallet_statements"].items():
        write_json(args.output / "wallet_statements" / f"{customer_id}.json", statement)
    for index, invoice in enumerate(result["invoices"], 1):
        write_json(args.output / "invoices" / f"{invoice['customer_id']}-{invoice['month']}.json", invoice)
    print(f"Simulation complete: {len(result['delivery_lists'])} hub/day lists, {len(result['invoices'])} invoices, {len(result['errors'])} command errors.")
    print(f"Reports: {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
