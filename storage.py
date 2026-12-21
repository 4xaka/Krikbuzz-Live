import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

import cricket
from intelligence import line, highlights


def now():
    return int(time.time() * 1000)


class Problem(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None, timeout=1)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
          PRAGMA journal_mode=WAL;
          PRAGMA foreign_keys=ON;
          CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
            salt BLOB, digest BLOB, role TEXT CHECK(role IN ('admin','fan')));
          CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user INTEGER REFERENCES users, expires INTEGER);
          CREATE TABLE IF NOT EXISTS current(id INTEGER PRIMARY KEY CHECK (id=1), state TEXT);
          CREATE TABLE IF NOT EXISTS balls(seq INTEGER PRIMARY KEY, game INTEGER, innings INTEGER, payload TEXT);
          CREATE INDEX IF NOT EXISTS innings_log ON balls(game,innings,seq);
          CREATE TABLE IF NOT EXISTS predictions(
            user INTEGER REFERENCES users, game INTEGER, innings INTEGER, over INTEGER, bucket TEXT,
            points INTEGER, PRIMARY KEY (user,game,innings,over));
          CREATE INDEX IF NOT EXISTS scoring ON predictions(game,innings,over);
          CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY, user INTEGER REFERENCES users, text TEXT, ts INTEGER);
          CREATE INDEX IF NOT EXISTS recent ON chat(user,ts);
          CREATE TABLE IF NOT EXISTS summaries(game INTEGER,innings INTEGER,payload TEXT, PRIMARY KEY(game,innings));
        """)
        self.db.execute("INSERT OR IGNORE INTO current VALUES(1,?)", (json.dumps(cricket.start()),))

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def state(self):
        return json.loads(self.db.execute("SELECT state FROM current").fetchone()[0])

    def balls(self, since, until=None, limit=-1):
        rows = self.db.execute("SELECT payload FROM balls WHERE seq>? AND seq<=? ORDER BY seq LIMIT ?",
                               (since, until if until is not None else 2**63-1, limit))
        return [json.loads(row[0]) for row in rows]

    def board(self):
        return [dict(r) for r in self.db.execute("""
          SELECT u.id,u.name,sum(p.points) as points,count(p.points) as played,
                 sum(p.points=10) as correct FROM users u JOIN predictions p ON u.id=p.user
          WHERE p.points IS NOT NULL GROUP BY u.id ORDER BY points DESC, correct DESC,u.id LIMIT 100""")]

    def predict(self, uid, data):
        with self.transaction():
            w = cricket.window(self.state())
            if w is None or any(data[k] != w[k] for k in ("innings", "over")) or data.get("game",w["game"]) != w["game"]:
                raise Problem(409, "That over is locked. Pick the next available over.")
            try:
                self.db.execute("INSERT INTO predictions VALUES(?,?,?,?,?,NULL)",
                                (uid, w["game"], w["innings"], w["over"], data["bucket"]))
            except sqlite3.IntegrityError:
                raise Problem(409, "You already picked a bucket for that over.")
        return dict(w, bucket=data["bucket"])

    def picks(self, uid):
        return [dict(r) for r in self.db.execute("""SELECT game,innings,over,bucket,points FROM predictions
            WHERE user=? ORDER BY game DESC,innings DESC,over DESC LIMIT 5""", (uid,))]

    def tick(self, event=None):
        with self.transaction():
            s, b = cricket.deliver(self.state(), event)
            b.update(commentary=line(b), ts=now(), source="rules")
            self.db.execute("INSERT INTO balls VALUES(?,?,?,?)", (b["seq"], b["game"], b["innings"], json.dumps(b)))
            self.db.execute("UPDATE current SET state=?", (json.dumps(s),))
            if b["complete"] or b["ended"]:
                # Score the last partial over when the innings closes. Future unplayed picks stay void.
                for pick in cricket.BUCKETS:
                    self.db.execute("""UPDATE predictions SET points=? WHERE game=? AND innings=?
                        AND over=? AND bucket=? AND points IS NULL""",
                        (cricket.award(pick, b["overRuns"]), b["game"], b["innings"], b["over"], pick))
            if b["ended"]:
                rows = self.db.execute("SELECT payload FROM balls WHERE game=? AND innings=? ORDER BY seq",
                                       (b["game"], b["innings"]))
                summary = dict(game=b["game"], innings=b["innings"], team=s["batting"],
                               score=f"{s['runs']}/{s['wickets']}", overs=s["overs"], result=s["result"],
                               highlights=highlights([json.loads(r[0]) for r in rows]), source="rules")
                self.save_summary(summary)
        return b, s

    def save_summary(self, summary):
        self.db.execute("INSERT OR REPLACE INTO summaries VALUES(?,?,?)",
                        (summary["game"], summary["innings"], json.dumps(summary)))

    def summaries(self):
        return [json.loads(r[0]) for r in self.db.execute(
            "SELECT payload FROM summaries ORDER BY game DESC,innings DESC LIMIT 4")]

    def messages(self):
        return [dict(r) for r in self.db.execute("""SELECT c.id,u.name,c.text,c.ts,u.id AS user FROM chat c
            JOIN users u ON c.user=u.id ORDER BY c.id DESC LIMIT 50""")][::-1]

    def check_rate(self, uid):
        n = self.db.execute("SELECT count(*) FROM chat WHERE user=? AND ts>?", (uid, now()-10000)).fetchone()[0]
        if n >= 5:
            raise Problem(429, "Five messages per 10 seconds. Try again shortly.")

    def chat(self, user, text):
        with self.transaction():
            self.check_rate(user["id"])
            ts = now()
            mid = self.db.execute("INSERT INTO chat(user,text,ts) VALUES(?,?,?)", (user["id"],text,ts)).lastrowid
        return dict(id=mid, user=user["id"], name=user["name"], text=text, ts=ts)
