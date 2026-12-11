from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import Product

client = TestClient(app)


def get_customer_token() -> str:
    response = client.post(
        "/auth/login",
        data={"username": "customer@smartstock.ai", "password": "customer123"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_concurrent_checkout_prevents_overselling():
    db = SessionLocal()
    product = db.query(Product).filter(Product.sku == "SKU-104").first()
    original_stock = product.stock_qty

    # Temporarily set stock to 1 unit to simulate a race condition
    product.stock_qty = 1
    db.commit()
    product_id = product.product_id
    db.close()

    token = get_customer_token()
    headers = {"Authorization": f"Bearer {token}"}

    def place_single_order():
        return client.post(
            "/orders/checkout",
            json={"items": [{"product_id": product_id, "quantity": 1}]},
            headers=headers,
        )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(place_single_order) for _ in range(2)]
            statuses = sorted([f.result().status_code for f in futures])

        # Exactly one request must succeed (200) and one must be rejected (400)
        assert statuses == [200, 400], f"Expected [200, 400], got {statuses}"
    finally:
        # Restore original stock after test
        db = SessionLocal()
        p = db.query(Product).filter(Product.product_id == product_id).first()
        p.stock_qty = original_stock
        db.commit()
        db.close()