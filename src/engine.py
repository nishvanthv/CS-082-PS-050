from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from .models import Customer, Product, Subscription
from .storage import write_json

CENT = Decimal("0.01")
RUPEE = Decimal("1")


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


class Simulation:
    def __init__(self, initial: dict[str, Any], commands: list[dict[str, Any]], start: date, end: date):
        self._initial = initial
        self.hubs = {h["id"]: h for h in initial.get("hubs", [])}
        self.customers: dict[str, Customer] = {}
        self.products: dict[str, Product] = {}
        self.subscriptions: dict[str, Subscription] = {}
        self.holds: list[dict[str, Any]] = []
        self.skips: set[tuple[str, date]] = set()
        self.addons: list[dict[str, Any]] = []
        self.passes: dict[str, dict[str, Any]] = {}
        self.commands = sorted(commands, key=lambda c: (c.get("submitted_at", ""), c.get("id", "")))
        self.start, self.end = start, end
        self.deliveries: list[dict[str, Any]] = []
        self.notifications: list[dict[str, Any]] = []
        self.errors: list[dict[str, Any]] = []
        self.invoices: list[dict[str, Any]] = []
        self.referral_earnings: dict[str, dict[str, Any]] = {}
        self.monthly_billed_months: set[tuple[str, str]] = set()
        self.monthly_failed: set[tuple[str, str]] = set()
        self.recharge_attempted: set[tuple[str, date]] = set()
        self.deferred_occurrences: dict[date, set[str]] = defaultdict(set)
        self._load_initial(initial)

    def _load_initial(self, initial: dict[str, Any]) -> None:
        for raw in initial.get("products", []):
            self.products[raw["id"]] = Product(raw["id"], raw["name"], money(raw["price"]), bool(raw.get("perishable")), bool(raw.get("monthly_billed")), raw.get("price_history", []))
        for raw in initial.get("customers", []):
            customer = Customer(raw["id"], raw["name"], raw.get("address", ""), raw["hub_id"], raw.get("slot", "MORNING"), money(raw.get("wallet_balance", 0)), money(raw.get("goodwill_balance", 0)), money(raw.get("referral_balance", 0)), bool(raw.get("auto_recharge", False)), money(raw.get("recharge_amount", 500)), raw.get("referrer_id"), False, tuple(raw.get("recharge_fail_dates", [])))
            self.customers[customer.id] = customer
        for raw in initial.get("subscriptions", []):
            sub = Subscription(raw["id"], raw["customer_id"], raw["product_id"], int(raw["quantity"]), raw["frequency"].upper(), date.fromisoformat(raw["start_date"]), raw.get("status", "ACTIVE").upper(), tuple(int(x) for x in raw.get("weekdays", [])))
            self.subscriptions[sub.id] = sub
        self._validate_initial()

    def _validate_initial(self) -> None:
        for field, table in (("hubs", self.hubs), ("customers", self.customers), ("products", self.products), ("subscriptions", self.subscriptions)):
            if len(table) != len(self._initial.get(field, [])):
                raise ValueError(f"{field.title()} IDs must be unique")
        for hub in self.hubs.values():
            if int(hub.get("daily_capacity", 0)) < 0:
                raise ValueError(f"Hub {hub['id']}: capacity cannot be negative")
        for product in self.products.values():
            if product.price < 0:
                raise ValueError(f"Product {product.id}: price cannot be negative")
        for customer in self.customers.values():
            if customer.hub_id not in self.hubs:
                raise ValueError(f"Customer {customer.id}: unknown hub {customer.hub_id}")
            if customer.cash < 0 or customer.goodwill < 0 or customer.referral_credit < 0:
                raise ValueError(f"Customer {customer.id}: wallet balances cannot be negative")
            if customer.auto_recharge and customer.recharge_amount <= 0:
                raise ValueError(f"Customer {customer.id}: recharge amount must be positive")
            if customer.referrer_id and customer.referrer_id not in self.customers:
                raise ValueError(f"Customer {customer.id}: unknown referrer {customer.referrer_id}")
        for sub in self.subscriptions.values():
            if sub.customer_id not in self.customers or sub.product_id not in self.products:
                raise ValueError(f"Subscription {sub.id}: unknown customer or product")
            if sub.quantity <= 0 or sub.frequency not in {"DAILY", "ALTERNATE", "WEEKDAYS", "WEEKLY", "CUSTOM"}:
                raise ValueError(f"Subscription {sub.id}: invalid quantity or frequency")
            if sub.frequency == "CUSTOM" and (not sub.weekdays or any(day < 0 or day > 6 for day in sub.weekdays)):
                raise ValueError(f"Subscription {sub.id}: CUSTOM frequency needs weekdays 0 through 6")

    def run(self) -> dict[str, Any]:
        applied: set[int] = set()
        for day in daterange(self.start, self.end):
            self._apply_commands(day, applied)
            self._process_day(day)
            for index, command in enumerate(self.commands):
                if index in applied or command.get("type", "").upper() != "DELIVERY_OUTCOME":
                    continue
                if command.get("delivery_date") == day.isoformat():
                    try:
                        self._settle_outcome(command)
                    except (KeyError, ValueError, TypeError) as exc:
                        self.errors.append({"command": index + 1, "type": command.get("type"), "error": str(exc)})
                    applied.add(index)
            for delivery in self.deliveries:
                if delivery["date"] == day.isoformat() and delivery["status"] in {"READY_FOR_DELIVERY", "DELIVERED"} and not delivery.get("referral_accrued"):
                    self._accrue_referral(self.customers[delivery["customer_id"]], day, delivery["item_total"])
                    delivery["referral_accrued"] = True
            self._credit_due_referrals(day)
        self._generate_invoices()
        return self.output()

    def _apply_commands(self, day: date, applied: set[int]) -> None:
        for index, command in enumerate(self.commands):
            if index in applied:
                continue
            if command.get("type", "").upper() == "DELIVERY_OUTCOME":
                continue
            try:
                submitted = datetime.fromisoformat(command["submitted_at"])
                kind = command.get("type", "").upper()
                if kind == "PRICE_REVISION":
                    effective = date.fromisoformat(command.get("announced_date", submitted.date().isoformat()))
                elif kind in {"BUY_DELIVERY_PASS", "CLOSE_WALLET"}:
                    effective = submitted.date()
                else:
                    effective = change_effective_date(submitted)
                if effective > day:
                    continue
                self._apply_command(command, effective)
                applied.add(index)
            except (KeyError, ValueError, TypeError) as exc:
                self.errors.append({"command": index + 1, "type": command.get("type"), "error": str(exc)})
                applied.add(index)

    def _apply_command(self, c: dict[str, Any], effective: date) -> None:
        kind = c["type"].upper()
        if kind == "CHANGE_QUANTITY":
            sub = self._sub(c["subscription_id"])
            quantity = int(c["quantity"])
            if quantity <= 0: raise ValueError("quantity must be positive")
            previous = sub.quantity_on(effective - timedelta(days=1))
            product = self.products[sub.product_id]
            if product.monthly_billed and (sub.id, effective.strftime("%Y-%m")) in self.monthly_billed_months and previous != quantity:
                days = calendar_days(effective.year, effective.month)
                remaining_days = days - effective.day + 1
                adjustment = money(product.price_on(effective, sub.start_date) * (quantity - previous) * Decimal(remaining_days) / Decimal(days))
                customer = self.customers[sub.customer_id]
                if adjustment > 0:
                    if not self._charge(customer, adjustment, effective, "MONTHLY_QUANTITY_PRORATION", f"Monthly box quantity {previous} to {quantity}, {remaining_days}/{days} days remaining"):
                        raise ValueError("wallet balance insufficient for quantity proration")
                elif adjustment < 0:
                    self._credit(customer, -adjustment, effective, "MONTHLY_QUANTITY_REFUND", f"Monthly box quantity {previous} to {quantity}, {remaining_days}/{days} days remaining", "cash")
            sub.quantity_changes.append({"effective_date": effective.isoformat(), "quantity": quantity})
        elif kind == "PAUSE":
            end_date = c.get("end_date", "9999-12-31")
            if date.fromisoformat(end_date) < effective: raise ValueError("pause end date precedes its effective date")
            self._sub(c["subscription_id"]).paused_dates.append({"start_date": effective.isoformat(), "end_date": end_date})
        elif kind == "RESUME":
            sub = self._sub(c["subscription_id"])
            resumed = False
            for interval in sub.paused_dates:
                start = date.fromisoformat(interval["start_date"])
                end = date.fromisoformat(interval.get("end_date", "9999-12-31"))
                if start <= effective <= end:
                    interval["end_date"] = (effective - timedelta(days=1)).isoformat()
                    resumed = True
            if not resumed: raise ValueError("subscription has no active pause to resume")
        elif kind == "VACATION_HOLD":
            start, end = date.fromisoformat(c["start_date"]), date.fromisoformat(c["end_date"])
            days = (end - start).days + 1
            if not 2 <= days <= 30: raise ValueError("hold must be 2 to 30 days inclusive")
            if start < effective: raise ValueError("hold must be submitted before its first held date, accounting for the 21:00 cutoff")
            customer_id = self._sub(c["subscription_id"]).customer_id
            month_holds = [h for h in self.holds if h["customer_id"] == customer_id and h["requested_date"][:7] == c["submitted_at"][:7]]
            if len(month_holds) >= 3: raise ValueError("maximum three holds per customer per calendar month")
            self.holds.append({"subscription_id": c["subscription_id"], "customer_id": customer_id, "start_date": start.isoformat(), "end_date": end.isoformat(), "requested_date": c["submitted_at"][:10]})
        elif kind == "SKIP_DELIVERY":
            delivery_date = date.fromisoformat(c["delivery_date"])
            if delivery_date < effective: raise ValueError("skip command was submitted after its effective cutoff")
            self.skips.add((c["subscription_id"], delivery_date))
        elif kind == "ADD_ON":
            delivery_date = date.fromisoformat(c.get("delivery_date", effective.isoformat()))
            if delivery_date < effective: raise ValueError("add-on delivery date is before the command effective date")
            customer = self._customer(c["customer_id"])
            if c["product_id"] not in self.products: raise ValueError(f"unknown product {c['product_id']}")
            if int(c["quantity"]) <= 0: raise ValueError("add-on quantity must be positive")
            self.addons.append({**c, "effective_date": delivery_date.isoformat()})
        elif kind == "BUY_DELIVERY_PASS":
            month = effective.strftime("%Y-%m")
            if self.passes.get(c["customer_id"], {}).get("month") == month:
                raise ValueError("customer already has a delivery pass for this month")
            days_in_month = calendar_days(effective.year, effective.month)
            remaining = days_in_month - effective.day + 1
            amount = (Decimal("149") * remaining / days_in_month).quantize(RUPEE, rounding=ROUND_HALF_UP)
            if not self._charge(self._customer(c["customer_id"]), amount, effective, "PASS_PURCHASE", "Monthly delivery pass"):
                raise ValueError("wallet balance insufficient for delivery pass")
            self.passes[c["customer_id"]] = {"month": month, "amount": amount}
        elif kind == "PRICE_REVISION":
            if c["product_id"] not in self.products: raise ValueError(f"unknown product {c['product_id']}")
            if money(c["price"]) < 0: raise ValueError("revised price cannot be negative")
            announced = date.fromisoformat(c.get("announced_date", effective.isoformat()))
            if announced > date.fromisoformat(c["submitted_at"][:10]): raise ValueError("announcement date cannot be after command submission")
            product = self.products[c["product_id"]]
            product.price_history.append({"announced_date": announced.isoformat(), "effective_date": (announced + timedelta(days=3)).isoformat(), "price": str(c["price"])})
        elif kind == "CLOSE_WALLET":
            customer = self._customer(c["customer_id"])
            debt = money(c.get("failed_recharge_debt", 0))
            if debt < 0: raise ValueError("failed recharge debt cannot be negative")
            debt_paid = min(customer.cash, debt)
            if debt_paid:
                customer.cash -= debt_paid
                self._record(customer, effective, "CLOSURE_DEBT_SETTLEMENT", -debt_paid, "Failed recharge liability settled at wallet closure")
            if debt > debt_paid:
                self.notifications.append({"date": effective.isoformat(), "customer_id": customer.id, "type": "UNPAID_CLOSURE_DEBT", "amount": debt - debt_paid, "message": "Failed recharge liability exceeded funded wallet balance"})
            refund = customer.cash
            customer.cash -= refund
            if refund: self._record(customer, effective, "CLOSURE_REFUND", -refund, "Cash balance paid out on wallet closure")
            goodwill_expired = customer.goodwill
            customer.goodwill -= goodwill_expired
            if goodwill_expired: self._record(customer, effective, "GOODWILL_EXPIRED", -goodwill_expired, "Promotional goodwill expires at wallet closure")
            referral_expired = customer.referral_credit
            customer.referral_credit -= referral_expired
            if referral_expired: self._record(customer, effective, "REFERRAL_EXPIRED", -referral_expired, "Referral credit expires at wallet closure")
            customer.closed = True
        elif kind in {"REGISTER_CUSTOMER", "CREATE_SUBSCRIPTION"}:
            raise ValueError(f"{kind} belongs in initial.json")
        else:
            raise ValueError(f"unsupported command type {kind}")

    def _process_day(self, day: date) -> None:
        self._charge_monthly_subscriptions(day)
        candidates: list[dict[str, Any]] = []
        for sub in self.subscriptions.values():
            deferred_today = sub.id in self.deferred_occurrences.get(day, set())
            if not sub.active_on(day) and not deferred_today: continue
            if (sub.id, day) in self.skips or any(h["subscription_id"] == sub.id and date.fromisoformat(h["start_date"]) <= day <= date.fromisoformat(h["end_date"]) for h in self.holds): continue
            customer, product = self.customers[sub.customer_id], self.products[sub.product_id]
            if customer.closed: continue
            if product.monthly_billed and (sub.id, day.strftime("%Y-%m")) in self.monthly_failed:
                self.deliveries.append({"date": day.isoformat(), "customer_id": customer.id, "hub_id": customer.hub_id, "lines": [{"id": sub.id, "product": product.name, "quantity": sub.quantity_on(day), "amount": money(product.price * sub.quantity_on(day)), "perishable": product.perishable}], "item_total": money(product.price * sub.quantity_on(day)), "fee": Decimal("0"), "status": "NOT_DELIVERED_LOW_BALANCE"})
                continue
            unit = product.price_on(day, sub.start_date)
            quantity = sub.quantity_on(day)
            if deferred_today:
                self.deferred_occurrences[day].discard(sub.id)
            candidates.append({"id": sub.id, "customer_id": customer.id, "hub_id": customer.hub_id, "product_id": product.id, "product": product.name, "quantity": quantity, "unit_price": unit, "amount": unit * quantity, "charge_amount": Decimal("0") if product.monthly_billed else unit * quantity, "monthly_billed": product.monthly_billed, "deferred_occurrence": deferred_today, "kind": "SUBSCRIPTION", "perishable": product.perishable})
        for addon in self.addons:
            if addon.get("effective_date") == day.isoformat():
                customer, product = self._customer(addon["customer_id"]), self.products[addon["product_id"]]
                candidates.append({"id": addon.get("id", "ADDON"), "customer_id": customer.id, "hub_id": customer.hub_id, "product_id": product.id, "product": product.name, "quantity": int(addon["quantity"]), "unit_price": product.price_on(day), "amount": product.price_on(day) * int(addon["quantity"]), "charge_amount": product.price_on(day) * int(addon["quantity"]), "monthly_billed": False, "kind": "ADD_ON", "perishable": product.perishable})
        candidates = self._allocate_capacity(day, candidates)
        grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for line in candidates: grouped[line["customer_id"]].append(line)
        for customer_id, lines in sorted(grouped.items()):
            customer = self.customers[customer_id]
            item_total = sum((line["amount"] for line in lines), Decimal("0"))
            has_pass = self.passes.get(customer_id, {}).get("month") == day.strftime("%Y-%m")
            fee = Decimal("0") if item_total >= 60 or has_pass else Decimal("10")
            daily_item_total = sum((line.get("charge_amount", line["amount"]) for line in lines), Decimal("0"))
            total = money(daily_item_total + fee)
            if not self._charge(customer, total, day, "DELIVERY_CHARGE", f"{len(lines)} order line(s), items {money(item_total)}, fee {fee}"):
                self.deliveries.append({"date": day.isoformat(), "customer_id": customer_id, "hub_id": customer.hub_id, "lines": lines, "item_total": money(item_total), "fee": fee, "status": "NOT_DELIVERED_LOW_BALANCE"})
                continue
            delivery = {"date": day.isoformat(), "customer_id": customer_id, "hub_id": customer.hub_id, "lines": lines, "item_total": money(item_total), "fee": fee, "status": "READY_FOR_DELIVERY"}
            self.deliveries.append(delivery)

    def _allocate_capacity(self, day: date, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        by_hub: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for line in candidates: by_hub[line["hub_id"]].append(line)
        accepted: list[dict[str, Any]] = []
        for hub_id, lines in by_hub.items():
            capacity = int(self.hubs[hub_id].get("daily_capacity", 10**9))
            overflow = max(0, len(lines) - capacity)
            new_lines = [line for line in lines if line["kind"] == "SUBSCRIPTION" and (line.get("deferred_occurrence") or self.subscriptions[line["id"]].start_date == day)]
            ordered_new = sorted(new_lines, key=lambda x: (x["amount"], x["id"], x["customer_id"]))
            deferred = set(id(line) for line in ordered_new[:overflow])
            for line in lines:
                if id(line) in deferred:
                    self.deferred_occurrences[day + timedelta(days=1)].add(line["id"])
                    self.notifications.append({"date": day.isoformat(), "customer_id": line["customer_id"], "type": "CAPACITY_DEFERRED", "order_id": line["id"], "message": "Order deferred due to hub capacity"})
                else: accepted.append(line)
            if len(deferred) < overflow:
                self.notifications.append({"date": day.isoformat(), "hub_id": hub_id, "type": "CAPACITY_EXCEEDED_EXISTING", "message": "Existing subscriptions exceed configured hub capacity and cannot be deferred under BR-12"})
        return accepted

    def _charge_monthly_subscriptions(self, day: date) -> None:
        month = day.strftime("%Y-%m")
        days = calendar_days(day.year, day.month)
        first = date(day.year, day.month, 1)
        for sub in self.subscriptions.values():
            product = self.products[sub.product_id]
            key = (sub.id, month)
            if not product.monthly_billed or key in self.monthly_billed_months or sub.status != "ACTIVE" or day < sub.start_date:
                continue
            customer = self.customers[sub.customer_id]
            if customer.closed or self._is_paused(sub, day):
                continue
            due = max(first, sub.start_date, self.start if month == self.start.strftime("%Y-%m") else first)
            if day < due:
                continue
            qty = sub.quantity_on(day)
            active_days = days - day.day + 1
            amount = money(product.price_on(day, sub.start_date) * qty * Decimal(active_days) / Decimal(days))
            if self._charge(customer, amount, day, "MONTHLY_SUBSCRIPTION_CHARGE", f"{product.name} monthly subscription, {active_days}/{days} days"):
                self.monthly_billed_months.add(key)
                self.monthly_failed.discard(key)
            else:
                self.monthly_failed.add(key)
                self.notifications.append({"date": day.isoformat(), "customer_id": customer.id, "type": "MONTHLY_CHARGE_FAILED", "subscription_id": sub.id, "message": "Monthly subscription charge failed; scheduled deliveries are held for this month"})

    @staticmethod
    def _is_paused(sub: Subscription, day: date) -> bool:
        for interval in sub.paused_dates:
            start = date.fromisoformat(interval["start_date"])
            end = date.fromisoformat(interval.get("end_date", "9999-12-31"))
            if start <= day <= end:
                return True
        return False

    def _charge(self, customer: Customer, amount: Decimal, day: date, kind: str, description: str) -> bool:
        amount = money(amount)
        if customer.closed or amount < 0: return False
        if customer.balance < amount and customer.auto_recharge:
            key = (customer.id, day)
            if key not in self.recharge_attempted:
                self.recharge_attempted.add(key)
                if day.isoformat() in customer.recharge_fail_dates:
                    self._record(customer, day, "AUTO_RECHARGE_FAILED", Decimal("0"), "Configured recharge declined", reference=kind)
                else:
                    customer.cash += customer.recharge_amount
                    self._record(customer, day, "AUTO_RECHARGE", customer.recharge_amount, "Configured wallet recharge", reference=kind)
        if customer.balance < amount: return False
        remaining = amount
        for bucket in ("goodwill", "referral_credit", "cash"):
            available = getattr(customer, bucket)
            used = min(available, remaining)
            if used:
                setattr(customer, bucket, available-used)
                remaining -= used
            if remaining == 0: break
        self._record(customer, day, kind, -amount, description, reference=day.isoformat())
        return True

    def _credit(self, customer: Customer, amount: Decimal, day: date, kind: str, description: str, bucket: str) -> None:
        amount = money(amount)
        setattr(customer, bucket, getattr(customer, bucket) + amount)
        self._record(customer, day, kind, amount, description)

    def _record(self, customer: Customer, day: date, kind: str, amount: Decimal, description: str, reference: str = "") -> None:
        customer.transactions.append({"date": day.isoformat(), "type": kind, "amount": money(amount), "balance_after": money(customer.balance), "cash_after": money(customer.cash), "goodwill_after": money(customer.goodwill), "referral_after": money(customer.referral_credit), "reference": reference, "description": description})

    def _settle_outcome(self, command: dict[str, Any]) -> None:
        delivery = next((d for d in reversed(self.deliveries) if d["date"] == command["delivery_date"] and d["customer_id"] == command["customer_id"]), None)
        if delivery is None: raise ValueError("delivery not found for outcome")
        outcome = command["outcome"].upper()
        if delivery["status"] != "READY_FOR_DELIVERY": raise ValueError("delivery is already held or settled")
        if outcome not in {"DELIVERED", "NOT_DELIVERED_OPS", "NOT_DELIVERED_CUSTOMER", "LEAKED", "DAMAGED"}:
            raise ValueError(f"unsupported delivery outcome {outcome}")
        if int(command.get("reported_within_hours", 999)) < 0: raise ValueError("reported_within_hours cannot be negative")
        delivery["status"] = outcome
        customer = self._customer(command["customer_id"])
        day = date.fromisoformat(command["delivery_date"])
        if outcome == "NOT_DELIVERED_OPS":
            for line in delivery["lines"]:
                self._credit(customer, line["amount"], day, "DELIVERY_REFUND", f"Refund for {outcome}", "cash")
            if delivery["fee"]:
                self._credit(customer, delivery["fee"], day, "FEE_REFUND", "Delivery fee refunded for operations failure", "cash")
            for line in delivery["lines"]:
                self._credit(customer, Decimal("5") * line["quantity"], day, "GOODWILL_CREDIT", "Operations failure goodwill", "goodwill")
            return
        for line in delivery["lines"]:
            refund = Decimal("0")
            if outcome == "NOT_DELIVERED_CUSTOMER":
                refund = line["amount"] * (Decimal("0.5") if line["perishable"] else Decimal("1"))
            elif outcome in {"LEAKED", "DAMAGED"} and command.get("reported_within_hours", 999) <= 24:
                refund = line["amount"]
            if refund: self._credit(customer, refund, day, "DELIVERY_REFUND", f"Refund for {outcome}", "cash")

    def _accrue_referral(self, referred: Customer, day: date, order_value: Decimal) -> None:
        if not referred.referrer_id or referred.referrer_id not in self.customers: return
        key = referred.id
        data = self.referral_earnings.setdefault(key, {"referrer_id": referred.referrer_id, "first_delivery": day.isoformat(), "earned": Decimal("0")})
        first = date.fromisoformat(data["first_delivery"])
        if first <= day <= first + timedelta(days=6):
            data["earned"] = min(Decimal("100"), data["earned"] + order_value * Decimal("0.10"))

    def _credit_due_referrals(self, day: date) -> None:
        for referred_id, data in self.referral_earnings.items():
            first = date.fromisoformat(data["first_delivery"])
            if day >= first + timedelta(days=7) and data["earned"] and not data.get("credited"):
                referrer = self.customers[data["referrer_id"]]
                self._credit(referrer, data["earned"], day, "REFERRAL_CREDIT", f"Referral earnings from {referred_id}", "referral_credit")
                data["credited"] = True

    def _generate_invoices(self) -> None:
        grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for customer in self.customers.values():
            for txn in customer.transactions:
                grouped[(customer.id, txn["date"][:7])].append(txn)
        months = sorted({day.strftime("%Y-%m") for day in daterange(self.start, self.end)})
        for customer_id in sorted(self.customers):
            for month in months:
                txns = grouped.get((customer_id, month), [])
                deliveries = [delivery for delivery in self.deliveries if delivery["customer_id"] == customer_id and delivery["date"][:7] == month]
                charge_types = {"DELIVERY_CHARGE", "MONTHLY_SUBSCRIPTION_CHARGE", "PASS_PURCHASE", "MONTHLY_QUANTITY_PRORATION"}
                credit_types = {"DELIVERY_REFUND", "FEE_REFUND", "GOODWILL_CREDIT", "REFERRAL_CREDIT", "MONTHLY_QUANTITY_REFUND"}
                charges = -sum((t["amount"] for t in txns if t["type"] in charge_types), Decimal("0"))
                credits = sum((t["amount"] for t in txns if t["type"] in credit_types), Decimal("0"))
                self.invoices.append({"customer_id": customer_id, "month": month, "transactions": txns, "deliveries": deliveries, "total_charges": money(charges), "total_credits": money(credits), "net_invoice_amount": money(charges - credits), "net_wallet_change": money(sum((t["amount"] for t in txns), Decimal("0")))})

    def output(self) -> dict[str, Any]:
        hub_reports: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
        for delivery in self.deliveries: hub_reports[(delivery["hub_id"], delivery["date"])].append(delivery)
        for day in daterange(self.start, self.end):
            for hub_id in self.hubs:
                hub_reports.setdefault((hub_id, day.isoformat()), [])
        return {"delivery_lists": [{"hub_id": hub, "delivery_date": day, "orders": rows} for (hub, day), rows in sorted(hub_reports.items())], "wallet_statements": {cid: customer.transactions for cid, customer in sorted(self.customers.items())}, "wallet_balances": {cid: {"cash": customer.cash, "goodwill": customer.goodwill, "referral": customer.referral_credit, "total": customer.balance} for cid, customer in sorted(self.customers.items())}, "invoices": self.invoices, "notifications": self.notifications, "errors": self.errors}

    def _customer(self, customer_id: str) -> Customer:
        if customer_id not in self.customers: raise ValueError(f"unknown customer {customer_id}")
        return self.customers[customer_id]

    def _sub(self, subscription_id: str) -> Subscription:
        if subscription_id not in self.subscriptions: raise ValueError(f"unknown subscription {subscription_id}")
        return self.subscriptions[subscription_id]


def daterange(start: date, end: date):
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def change_effective_date(submitted: datetime) -> date:
    day = submitted.date()
    return day + timedelta(days=1 if submitted.time() < time(21, 0) else 2)


def calendar_days(year: int, month: int) -> int:
    if month == 12: return (date(year+1, 1, 1) - date(year, month, 1)).days
    return (date(year, month+1, 1) - date(year, month, 1)).days
