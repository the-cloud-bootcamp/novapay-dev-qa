# app/ · the NovaPay app

This is the real code behind NovaPay. The same files run in AWS (as the Lambda function `novapay-api` and the pages
on CloudFront) and on your HQ computer (with `novapay dev`).

| Path | What it is |
|---|---|
| `api/novapay_api.py` | The API: one Python function, no framework, a small router. Routes: `/api/health`, `/api/menu`, `/api/payments`, `/api/receipts/{id}`, `/api/refunds`, `/api/payouts`, `/api/payouts/run`, `/api/status` |
| `api/store.py` | Where the data lives: `DynamoStore` (the four DynamoDB tables in AWS) or `MemoryStore` (in memory, for `novapay dev` and the tests) |
| `api/novapay_status.py` | The checks behind the `/status` page |
| `web/` | The pages: checkout, receipt, dashboard, refunds, payouts, status |
| `tests/` | The tests (pytest). `buy(*item_ids)` in `test_payments.py` buys items on an in-memory NovaPay |

The house rule: **every amount of money is a whole number of cents** (`1059` = $10.59).

## Run, test, publish (always from the repo folder)

| What | Command | What it touches |
|---|---|---|
| Run the app in HQ | `cd ~/novapay-dev-qa && novapay dev` → open port 3000 (or the port it prints) in HQ Preview | Nothing in AWS: an in-memory database that starts empty every time |
| Run the tests | `python3 -m pytest app/tests` | Nothing in AWS |
| Publish | `novapay deploy` (after the human's OK, tests green first) | Packs `app/` and updates the live `novapay-api` function and the pages |

If `python3 -m pytest` says "No module named pytest", the agent installs it once with `pip install --user pytest`
(or `uv pip install pytest`).

The live address is printed by `novapay status`. Pay with the test card `4242 4242 4242 4242` (fake money, no real
charge).
