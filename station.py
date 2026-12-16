#!/usr/bin/env python3
import argparse
import json
import math
import sqlite3
import subprocess
import sys
import time
import uuid

from sampler import sample

DATA = "lab/pi01/v2/data"
ACK = "lab/pi01/v2/ack"


def open_edge(path):
    db = sqlite3.connect(path, timeout=10)
    # Serialize first boot and migration across all three systemd services.
    with db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS samples (
            id INTEGER PRIMARY KEY, ts TEXT NOT NULL,
            temp_c REAL NOT NULL, rh_pct REAL NOT NULL, sent INTEGER NOT NULL DEFAULT 0)""")
        if "acked" not in {col[1] for col in db.execute("PRAGMA table_info(samples)")}:
            db.execute("ALTER TABLE samples ADD COLUMN acked INTEGER NOT NULL DEFAULT 0")
        db.execute("CREATE INDEX IF NOT EXISTS awaiting_ack ON samples(id) WHERE acked=0")
        db.execute("CREATE TABLE IF NOT EXISTS identity(stream TEXT PRIMARY KEY)")
        row = db.execute("SELECT stream FROM identity").fetchone()
        stream = row[0] if row else uuid.uuid4().hex
        if not row:
            db.execute("INSERT INTO identity VALUES(?)", (stream,))
    return db, stream


def open_receiver(path):
    db = sqlite3.connect(path, timeout=10)
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS readings(
            stream TEXT NOT NULL, id INTEGER NOT NULL, ts TEXT NOT NULL,
            temp_c REAL NOT NULL, rh_pct REAL NOT NULL,
            PRIMARY KEY(stream,id))""")
    return db


def next_sample(db, stream):
    row = db.execute("""SELECT id,ts,temp_c,rh_pct FROM samples
                        WHERE acked=0 ORDER BY id LIMIT 1""").fetchone()
    if row:
        return dict(stream=stream, id=row[0], ts=row[1], temp_c=row[2], rh_pct=row[3])


def key(msg):
    if not isinstance(msg, dict):
        raise ValueError("expected JSON object")
    stream, seq = msg["stream"], msg["id"]
    if not isinstance(stream, str) or uuid.UUID(hex=stream).hex != stream:
        raise ValueError("invalid stream")
    if type(seq) is not int or not 0 < seq < 2**63:
        raise ValueError("invalid id")
    return stream, seq


def store_reading(db, msg):
    stream, seq = key(msg)
    values = (msg["ts"], msg["temp_c"], msg["rh_pct"])
    if not isinstance(values[0], str) or not all(
        type(v) in (float, int) and math.isfinite(v) for v in values[1:]
    ):
        raise ValueError("invalid sensor values")
    with db:
        db.execute("""INSERT INTO readings VALUES(?,?,?,?,?)
                      ON CONFLICT(stream,id) DO NOTHING""", (stream, seq, *values))
        saved = db.execute("""SELECT ts,temp_c,rh_pct FROM readings
                              WHERE stream=? AND id=?""", (stream, seq)).fetchone()
        if saved != values:
            raise ValueError("same ID with different readings")
    return {"stream": stream, "id": seq}


def mark_acked(db, stream, msg):
    source, seq = key(msg)
    if source == stream:
        with db:
            db.execute("UPDATE samples SET acked=1,sent=1 WHERE id=? AND acked=0", (seq,))


def publish(host, topic, msg):
    subprocess.run(["mosquitto_pub", "-V", "mqttv311", "-h", host, "-q", "1",
                    "-t", topic, "-m", json.dumps(msg)], check=True, timeout=8)


def forward(db, stream, host):
    last_id = None
    retry_at = 0
    while True:
        msg = next_sample(db, stream)
        if msg and (last_id != msg["id"] or time.monotonic() >= retry_at):
            try:
                publish(host, DATA, msg)
            except subprocess.SubprocessError as exc:
                print(f"MQTT retry: {exc}", file=sys.stderr, flush=True)
            last_id = msg["id"]
            retry_at = time.monotonic() + 3
        time.sleep(0.2)


def listen(host, topic, handle):
    # A non-retained application ACK can be lost. The pending sample will
    # be resent until the receiver confirms the committed row again.
    while True:
        with subprocess.Popen(["mosquitto_sub", "-V", "mqttv311", "-h", host,
                               "-q", "1", "-R", "-t", topic],
                              stdout=subprocess.PIPE, text=True) as sub:
            try:
                for line in sub.stdout:
                    try:
                        handle(json.loads(line))
                    except (KeyError, TypeError, ValueError, OverflowError) as exc:
                        print(f"Invalid message: {exc}", file=sys.stderr, flush=True)
                    except subprocess.SubprocessError as exc:
                        print(f"ACK publish failed: {exc}", file=sys.stderr, flush=True)
            finally:
                sub.terminate()
        time.sleep(2)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["sample", "forward", "ack", "receive"])
    parser.add_argument("--db", default="station.db")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--period", type=int, default=10)
    parser.add_argument("--address", choices=["0x44", "0x45"], default="0x44")
    args = parser.parse_args()
    if args.period < 1:
        parser.error("--period must be positive")
    if args.mode == "receive":
        db = open_receiver(args.db)

        def receive(msg):
            ack = store_reading(db, msg)
            publish(args.host, ACK, ack)

        listen(args.host, DATA, receive)
    else:
        db, stream = open_edge(args.db)
        if args.mode == "sample":
            sample(db, args)
        elif args.mode == "forward":
            forward(db, stream, args.host)
        else:
            listen(args.host, ACK, lambda msg: mark_acked(db, stream, msg))


if __name__ == "__main__":
    main()
