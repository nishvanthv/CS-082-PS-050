from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


@dataclass
class Customer:
    id: str
    name: str
    address: str
    hub_id: str
    slot: str = "MORNING"
    cash: Decimal = Decimal("0.00")
    goodwill: Decimal = Decimal("0.00")
    referral_credit: Decimal = Decimal("0.00")
    auto_recharge: bool = False
    recharge_amount: Decimal = Decimal("500.00")
    referrer_id: str | None = None
    closed: bool = False
    recharge_fail_dates: tuple[str, ...] = ()
    transactions: list[dict[str, Any]] = field(default_factory=list)

    @property
    def balance(self) -> Decimal:
        return self.cash + self.goodwill + self.referral_credit


@dataclass
class Product:
    id: str
    name: str
    price: Decimal
    perishable: bool = False
    monthly_billed: bool = False
    price_history: list[dict[str, Any]] = field(default_factory=list)

    def price_on(self, day: date, subscription_created: date | None = None) -> Decimal:
        price = self.price
        for revision in sorted(self.price_history, key=lambda r: r["effective_date"]):
            announced = date.fromisoformat(revision["announced_date"])
            effective = date.fromisoformat(revision["effective_date"])
            new_price = Decimal(str(revision["price"]))
            if day >= effective:
                grandfather_end = effective.toordinal() + 6
                if subscription_created and subscription_created < announced and day.toordinal() <= grandfather_end:
                    continue
                price = new_price
        return price


@dataclass
class Subscription:
    id: str
    customer_id: str
    product_id: str
    quantity: int
    frequency: str
    start_date: date
    status: str = "ACTIVE"
    weekdays: tuple[int, ...] = ()
    quantity_changes: list[dict[str, Any]] = field(default_factory=list)
    paused_dates: list[dict[str, str]] = field(default_factory=list)

    def quantity_on(self, day: date) -> int:
        quantity = self.quantity
        for change in sorted(self.quantity_changes, key=lambda item: item["effective_date"]):
            if day >= date.fromisoformat(change["effective_date"]):
                quantity = int(change["quantity"])
        return quantity

    def active_on(self, day: date) -> bool:
        if self.status != "ACTIVE" or day < self.start_date:
            return False
        for interval in self.paused_dates:
            start = date.fromisoformat(interval["start_date"])
            end = date.fromisoformat(interval.get("end_date", "9999-12-31"))
            if start <= day <= end:
                return False
        if self.frequency == "DAILY":
            return True
        if self.frequency == "ALTERNATE":
            return (day - self.start_date).days % 2 == 0
        if self.frequency == "WEEKDAYS":
            return day.weekday() < 5
        if self.frequency == "WEEKLY":
            return day.weekday() == self.start_date.weekday()
        if self.frequency == "CUSTOM":
            return day.weekday() in self.weekdays
        return False
