from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import Optional
import sqlite3, os, logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [inventory] %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Inventory Service", version="1.0.0")
DB_PATH = "/data/inventory.db"

def get_db():
    os.makedirs("/data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_id INTEGER NOT NULL UNIQUE,
        stock_physical INTEGER DEFAULT 0,
        stock_digital  INTEGER DEFAULT 0,
        sede TEXT DEFAULT 'principal'
    )""")
    if conn.execute("SELECT COUNT(*) FROM inventory").fetchone()[0] == 0:
        seed = [(1,10,0,"principal"),(2,5,0,"principal"),(3,8,0,"norte"),
                (4,0,999,"digital"),(5,0,999,"digital"),(6,3,0,"principal")]
        conn.executemany(
            "INSERT INTO inventory (game_id,stock_physical,stock_digital,sede) VALUES (?,?,?,?)",seed)
        conn.commit()
        logger.info("Inventory seeded")
    conn.close()

class StockUpdate(BaseModel):
    quantity: int

@app.on_event("startup")
def startup(): init_db(); logger.info("Inventory Service started")

@app.get("/health")
def health(): return {"status": "ok", "service": "inventory"}

@app.get("/inventory")
def list_inventory(sede: Optional[str]=None):
    conn = get_db()
    query = "SELECT * FROM inventory WHERE 1=1"
    params = []
    if sede: query += " AND sede=?"; params.append(sede)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

@app.get("/inventory/{game_id}")
def get_inventory(game_id: int):
    conn = get_db()
    row = conn.execute("SELECT * FROM inventory WHERE game_id=?", (game_id,)).fetchone()
    conn.close()
    if not row: raise HTTPException(404, "Inventory not found for this game")
    return dict(row)

@app.get("/inventory/{game_id}/available")
def check_availability(game_id: int, quantity: int = 1, type: str = "physical"):
    conn = get_db()
    row = conn.execute("SELECT * FROM inventory WHERE game_id=?", (game_id,)).fetchone()
    conn.close()
    if not row: raise HTTPException(404, "Game not in inventory")
    stock = row["stock_physical"] if type == "physical" else row["stock_digital"]
    available = stock >= quantity
    logger.info("Availability check game_id=%d qty=%d type=%s available=%s", game_id, quantity, type, available)
    return {"game_id": game_id, "requested": quantity, "type": type,
            "stock": stock, "available": available}

@app.post("/inventory/{game_id}/reserve")
def reserve_stock(game_id: int, update: StockUpdate, type: str = "physical"):
    conn = get_db()
    row = conn.execute("SELECT * FROM inventory WHERE game_id=?", (game_id,)).fetchone()
    if not row: conn.close(); raise HTTPException(404, "Not found")
    field = "stock_physical" if type == "physical" else "stock_digital"
    current = row[field]
    if current < update.quantity:
        conn.close(); raise HTTPException(409, f"Insufficient stock. Available: {current}")
    conn.execute(f"UPDATE inventory SET {field}={field}-? WHERE game_id=?",
                 (update.quantity, game_id))
    conn.commit(); conn.close()
    logger.info("Reserved %d units of game_id=%d type=%s", update.quantity, game_id, type)
    return {"message": "Stock reserved", "game_id": game_id,
            "reserved": update.quantity, "remaining": current - update.quantity}

@app.post("/inventory/{game_id}/release")
def release_stock(game_id: int, update: StockUpdate, type: str = "physical"):
    field = "stock_physical" if type == "physical" else "stock_digital"
    conn = get_db()
    conn.execute(f"UPDATE inventory SET {field}={field}+? WHERE game_id=?",
                 (update.quantity, game_id))
    conn.commit(); conn.close()
    logger.info("Released %d units of game_id=%d", update.quantity, game_id)
    return {"message": "Stock released", "game_id": game_id, "released": update.quantity}
