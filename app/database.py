"""Conexão SQLite, criação do esquema e dados de demonstração."""

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterator


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "oficina_flow.db"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with connect() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL CHECK(length(name) BETWEEN 2 AND 100),
                phone TEXT NOT NULL CHECK(length(phone) BETWEEN 8 AND 24),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS equipment (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                customer_id INTEGER NOT NULL REFERENCES customers(id),
                equipment_type TEXT NOT NULL,
                brand TEXT NOT NULL,
                model TEXT NOT NULL,
                serial_number TEXT
            );

            CREATE TABLE IF NOT EXISTS work_orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                customer_id INTEGER NOT NULL REFERENCES customers(id),
                equipment_id INTEGER NOT NULL REFERENCES equipment(id),
                problem TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN (
                    'received', 'awaiting_quote', 'awaiting_approval',
                    'in_repair', 'completed', 'cancelled'
                )),
                estimate_cents INTEGER CHECK(estimate_cents IS NULL OR estimate_cents > 0),
                opened_at TEXT NOT NULL,
                promised_at TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS status_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                work_order_id INTEGER NOT NULL REFERENCES work_orders(id) ON DELETE CASCADE,
                from_status TEXT,
                to_status TEXT NOT NULL,
                note TEXT,
                changed_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_work_orders_status ON work_orders(status);
            CREATE INDEX IF NOT EXISTS idx_work_orders_opened_at ON work_orders(opened_at);
            CREATE INDEX IF NOT EXISTS idx_work_orders_customer ON work_orders(customer_id);
            CREATE INDEX IF NOT EXISTS idx_status_history_order ON status_history(work_order_id, changed_at);
            """
        )
        if connection.execute("SELECT COUNT(*) FROM work_orders").fetchone()[0] == 0:
            seed_demo_data(connection)


def seed_demo_data(connection: sqlite3.Connection) -> None:
    """Cria ordens fictícias para o painel abrir preenchido."""
    now = datetime.now().astimezone()
    examples = [
        ("Marina Costa", "11987654321", "Notebook", "Lenovo", "ThinkPad E14", "PF3A102", "Desliga depois de alguns minutos", "received", None, 0, 3),
        ("Rafael Mendes", "11999887766", "Smartphone", "Samsung", "Galaxy S22", "R58N214", "Tela sem resposta ao toque", "awaiting_quote", None, 1, 4),
        ("Clínica Horizonte", "1133557799", "Impressora", "HP", "LaserJet Pro M404", "CNB4Q01", "Impressão com faixas e atolamento", "awaiting_approval", 38900, 2, 2),
        ("João Ribeiro", "11988776655", "Notebook", "Dell", "Inspiron 15", "D4LL091", "Bateria não mantém carga", "in_repair", 24900, 4, 1),
        ("Ateliê Aurora", "11977665544", "Impressora", "Epson", "EcoTank L3250", "EP51L09", "Falha na alimentação de papel", "completed", 18000, 8, -1),
        ("Beatriz Lima", "11966554433", "Tablet", "Apple", "iPad 9ª geração", "F9K2T31", "Conector de carregamento frouxo", "in_repair", 32000, 5, 2),
    ]

    for customer_name, phone, kind, brand, model, serial, problem, status, estimate, age, due_offset in examples:
        opened_at = (now - timedelta(days=age)).isoformat(timespec="seconds")
        updated_at = opened_at
        promised_at = (date.today() + timedelta(days=due_offset)).isoformat()
        customer_cursor = connection.execute(
            "INSERT INTO customers(name, phone, created_at) VALUES (?, ?, ?)",
            (customer_name, phone, opened_at),
        )
        equipment_cursor = connection.execute(
            """INSERT INTO equipment(customer_id, equipment_type, brand, model, serial_number)
               VALUES (?, ?, ?, ?, ?)""",
            (customer_cursor.lastrowid, kind, brand, model, serial),
        )
        code = f"OS-{now.year}-{customer_cursor.lastrowid:04d}"
        order_cursor = connection.execute(
            """INSERT INTO work_orders(
                   code, customer_id, equipment_id, problem, status,
                   estimate_cents, opened_at, promised_at, updated_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (code, customer_cursor.lastrowid, equipment_cursor.lastrowid,
             problem, status, estimate, opened_at, promised_at, updated_at),
        )
        connection.execute(
            """INSERT INTO status_history(work_order_id, from_status, to_status, note, changed_at)
               VALUES (?, NULL, ?, 'Ordem criada para demonstração', ?)""",
            (order_cursor.lastrowid, status, opened_at),
        )
