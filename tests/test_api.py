import io
import json
import zipfile

from backend import security

Q = "What is the average review score by payment type?"


def sse_events(text):
    out = []
    for block in text.split("\n\n"):
        ev = data = None
        for line in block.splitlines():
            if line.startswith("event:"):
                ev = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
        if ev:
            out.append((ev, data))
    return out


def test_health(client):
    r = client.get("/api/py/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert r.headers.get("x-request-id")


def test_error_shape_404(client):
    r = client.get("/api/py/datasets/00000000-0000-4000-8000-0000000000ff")
    body = r.json()
    assert r.status_code == 404
    assert set(body["error"]) >= {"code", "message", "hint", "request_id"}


def test_validation_error_shape(client):
    r = client.post("/api/py/datasets/demo/query", json={})
    assert r.status_code == 422 and "code" in r.json()["error"]


def test_policy_violation_shape(client):
    r = client.post("/api/py/datasets/demo/query", json={"sql": "SELECT * FROM customers"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "POLICY_VIOLATION"


def test_query_masked_redacted(client):
    r = client.post("/api/py/datasets/demo/query",
                    json={"sql": "SELECT review_comment_message FROM reviews WHERE review_comment_message IS NOT NULL LIMIT 3"})
    assert r.status_code == 200
    assert all(row["review_comment_message"] == "[REDACTED]" for row in r.json()["rows"])


def test_demo_is_read_only(client):
    assert client.put("/api/py/datasets/demo/policy", json={"columns": []}).status_code == 403
    assert client.put("/api/py/datasets/demo/clean/recipe", json={"steps": []}).status_code == 403


def test_ask_sse_stream_and_cache(client):
    with client.stream("POST", "/api/py/datasets/demo/ask", json={"question": Q}) as r:
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/event-stream")
        text = "".join(r.iter_text())
    events = sse_events(text)
    names = [e for e, _ in events]
    assert names[0] == "run_started" and names[-1] == "done"
    for ev in ("plan", "tool_call", "tool_result", "report", "usage"):
        assert ev in names
    run_id = events[0][1]["run_id"]
    run = client.get(f"/api/py/runs/{run_id}").json()
    assert run["report"]["provenance"]["verified"] == run["report"]["provenance"]["total"]
    with client.stream("POST", "/api/py/datasets/demo/ask", json={"question": Q}) as r:
        again = sse_events("".join(r.iter_text()))
    assert again[0][1]["cached"] is True

    nb = client.get(f"/api/py/runs/{run_id}/export/notebook").json()
    assert nb["nbformat"] == 4 and len(nb["cells"]) >= 4
    md = client.get(f"/api/py/runs/{run_id}/export/markdown").text
    assert "# " in md
    audit = client.get(f"/api/py/runs/{run_id}/audit").json()
    assert audit["tool_calls"]

    share = client.post("/api/py/share", json={"kind": "report", "run_id": run_id}).json()
    assert len(share["token"]) >= 20
    snap = client.get(f"/api/py/share/{share['token']}").json()
    assert snap["kind"] == "report" and snap["snapshot"]["report"]["headline"]
    assert client.get("/api/py/share/not-a-real-token").status_code == 404


def test_runs_are_workspace_scoped(client):
    client.cookies.set("nova_ws", security.make_cookie())
    with client.stream("POST", "/api/py/datasets/demo/ask", json={"question": Q, "no_cache": True}) as r:
        run_id = sse_events("".join(r.iter_text()))[0][1]["run_id"]
    other = security.make_cookie()
    assert client.get(f"/api/py/runs/{run_id}").status_code == 200
    client.cookies.set("nova_ws", other)
    r = client.get(f"/api/py/runs/{run_id}")
    assert r.status_code == 404


def test_quota_enforced(client, monkeypatch):
    from backend.config import get_settings
    monkeypatch.setattr(get_settings(), "questions_per_day", 1)
    client.cookies.set("nova_ws", security.make_cookie())
    with client.stream("POST", "/api/py/datasets/demo/ask", json={"question": Q, "no_cache": True}) as r:
        assert r.status_code == 200
        "".join(r.iter_text())
    r = client.post("/api/py/datasets/demo/ask", json={"question": Q, "no_cache": True})
    assert r.status_code == 429 and r.json()["error"]["code"] == "QUOTA_EXCEEDED"


def test_cookie_tampering_ignored():
    good = security.make_cookie()
    ws = good.split(".")[0]
    assert security.verify_cookie(good) == ws
    assert security.verify_cookie(ws + ".deadbeef") is None
    assert security.verify_cookie("not-a-uuid." + good.split(".")[1]) is None
    assert security.verify_cookie(None) is None


def test_dashboard_generate_and_tile_sql_guarded(client):
    d = client.post("/api/py/datasets/demo/dashboards").json()
    assert 6 <= len(d["tiles"]) <= 8
    bad = {**d["tiles"][0], "id": "evil", "sql": "SELECT * FROM customers"}
    r = client.put(f"/api/py/dashboards/{d['id']}", json={"title": "x", "layout": d["layout"], "tiles": [*d["tiles"], bad]})
    assert r.status_code == 400 and r.json()["error"]["code"] == "POLICY_VIOLATION"


def test_bi_pack_excludes_blocked_column(client):
    r = client.get("/api/py/datasets/demo/export/bi-pack")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert {"data_dictionary.csv", "metrics.md", "README.txt", "customers.csv"} <= set(names)
    header = z.read("customers.csv").decode().splitlines()[0]
    assert "customer_unique_id" not in header
    reviews = z.read("reviews.csv").decode()
    assert "[REDACTED]" in reviews


def test_byok_never_logged(client, caplog):
    import logging
    caplog.set_level(logging.DEBUG)
    key = "AIzaSECRET-should-never-appear-123"
    client.get("/api/py/models/status", headers={"X-User-Gemini-Key": key})
    assert key not in caplog.text


def test_cron_requires_secret(client):
    assert client.post("/api/py/cron/cleanup").status_code == 401
    assert client.post("/api/py/cron/cleanup", headers={"authorization": "Bearer cron-test"}).status_code == 200


def test_local_upload_register_flow(client):
    client.cookies.set("nova_ws", security.make_cookie())
    files = {"file": ("sales.csv", b"Region,Revenue,Email\nNorth,10,a@x.com\nSouth,20,b@y.com\nEast,30,c@z.com\n", "text/csv")}
    up = client.post("/api/py/datasets/local-upload", files=files)
    assert up.status_code == 200, up.text
    reg = client.post("/api/py/datasets", json={"name": "Sales", "files": [up.json()]})
    assert reg.status_code == 200, reg.text
    ds = reg.json()["dataset"]
    pol = client.get(f"/api/py/datasets/{ds['id']}/policy").json()
    assert any(c["column"] == "email" and c["action"] != "allow" for c in pol["columns"])
    prof = client.get(f"/api/py/datasets/{ds['id']}/profile").json()
    assert prof["quality"]["score"] <= 100
