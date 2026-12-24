"""A local stand-in for the TMS, for working offline: python -m scripts.fake_tms_server  (port 8099)

Then start the app with TMS_BASE_URL=http://127.0.0.1:8099 and any TMS_API_KEY.
"""
import json
import random
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

from backend.services.planning import ist_now
from tests.fake_tms import FakeTMS

fake = FakeTMS(time.monotonic, ndrs=0)
fake.limit = 100_000
fake.today = ist_now().date()
fake.pick_fault = lambda: random.choices([None, "500", "lost500"], [90, 7, 3])[0]


def like_the_real_one(content: bytes) -> bytes:
    """The test fake keeps the timeline as plain names. The real TMS sends objects, starting with the failure."""
    data = json.loads(content or b"null")
    if isinstance(data, dict) and isinstance(data.get("timeline"), list):
        names = {"reattempt": "REATTEMPT_SCHEDULED"}
        data["timeline"] = [{"event": "NDR_RAISED"}] + [{"event": names.get(x, x.upper())} for x in data["timeline"]]
        return json.dumps(data).encode()
    return content


class Handler(BaseHTTPRequestHandler):
    def _answer(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        r = fake.handler(httpx.Request(self.command, "http://tms" + self.path, headers=dict(self.headers), content=body))
        content = like_the_real_one(r.content) if r.status_code == 200 else r.content
        self.send_response(r.status_code)
        for name, value in (("Content-Length", str(len(content))), ("Retry-After", r.headers.get("Retry-After", "1"))):
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(content)

    do_GET = do_POST = _answer

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    print("Fake TMS on http://127.0.0.1:8099")
    ThreadingHTTPServer(("127.0.0.1", 8099), Handler).serve_forever()
