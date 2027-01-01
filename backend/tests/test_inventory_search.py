from conftest import CSRF, login


def test_search_literal_unicode_and_location(client):
    login(client)
    for title in ("100% Bücher", "Andere"):
        response = client.post(
            "/api/items", json={"title": title, "location": "Büro"}, headers=CSRF
        )
        assert response.status_code == 201
    for term, count in (("BÜCHER", 1), ("%", 1), ("_", 0), ("BÜRO", 2)):
        assert len(client.get("/api/items", params={"q": term}).json()) == count
