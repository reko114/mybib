from __future__ import annotations

from conftest import CSRF, login

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 32
GIF_BYTES = b"GIF89a" + b"0" * 32


def _create_item(client, **overrides):
    payload = {"media_type": "book", "title": "Cover Test", "status": "owned"}
    payload.update(overrides)
    response = client.post("/api/items", json=payload, headers=CSRF)
    assert response.status_code == 201, response.text
    return response.json()


def test_cover_upload_get_replace_delete(client):
    login(client)
    item = _create_item(client)
    item_id = item["id"]
    assert item["cover_url"] is None

    response = client.post(
        f"/api/items/{item_id}/cover",
        files={"file": ("cover.png", PNG_BYTES, "image/png")},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text
    assert response.json()["cover_url"] == f"/api/items/{item_id}/cover"

    cover = client.get(f"/api/items/{item_id}/cover")
    assert cover.status_code == 200
    assert cover.headers["content-type"] == "image/png"
    assert cover.content == PNG_BYTES

    # Replace cover: old file is removed and new content is served.
    response = client.post(
        f"/api/items/{item_id}/cover",
        files={"file": ("cover.gif", GIF_BYTES, "image/gif")},
        headers=CSRF,
    )
    assert response.status_code == 200
    cover = client.get(f"/api/items/{item_id}/cover")
    assert cover.headers["content-type"] == "image/gif"
    assert cover.content == GIF_BYTES
    covers_dir = client.app.state.settings.data_dir / "covers"
    assert len(list(covers_dir.iterdir())) == 1

    # Unsupported content is rejected.
    bad = client.post(
        f"/api/items/{item_id}/cover",
        files={"file": ("notes.txt", b"not an image", "text/plain")},
        headers=CSRF,
    )
    assert bad.status_code == 415

    # Remove cover.
    response = client.delete(f"/api/items/{item_id}/cover", headers=CSRF)
    assert response.status_code == 200
    assert response.json()["cover_url"] is None
    assert client.get(f"/api/items/{item_id}/cover").status_code == 404
    assert list(covers_dir.iterdir()) == []


def test_cover_requires_login(client):
    assert (
        client.post(
            "/api/items/1/cover",
            files={"file": ("cover.png", PNG_BYTES, "image/png")},
            headers=CSRF,
        ).status_code
        == 401
    )
    assert client.get("/api/items/1/cover").status_code == 401


def test_delete_item_removes_cover_file(client):
    login(client)
    item = _create_item(client)
    item_id = item["id"]
    assert (
        client.post(
            f"/api/items/{item_id}/cover",
            files={"file": ("cover.png", PNG_BYTES, "image/png")},
            headers=CSRF,
        ).status_code
        == 200
    )
    covers_dir = client.app.state.settings.data_dir / "covers"
    assert len(list(covers_dir.iterdir())) == 1
    assert client.delete(f"/api/items/{item_id}", headers=CSRF).status_code == 204
    assert list(covers_dir.iterdir()) == []


def test_csv_import_german_headers_and_values(client):
    login(client)
    missing_title = ";".join(["", "Buch"] + [""] * 10)
    invalid_year = ";".join(["Bad Year", "Buch", "", "", "abc"] + [""] * 7)
    csv_text = (
        "title;medienart;autor;verlag;jahr;isbn;zustand;status;kaufpreis;kaufdatum;standort;tags\n"
        "Der Hobbit;Buch;J.R.R. Tolkien;Klett-Cotta;2012;9783608938400;Wie neu;"
        "Zu verkaufen;12,50;15.03.2024;Regal 2;fantasy, klassiker\n"
        "Wanderkarte Zugspitze;Karte;Kompass;Kompass;2023;;Neu;Besitz;9,90;"
        "2023-05-01;Karten;wandern\n"
        f"{missing_title}\n"
        f"{invalid_year}\n"
    )
    response = client.post(
        "/api/items/import/csv",
        files={"file": ("items.csv", csv_text.encode("utf-8"), "text/csv")},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["imported"] == 2
    assert result["failed"] == 2
    assert [error["row"] for error in result["errors"]] == [4, 5]

    items = {item["title"]: item for item in client.get("/api/items").json()}
    hobbit = items["Der Hobbit"]
    assert hobbit["media_type"] == "book"
    assert hobbit["creator"] == "J.R.R. Tolkien"
    assert hobbit["year"] == 2012
    assert hobbit["condition"] == "like_new"
    assert hobbit["status"] == "forsale"
    assert hobbit["purchase_price"] == 12.5
    assert hobbit["purchase_date"] == "2024-03-15"
    assert hobbit["location"] == "Regal 2"
    assert hobbit["tags"] == "fantasy, klassiker"

    map_item = items["Wanderkarte Zugspitze"]
    assert map_item["media_type"] == "map"
    assert map_item["status"] == "owned"


def test_csv_import_english_comma_delimited(client):
    login(client)
    csv_text = 'title,creator,media_type,status\n"Book, with comma",Jane Doe,dvd,wishlist\n'
    response = client.post(
        "/api/items/import/csv",
        files={"file": ("items.csv", csv_text.encode("utf-8"), "text/csv")},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["imported"] == 1
    assert result["failed"] == 0
    items = client.get("/api/items").json()
    assert items[0]["title"] == "Book, with comma"
    assert items[0]["media_type"] == "dvd"


def test_csv_import_new_fields_manga_disposed_and_sale(client):
    login(client)
    csv_text = (
        "title;medienart;herkunft;eigentümer:in;status;verkaufspreis;verkaufsdatum;"
        "käufer:in;rechnungsnummer;rebuy-link\n"
        "One Piece Band 1;Manga;Rebuy;Carina;Verkauft;8,50;02.04.2024;Max Mustermann;RE-42;"
        "https://www.rebuy.de/verkaufen/manga/one-piece_7?ref=a\n"
        "Alte DVD;DVD;Flohmarkt;Carina;Entsorgt;;;;\n"
    )
    response = client.post(
        "/api/items/import/csv",
        files={"file": ("items.csv", csv_text.encode("utf-8"), "text/csv")},
        headers=CSRF,
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["imported"] == 2
    assert result["failed"] == 0

    items = {
        item["title"]: item
        for item in client.get("/api/items", params={"include_archived": "true"}).json()
    }
    manga = items["One Piece Band 1"]
    assert manga["media_type"] == "manga"
    assert manga["status"] == "sold"
    assert manga["source"] == "Rebuy"
    assert manga["rebuy_url"] == "https://www.rebuy.de/verkaufen/manga/one-piece_7"
    assert manga["owner"] == "Carina"
    assert manga["sale_price"] == 8.5
    assert manga["sale_date"] == "2024-04-02"
    assert manga["buyer"] == "Max Mustermann"
    assert manga["invoice_number"] == "RE-42"

    dvd = items["Alte DVD"]
    assert dvd["status"] == "disposed"
    assert dvd["source"] == "Flohmarkt"
    assert dvd["owner"] == "Carina"


def test_csv_import_errors(client):
    login(client)
    response = client.post(
        "/api/items/import/csv",
        files={"file": ("items.csv", b"isbn;autor\n123;Someone\n", "text/csv")},
        headers=CSRF,
    )
    assert response.status_code == 400

    response = client.post(
        "/api/items/import/csv",
        files={"file": ("items.csv", b"", "text/csv")},
        headers=CSRF,
    )
    assert response.status_code == 400

    response = client.post(
        "/api/items/import/csv",
        files={"file": ("items.csv", b"title\n\xff\xfe\n", "text/csv")},
        headers=CSRF,
    )
    assert response.status_code == 400


def test_csv_template_and_malformed_prices(client):
    login(client)
    text = (
        "\ufefftitle;autor:in;kaufpreis;verkaufspreis\n"
        "Der Hobbit;J.R.R. Tolkien;1.234,56;1,234.56\n"
        "Bad;;Infinity;\nShifted;Name;5;2;extra\n"
    )
    result = client.post(
        "/api/items/import/csv", files={"file": ("books.csv", text)}, headers=CSRF
    ).json()
    assert [error["row"] for error in result["errors"]] == [3, 4]
    (item,) = client.get("/api/items").json()
    assert item["creator"] == "J.R.R. Tolkien"
    assert item["purchase_price"] == item["sale_price"] == 1234.56


def test_csv_unclosed_quote_rejects_entire_file(client):
    login(client)
    response = client.post(
        "/api/items/import/csv",
        files={"file": ("items.csv", 'title\nValid\n"Unclosed\n')},
        headers=CSRF,
    )
    assert response.status_code == 400
    assert client.get("/api/items").json() == []


def test_csv_import_requires_login(client):
    response = client.post(
        "/api/items/import/csv",
        files={"file": ("items.csv", b"title\nTest\n", "text/csv")},
        headers=CSRF,
    )
    assert response.status_code == 401
