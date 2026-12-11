from sqlalchemy import (
    Column, Integer, String, DECIMAL, Enum, TIMESTAMP, DATE, ForeignKey, text
)
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, autoincrement=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(120), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum("customer", "admin", "supplier"), nullable=False, default="customer")
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))


class Supplier(Base):
    __tablename__ = "suppliers"

    supplier_id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), unique=True)
    company_name = Column(String(120), nullable=False)
    avg_lead_time_days = Column(Integer, nullable=False, default=3)
    reliability_score = Column(DECIMAL(4, 2), default=95.00)

    products = relationship("Product", back_populates="supplier")


class Product(Base):
    __tablename__ = "products"

    product_id = Column(Integer, primary_key=True, autoincrement=True)
    sku = Column(String(40), nullable=False, unique=True)
    name = Column(String(150), nullable=False)
    category = Column(String(80), nullable=False)
    supplier_id = Column(Integer, ForeignKey("suppliers.supplier_id", ondelete="SET NULL"))
    unit_price = Column(DECIMAL(10, 2), nullable=False)
    cost_price = Column(DECIMAL(10, 2), nullable=False)
    stock_qty = Column(Integer, nullable=False, default=0)
    reorder_point = Column(Integer, nullable=False, default=15)
    safety_stock = Column(Integer, nullable=False, default=10)
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))

    supplier = relationship("Supplier", back_populates="products")


class Order(Base):
    __tablename__ = "orders"

    order_id = Column(Integer, primary_key=True, autoincrement=True)
    customer_id = Column(Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    total_amount = Column(DECIMAL(12, 2), nullable=False, default=0.00)
    status = Column(
        Enum("pending", "confirmed", "shipped", "cancelled", "flagged_anomaly"),
        default="confirmed",
    )
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))

    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    order_item_id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(Integer, ForeignKey("orders.order_id", ondelete="CASCADE"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(DECIMAL(10, 2), nullable=False)

    order = relationship("Order", back_populates="items")


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    po_id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False)
    supplier_id = Column(Integer, ForeignKey("suppliers.supplier_id", ondelete="CASCADE"), nullable=False)
    order_qty = Column(Integer, nullable=False)
    status = Column(Enum("requested", "approved", "delivered"), default="requested")
    triggered_by = Column(Enum("manual", "ml_auto_reorder"), default="ml_auto_reorder")
    created_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))
    delivered_at = Column(TIMESTAMP, nullable=True)


class StockAuditLog(Base):
    __tablename__ = "stock_audit_logs"

    log_id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False)
    old_qty = Column(Integer, nullable=False)
    new_qty = Column(Integer, nullable=False)
    delta = Column(Integer, nullable=False)
    changed_at = Column(TIMESTAMP, server_default=text("CURRENT_TIMESTAMP"))


class DailySalesHistory(Base):
    __tablename__ = "daily_sales_history"

    history_id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.product_id", ondelete="CASCADE"), nullable=False)
    sale_date = Column(DATE, nullable=False)
    units_sold = Column(Integer, nullable=False, default=0)
    is_promo = Column(Integer, nullable=False, default=0)