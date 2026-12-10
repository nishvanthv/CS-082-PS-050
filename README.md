# CS-082 / PS-050

Subscription Box and Daily Milk Delivery with Vacation Holds and Proration. This is a Python 3.10+ command-file driven simulation with JSON persistence and an optional local browser dashboard.

## Run

From the project root:

```powershell
python -m src.main --data data --output output --start-date 2026-12-10 --end-date 2027-01-31
```

The program reads `data/initial.json` and `data/commands.jsonl`. It writes combined reports, wallet statements and monthly invoices below `output/`. Copy the sample input and edit it for your scenario. Money should be entered as decimal strings. Dates use ISO format (`YYYY-MM-DD`); command timestamps include local time (`YYYY-MM-DDTHH:MM:SS`).

## Browser front end

Start the local dashboard from the project root:

```powershell
python -m src.web --data data --output output
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000). The dark operations dashboard can run a date-range simulation, review hub deliveries and wallet activity, add customers, and create subscriptions. Customer and subscription forms update `data/initial.json`; simulation output is saved under `output/`. Stop the local server with Ctrl+C.

## Input structure

`initial.json` contains `hubs`, `products`, `customers`, and `subscriptions`. Frequency values are `DAILY`, `ALTERNATE`, `WEEKDAYS`, `WEEKLY`, and `CUSTOM`; CUSTOM uses weekday integers Monday=0 through Sunday=6 in a `weekdays` array.

Commands are one JSON object per line. Supported operations: `CHANGE_QUANTITY`, `PAUSE`, `RESUME`, `VACATION_HOLD`, `SKIP_DELIVERY`, `ADD_ON`, `BUY_DELIVERY_PASS`, `PRICE_REVISION`, `DELIVERY_OUTCOME`, and `CLOSE_WALLET`. A `DELIVERY_OUTCOME` names `delivery_date`, `customer_id` and one of `DELIVERED`, `NOT_DELIVERED_OPS`, `NOT_DELIVERED_CUSTOMER`, `LEAKED`, or `DAMAGED`. Leaked/damaged commands may set `reported_within_hours`.

For subscription changes, before 21:00 takes effect the next date; at/after 21:00 takes effect the date after next. Outcome commands settle the matching delivery after the day's schedule is created.

## Design and rules

- [Software design](docs/design_document.md)
- [Business rule register](docs/business_rules.md)
- [Decision log](docs/decision_log.md)
- [Five-minute demo script](docs/demo_script.md)
- [Design PDF](output/pdf/CS-082-PS-050_Design.pdf)

The documented assumptions resolve underspecified details for reproducibility. Mentor clarifications and the assignment's visible expected outputs take precedence. The monthly-billed box hold/refund interaction should be confirmed against the instructor's examples when they are provided.

## Tests

Install dependencies with `python -m pip install -r requirements.txt`, then run `python -m pytest -q`. The suite covers BR-01 through BR-12, the listed edge cases, billing interactions, and output generation.

Regenerate the design PDF after editing its source documents with `python docs/generate_design_pdf.py`.
