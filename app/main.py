"""API e servidor web do OficinaFlow."""

from contextlib import asynccontextmanager
from datetime import date, datetime
from pathlib import Path
import sqlite3

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.database import connect, initialize_database
from app.schemas import WorkOrderCreate, WorkOrderStatusUpdate


PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
VALID_STATUSES = {
    "received", "awaiting_quote", "awaiting_approval",
    "in_repair", "completed", "cancelled",
}
STATUS_LABELS = {
    "received": "Recebida",
    "awaiting_quote": "Em orçamento",
    "awaiting_approval": "Aguardando aprovação",
    "in_repair": "Em reparo",
    "completed": "Concluída",
    "cancelled": "Cancelada",
}
ALLOWED_TRANSITIONS = {
    "received": {"awaiting_quote", "cancelled"},
    "awaiting_quote": {"awaiting_approval", "cancelled"},
    "awaiting_approval": {"in_repair", "cancelled"},
    "in_repair": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}

ORDER_SELECT = """
    SELECT
        work_orders.id, work_orders.code, work_orders.problem, work_orders.status,
        work_orders.estimate_cents, work_orders.opened_at, work_orders.promised_at,
        work_orders.updated_at, customers.name AS customer_name,
        customers.phone AS customer_phone, equipment.equipment_type,
        equipment.brand, equipment.model, equipment.serial_number
    FROM work_orders
    JOIN customers ON customers.id = work_orders.customer_id
    JOIN equipment ON equipment.id = work_orders.equipment_id
"""


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="OficinaFlow API",
    description="Ordens de serviço e fluxo de trabalho para pequenas assistências técnicas.",
    version="0.1.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


def order_from_row(row: sqlite3.Row) -> dict:
    return dict(row)


@app.get("/", include_in_schema=False)
def home() -> FileResponse:
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health", tags=["Sistema"])
def health() -> dict[str, str]:
    return {"status": "ok", "application": "OficinaFlow"}


@app.get("/api/dashboard", tags=["Painel"])
def dashboard() -> dict:
    with connect() as connection:
        summary = connection.execute(
            """SELECT
                   SUM(CASE WHEN status NOT IN ('completed', 'cancelled') THEN 1 ELSE 0 END) AS open_orders,
                   SUM(CASE WHEN status = 'awaiting_approval' THEN 1 ELSE 0 END) AS awaiting_approval,
                   SUM(CASE WHEN status = 'in_repair' THEN 1 ELSE 0 END) AS in_repair,
                   SUM(CASE WHEN status NOT IN ('completed', 'cancelled')
                            AND promised_at IS NOT NULL
                            AND promised_at < date('now', 'localtime') THEN 1 ELSE 0 END) AS overdue
               FROM work_orders"""
        ).fetchone()
        recent = connection.execute(
            ORDER_SELECT + " ORDER BY work_orders.opened_at DESC, work_orders.id DESC LIMIT 6"
        ).fetchall()

    return {
        "summary": {key: summary[key] or 0 for key in ("open_orders", "awaiting_approval", "in_repair", "overdue")},
        "recent_orders": [order_from_row(row) for row in recent],
    }


@app.get("/api/orders", tags=["Ordens de serviço"])
def list_orders(
    q: str = Query(default="", max_length=100),
    status: str | None = Query(default=None, max_length=30),
) -> list[dict]:
    if status is not None and status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Filtro de status inválido.")

    conditions: list[str] = []
    values: list[str] = []
    if status:
        conditions.append("work_orders.status = ?")
        values.append(status)
    search = q.strip()
    if search:
        pattern = f"%{search}%"
        conditions.append(
            "(work_orders.code LIKE ? OR customers.name LIKE ? OR customers.phone LIKE ? "
            "OR equipment.brand LIKE ? OR equipment.model LIKE ? OR work_orders.problem LIKE ?)"
        )
        values.extend([pattern] * 6)

    sql = ORDER_SELECT
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    sql += " ORDER BY work_orders.opened_at DESC, work_orders.id DESC"
    with connect() as connection:
        rows = connection.execute(sql, values).fetchall()
    return [order_from_row(row) for row in rows]


@app.get("/api/orders/{order_id}", tags=["Ordens de serviço"])
def get_order(order_id: int) -> dict:
    with connect() as connection:
        row = connection.execute(ORDER_SELECT + " WHERE work_orders.id = ?", (order_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="Ordem de serviço não encontrada.")
        history = connection.execute(
            """SELECT from_status, to_status, note, changed_at
               FROM status_history WHERE work_order_id = ? ORDER BY id DESC""",
            (order_id,),
        ).fetchall()
    result = order_from_row(row)
    result["history"] = [
        {
            **dict(item),
            "from_label": STATUS_LABELS.get(item["from_status"], "Nova ordem"),
            "to_label": STATUS_LABELS[item["to_status"]],
        }
        for item in history
    ]
    return result


@app.post("/api/orders", status_code=201, tags=["Ordens de serviço"])
def create_order(payload: WorkOrderCreate) -> dict:
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    promised_at = payload.promised_at.isoformat() if payload.promised_at else None

    try:
        with connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            customer = connection.execute(
                "SELECT id FROM customers WHERE phone = ? ORDER BY id LIMIT 1",
                (payload.phone,),
            ).fetchone()
            if customer:
                customer_id = customer["id"]
                connection.execute(
                    "UPDATE customers SET name = ? WHERE id = ?",
                    (payload.customer_name, customer_id),
                )
            else:
                cursor = connection.execute(
                    "INSERT INTO customers(name, phone, created_at) VALUES (?, ?, ?)",
                    (payload.customer_name, payload.phone, now),
                )
                customer_id = cursor.lastrowid

            equipment_cursor = connection.execute(
                """INSERT INTO equipment(customer_id, equipment_type, brand, model, serial_number)
                   VALUES (?, ?, ?, ?, ?)""",
                (customer_id, payload.equipment_type, payload.brand, payload.model, payload.serial_number),
            )
            next_number = connection.execute(
                "SELECT COALESCE(MAX(id), 0) + 1 FROM work_orders"
            ).fetchone()[0]
            code = f"OS-{date.today().year}-{next_number:04d}"
            order_cursor = connection.execute(
                """INSERT INTO work_orders(
                       code, customer_id, equipment_id, problem, status,
                       estimate_cents, opened_at, promised_at, updated_at
                   ) VALUES (?, ?, ?, ?, 'received', NULL, ?, ?, ?)""",
                (code, customer_id, equipment_cursor.lastrowid, payload.problem, now, promised_at, now),
            )
            connection.execute(
                """INSERT INTO status_history(work_order_id, from_status, to_status, note, changed_at)
                   VALUES (?, NULL, 'received', 'Ordem de serviço aberta', ?)""",
                (order_cursor.lastrowid, now),
            )
    except sqlite3.IntegrityError as error:
        raise HTTPException(status_code=400, detail="Não foi possível salvar a ordem. Confira os dados e tente novamente.") from error

    return get_order(order_cursor.lastrowid)


@app.patch("/api/orders/{order_id}/status", tags=["Ordens de serviço"])
def update_order_status(order_id: int, payload: WorkOrderStatusUpdate) -> dict:
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Status inválido.")

    now = datetime.now().astimezone().isoformat(timespec="seconds")
    with connect() as connection:
        connection.execute("BEGIN IMMEDIATE")
        order = connection.execute(
            "SELECT status FROM work_orders WHERE id = ?", (order_id,)
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Ordem de serviço não encontrada.")

        current_status = order["status"]
        if payload.status not in ALLOWED_TRANSITIONS[current_status]:
            raise HTTPException(
                status_code=409,
                detail=f"Não é possível mudar de {STATUS_LABELS[current_status]} para {STATUS_LABELS[payload.status]}.",
            )
        if payload.status == "awaiting_approval" and payload.estimate_cents is None:
            raise HTTPException(status_code=422, detail="Informe o valor do orçamento antes de enviá-lo para aprovação.")
        if payload.status != "awaiting_approval" and payload.estimate_cents is not None:
            raise HTTPException(status_code=422, detail="O valor do orçamento só pode ser informado ao enviá-lo para aprovação.")

        if payload.estimate_cents is None:
            connection.execute(
                "UPDATE work_orders SET status = ?, updated_at = ? WHERE id = ?",
                (payload.status, now, order_id),
            )
        else:
            connection.execute(
                "UPDATE work_orders SET status = ?, estimate_cents = ?, updated_at = ? WHERE id = ?",
                (payload.status, payload.estimate_cents, now, order_id),
            )
        connection.execute(
            """INSERT INTO status_history(work_order_id, from_status, to_status, note, changed_at)
               VALUES (?, ?, ?, ?, ?)""",
            (order_id, current_status, payload.status, STATUS_LABELS[payload.status], now),
        )

    return get_order(order_id)
