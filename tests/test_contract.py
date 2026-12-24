def test_contract(client):
    r = client.post(
        "/api/eval/token", json=dict(city="Mumbai", diet="veg", allergens=[], budget=300)
    )
    assert r.status_code == 200 and list(r.json()) == ["token"]
    assert (
        client.get("/api/profile", headers={"Authorization": "Bearer " + r.json()["token"]}).json()[
            "default_budget"
        ]
        == 300
    )
    assert client.post("/mcp").status_code == 401
