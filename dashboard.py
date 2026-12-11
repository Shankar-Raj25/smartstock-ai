import requests
import pandas as pd
import streamlit as st

API_URL = "http://127.0.0.1:8000"

st.set_page_config(page_title="SmartStock AI", page_icon="📦", layout="wide")
st.title("📦 SmartStock AI — Intelligent Inventory & E-Commerce")

if "token" not in st.session_state:
    st.session_state.token = None
    st.session_state.role = None
    st.session_state.name = None
    st.session_state.cart = {}


def auth_headers():
    return {"Authorization": f"Bearer {st.session_state.token}"}


# ---------- Sidebar Login ----------
with st.sidebar:
    st.header("🔐 Account Login")
    if st.session_state.token is None:
        email = st.text_input("Email", value="admin@smartstock.ai")
        password = st.text_input("Password", value="admin123", type="password")
        if st.button("Login", use_container_width=True):
            res = requests.post(
                f"{API_URL}/auth/login",
                data={"username": email, "password": password},
            )
            if res.status_code == 200:
                data = res.json()
                st.session_state.token = data["access_token"]
                st.session_state.role = data["role"]
                st.session_state.name = data["full_name"]
                st.rerun()
            else:
                st.error("Invalid credentials")

        st.info(
            "**Demo Accounts:**\n"
            "- Admin: `admin@smartstock.ai` / `admin123`\n"
            "- Customer: `customer@smartstock.ai` / `customer123`\n"
            "- Supplier: `supplier@smartstock.ai` / `supplier123`"
        )
    else:
        st.success(f"Logged in as **{st.session_state.name}** (`{st.session_state.role}`)")
        if st.button("Logout", use_container_width=True):
            st.session_state.token = None
            st.session_state.role = None
            st.session_state.cart = {}
            st.rerun()

if st.session_state.token is None:
    st.info("Sign in from the left sidebar using any Demo Account (Admin, Customer, or Supplier).")
    st.stop()


# ---------- 1. CUSTOMER STOREFRONT ----------
if st.session_state.role == "customer":
    st.subheader("🛒 Online Storefront")
    products = requests.get(f"{API_URL}/products").json()

    cols = st.columns(3)
    for idx, p in enumerate(products):
        with cols[idx % 3]:
            st.markdown(f"### {p['name']}")
            st.caption(f"SKU: {p['sku']} | Category: {p['category']}")
            st.write(f"**₹{p['unit_price']:,.2f}** — Stock: `{p['stock_qty']}`")
            qty = st.number_input(
                "Quantity",
                min_value=1,
                max_value=max(1, p["stock_qty"] + 20),
                value=1,
                key=f"q_{p['product_id']}",
            )
            if st.button("Add to Cart", key=f"add_{p['product_id']}"):
                st.session_state.cart[p["product_id"]] = {
                    "name": p["name"],
                    "price": p["unit_price"],
                    "qty": qty,
                }
                st.toast(f"Added {p['name']} x{qty}")

    st.subheader("🧾 Your Cart & Checkout")
    if st.session_state.cart:
        total = sum(v["price"] * v["qty"] for v in st.session_state.cart.values())
        for pid, item in st.session_state.cart.items():
            st.write(f"- **{item['name']}** × {item['qty']} = ₹{item['price'] * item['qty']:,.2f}")
        st.write(f"**Grand Total: ₹{total:,.2f}**")

        if st.button("Place Order (ACID Locked Checkout)", type="primary"):
            payload = {
                "items": [
                    {"product_id": pid, "quantity": item["qty"]}
                    for pid, item in st.session_state.cart.items()
                ]
            }
            res = requests.post(f"{API_URL}/orders/checkout", json=payload, headers=auth_headers())
            if res.status_code == 200:
                out = res.json()
                st.success(f"Order #{out['order_id']} confirmed! Status: `{out['status']}`")
                if out["auto_reorders_triggered"]:
                    st.warning(f"Auto-Reorder PO triggered for: {out['auto_reorders_triggered']}")
                st.session_state.cart = {}
            else:
                st.error(res.json().get("detail", "Checkout failed"))
    else:
        st.write("Your cart is empty. Add products from the catalog above.")


# ---------- 2. ADMIN AI COMMAND CENTER ----------
elif st.session_state.role == "admin":
    st.subheader("🧠 Admin AI & Supply-Chain Command Center")
    res = requests.get(f"{API_URL}/admin/intelligence", headers=auth_headers())
    insights = res.json()["insights"]
    df = pd.DataFrame(insights)

    c1, c2, c3 = st.columns(3)
    c1.metric("Total SKUs", len(df))
    c2.metric("Critical / High Risk SKUs", int(df["risk_level"].isin(["CRITICAL", "HIGH"]).sum()))
    c3.metric("Overstock SKUs", int((df["risk_level"] == "OVERSTOCK").sum()))

    st.markdown("#### 📊 Current Stock vs. Predicted 7-Day Demand")
    chart_df = df.set_index("sku")[["current_stock", "predicted_7d_demand", "dynamic_rop"]]
    st.bar_chart(chart_df)

    st.markdown("#### 🔍 Explainable AI (SHAP Drivers) & Recommended Actions")
    display_df = df[
        [
            "sku",
            "name",
            "current_stock",
            "predicted_7d_demand",
            "dynamic_rop",
            "recommended_eoq",
            "risk_level",
            "recommended_action",
        ]
    ].copy()
    display_df["top_shap_reason"] = df["shap_drivers"].apply(lambda x: x[0] if x else "")
    st.dataframe(display_df, use_container_width=True)

    if st.button("⚡ Trigger ML Auto-Reorder for At-Risk SKUs", type="primary"):
        po_res = requests.post(f"{API_URL}/admin/auto-reorder", headers=auth_headers()).json()
        if po_res["purchase_orders_created"]:
            st.success(f"Created Purchase Orders: {po_res['purchase_orders_created']}")
        else:
            st.info("Purchase orders are already active for all at-risk SKUs.")

    st.markdown("#### 📜 Immutable MySQL Trigger Audit Logs")
    logs = requests.get(f"{API_URL}/admin/audit-logs", headers=auth_headers()).json()
    if logs:
        st.dataframe(pd.DataFrame(logs), use_container_width=True)
    else:
        st.caption("No stock changes logged yet. Place an order or deliver a PO to see live trigger logs.")


# ---------- 3. SUPPLIER PORTAL ----------
elif st.session_state.role == "supplier":
    st.subheader("🚚 Supplier Purchase Orders Portal")
    pos = requests.get(f"{API_URL}/supplier/purchase-orders", headers=auth_headers()).json()
    if not pos:
        st.info("No pending purchase orders yet. Trigger Auto-Reorder from the Admin dashboard.")
    else:
        for po in pos:
            with st.container(border=True):
                col1, col2, col3 = st.columns([3, 2, 2])
                col1.write(f"**PO #{po['po_id']}** | Product ID: `{po['product_id']}` | Qty: **{po['order_qty']}**")
                col2.write(f"Status: `{po['status']}` | Source: `{po['triggered_by']}`")
                if po["status"] != "delivered":
                    if col3.button("Mark Delivered & Restock", key=f"del_{po['po_id']}", type="primary"):
                        d_res = requests.post(
                            f"{API_URL}/supplier/purchase-orders/{po['po_id']}/deliver",
                            headers=auth_headers(),
                        )
                        if d_res.status_code == 200:
                            st.success(d_res.json()["message"])
                            st.rerun()