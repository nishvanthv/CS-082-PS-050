# CS-082 / PS-050 — Software Design Document

**Project:** Subscription Box and Daily Milk Delivery with Vacation Holds and Proration  
**Version:** 0.1 — design for review  
**Language:** Python 3.10+  
**Persistence:** JSON files  
**Interface:** command-file driven; no UI or web framework

## 1. Purpose and scope

Build a deterministic backend simulator for recurring daily essentials. It registers customers, manages subscriptions and dated changes, expands eligible deliveries, applies wallet billing and refunds, enforces hub capacity, and emits delivery lists, statements, invoices and notifications. The project is one integrated system and is intended to be understood end to end.

In scope: customer and hub setup; product catalog and dated prices; five subscription frequencies; quantity changes, pause/resume, holds, skips and add-ons; passes; wallet recharge, charges and refunds; delivery outcomes; referral credits; monthly invoices; JSON input/output and validation.

Out of scope: graphical interface, web service, live payments, route optimization and multi-process concurrency.

## 2. Glossary

| Term | Meaning |
|---|---|
| Order line | One subscription or add-on for one customer on one delivery date |
| Delivery day | Local calendar date on which an eligible order is billed and scheduled |
| Hold | Inclusive date range suppressing planned occurrences without changing cadence |
| Skip | One dated suppression of an occurrence |
| Cut-off | Local 21:00 command boundary for next-day changes |
| Delivery pass | Customer monthly entitlement that waives daily delivery fees |
| Grandfathering | Temporary retention of an old product price after a revision |
| Wallet credit | Goodwill or referral value tracked separately from funded cash |
| Proration | Charge/refund proportional to the relevant days in a calendar month |

## 3. Functional requirements

1. Register customers with wallet, delivery slot, address, hub and auto-recharge settings.
2. Create subscriptions with product, quantity, start date and DAILY, ALTERNATE, WEEKDAYS, WEEKLY or CUSTOM frequency.
3. Process dated quantity changes, pause/resume, vacation holds, skips and add-ons.
4. Produce hub-wise daily delivery lists and record delivery outcomes.
5. Charge wallet by effective price, delivery fee, pass, hold and proration rules; support auto-recharge.
6. Produce customer wallet statements and monthly subscription invoices.

## 4. Architecture

```mermaid
flowchart LR
  A[JSON command file] --> B[Command parser and validator]
  B --> C[Simulation orchestrator]
  C --> D[Subscription and schedule services]
  C --> E[Capacity allocator]
  C --> F[Pricing and billing services]
  F --> G[Wallet ledger]
  C --> H[Delivery outcome and referral services]
  D --> I[JSON repositories]
  E --> I
  G --> I
  H --> I
  I --> J[Reports: deliveries, statements, invoices, notices]
```

The simulator advances one local date at a time. Commands are validated and applied according to their effective date, then candidate order lines are expanded, exclusions and capacity are applied, billing is attempted, deliverable lines are emitted, supplied outcomes are settled, and reports are written. All monetary values are `Decimal`; JSON represents money as decimal strings. Dates and times use ISO-8601 local values and an explicit configured timezone.

## 5. Main domain model

| Entity | Key fields and responsibility |
|---|---|
| Customer | id, name, address, hub_id, slot, wallet_id, auto-recharge amount, referrer_id |
| Wallet | id, customer_id, funded_balance, goodwill_balance, referral_balance, closed_at |
| WalletTransaction | id, customer_id, timestamp, type, amount, bucket allocations, balance_after, reference, explanation |
| Hub | id, name, daily_order_line_capacity |
| Product | id, name, perishable, base price and price history |
| PriceRevision | product_id, announced_at, effective_at, old/new price |
| Subscription | id, customer_id, product_id, quantity, frequency, start_date, status, billing_mode |
| SubscriptionChange | subscription_id, kind, submitted_at, effective_date, payload |
| VacationHold | subscription_id, inclusive start/end dates, submitted_at |
| Skip | subscription_id, delivery_date, submitted_at |
| AddOn | customer_id, product_id, quantity, delivery_date, submitted_at |
| DeliveryPass | customer_id, purchased_at, month, amount_paid |
| Delivery | id, date, customer_id, hub_id, source_id, lines, item_total, fee, status, outcome |
| Invoice | customer_id, month, line items, totals, generated_at |
| Referral | referrer_id, referred_customer_id, first_delivery_date, earned_value, credited_at |

```mermaid
erDiagram
 CUSTOMER ||--|| WALLET : owns
 CUSTOMER }o--|| HUB : assigned_to
 CUSTOMER ||--o{ SUBSCRIPTION : creates
 SUBSCRIPTION }o--|| PRODUCT : selects
 SUBSCRIPTION ||--o{ SUBSCRIPTION_CHANGE : receives
 SUBSCRIPTION ||--o{ VACATION_HOLD : has
 SUBSCRIPTION ||--o{ SKIP : has
 CUSTOMER ||--o{ ADD_ON : places
 CUSTOMER ||--o{ DELIVERY : receives
 HUB ||--o{ DELIVERY : fulfills
 WALLET ||--o{ WALLET_TRANSACTION : records
 CUSTOMER ||--o{ DELIVERY_PASS : buys
 CUSTOMER ||--o{ INVOICE : receives
 PRODUCT ||--o{ PRICE_REVISION : has
 CUSTOMER ||--o{ REFERRAL : participates
```

## 6. Frequency and lifecycle

DAILY matches each date on/after start; ALTERNATE matches when elapsed days from original start are divisible by two; WEEKDAYS matches Monday–Friday; WEEKLY matches the start date's weekday; CUSTOM matches explicitly listed weekdays. Holds and skips suppress an occurrence and never move the cadence anchor.

```mermaid
stateDiagram-v2
 [*] --> ACTIVE: create
 ACTIVE --> PAUSED: pause effective
 PAUSED --> ACTIVE: resume effective
 ACTIVE --> CANCELLED: cancel
 PAUSED --> CANCELLED: cancel
 ACTIVE --> COMPLETED: end date reached
```

Holds/skips are dated scheduling records, not subscription states. Changes submitted before 21:00 local time are effective for tomorrow; at or after 21:00 they are effective the day after tomorrow.

## 7. Daily processing and money flow

1. Load and validate commands, base data and existing state.
2. Apply commands whose effective date is reached, preserving submission time.
3. Expand subscription and add-on candidates for the date.
4. Exclude paused, held and skipped lines.
5. Allocate hub capacity; defer eligible lowest-value new subscriptions and notify.
6. Group remaining lines by customer/day; calculate item totals, fee and pass eligibility.
7. At 05:00, attempt the day's net charge. If needed, attempt one configured recharge that day; insufficient funds after recharge means `NOT_DELIVERED_LOW_BALANCE`.
8. Emit only paid lines as ready for delivery.
9. Apply recorded delivery outcome, refund and goodwill rules; accrue referral earnings.
10. Persist state and produce reports/invoices.

Wallet charge allocation consumes goodwill and referral credits before funded balance. The order between goodwill and referral is unspecified by the brief; proposed default is goodwill first, then referral, then funded balance. Every allocation is recorded. A failed auto-recharge does not authorize a negative balance; closure refund is funded balance less any recorded failed-recharge liability, floored at zero, while promotional credits are non-refundable.

## 8. Persistence and command contract

Use a `data/` directory for input fixtures and `output/` for generated state/reports. JSON repositories write to a temporary sibling file and atomically replace the target to avoid partial files. Inputs are versioned with a `schema_version`. IDs are stable strings; lists that affect results are sorted deterministically.

Command input is JSON Lines: one JSON object per line, with `type`, `submitted_at`, and operation-specific fields. Supported types include `REGISTER_CUSTOMER`, `CREATE_SUBSCRIPTION`, `CHANGE_QUANTITY`, `PAUSE`, `RESUME`, `VACATION_HOLD`, `SKIP_DELIVERY`, `ADD_ON`, `BUY_DELIVERY_PASS`, `PRICE_REVISION`, `DELIVERY_OUTCOME`, `CLOSE_WALLET`, and `GENERATE_REPORTS`. Invalid commands produce a line-numbered error and do not mutate state.

Money fields serialize as two-decimal strings (for example `"60.00"`); timestamps are ISO-8601; enum values are uppercase. Output includes hub/date delivery JSON, per-customer transaction statements, monthly invoices, notifications and validation errors.

## 9. Validation and reproducibility

Validate unique IDs, references, positive quantities and prices, valid dates, frequency configuration, hold duration/count, hub capacity, and command-specific required fields. Fail invalid setup before simulation; reject invalid individual commands without partially applying them. For identical inputs/configuration, outputs must be byte-stable apart from explicitly supplied generation timestamps.

## 10. Module ownership

The student has asked to complete and understand the whole project as one integrated effort. Therefore the design assigns end-to-end implementation and integration ownership to Nishvanth; teammates may review and contribute commits without isolating the project into separate subprojects. Confirm this ownership wording with the team before the formal Week 1 submission because the assignment asks for named module ownership for all three members.

## 11. Delivery plan

Week 1: review this design and rule register, resolve assumptions, submit design. Week 2: implement core input, customer/subscription, scheduling, wallet and output flows. Week 3: complete all rules, validation, edge cases and interactions. Week 4: documentation, single-command tests, demo and viva preparation. Coding begins after design submission and review, as stated in the assignment.

## 12. Open decisions for design review

See `business_rules.md` for rule-specific interpretations. Main items: boundary inclusivity and timezone; referral day definition; pricing grandfathering interval; billing model for monthly boxes; whether hold count is per customer or subscription; capacity tie-break and treatment of regular lines; fee/refund allocation when a multi-subscription daily order partially fails; recharge timing when multiple orders share a customer; rounding mode for pass/proration; wallet closure with failed recharge debt; and precise day-eight referral credit timing.
