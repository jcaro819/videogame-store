from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional, List
import sqlite3, os, logging, httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s [orders] %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Orders Service", version="1.0.0")
DB_PATH = "/data/orders.db"
INVENTORY_URL = os.getenv("INVENTORY_SERVICE_URL", "http://inventory-service:8002")
PAYMENT_FAIL_SIMULATION = os.getenv("PAYMENT_FAIL_SIMULATION", "false")

def get_db():
    os.makedirs("/data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        game_id INTEGER NOT NULL,
        quantity INTEGER DEFAULT 1,
        type TEXT DEFAULT 'physical',
        delivery TEXT DEFAULT 'home',
        status TEXT DEFAULT 'pending',
        payment_status TEXT DEFAULT 'pending',
        total REAL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit(); conn.close()

class OrderRequest(BaseModel):
    user_id: int
    game_id: int
    quantity: int = 1
    type: str = "physical"
    delivery: str = "home"
    price_per_unit: float

@app.on_event("startup")
def startup(): init_db(); logger.info("Orders Service started")

@app.get("/health")
def health(): return {"status": "ok", "service": "orders"}

@app.get("/orders")
def list_orders(user_id: Optional[int]=None):
    conn = get_db()
    if user_id:
        rows = conn.execute("SELECT * FROM orders WHERE user_id=?", (user_id,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM orders").fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.get("/orders/{order_id}")
def get_order(order_id: int):
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    conn.close()
    if not row: raise HTTPException(404, "Order not found")
    return dict(row)

@app.post("/orders", status_code=201)
def create_order(order: OrderRequest):
    logger.info("Creating order: user=%d game=%d qty=%d", order.user_id, order.game_id, order.quantity)

    # 1. Check inventory (sync HTTP call to inventory-service)
    try:
        resp = httpx.get(
            f"{INVENTORY_URL}/inventory/{order.game_id}/available",
            params={"quantity": order.quantity, "type": order.type}, timeout=5.0)
        if resp.status_code != 200:
            raise HTTPException(503, "Inventory service unavailable")
        availability = resp.json()
        logger.info("Inventory check result: %s", availability)
        if not availability["available"]:
            raise HTTPException(409, f"Insufficient stock. Available: {availability['stock']}")
    except httpx.RequestError as e:
        logger.error("Could not reach inventory service: %s", e)
        raise HTTPException(503, "Inventory service unreachable")

    # 2. Simulate payment
    if PAYMENT_FAIL_SIMULATION == "true":
        logger.warning("PAYMENT SIMULATION: FAILED")
        raise HTTPException(402, "Payment failed (simulation mode active)")

    total = order.quantity * order.price_per_unit

    # 3. Reserve stock
    try:
        reserve_resp = httpx.post(
            f"{INVENTORY_URL}/inventory/{order.game_id}/reserve",
            params={"type": order.type},
            json={"quantity": order.quantity}, timeout=5.0)
        if reserve_resp.status_code != 200:
            raise HTTPException(503, "Could not reserve stock")
        logger.info("Stock reserved successfully")
    except httpx.RequestError as e:
        logger.error("Reserve failed: %s", e)
        raise HTTPException(503, "Could not reserve stock")

    # 4. Save order
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO orders (user_id,game_id,quantity,type,delivery,status,payment_status,total) VALUES (?,?,?,?,?,?,?,?)",
        (order.user_id, order.game_id, order.quantity, order.type,
         order.delivery, "confirmed", "paid", total))
    conn.commit(); order_id = cur.lastrowid; conn.close()
    logger.info("Order created id=%d total=%.2f", order_id, total)
    return {"id": order_id, "status": "confirmed", "payment_status": "paid",
            "total": total, **order.dict()}

@app.delete("/orders/{order_id}/cancel")
def cancel_order(order_id: int):
    conn = get_db()
    row = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
    if not row: conn.close(); raise HTTPException(404, "Order not found")
    if row["status"] == "cancelled":
        conn.close(); raise HTTPException(409, "Already cancelled")
    conn.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order_id,))
    conn.commit(); conn.close()
    # Release stock back
    try:
        httpx.post(f"{INVENTORY_URL}/inventory/{row['game_id']}/release",
                   params={"type": row["type"]},
                   json={"quantity": row["quantity"]}, timeout=5.0)
        logger.info("Stock released for cancelled order %d", order_id)
    except: logger.warning("Could not release stock for order %d", order_id)
    return {"message": "Order cancelled", "order_id": order_id}
