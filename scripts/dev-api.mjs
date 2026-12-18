// Starts the FastAPI backend on :8000 using the local .venv (Windows or POSIX).
import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";

const win = process.platform === "win32";
const venvPy = path.join(".venv", win ? "Scripts" : "bin", win ? "python.exe" : "python");
const py = existsSync(venvPy) ? venvPy : "python";
const args = ["-m", "uvicorn", "backend.main:app", "--port", "8000", "--reload", "--reload-dir", "backend"];
const child = spawn(py, args, { stdio: "inherit", shell: false });
child.on("exit", (code) => process.exit(code ?? 0));
