"""Load datasets into Parquet files under the /tmp cache.

* Demo: data/demo/*.parquet (from Kaggle notebook 01). If missing, a synthetic tiny_olist is generated once.
* Uploads: CSV / XLSX / Parquet from a Vercel Blob URL (or a local path in tests), downloaded once into
  {cache_root}/{sha}/ and converted to Parquet. Sessions always read Parquet.
"""
from __future__ import annotations

import csv
import hashlib
import logging
import os
import re
import shutil
import threading
import uuid
from pathlib import Path

import duckdb
import httpx

from ..config import get_settings
from ..errors import NovaError
from . import fixtures

log = logging.getLogger("nova.loader")

DEMO_ID = "00000000-0000-4000-8000-000000000001"
DEMO_NAME = "Olist Brazilian e-commerce (demo)"
ALLOWED_EXT = {".csv": "csv", ".xlsx": "xlsx", ".parquet": "parquet"}
MAX_FILES = 5


def sanitize(name: str, used: set[str] | None = None) -> str:
    """snake_case identifier: lowercase, [a-z0-9_], not starting with a digit, unique within `used`."""
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", str(name).strip())
    s = re.sub(r"[^0-9a-zA-Z]+", "_", s).strip("_").lower() or "col"
    if s[0].isdigit():
        s = f"t_{s}"
    if s.startswith("_"):
        s = s.lstrip("_") or "col"
    if used is not None:
        base, i = s, 2
        while s in used:
            s = f"{base}_{i}"
            i += 1
        used.add(s)
    return s


_demo_lock = threading.Lock()
_DEMO_DONE = ".complete"


def demo_dir() -> Path:
    """Directory holding the demo Parquet files (real Kaggle data, else generated tiny_olist).

    The synthetic demo is built once, under a lock, in a temporary folder that is renamed into place with a
    completion marker. Concurrent first requests on a fresh server therefore wait for the build instead of
    seeing a half-written set of tables."""
    real = Path(get_settings().demo_dir)
    if real.exists() and list(real.glob("*.parquet")):
        return real
    root = get_settings().cache_root
    fallback = root / "demo_tiny_olist"
    if (fallback / _DEMO_DONE).exists():
        return fallback
    with _demo_lock:
        if (fallback / _DEMO_DONE).exists():
            return fallback
        tmp = root / f"demo_tiny_olist.tmp-{uuid.uuid4().hex[:8]}"
        try:
            paths = fixtures.generate(tmp / "csv")
            con = duckdb.connect()
            try:
                for table, p in paths.items():
                    out = (tmp / f"{table}.parquet").as_posix()
                    con.execute(f"COPY (SELECT * FROM read_csv_auto(?, header=true)) TO '{out}' (FORMAT parquet)",
                                [p.as_posix()])
            finally:
                con.close()
            shutil.rmtree(tmp / "csv", ignore_errors=True)
            (tmp / _DEMO_DONE).touch()
            if not (fallback / _DEMO_DONE).exists():  # another process may have finished first
                shutil.rmtree(fallback, ignore_errors=True)  # leftovers from an interrupted build
                os.replace(tmp, fallback)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    return fallback


def demo_is_synthetic() -> bool:
    return demo_dir() != Path(get_settings().demo_dir)


def demo_tables() -> list[dict]:
    d = demo_dir()
    return [{"table_name": p.stem, "path": str(p), "file_format": "parquet"} for p in sorted(d.glob("*.parquet"))]


def dir_sha(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.name.encode())
        h.update(str(p.stat().st_size).encode())
        with p.open("rb") as f:
            h.update(f.read(1 << 16))
    return h.hexdigest()[:24]


# ---------------------------------------------------------------- uploads
def local_upload_root() -> Path:
    return get_settings().cache_root / "local_uploads"


def local_upload_path(ref: str) -> Path:
    """Resolve a "local:<id>/<file>" reference. Only enabled with ALLOW_LOCAL_UPLOADS (local dev / tests) and
    only inside the local_uploads folder, so it can never read other files on the server."""
    if not get_settings().allow_local_uploads:
        raise NovaError("UPLOAD_INVALID", "Local uploads are disabled on this server.")
    root = local_upload_root().resolve()
    path = (root / ref[len("local:"):]).resolve()
    if root not in path.parents or not path.is_file():
        raise NovaError("UPLOAD_INVALID", "Unknown local upload.")
    return path


def _download(url: str, dest: Path, max_bytes: int) -> None:
    if url.startswith("local:"):
        local = local_upload_path(url)
        if local.stat().st_size > max_bytes:
            raise NovaError("UPLOAD_TOO_LARGE", f"{local.name} is larger than {max_bytes // 2**20} MB.")
        shutil.copyfile(local, dest)
        return
    if not url.startswith("https://"):
        raise NovaError("UPLOAD_INVALID", "Only https Blob URLs are accepted.")
    if ".blob.vercel-storage.com/" not in url:
        raise NovaError("UPLOAD_INVALID", "Files must come from this app's Vercel Blob store.")
    size = 0
    # Private Blob stores only serve files with the store's read-write token (httpx drops the header on
    # cross-origin redirects, and the host check above keeps it on Vercel Blob).
    token = get_settings().blob_read_write_token
    headers = {"authorization": f"Bearer {token}"} if token else {}
    with httpx.stream("GET", url, headers=headers, timeout=60, follow_redirects=True) as r:
        if r.status_code != 200:
            raise NovaError("UPLOAD_INVALID", f"Could not download the uploaded file (HTTP {r.status_code}).")
        with dest.open("wb") as f:
            for chunk in r.iter_bytes(1 << 16):
                size += len(chunk)
                if size > max_bytes:
                    raise NovaError("UPLOAD_TOO_LARGE", f"File is larger than {max_bytes // 2**20} MB.")
                f.write(chunk)


def _xlsx_to_csv(src: Path, dest: Path) -> None:
    from openpyxl import load_workbook

    wb = load_workbook(src, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    with dest.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for row in ws.iter_rows(values_only=True):
            if row is None or all(v is None for v in row):
                continue
            w.writerow(["" if v is None else (v.isoformat() if hasattr(v, "isoformat") else v) for v in row])
    wb.close()


def _to_parquet(con: duckdb.DuckDBPyConnection, src: Path, fmt: str, out: Path) -> None:
    out_s = out.as_posix()
    if fmt == "parquet":
        reader = "read_parquet(?)"
    else:
        reader = "read_csv_auto(?, header=true)"
    try:
        con.execute(f"CREATE OR REPLACE TABLE _t AS SELECT * FROM {reader}", [src.as_posix()])
    except duckdb.Error:
        if fmt == "parquet":
            raise
        # type sniffing failed on a later row: scan the whole file
        con.execute("CREATE OR REPLACE TABLE _t AS SELECT * FROM read_csv_auto(?, header=true, sample_size=-1)",
                    [src.as_posix()])
    cols = [r[0] for r in con.execute("DESCRIBE _t").fetchall()]
    used: set[str] = set()
    select = ", ".join(f'"{c.replace(chr(34), chr(34) * 2)}" AS "{sanitize(c, used)}"' for c in cols)
    con.execute(f"COPY (SELECT {select} FROM _t) TO '{out_s}' (FORMAT parquet)")
    con.execute("DROP TABLE _t")


def load_upload(files: list[dict]) -> tuple[str, list[dict]]:
    """files: [{blob_url, filename, size}] → (content_sha, [{table_name, path, file_format, blob_url}])."""
    s = get_settings()
    if not files:
        raise NovaError("UPLOAD_INVALID", "No files were provided.")
    if len(files) > MAX_FILES:
        raise NovaError("UPLOAD_INVALID", f"At most {MAX_FILES} files per dataset.")
    max_bytes = s.max_upload_mb * 1024 * 1024
    key = hashlib.sha256("|".join(f["blob_url"] for f in files).encode()).hexdigest()[:24]
    root = s.cache_root / key
    root.mkdir(parents=True, exist_ok=True)
    used: set[str] = set()
    tables = []
    con = duckdb.connect()
    try:
        for f in files:
            name = f.get("filename") or Path(f["blob_url"]).name
            ext = Path(name.split("?")[0]).suffix.lower()
            if ext not in ALLOWED_EXT:
                raise NovaError("UPLOAD_INVALID", f"{name}: only CSV, XLSX or Parquet files are supported.")
            fmt = ALLOWED_EXT[ext]
            table = sanitize(Path(name).stem, used)
            out = root / f"{table}.parquet"
            if not out.exists():
                raw = root / f"_raw_{table}{ext}"
                _download(f["blob_url"], raw, max_bytes)
                src = raw
                if fmt == "xlsx":
                    src = root / f"_raw_{table}.csv"
                    _xlsx_to_csv(raw, src)
                try:
                    _to_parquet(con, src, "parquet" if fmt == "parquet" else "csv", out)
                except duckdb.Error as e:
                    raise NovaError("UPLOAD_INVALID", f"{name}: could not parse the file ({str(e)[:200]}).") from e
                finally:
                    for p in root.glob(f"_raw_{table}*"):
                        p.unlink(missing_ok=True)
            tables.append({"table_name": table, "path": str(out), "file_format": fmt, "blob_url": f["blob_url"]})
    finally:
        con.close()
    return key, tables


def table_paths(ds: dict) -> list[dict]:
    """Resolve local Parquet paths for a dataset (re-downloads uploads if this instance has no cache)."""
    if ds["source"] == "demo":
        return demo_tables()
    root = get_settings().cache_root / (ds.get("content_sha") or "")
    out, missing = [], []
    for t in ds["tables"]:
        p = root / f"{t['table_name']}.parquet"
        if p.exists():
            out.append({**t, "path": str(p)})
        else:
            missing.append(t)
    if missing:
        files = [{"blob_url": t["blob_url"], "filename": f"{t['table_name']}.{t.get('file_format', 'csv')}"}
                 for t in ds["tables"]]
        _, tables = load_upload(files)
        return tables
    return out
