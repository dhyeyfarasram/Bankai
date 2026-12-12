from bankai_core.models import Role, User, Accounts

def test_customer_can_not_read_other_customers_accounts(client, make_user, make_account,login):
    make_user("a@example.com", Role.customer)
    b_id = make_user("b@example.com", Role.customer)
    b_account = make_account(owner_id=b_id, balance_cents=500_00)
    r = client.get(f"/get/accounts/{b_account}", headers=login("a@example.com"))
    assert r.status_code == 404

def test_customer_can_read_own_accounts(client, make_user, make_account,login):
    b_id = make_user("a@example.com", Role.customer)
    b_account = make_account(owner_id = b_id, balance_cents=500_00)
    r = client.get(f"/get/accounts/{b_account}", headers=login("a@example.com"))
    assert r.status_code == 200
    assert r.json() == {"account_id": b_account, "balance_cents": 500_00}

def test_non_existent_account_look_the_same_as_someone_else_account(client, make_user, make_account,login):
    make_user("a@example.com", Role.customer)
    b_id = make_user("b@example.com", Role.customer)
    b_account = make_account(owner_id= b_id, balance_cents=500_00)
    h = login("a@example.com")
    
    other = client.get(f"/get/accounts/{b_account}", headers=h)
    missing = client.get(f"/get/accounts/99999", headers=h)

    assert other.status_code == missing.status_code == 404
    assert other.json() == missing.json()

def test_account_requires_token(client):
    assert client.get("/get/accounts/1").status_code == 401