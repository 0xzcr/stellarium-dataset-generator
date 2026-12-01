"""
Runs the whole notebook, top to bottom, against a fake Stellarium Remote Control API,
then checks the CSVs it wrote. No Stellarium install needed.
"""

import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pandas as pd
import pytest

NOTEBOOK = Path(__file__).parent.parent / "stellarium_pipeline.ipynb"
KNOWN = {"Mars": "Planet", "Moon": "Moon"}


class FakeStellarium(BaseHTTPRequestHandler):
    """The four endpoints the notebook uses, answering like Stellarium's RemoteControl plugin."""

    calls = 0

    def reply(self, status, body):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/api/main/status":
            self.reply(200, {"time": {"jday": 2461000.5}})
        elif url.path == "/api/objects/find":
            text = query["str"][0].lower()
            self.reply(200, [name for name in KNOWN if name.lower().startswith(text)])
        elif url.path == "/api/objects/info":
            name = query["name"][0]
            FakeStellarium.calls += 1
            angle = FakeStellarium.calls * 0.25          # the object moves a little each call
            self.reply(200, {"name": name, "type": KNOWN[name], "altitude": 30 + angle, "azimuth": 120 + angle,
                             "ra": 210.5, "dec": -12.25, "above-horizon": True, "vmag": 0.9})
        else:
            self.reply(404, {})

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.reply(200 if self.path == "/api/location/setlocationfields" else 404, {})

    def log_message(self, *args):
        pass   # keep test output quiet


@pytest.fixture
def stellarium():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeStellarium)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()


def test_notebook_logs_every_object_until_the_end_time(stellarium, tmp_path):
    end = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=4)
    overrides = {
        "host": "127.0.0.1",
        "port": stellarium,
        "objects": ["Mars", "Moon", "Planet Nine"],     # the last one must be skipped, not crash
        "interval_seconds": 1,
        "end_time": end.strftime("%Y-%m-%d %H:%M:%S"),
        "output_dir": str(tmp_path / "data"),
    }
    environment = {**os.environ, "STELLARIUM_CONFIG": json.dumps(overrides)}
    result = subprocess.run(
        [sys.executable, "-m", "nbconvert", "--to", "notebook", "--execute",
         "--ExecutePreprocessor.timeout=120", "--output-dir", str(tmp_path), str(NOTEBOOK)],
        env=environment, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr[-2000:]

    executed = (tmp_path / NOTEBOOK.name).read_text()
    assert "not found in Stellarium. Skipping." in executed

    files = sorted((tmp_path / "data").glob("*.csv"))
    names = [path.name for path in files]
    assert any(name.startswith("Mars_") for name in names)
    assert any(name.startswith("Moon_") for name in names)

    mars = pd.read_csv(next(path for path in files if path.name.startswith("Mars_")))
    assert len(mars) >= 2
    assert set(mars["collection_status"]) == {"ok"}
    assert mars.filter(like="altitude").iloc[:, 0].is_monotonic_increasing   # each row is a fresh reading
