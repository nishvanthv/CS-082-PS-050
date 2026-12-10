# Five-minute demo script — CS-082 / PS-050

## Before recording

1. From the project root, run `python -m pytest -q` and confirm the suite passes.
2. Start the browser app with `python -m src.web --data data --output output` and open `http://127.0.0.1:8000`.
3. Keep `data/initial.json`, `data/commands.jsonl`, and `docs/business_rules.md` open for the code/input explanation.
4. Use the sample date range 2026-12-10 through 2027-01-31. The dashboard saves generated reports to `output/`.

## Recording outline (5:00)

| Time | Screen / narration |
|---|---|
| 0:00–0:30 | Introduce CS-082 / PS-050: one integrated Python and JSON subscription delivery backend, with a small local operations dashboard. |
| 0:30–1:10 | Show `initial.json`: hubs, products, customers, wallet settings, and daily, alternate-day, and weekly subscriptions. Explain that money is parsed with `Decimal`. |
| 1:10–1:50 | Run the date-range simulation from the dashboard. Show hub dispatch lists and explain that the engine advances one day at a time. |
| 1:50–2:30 | Open the customer and subscription screens. Add a demo customer and subscription; show that the JSON input is updated. |
| 2:30–3:20 | Show the wallet ledger and monthly invoice. Point out the transaction order: recharge attempt, daily charge, then settlement/refund entries. |
| 3:20–4:10 | Edge case 1: show the 21:00 cutoff test and the alternate-day subscription with a three-day hold. Explain that the hold suppresses occurrences without moving the cadence anchor. |
| 4:10–4:45 | Edge case 2: show the exact ₹60 fee boundary or monthly box quantity proration test. Explain the expected charge and transaction audit trail. |
| 4:45–5:00 | Show `python -m pytest -q`, the design PDF, and close with outputs: hub delivery lists, wallet statements, and monthly invoices. |

## Evidence to capture

- Dashboard overview and one hub's delivery list.
- Customer wallet statement with a charge and a settlement/credit.
- One BR-01/BR-02 boundary and one BR-06/BR-09 boundary.
- Passing test output.

Record the video locally with the institution's approved screen recorder, upload it to an approved share location, and paste the share link into the final submission email. Do not include real customer or payment data.
