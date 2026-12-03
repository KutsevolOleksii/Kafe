from datetime import date
from decimal import Decimal, InvalidOperation

import psycopg
from flask import Flask, abort, g, redirect, render_template, request, url_for
from psycopg.rows import dict_row

app = Flask(__name__)


def db():
    if "connection" not in g:
        g.connection = psycopg.connect(row_factory=dict_row)
    return g.connection


@app.teardown_appcontext
def close_connection(error):
    if "connection" in g:
        g.connection.close()


def rows(sql, args=()):
    return db().execute(sql, args).fetchall()


def positive(field, maximum=2147483647):
    value = request.form.get(field, type=int)
    if value is None or not 1 <= value <= maximum:
        abort(400, "Перевірте вибране значення або кількість.")
    return value


@app.template_filter("money")
def money(value):
    return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " ₴"


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(409)
def problem(error):
    return render_template("error.html", message=error.description), error.code


@app.errorhandler(psycopg.IntegrityError)
def conflict(error):
    return render_template("error.html", message="Запис уже існує або вибрані дані змінилися. Оновіть сторінку та перевірте вибір."), 409


@app.get("/")
def hall():
    tables = rows("""SELECT t.*, o.id AS order_id, s.name AS waiter,
                     coalesce(sum(i.quantity*i.unit_price),0) AS total
                     FROM cafe_tables t LEFT JOIN orders o ON o.table_id=t.id AND o.paid_at IS NULL
                     LEFT JOIN staff s ON s.id=o.staff_id LEFT JOIN order_items i ON i.order_id=o.id
                     GROUP BY t.id,o.id,s.name ORDER BY t.id""")
    return render_template("hall.html", tables=tables, staff=rows("SELECT * FROM staff ORDER BY id"))


@app.post("/orders")
def open_order():
    order = db().execute("INSERT INTO orders(table_id,staff_id) VALUES (%s,%s) RETURNING id",
                         (positive("table"), positive("staff"))).fetchone()
    db().commit()
    return redirect(url_for("ticket", oid=order["id"]), 303)


@app.get("/orders/<int:oid>")
def ticket(oid):
    order = db().execute("""SELECT o.*,s.name AS waiter FROM orders o JOIN staff s ON s.id=o.staff_id
                            WHERE o.id=%s""", (oid,)).fetchone()
    if not order:
        abort(404, "Замовлення не знайдено.")
    items = rows("""SELECT i.*,d.name FROM order_items i JOIN dishes d ON d.id=i.dish_id
                    WHERE order_id=%s ORDER BY i.id""", (oid,))
    dishes = rows("SELECT * FROM dishes WHERE available ORDER BY category_id,name")
    return render_template("ticket.html", order=order, items=items, dishes=dishes,
                           total=sum(i["quantity"] * i["unit_price"] for i in items))


@app.post("/orders/<int:oid>/<action>")
def change_order(oid, action):
    order = db().execute("SELECT * FROM orders WHERE id=%s FOR UPDATE", (oid,)).fetchone()
    if not order or order["paid_at"]:
        abort(409, "Замовлення вже закрито або скасовано.")
    if action == "add":
        result = db().execute("""INSERT INTO order_items(order_id,dish_id,quantity,unit_price)
            SELECT %s,id,%s,price FROM dishes WHERE id=%s AND available""",
            (oid, positive("quantity", 99), positive("dish")))
        if not result.rowcount:
            abort(409, "Ця позиція зараз недоступна.")
    elif action == "remove":
        db().execute("DELETE FROM order_items WHERE id=%s AND order_id=%s", (positive("item"), oid))
    elif action in ("pay", "cancel"):
        has_items = db().execute("SELECT 1 FROM order_items WHERE order_id=%s LIMIT 1", (oid,)).fetchone()
        if action == "pay":
            if not has_items:
                abort(409, "Додайте страву перед оплатою.")
            db().execute("UPDATE orders SET paid_at=clock_timestamp() WHERE id=%s", (oid,))
        else:
            if has_items:
                abort(409, "Скасувати можна лише порожнє замовлення.")
            db().execute("DELETE FROM orders WHERE id=%s", (oid,))
    else:
        abort(404, "Невідома дія.")
    db().commit()
    return redirect(url_for("hall") if action == "cancel" else url_for("ticket", oid=oid), 303)


@app.get("/menu")
def menu():
    search = request.args.get("q", "").strip()
    dishes = rows("""SELECT d.*,c.name AS category FROM dishes d JOIN categories c ON c.id=d.category_id
                     WHERE strpos(lower(d.name),lower(%s))>0 ORDER BY c.id,d.name""", (search,))
    return render_template("menu.html", dishes=dishes, search=search, categories=rows("SELECT * FROM categories ORDER BY id"))


@app.post("/menu")
def save_dish():
    try:
        price = Decimal(request.form.get("price", "").replace(",", "."))
        valid = price.is_finite() and 0 < price <= 999999 and price == price.quantize(Decimal(".01"))
    except InvalidOperation:
        valid = False
    if not valid:
        abort(400, "Введіть додатну ціну до 999 999 грн із точністю до копійки.")
    if "id" in request.form:
        db().execute("UPDATE dishes SET price=%s, available=%s WHERE id=%s",
                     (price, "available" in request.form, positive("id")))
    else:
        name = request.form.get("name", "").strip()
        if not 1 <= len(name) <= 80:
            abort(400, "Назва має містити від 1 до 80 символів.")
        db().execute("INSERT INTO dishes(category_id,name,price) VALUES (%s,%s,%s)",
                     (positive("category"), name, price))
    db().commit()
    return redirect(url_for("menu"), 303)


@app.get("/sales")
def sales():
    today = db().execute("SELECT current_date AS day").fetchone()["day"].isoformat()
    try:
        day = date.fromisoformat(request.args.get("day", today))
    except ValueError:
        abort(400, "Перевірте дату звіту.")
    bounds = "o.paid_at >= %s::date AND o.paid_at < (%s::date + 1)"
    receipts = rows(f"""SELECT o.id,o.table_id,o.paid_at,s.name,sum(i.quantity*i.unit_price) AS total
        FROM orders o JOIN staff s ON s.id=o.staff_id JOIN order_items i ON i.order_id=o.id
        WHERE {bounds} GROUP BY o.id,s.name ORDER BY o.paid_at DESC""", (day, day))
    popular = rows(f"""SELECT d.name,sum(i.quantity) AS qty,sum(i.quantity*i.unit_price) AS revenue
        FROM orders o JOIN order_items i ON i.order_id=o.id JOIN dishes d ON d.id=i.dish_id
        WHERE {bounds} GROUP BY d.id ORDER BY qty DESC,revenue DESC,d.name""", (day, day))
    return render_template("sales.html", day=day, receipts=receipts, popular=popular,
                           total=sum(r["total"] for r in receipts))
