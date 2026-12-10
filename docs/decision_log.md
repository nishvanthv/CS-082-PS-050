# Technical Decision Log — CS-082 / PS-050

| ID | Decision | Reason / status |
|---|---|---|
| D-01 | Use Python 3.10+ | User-selected language; supported by assignment. |
| D-02 | Use JSON files for persistence | User-selected storage; no database server required. |
| D-03 | Use a command-file interface | Matches assignment; avoids unscored UI work. |
| D-04 | Use `Decimal` for all monetary calculations | Prevents binary floating-point errors. |
| D-05 | Serialize money as decimal strings | JSON has no decimal type; preserves exact values. |
| D-06 | Separate subscription agreements from delivery occurrences | Holds, skips and failures must not erase recurring agreement state. |
| D-07 | Represent holds/skips as dated records | Keeps recurring cadence stable. |
| D-08 | Process one local date at a time in a fixed ordered pipeline | Makes billing, scheduling and reports reproducible. |
| D-09 | Keep a transaction ledger with balance-after and explanation | Each support question must be traceable. |
| D-10 | Track cash, goodwill and referral balances separately | Promotional funds are non-refundable and must be auditable. |
| D-11 | Consume goodwill before referral before funded cash | The brief requires promotional credits before funded balance but leaves the two credit types unordered; the implementation fixes a stable order for explainable statements. |
| D-12 | Apply command cutoff at 21:00 local time; at exactly 21:00 use day-after-next | Direct interpretation of “before 21:00”; verify boundary expected output. |
| D-13 | Use JSON Lines for command stream | Allows ordered, line-addressable commands and clear validation errors. |
| D-14 | Reject invalid commands without partial mutation | Preserves valid state and makes failures understandable. |
| D-15 | Sort IDs for deterministic tie-breaks and output | Prevents input ordering from changing results. |
| D-16 | Defer a new subscription occurrence without moving its cadence anchor; retry one day at a time until capacity is free | Preserves BR-02 frequency expansion while respecting the hub's daily line limit. |
| D-17 | End-to-end ownership belongs to Nishvanth in this working plan | Matches request to complete the whole project; formal three-member ownership table needs team confirmation. |
| D-18 | Monthly-billed subscriptions are charged once per month and prorated on mid-month starts and quantity changes | Implements BR-09 with calendar-day proration and Decimal rounding. |
| D-19 | Recharge failure can be reproduced with `recharge_fail_dates` in customer input | Makes payment-failure scenarios deterministic without a live payment provider. |
| D-20 | Monthly invoices include wallet transactions and dated delivery details for every month in the selected range | Keeps customer billing reports present even in quiet months. |

Decisions D-11, D-12, D-16 and D-18 encode assumptions to compare with mentor guidance and visible expected outputs.
