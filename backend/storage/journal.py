"""Append-only event cursors and historic telemetry summaries, partitioned by run."""
import json
import sqlite3
from contextlib import contextmanager
from fastapi.encoders import jsonable_encoder


class Journal:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, config TEXT, engine TEXT, status TEXT);
            CREATE TABLE IF NOT EXISTS events (cursor INTEGER PRIMARY KEY, run TEXT, kind TEXT, body TEXT);
            CREATE INDEX IF NOT EXISTS event_run ON events(run, cursor);
            CREATE TABLE IF NOT EXISTS samples (run TEXT, sequence INTEGER, body TEXT, PRIMARY KEY(run, sequence));
            CREATE TABLE IF NOT EXISTS comparisons (id INTEGER PRIMARY KEY, body TEXT);
        """)

    @contextmanager
    def transaction(self):
        with self.db:
            yield

    def start(self, config, caps):
        self.db.execute("INSERT INTO runs VALUES (?,?,?,?)",
                        (config.run_id,config.model_dump_json(),caps.model_dump_json(),"initialized"))

    def status(self, run, value):
        self.db.execute("UPDATE runs SET status=? WHERE id=?", (value,run))

    def exists(self, run):
        return bool(self.db.execute("SELECT 1 FROM runs WHERE id=?", (run,)).fetchone())

    def runs(self):
        rows = self.db.execute("SELECT id, engine, status FROM runs ORDER BY rowid DESC LIMIT 100")
        return [dict(run_id=r["id"],engine=json.loads(r["engine"]),status=r["status"]) for r in rows]

    def event(self, event):
        self.db.execute("INSERT INTO events(run,kind,body) VALUES (?,?,?)",
                        (event.run_id,event.event_type,event.model_dump_json()))

    def events(self, run, after, limit=64):
        rows = self.db.execute("SELECT cursor,body FROM events WHERE run=? AND cursor>? ORDER BY cursor LIMIT ?",
                               (run,after,limit))
        return [dict(cursor=r["cursor"], **json.loads(r["body"])) for r in rows]

    def sample(self, run, seq, data):
        self.db.execute("INSERT OR REPLACE INTO samples VALUES (?,?,?)",(run,seq,json.dumps(jsonable_encoder(data))))

    def samples(self, run, limit):
        rows = self.db.execute("SELECT body FROM samples WHERE run=? ORDER BY sequence DESC LIMIT ?",(run,limit))
        return list(reversed([json.loads(r[0]) for r in rows]))

    def comparisons(self):
        return [json.loads(r[0]) for r in self.db.execute("SELECT body FROM comparisons ORDER BY id DESC LIMIT 25")]

    def close(self):
        self.db.close()
