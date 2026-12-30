"""Invoice Tracker: record invoices and part payments, and see what is overdue."""
import sqlite3
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Flask, abort, g, redirect, render_template, request, url_for

HERE = Path(__file__).parent
MAX_CENTS = 10**12

SUMMARY = """
    SELECT i.*,
        (SELECT COALESCE(SUM(quantity * price_cents), 0) FROM items WHERE invoice_id = i.id) AS total,
        (SELECT COALESCE(SUM(amount_cents), 0) FROM payments WHERE invoice_id = i.id) AS paid
    FROM invoices i
"""


def to_cents(text):
    """Turn '1,250.50' into 125050. Raises ValueError if it isn't a valid amount."""
    try:
        cents = Decimal(text.replace(",", "").strip()) * 100
        if not cents.is_finite() or cents != cents.to_integral_value() or not 0 <= cents <= MAX_CENTS:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError(f"'{text}' is not a valid amount.") from None
    return int(cents)


def status(invoice, today=None):
    today = today or date.today().isoformat()
    if invoice["paid"] >= invoice["total"]:
        return "Paid"
    if invoice["due_on"] < today:
        return "Overdue"
    return "Part paid" if invoice["paid"] else "Unpaid"


def read_items(form):
    items = []
    rows = zip(form.getlist("description"), form.getlist("quantity"), form.getlist("price"))
    for description, quantity, price in rows:
        if not description.strip():
            continue
        if not quantity.isascii() or not quantity.isdigit() or not 1 <= int(quantity) <= 100_000:
            raise ValueError("Quantity must be a whole number from 1 to 100,000.")
        items.append((description.strip(), int(quantity), to_cents(price)))
    if not items:
        raise ValueError("Add at least one item.")
    return items


def create_app(database=None):
    app = Flask(__name__)
    app.config["DATABASE"] = str(database or HERE / "invoices.db")

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
        return g.db

    @app.teardown_appcontext
    def close_db(_error):
        if "db" in g:
            g.pop("db").close()

    with app.app_context():
        db().executescript((HERE / "schema.sql").read_text())

    app.jinja_env.filters["money"] = lambda cents: f"KSh {cents / 100:,.2f}"
    app.jinja_env.globals["status"] = status

    def find(invoice_id):
        invoice = db().execute(SUMMARY + " WHERE i.id = ?", (invoice_id,)).fetchone()
        return invoice or abort(404)

    def show(invoice_id, error=None):
        items = db().execute("SELECT * FROM items WHERE invoice_id = ?", (invoice_id,)).fetchall()
        payments = db().execute(
            "SELECT * FROM payments WHERE invoice_id = ? ORDER BY paid_on, id", (invoice_id,)
        ).fetchall()
        page = render_template(
            "invoice.html", invoice=find(invoice_id), items=items, payments=payments, error=error
        )
        return page, 400 if error else 200

    @app.get("/")
    def home():
        invoices = db().execute(SUMMARY + " ORDER BY i.due_on").fetchall()
        owed = sum(max(i["total"] - i["paid"], 0) for i in invoices)
        overdue = sum(i["total"] - i["paid"] for i in invoices if status(i) == "Overdue")
        return render_template("index.html", invoices=invoices, owed=owed, overdue=overdue)

    @app.route("/invoices/new", methods=["GET", "POST"])
    def new_invoice():
        if request.method == "GET":
            return render_template("new.html", error=None)
        try:
            client = request.form.get("client", "").strip()
            if not client:
                raise ValueError("Enter the client's name.")
            try:
                due_on = date.fromisoformat(request.form.get("due_on", "")).isoformat()
            except ValueError:
                raise ValueError("Choose a due date.") from None
            items = read_items(request.form)
        except ValueError as error:
            return render_template("new.html", error=str(error)), 400
        with db() as connection:
            invoice_id = connection.execute(
                "INSERT INTO invoices (client, due_on, created_on) VALUES (?, ?, ?)",
                (client, due_on, date.today().isoformat()),
            ).lastrowid
            connection.executemany(
                "INSERT INTO items (invoice_id, description, quantity, price_cents) VALUES (?, ?, ?, ?)",
                [(invoice_id, *item) for item in items],
            )
        return redirect(url_for("view_invoice", invoice_id=invoice_id))

    @app.get("/invoices/<int:invoice_id>")
    def view_invoice(invoice_id):
        return show(invoice_id)

    @app.post("/invoices/<int:invoice_id>/payments")
    def add_payment(invoice_id):
        invoice = find(invoice_id)
        try:
            amount = to_cents(request.form.get("amount", ""))
            if amount == 0:
                raise ValueError("Enter an amount above zero.")
            if amount > invoice["total"] - invoice["paid"]:
                raise ValueError("That is more than the amount still owed.")
        except ValueError as error:
            return show(invoice_id, str(error))
        with db() as connection:
            connection.execute(
                "INSERT INTO payments (invoice_id, amount_cents, paid_on) VALUES (?, ?, ?)",
                (invoice_id, amount, date.today().isoformat()),
            )
        return redirect(url_for("view_invoice", invoice_id=invoice_id))

    return app


if __name__ == "__main__":
    create_app().run()
