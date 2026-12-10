"""Local browser interface for the CS-082-PS-050 simulator."""
from __future__ import annotations

import argparse
import json
from datetime import date
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .engine import Simulation
from .storage import load_json, read_jsonl, write_json


def encode(value: Any) -> Any:
    if isinstance(value, Decimal):
        return f"{value:.2f}"
    if hasattr(value, "isoformat"):
        return value.isoformat()
    raise TypeError(f"Cannot encode {type(value).__name__}")


class AppHandler(BaseHTTPRequestHandler):
    data_dir = Path("data")
    output_dir = Path("output")
    web_dir = Path("web")

    def log_message(self, format: str, *args: Any) -> None:
        print(f"{self.client_address[0]} - {format % args}")

    def _send(self, status: int, payload: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _json(self, status: int, value: Any) -> None:
        body = json.dumps(value, default=encode, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/data":
            self._json(200, load_json(self.data_dir / "initial.json", {})); return
        if path == "/api/reports":
            self._json(200, load_json(self.output_dir / "reports.json", {"delivery_lists": [], "wallet_statements": {}, "wallet_balances": {}, "invoices": [], "notifications": [], "errors": []})); return
        if path == "/api/health":
            self._json(200, {"status": "ok"}); return
        relative = "index.html" if path in {"", "/"} else path.lstrip("/")
        file_path = (self.web_dir / relative).resolve()
        try:
            file_path.relative_to(self.web_dir.resolve())
        except ValueError:
            self._json(403, {"error": "forbidden"}); return
        if not file_path.is_file():
            self._json(404, {"error": "not found"}); return
        types = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}
        self._send(200, file_path.read_bytes(), types.get(file_path.suffix, "application/octet-stream"))

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self._body()
            if path == "/api/run":
                start, end = date.fromisoformat(body["start_date"]), date.fromisoformat(body["end_date"])
                if end < start: raise ValueError("End date must be on or after start date.")
                initial = load_json(self.data_dir / "initial.json", {})
                simulation = Simulation(initial, read_jsonl(self.data_dir / "commands.jsonl"), start, end)
                result = simulation.run()
                write_json(self.output_dir / "reports.json", result)
                for cid, statement in result["wallet_statements"].items():
                    write_json(self.output_dir / "wallet_statements" / f"{cid}.json", statement)
                for invoice in result["invoices"]:
                    write_json(self.output_dir / "invoices" / f"{invoice['customer_id']}-{invoice['month']}.json", invoice)
                self._json(200, result); return
            if path == "/api/customers":
                initial = load_json(self.data_dir / "initial.json", {})
                name, hub_id = str(body.get("name", "")).strip(), str(body.get("hub_id", "")).strip()
                if not name or not hub_id: raise ValueError("Customer name and hub are required.")
                if hub_id not in {h["id"] for h in initial.get("hubs", [])}: raise ValueError("Choose a valid hub.")
                customer_id = next_id("C", [x["id"] for x in initial.get("customers", [])])
                record = {"id": customer_id, "name": name, "address": str(body.get("address", "")).strip(), "hub_id": hub_id, "slot": body.get("slot", "MORNING"), "wallet_balance": str(body.get("wallet_balance", "0.00")), "auto_recharge": bool(body.get("auto_recharge", False)), "recharge_amount": str(body.get("recharge_amount", "500.00"))}
                initial.setdefault("customers", []).append(record)
                write_json(self.data_dir / "initial.json", initial)
                self._json(201, record); return
            if path == "/api/subscriptions":
                initial = load_json(self.data_dir / "initial.json", {})
                customer_id, product_id = body.get("customer_id"), body.get("product_id")
                if customer_id not in {x["id"] for x in initial.get("customers", [])}: raise ValueError("Choose a valid customer.")
                if product_id not in {x["id"] for x in initial.get("products", [])}: raise ValueError("Choose a valid product.")
                quantity = int(body.get("quantity", 0))
                if quantity < 1: raise ValueError("Quantity must be at least 1.")
                frequency = str(body.get("frequency", "DAILY")).upper()
                if frequency not in {"DAILY", "ALTERNATE", "WEEKDAYS", "WEEKLY", "CUSTOM"}: raise ValueError("Choose a supported frequency.")
                record = {"id": next_id("S", [x["id"] for x in initial.get("subscriptions", [])]), "customer_id": customer_id, "product_id": product_id, "quantity": quantity, "frequency": frequency, "start_date": date.fromisoformat(body["start_date"]).isoformat(), "status": "ACTIVE"}
                if frequency == "CUSTOM":
                    weekdays = sorted(set(int(x) for x in body.get("weekdays", [])))
                    if not weekdays or any(x < 0 or x > 6 for x in weekdays): raise ValueError("Choose one or more valid weekdays.")
                    record["weekdays"] = weekdays
                initial.setdefault("subscriptions", []).append(record)
                write_json(self.data_dir / "initial.json", initial)
                self._json(201, record); return
            self._json(404, {"error": "route not found"})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)})


def next_id(prefix: str, existing: list[str]) -> str:
    numbers = [int(value[1:]) for value in existing if value.startswith(prefix) and value[1:].isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1:03d}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local CS-082-PS-050 browser dashboard")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("output"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    AppHandler.data_dir, AppHandler.output_dir = args.data, args.output
    AppHandler.web_dir = Path(__file__).resolve().parent.parent / "web"
    server = ThreadingHTTPServer((args.host, args.port), AppHandler)
    print(f"Dashboard running at http://{args.host}:{args.port} — press Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDashboard stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
