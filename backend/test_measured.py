import sqlite3
import tempfile
import unittest
from pathlib import Path
from measured_alerts import ack, alerts


class MeasuredAlerts(unittest.TestCase):
    def test_queue(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"test.db"
            db = sqlite3.connect(path)
            db.executescript("""
            CREATE TABLE samples(id INTEGER,source_id TEXT,collected_at TEXT);
            INSERT INTO samples VALUES(1,'A','2022-01-01');
            CREATE TABLE measurements(sample_id INTEGER,parameter TEXT,value REAL,unit TEXT,
                 unit_status TEXT,PRIMARY KEY(sample_id,parameter));
            INSERT INTO measurements VALUES(1,'NO3',46,'mg/L','assumed'),
            (1,'TDS',501,'mg/L','assumed'),(1,'EC',800,'uS/cm','assumed'),
            (1,'chloride',NULL,'mg/L','assumed'),(1,'fluoride',2,'mg/L','assumed');
            CREATE TABLE alerts(reading_id INTEGER,rule TEXT,acknowledged_at TEXT);
            INSERT INTO alerts VALUES(1,'fluoride-v3',NULL);
            """)
            db.close()
            self.assertEqual(len(alerts(path=path)),3)
            self.assertEqual(ack(1,"NO3",path),1)
            self.assertEqual(ack(1,"NO3",path),0)
            self.assertEqual(ack(1,"fluoride",path),1)
            self.assertEqual([r["parameter"] for r in alerts(None,True,path)],["TDS"])
            self.assertEqual(len(alerts(path=path)),3)
