from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List, Optional
import sqlite3, os, logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [catalog] %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="Catalog Service", version="1.0.0")
DB_PATH = "/data/catalog.db"

def get_db():
    os.makedirs("/data", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    conn.execute("""CREATE TABLE IF NOT EXISTS games (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        genre TEXT,
        platform TEXT,
        price REAL,
        type TEXT DEFAULT 'physical',
        description TEXT
    )""")
    # Seed data
    if conn.execute("SELECT COUNT(*) FROM games").fetchone()[0] == 0:
        games = [
            ("The Last of Us Part II", "Action", "PS5", 59.99, "physical", "Survival action game"),
            ("God of War Ragnarok",    "Action", "PS5", 69.99, "physical", "Norse mythology adventure"),
            ("FIFA 25",               "Sports", "Multi", 49.99, "physical", "Football simulation"),
            ("Minecraft",             "Sandbox","Multi", 29.99, "digital", "Open world building game"),
            ("Cyberpunk 2077",        "RPG",    "PC",   39.99, "digital", "Open world RPG"),
            ("Spider-Man 2",          "Action", "PS5",  69.99, "physical","Marvel superhero game"),
        ]
        conn.executemany(
            "INSERT INTO games (title,genre,platform,price,type,description) VALUES (?,?,?,?,?,?)",
            games)
        conn.commit()
        logger.info("Database seeded with %d games", len(games))
    conn.close()

class Game(BaseModel):
    title: str
    genre: Optional[str] = None
    platform: Optional[str] = None
    price: float
    type: str = "physical"
    description: Optional[str] = None

@app.on_event("startup")
def startup(): init_db(); logger.info("Catalog Service started")

@app.get("/health")
def health(): return {"status": "ok", "service": "catalog"}

@app.get("/games")
def list_games(genre: Optional[str]=None, platform: Optional[str]=None, type: Optional[str]=None):
    conn = get_db()
    query = "SELECT * FROM games WHERE 1=1"
    params = []
    if genre:    query += " AND genre=?";    params.append(genre)
    if platform: query += " AND platform=?"; params.append(platform)
    if type:     query += " AND type=?";     params.append(type)
    rows = conn.execute(query, params).fetchall()
    conn.close()
    logger.info("GET /games returned %d results", len(rows))
    return [dict(r) for r in rows]

@app.get("/games/{game_id}")
def get_game(game_id: int):
    conn = get_db()
    row = conn.execute("SELECT * FROM games WHERE id=?", (game_id,)).fetchone()
    conn.close()
    if not row: raise HTTPException(404, "Game not found")
    logger.info("GET /games/%d", game_id)
    return dict(row)

@app.post("/games", status_code=201)
def create_game(game: Game):
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO games (title,genre,platform,price,type,description) VALUES (?,?,?,?,?,?)",
        (game.title, game.genre, game.platform, game.price, game.type, game.description))
    conn.commit(); game_id = cur.lastrowid; conn.close()
    logger.info("Created game id=%d title=%s", game_id, game.title)
    return {"id": game_id, **game.dict()}
