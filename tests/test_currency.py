from app import create_app


def test_default_currency():
    app = create_app("testing")
    client = app.test_client()

    response = client.get("/")

    assert response.status_code == 200
    assert 'value="NPR" selected' in response.get_data(as_text=True)


def test_supported_currency_selection():
    app = create_app("testing")
    client = app.test_client()

    for code in ("NPR", "USD", "EUR", "GBP", "INR", "DKK"):
        response = client.post("/currency", data={"currency": code})

        assert response.status_code == 302
        assert response.headers["Location"] == "/"

        with client.session_transaction() as session:
            assert session["display_currency"] == code

        homepage = client.get("/")
        assert f'value="{code}" selected' in homepage.get_data(as_text=True)


def test_invalid_currency_rejected():
    app = create_app("testing")
    client = app.test_client()

    response = client.post("/currency", data={"currency": "XYZ"})

    assert response.status_code == 400

    with client.session_transaction() as session:
        assert "display_currency" not in session


def test_currency_preference_persists():
    app = create_app("testing")
    client = app.test_client()

    client.post("/currency", data={"currency": "EUR"})

    first_visit = client.get("/")
    second_visit = client.get("/")

    assert 'value="EUR" selected' in first_visit.get_data(as_text=True)
    assert 'value="EUR" selected' in second_visit.get_data(as_text=True)
