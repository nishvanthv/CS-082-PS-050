from datetime import date, datetime
from decimal import Decimal

from src.engine import Simulation, change_effective_date
from src.models import Subscription


def test_cutoff_exactly_2100_is_day_after_next():
    assert change_effective_date(datetime.fromisoformat("2026-12-10T21:00:00")) == date(2026, 12, 12)


def test_alternate_cadence_does_not_depend_on_skipped_delivery():
    sub = Subscription("S1", "C1", "P1", 1, "ALTERNATE", date(2026, 12, 10))
    assert sub.active_on(date(2026, 12, 10))
    assert not sub.active_on(date(2026, 12, 11))
    assert sub.active_on(date(2026, 12, 12))


def test_wallet_uses_goodwill_then_referral_then_cash():
    initial = {
        "hubs": [{"id": "H1", "daily_capacity": 10}],
        "products": [{"id": "P1", "name": "Milk", "price": "60.00"}],
        "customers": [{"id": "C1", "name": "A", "hub_id": "H1", "wallet_balance": "40.00", "goodwill_balance": "10.00", "referral_balance": "10.00"}],
        "subscriptions": [],
    }
    sim = Simulation(initial, [], date(2026, 12, 10), date(2026, 12, 10))
    customer = sim.customers["C1"]
    assert sim._charge(customer, Decimal("60"), date(2026, 12, 10), "TEST", "charge")
    assert customer.goodwill == 0
    assert customer.referral_credit == 0
    assert customer.cash == 0


def test_order_value_exactly_60_has_no_delivery_fee():
    initial = {
        "hubs": [{"id": "H1", "daily_capacity": 10}],
        "products": [{"id": "P1", "name": "Milk", "price": "60.00"}],
        "customers": [{"id": "C1", "name": "A", "hub_id": "H1", "wallet_balance": "100.00"}],
        "subscriptions": [{"id": "S1", "customer_id": "C1", "product_id": "P1", "quantity": 1, "frequency": "DAILY", "start_date": "2026-12-10"}],
    }
    result = Simulation(initial, [], date(2026, 12, 10), date(2026, 12, 10)).run()
    delivery = result["delivery_lists"][0]["orders"][0]
    assert delivery["fee"] == 0
    assert result["wallet_balances"]["C1"]["total"] == Decimal("40.00")


def test_hold_length_boundaries_are_inclusive():
    initial = {
        "hubs": [{"id": "H1", "daily_capacity": 10}],
        "products": [{"id": "P1", "name": "Milk", "price": "30.00"}],
        "customers": [{"id": "C1", "name": "A", "hub_id": "H1", "wallet_balance": "100.00"}],
        "subscriptions": [{"id": "S1", "customer_id": "C1", "product_id": "P1", "quantity": 1, "frequency": "DAILY", "start_date": "2026-12-10"}],
    }
    commands = [
        {"type": "VACATION_HOLD", "submitted_at": "2026-12-09T10:00:00", "subscription_id": "S1", "start_date": "2026-12-12", "end_date": "2026-12-13"},
        {"type": "VACATION_HOLD", "submitted_at": "2026-12-09T10:01:00", "subscription_id": "S1", "start_date": "2026-12-15", "end_date": "2027-01-13"},
    ]
    result = Simulation(initial, commands, date(2026, 12, 10), date(2026, 12, 10)).run()
    assert not result["errors"]
