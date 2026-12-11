from datetime import datetime, timezone
from typing import List
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, Supplier, Product, Order, OrderItem, PurchaseOrder, StockAuditLog
from app.auth import hash_password, verify_password, create_access_token, get_current_user, require_role
from app.ml.forecaster import analyze_inventory_intelligence, detect_order_anomaly

app = FastAPI(
    title="SmartStock AI API",
    description="Concurrency-Safe E-Commerce & Explainable Supply-Chain Platform",
    version="1.0.0",
)


# ---------- Pydantic Schemas ----------
class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    password: str = Field(min_length=6)


class CartItem(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)


class CheckoutRequest(BaseModel):
    items: List[CartItem]


# ---------- Auth Routes ----------
@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register_customer(payload: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password),
        role="customer",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"message": "Customer registered", "user_id": user.user_id}


@app.post("/auth/login")
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": user.role,
        "full_name": user.full_name,
    }


# ---------- Public Storefront ----------
@app.get("/products")
def list_products(db: Session = Depends(get_db)):
    products = db.query(Product).all()
    return [
        {
            "product_id": p.product_id,
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "unit_price": float(p.unit_price),
            "stock_qty": p.stock_qty,
            "reorder_point": p.reorder_point,
        }
        for p in products
    ]


# ---------- Concurrency-Safe Customer Checkout ----------
@app.post("/orders/checkout")
def checkout(
    payload: CheckoutRequest,
    current_user: User = Depends(require_role("customer", "admin")),
    db: Session = Depends(get_db),
):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Cart is empty")

    try:
        total_amount = 0.0
        order_status = "confirmed"
        order = Order(customer_id=current_user.user_id, total_amount=0.0, status="pending")
        db.add(order)
        db.flush()

        auto_reorders_triggered = []

        for item in payload.items:
            # Row-level lock (SELECT ... FOR UPDATE) prevents race-condition overselling
            product = (
                db.query(Product)
                .filter(Product.product_id == item.product_id)
                .with_for_update()
                .first()
            )
            if not product:
                raise HTTPException(status_code=404, detail=f"Product {item.product_id} not found")
            if product.stock_qty < item.quantity:
                raise HTTPException(
                    status_code=400,
                    detail=f"Insufficient stock for {product.name}. Available: {product.stock_qty}",
                )

            if detect_order_anomaly(db, product.product_id, item.quantity):
                order_status = "flagged_anomaly"

            product.stock_qty -= item.quantity
            line_total = float(product.unit_price) * item.quantity
            total_amount += line_total

            db.add(
                OrderItem(
                    order_id=order.order_id,
                    product_id=product.product_id,
                    quantity=item.quantity,
                    unit_price=product.unit_price,
                )
            )

            # Auto-trigger Purchase Order if stock drops below reorder point
            if product.stock_qty <= product.reorder_point and product.supplier_id:
                existing_po = (
                    db.query(PurchaseOrder)
                    .filter(
                        PurchaseOrder.product_id == product.product_id,
                        PurchaseOrder.status == "requested",
                    )
                    .first()
                )
                if not existing_po:
                    po = PurchaseOrder(
                        product_id=product.product_id,
                        supplier_id=product.supplier_id,
                        order_qty=max(product.reorder_point * 2, 20),
                        status="requested",
                        triggered_by="ml_auto_reorder",
                    )
                    db.add(po)
                    auto_reorders_triggered.append(product.sku)

        order.total_amount = round(total_amount, 2)
        order.status = order_status
        db.commit()
        return {
            "order_id": order.order_id,
            "status": order.status,
            "total_amount": float(order.total_amount),
            "auto_reorders_triggered": auto_reorders_triggered,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc))


# ---------- Admin AI & Audit Endpoints ----------
@app.get("/admin/intelligence")
def get_ai_intelligence(
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    return {"insights": analyze_inventory_intelligence(db)}


@app.post("/admin/auto-reorder")
def run_auto_reorder(
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    insights = analyze_inventory_intelligence(db)
    created_pos = []
    for item in insights:
        if item["risk_level"] in ("CRITICAL", "HIGH"):
            product = db.query(Product).filter(Product.product_id == item["product_id"]).first()
            existing = (
                db.query(PurchaseOrder)
                .filter(
                    PurchaseOrder.product_id == product.product_id,
                    PurchaseOrder.status == "requested",
                )
                .first()
            )
            if product and product.supplier_id and not existing:
                po = PurchaseOrder(
                    product_id=product.product_id,
                    supplier_id=product.supplier_id,
                    order_qty=item["recommended_eoq"],
                    status="requested",
                    triggered_by="ml_auto_reorder",
                )
                db.add(po)
                created_pos.append({"sku": product.sku, "order_qty": item["recommended_eoq"]})
    db.commit()
    return {"purchase_orders_created": created_pos}


@app.get("/admin/audit-logs")
def get_audit_logs(
    current_user: User = Depends(require_role("admin")),
    db: Session = Depends(get_db),
):
    logs = db.query(StockAuditLog).order_by(StockAuditLog.log_id.desc()).limit(30).all()
    return [
        {
            "log_id": l.log_id,
            "product_id": l.product_id,
            "old_qty": l.old_qty,
            "new_qty": l.new_qty,
            "delta": l.delta,
            "changed_at": str(l.changed_at),
        }
        for l in logs
    ]


# ---------- Supplier Portal Endpoints ----------
@app.get("/supplier/purchase-orders")
def list_purchase_orders(
    current_user: User = Depends(require_role("supplier", "admin")),
    db: Session = Depends(get_db),
):
    pos = db.query(PurchaseOrder).order_by(PurchaseOrder.po_id.desc()).all()
    return [
        {
            "po_id": po.po_id,
            "product_id": po.product_id,
            "order_qty": po.order_qty,
            "status": po.status,
            "triggered_by": po.triggered_by,
            "created_at": str(po.created_at),
        }
        for po in pos
    ]


@app.post("/supplier/purchase-orders/{po_id}/deliver")
def deliver_purchase_order(
    po_id: int,
    current_user: User = Depends(require_role("supplier", "admin")),
    db: Session = Depends(get_db),
):
    po = db.query(PurchaseOrder).filter(PurchaseOrder.po_id == po_id).first()
    if not po:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    if po.status == "delivered":
        raise HTTPException(status_code=400, detail="Purchase order already delivered")

    product = db.query(Product).filter(Product.product_id == po.product_id).with_for_update().first()
    product.stock_qty += po.order_qty
    po.status = "delivered"
    po.delivered_at = datetime.now(timezone.utc)
    db.commit()
    return {
        "message": f"Delivered {po.order_qty} units for {product.sku}",
        "new_stock_qty": product.stock_qty,
    }