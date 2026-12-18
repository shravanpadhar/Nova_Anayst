// Starts the FastAPI backend on :8000 using the local .venv (Windows or POSIX) and restarts it when backend files
// change. We do our own reload instead of `uvicorn --reload`: on Windows uvicorn's reloader stops its worker with a
// console Ctrl+C event, which also kills `concurrently`, npm and the Next.js dev server sharing the console.
import { spawn } from "node:child_process";
import { existsSync, watch } from "node:fs";
import path from "node:path";

const win = process.platform === "win32";
const venvPy = path.join(".venv", win ? "Scripts" : "bin", win ? "python.exe" : "python");
const py = existsSync(venvPy) ? venvPy : "python";
const args = ["-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000"];

let child = null;
let restarting = false;
let timer = null;

function start() {
  child = spawn(py, args, { stdio: "inherit", shell: false });
  child.on("exit", (code) => {
    if (restarting) {
      restarting = false;
      start();
    } else if (code !== 0 && code !== null) {
      console.error(`[dev-api] backend exited with code ${code}; waiting for a file change to restart`);
    }
  });
}

function restart(file) {
  clearTimeout(timer);
  timer = setTimeout(() => {
    console.log(`[dev-api] ${file} changed, restarting backend`);
    if (child && child.exitCode === null) {
      restarting = true;
      child.kill(); // TerminateProcess on Windows: no console Ctrl+C event
    } else {
      start();
    }
  }, 300);
}

watch("backend", { recursive: true }, (_event, file) => {
  if (file && /\.(py|md|sql)$/.test(file) && !file.includes("__pycache__")) restart(file);
});

const stop = () => {
  if (child && child.exitCode === null) child.kill();
  process.exit(0);
};
process.on("SIGINT", stop);
process.on("SIGTERM", stop);
start();
