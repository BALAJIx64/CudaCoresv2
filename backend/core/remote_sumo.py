"""Run the existing SUMO controller on an operator-configured SSH host via stdio."""
import contextlib
import json
import os
import queue
import re
import subprocess
import sys
import threading

from backend.core.sumo_adapter import SumoAdapter

METHODS = {"start", "get_state", "step", "apply_command", "drain_command_feedback", "geometry", "telemetry", "probe", "close"}


class RemoteSumo:
    def __init__(self):
        alias = os.environ.get("BRAIN_SSH_HOST", "")
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", alias):
            raise OSError("Set BRAIN_SSH_HOST to an authorized SSH config alias")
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


if __name__ == "__main__":
    serve()
