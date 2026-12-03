BEGIN;
CREATE TABLE categories (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text UNIQUE NOT NULL
);
CREATE TABLE dishes (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category_id integer NOT NULL REFERENCES categories,
    name varchar(80) UNIQUE NOT NULL CHECK (trim(name) <> ''),
    price numeric(8,2) NOT NULL CHECK (price > 0),
    available boolean NOT NULL DEFAULT true
);
CREATE TABLE cafe_tables (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seats smallint NOT NULL CHECK (seats > 0)
);
CREATE TABLE staff (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL
);
CREATE TABLE orders (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_id integer NOT NULL REFERENCES cafe_tables,
    staff_id integer NOT NULL REFERENCES staff,
    opened_at timestamptz NOT NULL DEFAULT now(),
    paid_at timestamptz,
    CHECK (paid_at IS NULL OR paid_at >= opened_at)
);
CREATE UNIQUE INDEX one_open_order_per_table ON orders(table_id) WHERE paid_at IS NULL;
CREATE INDEX orders_payment_time ON orders(paid_at);
CREATE TABLE order_items (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    order_id integer NOT NULL REFERENCES orders,
    dish_id integer NOT NULL REFERENCES dishes,
    quantity integer NOT NULL CHECK (quantity BETWEEN 1 AND 99),
    unit_price numeric(8,2) NOT NULL CHECK (unit_price > 0)
);
CREATE INDEX items_by_order ON order_items(order_id);
COMMIT;
