import ast

import pytest

from backend.data import cleaning, loader, pii
from backend.data.cleaning import Step
from backend.errors import NovaError


def test_sanitize():
    used: set[str] = set()
    assert loader.sanitize("Order Date", used) == "order_date"
    assert loader.sanitize("Order Date", used) != "order_date"  # deduplicated
    assert loader.sanitize("123 abc") [0].isalpha() or loader.sanitize("123 abc").startswith("_")
    assert loader.sanitize("Prix (€)") .replace("_", "").isalnum()


def test_local_upload_path_is_sandboxed():
    with pytest.raises(NovaError):
        loader.local_upload_path("local:../../etc/passwd")
    with pytest.raises(NovaError):
        loader.local_upload_path("/etc/passwd")
    with pytest.raises(NovaError):
        loader.local_upload_path("C:/Windows/win.ini")


def test_download_rejects_non_blob_urls(tmp_path):
    with pytest.raises(NovaError):
        loader._download("https://evil.example.com/x.csv", tmp_path / "x.csv", 1000)
    with pytest.raises(NovaError):
        loader._download("file:///etc/passwd", tmp_path / "x.csv", 1000)


def test_upload_pipeline_via_local_ref(tmp_path):
    root = loader.local_upload_root()
    d = root / "11111111-1111-4111-8111-111111111111"
    d.mkdir(parents=True, exist_ok=True)
    (d / "people.csv").write_text("Full Name,Email Address,Amount\nAsha K,asha@example.com,10\nRavi P,ravi@example.com,20\n"
                                  "Meera S,meera@example.com,30\n", encoding="utf-8")
    sha, tables = loader.load_upload([{"blob_url": f"local:{d.name}/people.csv", "filename": "people.csv", "size": 1}])
    assert tables[0]["table_name"] == "people"
    from backend.data.governance import Policy
    from backend.data.session import DataSession
    s = DataSession(tables, Policy())
    policy = pii.suggest_policy(s)
    acts = {c.column: c.action for c in policy.columns}
    assert acts.get("email_address") in ("mask", "block")
    s.close()


@pytest.mark.parametrize("name,ctype,samples,expected", [
    ("email", "VARCHAR", [], "email"),
    ("contact", "VARCHAR", ["a@b.com", "c@d.org", "e@f.net"], "email"),
    ("pan_no", "VARCHAR", [], "pan"),
    ("ref", "VARCHAR", ["ABCDE1234F", "PQRSX9876Z", "LMNOP4321K"], "pan"),
    ("mobile", "VARCHAR", [], "phone"),
    ("customer_unique_id", "VARCHAR", [], "person_id"),
    ("comment", "VARCHAR", ["this is a long free text comment with many words inside it ok"] * 4, "free_text"),
    ("customer_zip_code_prefix", "INTEGER", [], None),
    ("price", "DOUBLE", [], None),
    ("product_category", "VARCHAR", ["toys", "books", "garden"], None),
])
def test_pii_detection(name, ctype, samples, expected):
    r = pii.detect_column(name, ctype, samples)
    assert (r or {}).get("pii_type") == expected


def test_pii_never_returns_sample_values():
    r = pii.detect_column("contact", "VARCHAR", ["a@b.com", "c@d.org", "e@f.net"])
    assert "a@b.com" not in str(r)


OPS = [
    Step(op="trim", table="t", column="name"),
    Step(op="lower", table="t", column="name"),
    Step(op="upper", table="t", column="name"),
    Step(op="title", table="t", column="name"),
    Step(op="cast", table="t", column="amount", params={"type": "DOUBLE"}),
    Step(op="parse_date", table="t", column="d", params={"format": "%Y-%m-%d"}),
    Step(op="fill_null", table="t", column="amount", params={"strategy": "median"}),
    Step(op="fill_null", table="t", column="name", params={"strategy": "value", "value": "unknown"}),
    Step(op="drop_duplicates", table="t"),
    Step(op="cap_outliers", table="t", column="amount"),
    Step(op="drop_column", table="t", column="d"),
    Step(op="rename_column", table="t", column="name", params={"new_name": "full_name"}),
    Step(op="filter_rows", table="t", params={"condition": "amount > 0"}),
]


@pytest.mark.parametrize("step", OPS, ids=lambda s: s.op + str(s.params))
def test_cleaning_ops_apply_and_pandas_code_parses(step):
    import duckdb
    con = duckdb.connect()
    con.execute("CREATE SCHEMA _raw")
    con.execute("CREATE TABLE _raw.t AS SELECT * FROM (VALUES ('  asha ', '10', '2024-01-02', 10.0),"
                " ('ravi', NULL, '2024-02-03', NULL), ('ravi', NULL, '2024-02-03', NULL),"
                " ('x', '99999', '2024-03-04', 99999.0)) v(name, amount_s, d, amount)")
    report = cleaning.apply_recipe(con, [step])
    assert report and report[0].get("ok", True), report
    ast.parse(cleaning.pandas_code(step))


def test_cleaning_rejects_bad_cast_and_condition():
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        Step.model_validate({"op": "nope", "table": "t"})
    import duckdb
    con = duckdb.connect()
    con.execute("CREATE SCHEMA _raw")
    con.execute("CREATE TABLE _raw.t AS SELECT 1 AS amount")
    rep = cleaning.apply_recipe(con, [Step(op="filter_rows", table="t", params={"condition": "1=1; DROP TABLE x"}),
                                      Step(op="cast", table="t", column="amount", params={"type": "BLOB); DROP TABLE t; --"})])
    assert [r.get("ok") for r in rep] == [False, False]
    assert con.execute("SELECT count(*) FROM _raw.t").fetchall()[0][0] == 1


def test_download_sends_blob_token_for_private_stores(tmp_path, monkeypatch):
    import httpx
    import respx

    from backend.config import get_settings

    monkeypatch.setenv("BLOB_READ_WRITE_TOKEN", "vercel_blob_rw_test")
    get_settings.cache_clear()
    try:
        url = "https://abc.private.blob.vercel-storage.com/ws/data.csv"
        with respx.mock:
            route = respx.get(url).mock(return_value=httpx.Response(200, content=b"a,b\n1,2\n"))
            loader._download(url, tmp_path / "data.csv", 1000)
        assert route.calls.last.request.headers["authorization"] == "Bearer vercel_blob_rw_test"
        assert (tmp_path / "data.csv").read_bytes() == b"a,b\n1,2\n"
    finally:
        get_settings.cache_clear()
