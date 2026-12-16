"""Compare a bounded window of Pi data with committed receiver rows."""
import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("edge", type=Path)
parser.add_argument("receiver", type=Path)
parser.add_argument("first_id", type=int)
parser.add_argument("last_id", type=int)
args = parser.parse_args()
if not args.edge.is_file() or not args.receiver.is_file():
    parser.error("Cần hai file SQLite đã tồn tại")
if args.last_id < args.first_id:
    parser.error("ID kết thúc phải >= ID bắt đầu")
with sqlite3.connect(args.edge.resolve().as_uri() + "?mode=ro", uri=True) as db:
    stream = db.execute("SELECT stream FROM identity").fetchone()[0]
    expected = db.execute("""SELECT id,ts,temp_c,rh_pct FROM samples
                             WHERE id BETWEEN ? AND ? ORDER BY id""",
                          (args.first_id, args.last_id)).fetchall()
if not expected:
    parser.error("Khoảng ID không chứa mẫu")
with sqlite3.connect(args.receiver.resolve().as_uri() + "?mode=ro", uri=True) as db:
    received = db.execute("""SELECT id,ts,temp_c,rh_pct FROM readings
                             WHERE stream=? AND id BETWEEN ? AND ?""",
                          (stream, args.first_id, args.last_id)).fetchall()
wanted = {r[0]: r[1:] for r in expected}
actual = {r[0]: r[1:] for r in received}
times = [datetime.fromisoformat(r[1]) for r in expected]
gaps = [(b-a).total_seconds() for a,b in zip(times, times[1:])]
missing = sorted(wanted.keys() - actual.keys())
extra = sorted(actual.keys() - wanted.keys())
wrong = sorted(i for i in actual.keys() & wanted.keys() if actual[i] != wanted[i])
print(f"Mẫu trên Pi: {len(wanted)}; mẫu duy nhất trên máy nhận: {len(actual)}")
print(f"ID thiếu: {missing}; ID dư: {extra}; ID sai nội dung: {wrong}")
print("Khoảng cách lớn nhất giữa hai mẫu (giây):", max(gaps) if gaps else "chỉ có 1 mẫu")
raise SystemExit(int(bool(missing or extra or wrong)))
