"""Create a synthetic example database at a new file path."""
import sqlite3
import sys
from pathlib import Path


if len(sys.argv) != 2:
    raise SystemExit('Usage: python examples/make_demo.py NEW_DB_FILE')
path = Path(sys.argv[1])
with path.open('xb'):
    pass
with sqlite3.connect(path) as db:
    db.executescript("""
    CREATE TABLE orders(store_id INT, order_id INT, PRIMARY KEY(store_id, order_id));
    CREATE TABLE shipments(store_id INT, order_id INT, state TEXT,
        FOREIGN KEY(store_id, order_id) REFERENCES orders(store_id, order_id));
    CREATE INDEX shipments_order ON shipments(order_id, store_id, state);
    CREATE TABLE returns(store_id INT, order_id INT, state TEXT,
        FOREIGN KEY(store_id, order_id) REFERENCES orders(store_id, order_id));
    CREATE INDEX returns_recent ON returns(store_id, order_id) WHERE state = 'new';
    """)
