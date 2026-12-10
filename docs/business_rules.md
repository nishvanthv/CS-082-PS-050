# Business Rule Register — CS-082 / PS-050

Status: implementation register. Where the assignment leaves details open, assumptions are explicit and documented.

| ID | Requirement and planned behavior | Key tests / unresolved interpretation |
|---|---|---|
| BR-01 | Changes to quantity, skip, hold or resume submitted before 21:00 take effect next day; at/after 21:00 take effect day after next. | Test 20:59, exactly 21:00, 21:01, date rollover, timezone. Assignment says “before 21:00”; exact boundary is after-cutoff. |
| BR-02 | Expand DAILY, ALTERNATE (start and every 2nd day), WEEKDAYS, WEEKLY on start weekday, CUSTOM weekdays. Hold/skip suppress but do not shift cadence. | CUSTOM uses Monday=0 through Sunday=6. Tests cover each frequency and alternate cadence through a 3-day hold. |
| BR-03 | Charge at 05:00 delivery day using price effective that date. If net amount exceeds available wallet funds after allowed recharge, mark `NOT_DELIVERED_LOW_BALANCE`. | Exact zero succeeds; insufficient funds produces no delivery; determine whether fee is included in the same atomic charge. |
| BR-04 | If balance would go below zero, attempt configured recharge (default ₹500) once per customer per day. Failed recharge leaves delivery held. | Several due lines cause one daily grouped charge and one recharge attempt. A customer's `recharge_fail_dates` list simulates a declined recharge. |
| BR-05 | Holds are 2–30 inclusive days and at most three requests per customer per request-calendar-month. A hold starting tomorrow submitted before 21:00 takes effect tomorrow; at/after 21:00 it is rejected for tomorrow. Held occurrences are not charged. A covered weekly occurrence is skipped, not moved. | Tests cover exactly 2 and 30 days and a fourth request. Cross-month ranges count against the month in which the request was submitted. |
| BR-06 | Daily fee is ₹0 when day's combined order value is at least ₹60, otherwise ₹10; charged once per customer/day. Active monthly ₹149 pass waives fee; mid-month pass is prorated by remaining days, including purchase day, divided by days in month and rounded half-up to a rupee. | Tests cover exact ₹60 and last-day purchase. Failed pass charges do not activate a pass. |
| BR-07 | Price revision applies from announcement date + 3 days. Existing subscriptions retain the old price for seven calendar days starting on the general effective date; the new price applies on effective date + 7. | Test announcement and effective boundaries; a revision announced five days after subscription creation retains the earlier price during the seven-day grace window. |
| BR-08 | Company-fault failure refunds each item and the one daily fee, then adds ₹5 goodwill per item. Customer-access failure refunds 50% perishable and 100% non-perishable; the daily fee remains. Leaked/damaged items reported within 24 hours, inclusive, get 100% item refund. | Tests cover company fault, both perishability cases, and the exact 24-hour boundary. The daily fee is refunded only for company fault. |
| BR-09 | A monthly-billed subscription is charged once per month. Mid-month start is prorated. A quantity change after the monthly charge adjusts by `(new quantity - old quantity) × monthly price × remaining calendar days / days in month`, including the change date. | Uses Decimal half-up to cents. If that month's base charge has not posted yet, the upcoming charge uses the new quantity with no separate adjustment. |
| BR-10 | Referrer earns 10% of referred customer's delivery value in the first seven calendar days starting with the first paid delivery, capped at ₹100 per referred customer, credited seven days later. | A ready order with no failure outcome is treated as delivered; failed/held orders earn no referral value. Credit posts on the calendar date seven days after the first paid delivery. |
| BR-11 | On wallet closure, refund funded cash less supplied failed-recharge liability, floored at zero. Goodwill/referral credits are consumed before cash and are non-refundable. | Failed recharge dates are simulated using `recharge_fail_dates` in customer input. The brief does not define a persistent debt ledger, so any failure liability is supplied to the close command. |
| BR-12 | Hub capacity counts order lines. Lowest-value new subscription occurrences are deferred one day and retried until a slot is available; cadence anchors do not change and no charge occurs before delivery. | Ties use subscription ID then customer ID. Existing orders are not deferred. If existing lines alone exceed capacity, a notification records the unresolved conflict. |

## Required edge-case checklist

- [x] Quantity change submitted exactly 21:00 → day after next.
- [x] ALTERNATE subscription with a 3-day hold → original cadence continues.
- [x] Holds of exactly 2 and 30 days accepted.
- [x] Wallet reaches exactly ₹0 with auto-recharge off → charge succeeds, balance remains zero.
- [x] Pass purchased on final calendar day → one eligible day, prorated amount rounded to rupee.
- [x] Price revision announced 5 days after subscription creation → grandfathering behavior explicit.
- [x] Combined order exactly ₹60 → no delivery fee.
- [x] Fourth hold request in a calendar month → rejected.

## Proposed policy decisions for review

1. All schedule dates use local dates; hold and pause ranges are inclusive.
2. Cutoff comparisons use the submitted command timestamp, not processing time; exactly 21:00 is after cutoff.
3. Promotional balances are consumed goodwill first, referral second, funded cash last.
4. Pass proration rounds half-up to whole rupees; other ledger amounts round half-up to cents.
5. Referral accrual uses the first seven calendar days from the first paid delivery; day-eight credit is posted even if no delivery occurs on that date.
6. Capacity ties break by subscription ID, then customer ID; a deferred first occurrence retries until a slot is free.
7. A day's wallet debit is atomic across a customer's eligible lines and one shared fee. Customer-caused delivery failures do not refund that fee.
8. Monthly subscription fees cover the subscription month; holds and delivery failures affect scheduled occurrences and refunds but do not reverse the monthly base fee unless BR-09 quantity proration applies.

These are implementation assumptions where the email leaves details open. Mentor clarification and visible expected outputs take precedence.
