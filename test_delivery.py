import sqlite3
import tempfile
import unittest
from pathlib import Path

from station import mark_acked, next_sample, open_edge, open_receiver, store_reading


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.edge_path = Path(tmp.name) / "edge.db"
        self.server_path = Path(tmp.name) / "server.db"
        self.edge, self.stream = open_edge(self.edge_path)
        self.server = open_receiver(self.server_path)

    def tearDown(self):
        self.edge.close()
        self.server.close()

    def capture(self, count):
        with self.edge:
            self.edge.executemany("INSERT INTO samples(ts,temp_c,rh_pct) VALUES(?,?,?)",
                                  [(f"demo-{i}", 27.0, 65.0) for i in range(count)])

    def test_outage_and_recovery(self):
        self.capture(30)
        self.assertEqual(self.edge.execute("SELECT count(*) FROM samples WHERE acked=0").fetchone()[0], 30)
        for i in range(1, 31):
            message = next_sample(self.edge, self.stream)
            self.assertEqual(message["id"], i)
            mark_acked(self.edge, self.stream, store_reading(self.server, message))
        self.assertIsNone(next_sample(self.edge, self.stream))
        self.assertEqual(self.server.execute("SELECT count(*) FROM readings").fetchone()[0], 30)

    def test_ack_loss_and_receiver_restart(self):
        self.capture(1)
        msg = next_sample(self.edge, self.stream)
        store_reading(self.server, msg)
        self.server.close()
        self.server = open_receiver(self.server_path)
        self.assertEqual(msg, next_sample(self.edge, self.stream))
        ack = store_reading(self.server, msg)
        mark_acked(self.edge, self.stream, ack)
        mark_acked(self.edge, self.stream, ack)
        self.assertIsNone(next_sample(self.edge, self.stream))
        self.assertEqual(self.server.execute("SELECT count(*) FROM readings").fetchone()[0], 1)

    def test_edge_restart(self):
        self.capture(1)
        before = next_sample(self.edge, self.stream)
        self.edge.close()
        self.edge, stream = open_edge(self.edge_path)
        self.assertEqual(next_sample(self.edge, stream), before)

    def test_wrong_stream_and_conflict(self):
        self.capture(1)
        msg = next_sample(self.edge, self.stream)
        ack = store_reading(self.server, msg)
        mark_acked(self.edge, self.stream, dict(ack, stream="0"*32))
        self.assertEqual(next_sample(self.edge, self.stream), msg)
        with self.assertRaises(ValueError):
            store_reading(self.server, dict(msg, temp_c=42))

    def test_upgrade_old_database(self):
        path = self.edge_path.parent / "old.db"
        with sqlite3.connect(path) as old:
            old.execute("CREATE TABLE samples(id INTEGER PRIMARY KEY,ts TEXT,temp_c REAL,rh_pct REAL,sent INTEGER DEFAULT 0)")
            old.execute("INSERT INTO samples VALUES(1,'before',27,60,1)")
        old.close()
        upgraded, stream = open_edge(path)
        try:
            self.assertEqual(next_sample(upgraded, stream)["ts"], "before")
        finally:
            upgraded.close()


if __name__ == "__main__":
    unittest.main()
