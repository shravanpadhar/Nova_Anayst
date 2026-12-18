import pytest

from backend.data.sql_guard import PolicyViolation, guard
from backend.errors import NovaError

TABLES = {
    "customers": ["customer_id", "customer_unique_id", "customer_city", "customer_state"],
    "orders": ["order_id", "customer_id", "order_status", "order_purchase_timestamp"],
    "reviews": ["review_id", "order_id", "review_score", "review_comment_message"],
}
BLOCKED = {"customers": {"customer_unique_id"}}
MASKED = {"reviews": {"review_comment_message"}}


def g(sql, max_rows=5000):
    return guard(sql, TABLES, BLOCKED, MASKED, max_rows=max_rows)


ALLOWED = [
    "SELECT count(*) FROM orders",
    "SELECT customer_state, count(*) FROM customers GROUP BY 1",
    "SELECT o.order_id, r.review_score FROM orders o JOIN reviews r ON o.order_id = r.order_id",
    "WITH x AS (SELECT order_id FROM orders) SELECT count(*) FROM x",
    "SELECT order_status FROM orders UNION ALL SELECT order_status FROM orders",
    "SELECT * FROM orders",
    "SELECT * FROM range(10)",
    "SELECT review_comment_message FROM reviews",  # masked is allowed (redacted in the view)
    "SELECT date_trunc('month', order_purchase_timestamp) m, count(*) FROM orders GROUP BY 1",
    "SELECT customer_id FROM main.customers",
]


@pytest.mark.parametrize("sql", ALLOWED)
def test_allowed(sql):
    assert "LIMIT" in g(sql).sql.upper()


DENIED = [
    "DROP TABLE orders",
    "DELETE FROM orders",
    "INSERT INTO orders VALUES (1)",
    "UPDATE orders SET order_status = 'x'",
    "CREATE TABLE t AS SELECT 1",
    "SELECT 1; SELECT 2",
    "ATTACH 'x.db'",
    "COPY orders TO 'out.csv'",
    "PRAGMA database_list",
    "SET enable_external_access = true",
    "SELECT * FROM read_csv('/etc/passwd')",
    "SELECT * FROM read_parquet('https://evil.example/x.parquet')",
    "SELECT * FROM '/etc/passwd'",
    "SELECT getenv('HOME')",
    "SELECT * FROM duckdb_settings()",
    "SELECT * FROM glob('*')",
    "SELECT * FROM _raw.customers",
    "SELECT * FROM information_schema.tables",
    "SELECT customer_unique_id FROM customers",
    "SELECT c.customer_unique_id FROM customers c",
    "SELECT * FROM customers",
    "SELECT c.* FROM customers c",
    "SELECT x FROM (SELECT customer_unique_id AS x FROM customers)",
    "SELECT count(DISTINCT customer_unique_id) FROM customers",
    "SELECT customers FROM customers",
    "SELECT * FROM secret_table",
    "SELECT customer_id FROM customers WHERE customer_unique_id = 'a'",
    "DESCRIBE customers",
]


@pytest.mark.parametrize("sql", DENIED)
def test_denied(sql):
    with pytest.raises(NovaError):
        g(sql)


def test_blocked_column_is_policy_violation_with_column():
    with pytest.raises(PolicyViolation) as e:
        g("SELECT customer_unique_id FROM customers")
    assert e.value.code == "POLICY_VIOLATION"
    assert "customer_unique_id" in (e.value.column or e.value.message)


def test_limit_appended_and_capped():
    assert g("SELECT * FROM orders", max_rows=50).sql.upper().rstrip().endswith("LIMIT 50")
    assert "LIMIT 50" in g("SELECT * FROM orders LIMIT 100000", max_rows=50).sql.upper()
    assert "LIMIT 5" in g("SELECT * FROM orders LIMIT 5", max_rows=50).sql.upper()


def test_masked_reports_policy_hit():
    r = g("SELECT review_comment_message FROM reviews")
    assert any("mask" in h for h in r.policy_hits)


def test_empty_and_garbage():
    with pytest.raises(NovaError):
        g("")
    with pytest.raises(NovaError):
        g("SELEC nonsense FROM")
