"""Start both services in default governed mode. Run with the installed Python environment."""
import os
import platform
import signal
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
env = os.environ.copy()
env["TIDEFORGE_INTERNAL_ML_MODEL"] = "off"
env["TIDEFORGE_INTERNAL_ML_V64"] = "false"
# Match the frozen reference reduction order on x86 and ARM.
if platform.machine().lower() in {"x86_64", "amd64"}:
    env.setdefault("NPY_DISABLE_CPU_FEATURES", "X86_V3,X86_V4")
env.setdefault("TIDEFORGE_LEDGER_PATH", str(ROOT / ".local/decision-ledger.sqlite3"))
env.setdefault("TIDEFORGE_INTELLIGENCE_API_URL", "http://127.0.0.1:8000")
children = []

def stop(*_args):
    for child in children:
        if child.poll() is None:
            child.terminate()

signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGTERM, stop)
print("DEFAULT GOVERNED MODE — http://localhost:3000 — explicit TF-RC01 reference action", flush=True)
try:
    children.append(subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"], cwd=ROOT / "services/intelligence", env=env))
    children.append(subprocess.Popen(["node", str(ROOT / "node_modules/next/dist/bin/next"), "dev", "apps/web", "--hostname", "127.0.0.1"], cwd=ROOT, env=env))
    while all(child.poll() is None for child in children):
        time.sleep(0.5)
finally:
    stop()
    for child in children:
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
