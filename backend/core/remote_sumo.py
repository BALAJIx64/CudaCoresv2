"""Run the existing SUMO controller on an authorized remote host via SSH stdio or HTTP."""
import argparse
import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import queue
import re
import subprocess
import sys
import threading
import urllib.error
import urllib.request

from backend.core.sumo_adapter import SumoAdapter

METHODS = {"start", "get_state", "step", "apply_command", "drain_command_feedback", "geometry", "telemetry", "probe", "close"}


class RemoteSumo:
    def __init__(self):
        url = os.environ.get("BRAIN_SUMO_URL", "").strip()
        if url:
            if not re.fullmatch(r"https?://[a-zA-Z0-9._:-]+(?:/[a-zA-Z0-9._/-]*)?", url):
                raise OSError("Set BRAIN_SUMO_URL to a valid http(s)://host:port URL")
            self.url = url.rstrip("/")
            self.process = None
            return
        self.url = None
        alias = os.environ.get("BRAIN_SSH_HOST", "")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", alias):
            raise OSError("Set BRAIN_SSH_HOST to an authorized SSH config alias or BRAIN_SUMO_URL to an HTTP SUMO worker")
        self.process = subprocess.Popen(
            ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=4",
             alias, "python3 -m backend.core.remote_sumo"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf-8")
        self.responses = queue.Queue()
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self):
        try:
            for line in self.process.stdout:
                self.responses.put(line)
        finally:
            self.responses.put(None)

    def _call(self, method, *args):
        if self.url:
            payload = json.dumps([method, args], allow_nan=False).encode("utf-8")
            req = urllib.request.Request(
                f"{self.url}/rpc",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=12) as resp:
                    reply = json.loads(resp.read().decode("utf-8"))
            except (urllib.error.URLError, OSError, ValueError) as exc:
                raise OSError(f"Remote HTTP SUMO worker unavailable at {self.url}: {exc}") from exc
            if "error" in reply:
                raise OSError(reply["error"])
            return reply["value"]
        try:
            self.process.stdin.write(json.dumps([method, args]) + "\n")
            self.process.stdin.flush()
            line = self.responses.get(timeout=12)
            if not line:
                raise OSError("SSH SUMO worker disconnected")
            reply = json.loads(line)
        except (OSError, queue.Empty, ValueError) as exc:
            self.close()
            raise OSError("SUMO worker unavailable; verify SSH access and worker installation") from exc
        if "error" in reply:
            raise OSError(reply["error"])
        return reply["value"]

    def __getattr__(self, name):
        if name in METHODS:
            return lambda *args: self._call(name, *args)
        raise AttributeError(name)

    def close(self):
        if self.url:
            try:
                self._call("close")
            except OSError:
                pass
            return
        if self.process is None:
            return
        self.process.stdin.close()
        try:
            self.process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()


def serve():
    controller = SumoAdapter()
    output = sys.stdout
    with contextlib.redirect_stdout(sys.stderr):
        try:
            for line in sys.stdin:
                try:
                    method, args = json.loads(line)
                    if method not in METHODS:
                        raise ValueError("Unsupported controller method")
                    reply = {"value": getattr(controller, method)(*args)}
                except Exception as exc:
                    reply = {"error": str(exc)}
                print(json.dumps(reply, allow_nan=False), file=output, flush=True)
        finally:
            controller.close()


def serve_http(host: str, port: int):
    controller = SumoAdapter()
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path != "/rpc":
                self.send_error(404)
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            try:
                method, args = json.loads(body.decode("utf-8"))
                if method not in METHODS:
                    raise ValueError("Unsupported controller method")
                with lock:
                    reply = {"value": getattr(controller, method)(*args)}
            except Exception as exc:
                reply = {"error": str(exc)}
            encoded = json.dumps(reply, allow_nan=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Remote SUMO HTTP worker listening on http://{host}:{port}", file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    finally:
        controller.close()
        server.server_close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Remote SUMO worker (stdio or HTTP)")
    parser.add_argument("--http", metavar="HOST:PORT", help="Listen for JSON-RPC over HTTP instead of stdio")
    parsed = parser.parse_args()
    if parsed.http:
        host, _, port_str = parsed.http.rpartition(":")
        serve_http(host or "127.0.0.1", int(port_str))
    else:
        serve()
