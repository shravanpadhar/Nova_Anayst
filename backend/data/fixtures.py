"""Deterministic synthetic Olist-shaped data ("tiny_olist").

Used by tests and as a fallback demo when data/demo/*.parquet (from Kaggle notebook 01) is not present yet.
Same 9 tables and column names as the real Olist dataset; values are made up.
"""
from __future__ import annotations

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

STATES = ["SP", "RJ", "MG", "RS", "PR", "SC", "BA", "DF", "GO", "ES", "PE", "CE"]
STATE_W = [40, 13, 12, 6, 5, 4, 3, 2, 2, 2, 2, 2]
CITIES = {"SP": "sao paulo", "RJ": "rio de janeiro", "MG": "belo horizonte", "RS": "porto alegre",
          "PR": "curitiba", "SC": "florianopolis", "BA": "salvador", "DF": "brasilia", "GO": "goiania",
          "ES": "vitoria", "PE": "recife", "CE": "fortaleza"}
CATEGORIES = [
    ("beleza_saude", "health_beauty"), ("cama_mesa_banho", "bed_bath_table"), ("esporte_lazer", "sports_leisure"),
    ("informatica_acessorios", "computers_accessories"), ("moveis_decoracao", "furniture_decor"),
    ("relogios_presentes", "watches_gifts"), ("utilidades_domesticas", "housewares"), ("telefonia", "telephony"),
    ("automotivo", "auto"), ("brinquedos", "toys"), ("cool_stuff", "cool_stuff"), ("perfumaria", "perfumery"),
    ("bebes", "baby"), ("eletronicos", "electronics"),
]
PAYMENT_TYPES = ["credit_card", "boleto", "voucher", "debit_card"]
PAYMENT_W = [74, 19, 5, 2]
STATUSES = ["delivered"] * 92 + ["shipped"] * 3 + ["canceled"] * 2 + ["unavailable", "invoiced", "processing"]
COMMENTS = ["recebi bem antes do prazo", "produto muito bom", "nao recebi o produto", "otimo vendedor",
            "veio com defeito", "entrega rapida, recomendo", "", "", ""]


def _hex(rng: random.Random, n: int = 32) -> str:
    return "".join(rng.choice("0123456789abcdef") for _ in range(n))


def generate(out_dir: str | Path, n_orders: int = 1500, seed: int = 42) -> dict[str, Path]:
    """Write the 9 Olist-shaped CSVs into out_dir. Returns {table: path}."""
    rng = random.Random(seed)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fmt = "%Y-%m-%d %H:%M:%S"

    unique_people = [_hex(rng) for _ in range(int(n_orders * 0.9))]
    customers, orders, items, payments, reviews = [], [], [], [], []
    products = []
    for _ in range(200):
        cat = rng.choice(CATEGORIES)
        products.append([_hex(rng), cat[0], rng.randint(20, 60), rng.randint(100, 3000), rng.randint(1, 6),
                         rng.randint(100, 20000), rng.randint(10, 80), rng.randint(2, 60), rng.randint(10, 60)])
    sellers = []
    for _ in range(60):
        st = rng.choices(STATES, STATE_W)[0]
        sellers.append([_hex(rng), f"{rng.randint(1000, 99999):05d}", CITIES[st], st])

    start = datetime(2017, 1, 1)
    for i in range(n_orders):
        st = rng.choices(STATES, STATE_W)[0]
        cust_id = _hex(rng)
        person = unique_people[i] if i < len(unique_people) else rng.choice(unique_people)
        zip_prefix = f"{rng.randint(1000, 99999):05d}"
        customers.append([cust_id, person, zip_prefix, CITIES[st], st])

        # orders grow over time (more recent months have more orders)
        day = int((rng.random() ** 0.6) * 600)
        purchase = start + timedelta(days=day, minutes=rng.randint(0, 1439))
        status = rng.choice(STATUSES)
        approved = purchase + timedelta(hours=rng.randint(1, 48))
        estimated = purchase + timedelta(days=rng.randint(15, 35))
        delivered = None
        carrier = None
        if status == "delivered":
            carrier = approved + timedelta(days=rng.randint(1, 5))
            delivered = purchase + timedelta(days=max(2, int(rng.gauss(12, 7))))
        oid = _hex(rng)
        orders.append([oid, cust_id, status, purchase.strftime(fmt), approved.strftime(fmt),
                       carrier.strftime(fmt) if carrier else "", delivered.strftime(fmt) if delivered else "",
                       estimated.strftime(fmt)])

        n_items = rng.choices([1, 2, 3], [85, 12, 3])[0]
        total = 0.0
        for k in range(n_items):
            p = rng.choice(products)
            price = round(rng.lognormvariate(4.3, 0.8), 2)
            freight = round(rng.uniform(7, 40), 2)
            total += price + freight
            items.append([oid, k + 1, p[0], rng.choice(sellers)[0],
                          (purchase + timedelta(days=3)).strftime(fmt), price, freight])
        ptype = rng.choices(PAYMENT_TYPES, PAYMENT_W)[0]
        payments.append([oid, 1, ptype, rng.randint(1, 10) if ptype == "credit_card" else 1, round(total, 2)])

        late = delivered is not None and delivered > estimated
        base = 2.6 if late else 4.3
        score = int(min(5, max(1, round(rng.gauss(base, 1.1)))))
        comment = rng.choice(COMMENTS)
        reviews.append([_hex(rng), oid, score, "otimo" if comment and score >= 4 else "", comment,
                        (purchase + timedelta(days=20)).strftime(fmt), (purchase + timedelta(days=21)).strftime(fmt)])

    geo = []
    for st in STATES:
        for _ in range(5):
            geo.append([f"{rng.randint(1000, 99999):05d}", round(rng.uniform(-30, -3), 6),
                        round(rng.uniform(-60, -35), 6), CITIES[st], st])

    tables = {
        "customers": (["customer_id", "customer_unique_id", "customer_zip_code_prefix", "customer_city",
                       "customer_state"], customers),
        "orders": (["order_id", "customer_id", "order_status", "order_purchase_timestamp", "order_approved_at",
                    "order_delivered_carrier_date", "order_delivered_customer_date",
                    "order_estimated_delivery_date"], orders),
        "order_items": (["order_id", "order_item_id", "product_id", "seller_id", "shipping_limit_date", "price",
                         "freight_value"], items),
        "payments": (["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"],
                     payments),
        "reviews": (["review_id", "order_id", "review_score", "review_comment_title", "review_comment_message",
                     "review_creation_date", "review_answer_timestamp"], reviews),
        "products": (["product_id", "product_category_name", "product_name_lenght", "product_description_lenght",
                      "product_photos_qty", "product_weight_g", "product_length_cm", "product_height_cm",
                      "product_width_cm"], products),
        "sellers": (["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"], sellers),
        "geolocation": (["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng", "geolocation_city",
                         "geolocation_state"], geo),
        "category_translation": (["product_category_name", "product_category_name_english"],
                                 [list(c) for c in CATEGORIES]),
    }
    paths = {}
    for name, (header, rows) in tables.items():
        path = out / f"{name}.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)
        paths[name] = path
    return paths
