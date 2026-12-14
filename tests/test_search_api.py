from bankai_core.models import Role

INTERNAL_QUERY = "refund approval limit tier-2 supervisor"


def test_search_requires_login(client):
    assert client.post("/search", json={"query": "overdraft fee"}).status_code == 401


def test_customer_gets_public_results(client, make_user, login):
    make_user("c@example.com", Role.customer)
    r = client.post("/search", json={"query": "overdraft fee"}, headers=login("c@example.com"))
    assert r.status_code == 200
    assert r.json()["results"][0]["title"] == "Personal Banking Fee Schedule"


def test_customer_cannot_pull_internal_text(client, make_user, login):
    make_user("c@example.com", Role.customer)
    r = client.post("/search", json={"query": INTERNAL_QUERY}, headers=login("c@example.com"))
    assert "Tier-2" not in str(r.json())


def test_employee_gets_internal_text(client, make_user, login):
    make_user("e@example.com", Role.employee)
    r = client.post("/search", json={"query": INTERNAL_QUERY}, headers=login("e@example.com"))
    assert "Tier-2" in str(r.json())


def test_client_cannot_claim_a_role(client, make_user, login):
    make_user("c@example.com", Role.customer)
    r = client.post("/search", json={"query": INTERNAL_QUERY, "role": "admin"},
                    headers=login("c@example.com"))
    assert r.status_code == 200 and "Tier-2" not in str(r.json())


def test_too_short_query_is_rejected(client, make_user, login):
    make_user("c@example.com", Role.customer)
    assert client.post("/search", json={"query": "a"},
                       headers=login("c@example.com")).status_code == 422

def test_admin_gets_internal_text(client,make_user,login):
    make_user("a@example.com", Role.admin)
    make_user("c@example.com", Role.customer)

    admin = client.post("/search", json={"query": INTERNAL_QUERY},
                        headers=login("a@example.com"))
    customer = client.post("/search", json={"query": INTERNAL_QUERY},
                           headers=login("c@example.com"))

    assert admin.status_code == customer.status_code == 200
    assert "Tier-2" in str(admin.json())
    assert "Tier-2" not in str(customer.json())