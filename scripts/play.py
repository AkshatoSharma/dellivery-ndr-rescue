"""Try the app by hand with a fake TMS, so no order is made in the real sandbox: python -m scripts.play

Uses the LLM from .env, a new empty database and port 8010. Stop it with Ctrl+C.
"""
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer

import httpx

from scripts import fake_tms_server


def start_private_app(port: int, **settings) -> subprocess.Popen:
    server = ThreadingHTTPServer(("127.0.0.1", 0), fake_tms_server.Handler)
    fake_tms_server.fake.limit = 30
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = {**os.environ, "TMS_BASE_URL": f"http://127.0.0.1:{server.server_port}", "TMS_API_KEY": "local-check", "EVAL_HOOKS": "1",
           "DEMO_LOGIN": "1", "COOKIE_SECURE": "0", "AUTO_CONTACT": "0", "RENDER": "false",
           "DB_PATH": os.path.join(tempfile.mkdtemp(), "play.db"), **settings}
    app = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(port), "--log-level", "error"],
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if app.poll() is not None:
            break
        try:
            httpx.get(f"http://127.0.0.1:{port}/health", timeout=2)
            return app
        except httpx.TransportError:
            time.sleep(0.5)
    app.kill()
    raise SystemExit(f"The app did not start. Is something else using port {port}?")


if __name__ == "__main__":
    running = start_private_app(8010)
    print("Open http://127.0.0.1:8010   (fake TMS, nothing real is touched). Ctrl+C to stop.", flush=True)
    try:
        running.wait()
    except KeyboardInterrupt:
        running.terminate()
