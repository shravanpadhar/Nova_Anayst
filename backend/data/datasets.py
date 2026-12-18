"""Dataset service: demo + uploads, policy/semantic/recipe lookup, opening governed sessions."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from ..config import get_settings
from ..db import repo
from ..errors import NovaError
from . import loader
from .governance import Policy, SqlPolicy, demo_policy
from .semantic import DEMO_QUESTIONS, DEMO_SEMANTIC, Semantic
from .session import DataSession


def resolve_id(ds_id: str) -> str:
    return loader.DEMO_ID if ds_id in ("demo", loader.DEMO_ID) else ds_id


def demo_dataset() -> dict:
    tables = loader.demo_tables()
    return {
        "id": loader.DEMO_ID, "workspace_id": None, "name": loader.DEMO_NAME, "source": "demo", "status": "ready",
        "content_sha": loader.dir_sha([__import__("pathlib").Path(t["path"]) for t in tables]),
        "expires_at": None, "synthetic": loader.demo_is_synthetic(),
        "tables": [{"table_name": t["table_name"], "file_format": "parquet"} for t in tables],
        "meta": {"suggested_questions": DEMO_QUESTIONS},
    }


def get(ds_id: str, ws_id: str | None) -> dict:
    ds_id = resolve_id(ds_id)
    if ds_id == loader.DEMO_ID:
        return demo_dataset()
    try:
        uuid.UUID(ds_id)
    except ValueError as e:
        raise NovaError("DATASET_NOT_FOUND", "Dataset not found.") from e
    ds = repo.get_dataset(ds_id)
    if not ds or (ds.get("workspace_id") and ds["workspace_id"] != ws_id):
        raise NovaError("DATASET_NOT_FOUND", "Dataset not found.")
    if ds.get("status") == "expired" or (
        ds.get("expires_at") and datetime.fromisoformat(str(ds["expires_at"])) < datetime.now(timezone.utc)
    ):
        raise NovaError("DATASET_EXPIRED", "This upload has expired.")
    return ds


def policy_for(ds: dict) -> tuple[int, Policy]:
    s = get_settings()
    found = repo.get_policy(ds["id"])
    if found:
        version, data = found
        return version, Policy(**data)
    if ds["source"] == "demo":
        return 0, demo_policy(s.sql_max_rows, s.sql_timeout_s)
    return 0, Policy(sql=SqlPolicy(max_rows=s.sql_max_rows, timeout_s=s.sql_timeout_s))


def semantic_for(ds: dict) -> Semantic:
    found = repo.get_semantic(ds["id"])
    if found:
        return Semantic(**found)
    return DEMO_SEMANTIC if ds["source"] == "demo" else Semantic()


def open_session(ds: dict, policy: Policy | None = None, recipe: list | None = None, lock: bool = True
                 ) -> DataSession:
    if policy is None:
        _, policy = policy_for(ds)
    if recipe is None:
        recipe = repo.get_recipe(ds["id"])
    return DataSession(loader.table_paths(ds), policy, recipe, lock=lock)


def new_upload(ws_id: str | None, name: str, content_sha: str, tables: list[dict]) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "id": str(uuid.uuid4()), "workspace_id": ws_id, "name": name[:120] or "My dataset", "source": "upload",
        "status": "processing", "content_sha": content_sha, "created_at": now.isoformat(),
        "expires_at": (now + timedelta(hours=24)).isoformat(),
        "tables": [{"table_name": t["table_name"], "blob_url": t.get("blob_url"),
                    "file_format": t["file_format"]} for t in tables],
        "meta": {},
    }


def public_view(ds: dict, policy: Policy | None = None, session: DataSession | None = None) -> dict:
    """Dataset with tables, columns and governance tags (no values)."""
    out = {k: ds.get(k) for k in ("id", "name", "source", "status", "expires_at", "created_at", "synthetic")}
    out["suggested_questions"] = (ds.get("meta") or {}).get("suggested_questions", [])
    tables = []
    if session is not None:
        for t, cols in session.columns.items():
            tables.append({
                "name": t, "row_count": session.row_count(t),
                "columns": [{"name": c, "type": session.types[t][c],
                             "governance": (policy or session.policy).action(t, c),
                             "reason": (policy or session.policy).reason(t, c)} for c in cols],
            })
    else:
        tables = [{"name": t["table_name"], "row_count": t.get("row_count"), "columns": []} for t in ds["tables"]]
    out["tables"] = tables
    return out
