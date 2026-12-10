from datetime import date
from decimal import Decimal

import pytest

from src.engine import Simulation, change_effective_date
from src.models import Product, Subscription


def initial(*, price="30.00", balance="1000.00", frequency="DAILY", start="2026-12-10", perishable=True, monthly=False, capacity=20, quantity=1, customers=None):
    return {
        "hubs": [{"id": "H1", "name": "Hub", "daily_capacity": capacity}],
        "products": [{"id": "P1", "name": "Item", "price": price, "perishable": perishable, "monthly_billed": monthly}],
        "customers": customers or [{"id": "C1", "name": "Buyer", "hub_id": "H1", "wallet_balance": balance}],
        "subscriptions": [{"id": "S1", "customer_id": "C1", "product_id": "P1", "quantity": quantity, "frequency": frequency, "start_date": start}],
    }


def sim(data, commands=None, start="2026-12-10", end="2026-12-10"):
    return Simulation(data, commands or [], date.fromisoformat(start), date.fromisoformat(end))


def test_br01_before_and_exact_cutoff():
    assert change_effective_date(__import__("datetime").datetime.fromisoformat("2026-12-10T20:59:59")) == date(2026, 12, 11)
    assert change_effective_date(__import__("datetime").datetime.fromisoformat("2026-12-10T21:00:00")) == date(2026, 12, 12)


def test_br01_exact_cutoff_quantity_change_takes_effect_day_after_next():
    commands = [{"type": "CHANGE_QUANTITY", "submitted_at": "2026-12-10T21:00:00", "subscription_id": "S1", "quantity": 2}]
    result = sim(initial(price="30.00"), commands, "2026-12-10", "2026-12-12").run()
    quantities = {order["date"]: order["lines"][0]["quantity"] for report in result["delivery_lists"] for order in report["orders"]}
    assert quantities == {"2026-12-10": 1, "2026-12-11": 1, "2026-12-12": 2}


@pytest.mark.parametrize("frequency,expected", [
    ("DAILY", [10, 11, 12, 13, 14, 15, 16, 17]),
    ("ALTERNATE", [10, 12, 14, 16]),
    ("WEEKDAYS", [10, 11, 14, 15, 16, 17]),
    ("WEEKLY", [10, 17]),
    ("CUSTOM", [10, 12, 14, 16, 17]),
])
def test_br02_frequency_expansion(frequency, expected):
    sub = Subscription("S1", "C1", "P1", 1, frequency, date(2026, 12, 10), weekdays=(3, 5, 0, 2) if frequency == "CUSTOM" else ())
    days = [d.day for d in (date(2026, 12, n) for n in range(10, 18)) if sub.active_on(d)]
    assert days == expected


def test_br02_alternate_cadence_survives_three_day_hold():
    data = initial(frequency="ALTERNATE", price="60.00")
    commands = [{"type": "VACATION_HOLD", "submitted_at": "2026-12-09T19:00:00", "subscription_id": "S1", "start_date": "2026-12-11", "end_date": "2026-12-13"}]
    result = sim(data, commands, "2026-12-10", "2026-12-16").run()
    dates = [row["delivery_date"] for row in result["delivery_lists"] if row["orders"]]
    assert dates == ["2026-12-10", "2026-12-14", "2026-12-16"]


def test_br03_zero_balance_after_charge_succeeds():
    result = sim(initial(price="50.00", balance="60.00")).run()
    assert result["delivery_lists"][0]["orders"][0]["status"] == "READY_FOR_DELIVERY"
    assert result["wallet_balances"]["C1"]["total"] == Decimal("0.00")


def test_br03_insufficient_balance_holds_delivery():
    result = sim(initial(price="60.00", balance="20.00")).run()
    assert result["delivery_lists"][0]["orders"][0]["status"] == "NOT_DELIVERED_LOW_BALANCE"


def test_br04_recharge_once_and_record_it():
    data = initial(price="60.00", balance="0.00")
    data["customers"][0].update(auto_recharge=True, recharge_amount="100.00")
    result = sim(data).run()
    kinds = [t["type"] for t in result["wallet_statements"]["C1"]]
    assert kinds.count("AUTO_RECHARGE") == 1
    assert result["delivery_lists"][0]["orders"][0]["status"] == "READY_FOR_DELIVERY"


def test_br04_many_lines_for_one_customer_only_need_one_daily_recharge():
    data = initial(price="30.00", balance="0.00")
    data["customers"][0].update(auto_recharge=True, recharge_amount="60.00")
    data["products"].append({"id": "P2", "name": "Second", "price": "30.00"})
    data["subscriptions"].append({"id": "S2", "customer_id": "C1", "product_id": "P2", "quantity": 1, "frequency": "DAILY", "start_date": "2026-12-10"})
    result = sim(data).run()
    transactions = result["wallet_statements"]["C1"]
    assert sum(t["type"] == "AUTO_RECHARGE" for t in transactions) == 1
    assert sum(t["type"] == "DELIVERY_CHARGE" for t in transactions) == 1


def test_br04_failed_recharge_holds_order():
    data = initial(price="60.00", balance="0.00")
    data["customers"][0].update(auto_recharge=True, recharge_amount="50.00", recharge_fail_dates=["2026-12-10"])
    result = sim(data).run()
    assert result["wallet_statements"]["C1"][0]["type"] == "AUTO_RECHARGE_FAILED"
    assert result["delivery_lists"][0]["orders"][0]["status"] == "NOT_DELIVERED_LOW_BALANCE"


def test_br05_hold_boundaries_and_fourth_request():
    commands = []
    ranges = [("2026-12-12", "2026-12-13"), ("2026-12-15", "2027-01-13"), ("2026-12-20", "2026-12-21"), ("2026-12-24", "2026-12-25")]
    for index, (start, end) in enumerate(ranges):
        commands.append({"type": "VACATION_HOLD", "submitted_at": f"2026-12-09T{10+index:02}:00:00", "subscription_id": "S1", "start_date": start, "end_date": end})
    result = sim(initial(), commands, "2026-12-10", "2026-12-10").run()
    assert len(result["errors"]) == 1
    assert "maximum three" in result["errors"][0]["error"]


def test_br06_exact_sixty_has_no_daily_fee():
    result = sim(initial(price="60.00")).run()
    txn = result["wallet_statements"]["C1"][-1]
    assert txn["amount"] == Decimal("-60.00")


def test_br06_last_day_pass_is_five_rupees_and_waives_fee():
    data = initial(price="30.00", start="2026-12-31")
    commands = [{"type": "BUY_DELIVERY_PASS", "submitted_at": "2026-12-31T18:00:00", "customer_id": "C1"}]
    result = sim(data, commands, "2026-12-31", "2026-12-31").run()
    txns = result["wallet_statements"]["C1"]
    assert txns[0]["type"] == "PASS_PURCHASE" and txns[0]["amount"] == Decimal("-5.00")
    assert next(t for t in txns if t["type"] == "DELIVERY_CHARGE")["amount"] == Decimal("-30.00")


def test_br06_failed_pass_charge_does_not_create_entitlement():
    data = initial(price="30.00", balance="0.00")
    command = {"type": "BUY_DELIVERY_PASS", "submitted_at": "2026-12-10T10:00:00", "customer_id": "C1"}
    simulation = sim(data, [command])
    result = simulation.run()
    assert simulation.passes == {}
    assert any("insufficient" in row["error"] for row in result["errors"])


def test_br07_revision_effective_date_and_grandfather_window():
    product = Product("P", "Item", Decimal("30.00"), price_history=[{"announced_date": "2026-12-10", "effective_date": "2026-12-13", "price": "40.00"}])
    assert product.price_on(date(2026, 12, 12), date(2026, 12, 5)) == Decimal("30.00")
    assert product.price_on(date(2026, 12, 19), date(2026, 12, 5)) == Decimal("30.00")
    assert product.price_on(date(2026, 12, 20), date(2026, 12, 5)) == Decimal("40.00")
    assert product.price_on(date(2026, 12, 13), date(2026, 12, 11)) == Decimal("40.00")


def test_br08_operations_failure_refunds_item_and_fee_adds_goodwill():
    commands = [{"type": "DELIVERY_OUTCOME", "submitted_at": "2026-12-10T08:00:00", "delivery_date": "2026-12-10", "customer_id": "C1", "outcome": "NOT_DELIVERED_OPS"}]
    result = sim(initial(price="30.00"), commands).run()
    txns = result["wallet_statements"]["C1"]
    assert [t["type"] for t in txns][-3:] == ["DELIVERY_REFUND", "FEE_REFUND", "GOODWILL_CREDIT"]
    assert result["wallet_balances"]["C1"]["total"] == Decimal("1005.00")


@pytest.mark.parametrize("perishable,expected", [(True, Decimal("15.00")), (False, Decimal("30.00"))])
def test_br08_customer_fault_refund_uses_product_type(perishable, expected):
    commands = [{"type": "DELIVERY_OUTCOME", "submitted_at": "2026-12-10T08:00:00", "delivery_date": "2026-12-10", "customer_id": "C1", "outcome": "NOT_DELIVERED_CUSTOMER"}]
    result = sim(initial(price="30.00", perishable=perishable), commands).run()
    refund = next(t for t in result["wallet_statements"]["C1"] if t["type"] == "DELIVERY_REFUND")
    assert refund["amount"] == expected


def test_br08_damaged_report_at_24_hours_is_refunded():
    commands = [{"type": "DELIVERY_OUTCOME", "submitted_at": "2026-12-10T08:00:00", "delivery_date": "2026-12-10", "customer_id": "C1", "outcome": "DAMAGED", "reported_within_hours": 24}]
    result = sim(initial(price="30.00"), commands).run()
    assert next(t for t in result["wallet_statements"]["C1"] if t["type"] == "DELIVERY_REFUND")["amount"] == Decimal("30.00")


def test_br09_monthly_quantity_change_prorates_remaining_days():
    data = initial(price="310.00", balance="1000.00", monthly=True)
    commands = [{"type": "CHANGE_QUANTITY", "submitted_at": "2026-12-10T20:59:00", "subscription_id": "S1", "quantity": 2}]
    result = sim(data, commands, "2026-12-10", "2026-12-11").run()
    adjustment = next(t for t in result["wallet_statements"]["C1"] if t["type"] == "MONTHLY_QUANTITY_PRORATION")
    assert adjustment["date"] == "2026-12-11"
    assert adjustment["amount"] == Decimal("-210.00")


def test_br09_monthly_quantity_decrease_refunds_prorated_difference():
    data = initial(price="310.00", balance="1500.00", monthly=True, quantity=2)
    commands = [{"type": "CHANGE_QUANTITY", "submitted_at": "2026-12-10T20:59:00", "subscription_id": "S1", "quantity": 1}]
    result = sim(data, commands, "2026-12-10", "2026-12-11").run()
    refund = next(t for t in result["wallet_statements"]["C1"] if t["type"] == "MONTHLY_QUANTITY_REFUND")
    assert refund["amount"] == Decimal("210.00")


def test_br09_monthly_subscription_starting_midmonth_is_prorated():
    data = initial(price="310.00", balance="1000.00", monthly=True, start="2026-12-15")
    result = sim(data, start="2026-12-10", end="2026-12-15").run()
    charge = next(t for t in result["wallet_statements"]["C1"] if t["type"] == "MONTHLY_SUBSCRIPTION_CHARGE")
    assert charge["date"] == "2026-12-15"
    assert charge["amount"] == Decimal("-170.00")


def test_monthly_charge_retries_after_a_declined_recharge_day():
    data = initial(price="310.00", balance="0.00", monthly=True)
    data["customers"][0].update(auto_recharge=True, recharge_amount="500.00", recharge_fail_dates=["2026-12-10"])
    result = sim(data, start="2026-12-10", end="2026-12-11").run()
    assert [d["orders"][0]["status"] for d in result["delivery_lists"] if d["orders"]] == ["NOT_DELIVERED_LOW_BALANCE", "READY_FOR_DELIVERY"]
    assert sum(t["type"] == "MONTHLY_SUBSCRIPTION_CHARGE" for t in result["wallet_statements"]["C1"]) == 1


def test_br10_referral_credit_caps_and_posts_day_eight():
    customers = [{"id": "C1", "name": "Referrer", "hub_id": "H1", "wallet_balance": "0"}, {"id": "C2", "name": "Referred", "hub_id": "H1", "wallet_balance": "2000", "referrer_id": "C1"}]
    data = initial(price="200.00", customers=customers)
    data["subscriptions"][0]["customer_id"] = "C2"
    result = sim(data, start="2026-12-10", end="2026-12-18").run()
    txns = result["wallet_statements"]["C1"]
    credit = next(t for t in txns if t["type"] == "REFERRAL_CREDIT")
    assert credit["date"] == "2026-12-17"
    assert credit["amount"] == Decimal("100.00")


def test_br10_failed_company_delivery_does_not_earn_referral_credit():
    customers = [{"id": "C1", "name": "Referrer", "hub_id": "H1", "wallet_balance": "0"}, {"id": "C2", "name": "Referred", "hub_id": "H1", "wallet_balance": "200", "referrer_id": "C1"}]
    data = initial(price="30.00", customers=customers)
    data["subscriptions"][0]["customer_id"] = "C2"
    command = {"type": "DELIVERY_OUTCOME", "submitted_at": "2026-12-10T08:00:00", "delivery_date": "2026-12-10", "customer_id": "C2", "outcome": "NOT_DELIVERED_OPS"}
    result = sim(data, [command], "2026-12-10", "2026-12-10").run()
    assert not any(t["type"] == "REFERRAL_CREDIT" for t in result["wallet_statements"]["C1"])


def test_br11_closure_refunds_funded_cash_only_and_zeros_wallet():
    data = initial(balance="300.00")
    data["customers"][0].update(goodwill_balance="50.00", referral_balance="25.00")
    commands = [{"type": "CLOSE_WALLET", "submitted_at": "2026-12-10T09:00:00", "customer_id": "C1", "failed_recharge_debt": "20.00"}]
    result = sim(data, commands).run()
    assert result["wallet_balances"]["C1"]["total"] == Decimal("0.00")
    close = next(t for t in result["wallet_statements"]["C1"] if t["type"] == "CLOSURE_REFUND")
    assert close["amount"] == Decimal("-280.00")
    assert sum(t["amount"] for t in result["wallet_statements"]["C1"]) == Decimal("-375.00")


def test_br12_capacity_defers_lowest_value_new_line():
    data = initial(price="10.00", balance="1000.00", capacity=1)
    data["products"].append({"id": "P2", "name": "Premium", "price": "60.00"})
    data["subscriptions"].append({"id": "S2", "customer_id": "C1", "product_id": "P2", "quantity": 1, "frequency": "WEEKLY", "start_date": "2026-12-10"})
    simulation = sim(data, start="2026-12-10", end="2026-12-11")
    result = simulation.run()
    delivered = [(order["date"], order["lines"][0]["id"]) for report in result["delivery_lists"] for order in report["orders"]]
    assert delivered == [("2026-12-10", "S2"), ("2026-12-11", "S1")]
    assert simulation.subscriptions["S1"].start_date == date(2026, 12, 10)
    assert any(n["type"] == "CAPACITY_DEFERRED" and n["order_id"] == "S1" for n in result["notifications"])


def test_invoices_exist_for_each_customer_and_month_even_without_transactions():
    data = initial()
    data["hubs"].append({"id": "H2", "name": "Empty", "daily_capacity": 2})
    result = sim(data, start="2026-12-10", end="2027-01-02").run()
    assert len(result["invoices"]) == 2
    assert all(invoice["customer_id"] == "C1" for invoice in result["invoices"])
    assert all("transactions" in invoice and "deliveries" in invoice for invoice in result["invoices"])


def test_invoice_totals_separate_wallet_recharge_from_subscription_charges():
    data = initial(price="60.00", balance="0.00")
    data["customers"][0].update(auto_recharge=True, recharge_amount="100.00")
    result = sim(data).run()
    invoice = result["invoices"][0]
    assert invoice["total_charges"] == Decimal("60.00")
    assert invoice["total_credits"] == Decimal("0.00")
    assert invoice["net_wallet_change"] == Decimal("40.00")


def test_daily_hub_reports_include_empty_hub_days():
    data = initial()
    data["hubs"].append({"id": "H2", "name": "Empty", "daily_capacity": 2})
    result = sim(data).run()
    assert {(r["hub_id"], r["delivery_date"]) for r in result["delivery_lists"]} == {("H1", "2026-12-10"), ("H2", "2026-12-10")}
