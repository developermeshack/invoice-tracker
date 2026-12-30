import pytest

from app import create_app, status, to_cents


@pytest.fixture
def client(tmp_path):
    return create_app(tmp_path / "test.db").test_client()


def add(client, /, **changes):
    form = {
        "client": "Sample Client", "due_on": "2099-01-31",
        "description": ["Website", "Hosting", ""], "quantity": ["1", "12", "1"],
        "price": ["15,000.50", "500", ""],
    }
    form.update(changes)
    return client.post("/invoices/new", data=form)


def test_create_and_total(client):
    response = add(client)
    assert response.status_code == 302
    page = client.get(response.location).text
    assert "KSh 21,000.50" in page
    assert "Unpaid" in page


def test_part_payment_then_full_payment(client):
    add(client)
    client.post("/invoices/1/payments", data={"amount": "1000.50"})
    assert "Part paid" in client.get("/").text
    client.post("/invoices/1/payments", data={"amount": "20000"})
    page = client.get("/invoices/1").text
    assert 'class="Paid"' in page
    assert "Record payment" not in page


@pytest.mark.parametrize("amount", ["0", "-5", "abc", "1.234", "NaN", "Infinity", "99999999", ""])
def test_bad_payments_are_refused(client, amount):
    add(client)
    assert client.post("/invoices/1/payments", data={"amount": amount}).status_code == 400


@pytest.mark.parametrize("changes", [
    {"client": " "}, {"due_on": "soon"}, {"description": ["", "", ""]},
    {"quantity": ["0", "1", "1"]}, {"price": ["x", "1", "1"]},
])
def test_bad_invoices_are_refused(client, changes):
    assert add(client, **changes).status_code == 400
    assert "No invoices yet" in client.get("/").text


def test_status():
    invoice = {"total": 100, "paid": 0, "due_on": "2026-01-10"}
    assert status(invoice, "2026-01-10") == "Unpaid"
    assert status(invoice, "2026-01-11") == "Overdue"
    assert status({**invoice, "paid": 100}, "2026-01-11") == "Paid"


def test_to_cents():
    assert to_cents("1,250.5") == 125050


def test_names_are_escaped(client):
    add(client, client="<script>alert(1)</script>")
    assert "<script>alert" not in client.get("/").text


def test_missing_invoice(client):
    assert client.get("/invoices/9").status_code == 404
