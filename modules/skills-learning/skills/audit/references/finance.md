# Audit playbook: Budgets, Invoices, Forecasts & Financial Records

Load when auditing spreadsheets, budgets, cost models, reconciliations, invoices, or financial summaries under `MODE = READ_ONLY`.

## Promise inventory

- Record stated totals, balances, period boundaries (start/end dates, cash vs. accrual), currencies, tax rates, exchange rates, and approval thresholds.
- Note every assumption driving forecasts (headcount, growth, utilization, inflation, unit costs).

## Cold-start walkthrough

1. Recompute all key totals, ratios, and rollups independently with a short script — never rely on mental arithmetic or cached formula displays.
2. Trace a sample of line items end-to-end from raw source receipts/statements to sub-ledgers to summary tables.
3. Verify opening balance + period movements = closing balance for every account and period.

## Cross-surface join checks

- Confirm every summary figure matches its backing detail sheet, invoice list, or bank/ledger extract.
- Verify unit consistency (monthly vs. annual, pre-tax vs. post-tax, net vs. gross, single currency vs. FX-converted).
- Check that prose narratives, slides, and executive tables quote the exact current numbers from the backing model.

## Disconfirmation pass

- Hunt double-counted transfers, omitted recurring obligations, broken formula ranges, hardcoded overrides inside formula columns, and rounding drift.
- Test boundary dates (period cutoffs, delayed invoices, refunds, one-time vs. recurring items).
- Flag unverified external figures (unconfirmed tax treatment, unquoted vendor rates, missing receipts) as `UNTESTED`, never `KEPT`.
