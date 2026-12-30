# Invoice Tracker

A small web app for freelancers: record invoices and part payments, and see what is still owed and what is overdue.

**Built with:** Python, Flask, SQLite, Jinja templates

## Run it

```
python3 -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open http://localhost:5000. The database file is created the first time you run it.

## Test it

```
pytest
```

## Design choices

- Money is stored in cents as whole numbers, so totals never pick up rounding errors.
- An invoice's status is worked out from its payments and due date rather than stored, so it can't go out of date.
- A payment larger than the amount owed is refused.

**Limits:** there is no login, so run it on your own computer only. An invoice has up to five items.
