"""Automated tests.  Run:  python -m unittest discover tests -v"""
import sqlite3
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from app import create_app  # noqa: E402
from automation import run_checks  # noqa: E402


class SatTrackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(Path(self.tmp.name) / "test.db", demo=False)
        self.c = self.app.test_client()
        self.login("admin", "admin123")
        self.post("/api/components", part_number="x-1", name="Sensor", subsystem="Payload",
                  grade="Space", unit="pcs", min_stock=5)
        self.code = self.post("/api/lots", component_id=1, batch_no="B1",
                              quantity=10, location="A1").json["code"]

    def tearDown(self):
        self.tmp.cleanup()

    def login(self, user, password):
        return self.post("/api/login", username=user, password=password)

    def post(self, url, **data):
        return self.c.post(url, json=data)

    def inspect(self, passed=True):
        return self.post("/api/inspections", code=self.code, visual_ok=passed, dimension_ok=True,
                         electrical_ok=True, document_ok=True, remarks="" if passed else "Scratch")

    def order(self, days=1):
        return self.post("/api/dispatches", customer="Lab",
                         due_date=(date.today() + timedelta(days=days)).isoformat()).json["id"]

    def keys(self):
        return {a["key"] for a in self.c.get("/api/alerts").json}

    def test_login_and_roles(self):
        self.post("/api/logout")
        self.assertEqual(self.c.get("/api/lots").status_code, 401)
        self.assertEqual(self.login("admin", "bad").status_code, 401)
        self.login("viewer", "viewer123")
        self.assertEqual(self.post("/api/dispatches", customer="a").status_code, 403)

    def test_scan(self):
        self.assertEqual(self.c.get(f"/api/scan/{self.code.lower()}").json["quantity"], 10)
        self.assertEqual(self.c.get("/api/scan/NOPE").status_code, 404)

    def test_quarantine_stock_is_blocked(self):
        order = self.order()
        self.assertEqual(self.post(f"/api/dispatches/{order}/items", code=self.code, quantity=1).status_code, 400)
        self.assertEqual(self.post(f"/api/lots/{self.code}/issue", quantity=1, reason="r").status_code, 400)

    def test_full_dispatch_flow_and_alerts(self):
        self.assertIn("out-1", self.keys())
        self.assertEqual(self.inspect().status_code, 201)
        order = self.order()
        url = f"/api/dispatches/{order}"
        self.assertEqual(self.post(url + "/items", code=self.code, quantity=7).status_code, 201)
        self.assertEqual(self.post(url + "/items", code=self.code, quantity=4).status_code, 400)
        self.assertTrue({"low-1", f"due-{order}"} <= self.keys())
        self.assertEqual(self.post(f"/api/lots/{self.code}/issue", quantity=4, reason="r").status_code, 400)
        self.assertEqual(self.c.post(url + "/ship", data="x").status_code, 415)  # not JSON
        self.assertEqual(self.c.post(url + "/ship", json={}).status_code, 200)
        self.assertEqual(self.c.post(url + "/ship", json={}).status_code, 400)
        self.assertEqual(self.c.get(f"/api/scan/{self.code}").json["quantity"], 3)
        self.assertEqual(self.c.post(url + "/deliver", json={}).status_code, 200)

    def test_failed_qc_creates_ncr_and_releases_reservation(self):
        self.inspect()
        order = self.order(-2)
        self.post(f"/api/dispatches/{order}/items", code=self.code, quantity=2)
        self.assertIn(f"late-{order}", self.keys())
        self.assertEqual(self.inspect(False).json["result"], "FAIL")
        self.assertEqual(self.c.get("/api/dispatches").json[0]["items"], [])
        self.assertIn("ncr-1", self.keys())
        self.assertEqual(self.post("/api/ncrs/1/close", corrective_action="Returned").status_code, 200)
        self.assertEqual(self.inspect().status_code, 400)

    def test_automatic_reading_check(self):
        self.assertEqual(self.post("/api/qc-limits", component_id=1, parameter="Voltage", unit="V",
                                   min_value=3.5, max_value=4.2).status_code, 200)
        self.assertEqual(self.inspect().status_code, 400)  # reading is required
        for bad in ("nan", "abc"):
            r = self.post("/api/inspections", code=self.code, measured_value=bad)
            self.assertEqual(r.status_code, 400)
        data = dict(code=self.code, visual_ok=True, dimension_ok=True, document_ok=True)
        self.assertEqual(self.post("/api/inspections", **data, measured_value=4.2).json["result"], "PASS")
        r = self.post("/api/inspections", **data, electrical_ok=True, measured_value=5)
        self.assertEqual(r.json["result"], "FAIL")
        self.assertIn("Auto FAIL", self.c.get("/api/ncrs").json[0]["description"])

    def test_background_checks(self):
        old = (date.today() - timedelta(days=1)).isoformat()
        self.inspect()
        order = self.order()
        self.post(f"/api/dispatches/{order}/items", code=self.code, quantity=2)
        with sqlite3.connect(self.app.config["DATABASE"]) as db:
            db.execute("UPDATE lots SET expiry_date=?", (old,))
        db.close()
        seen = run_checks(self.app, set())
        run_checks(self.app, seen)  # second round must not duplicate anything
        self.assertEqual(self.c.get(f"/api/scan/{self.code}").json["status"], "REJECTED")
        self.assertEqual(len(self.c.get("/api/ncrs").json), 1)
        self.assertEqual(self.c.get("/api/dispatches").json[0]["items"], [])
        actions = [a["action"] for a in self.c.get("/api/activity").json]
        self.assertEqual(actions.count("AUTO REJECT"), 1)
        self.assertEqual(actions.count("ALERT STOCK"), 1)

    def test_expired_lot_and_bad_input(self):
        old = (date.today() - timedelta(days=1)).isoformat()
        self.code = self.post("/api/lots", component_id=1, batch_no="B2", quantity=5,
                              location="A", expiry_date=old).json["code"]
        self.inspect()
        self.assertEqual(self.post(f"/api/lots/{self.code}/issue", quantity=1, reason="r").status_code, 400)
        for bad in (-1, 0, "abc", 1.5):
            self.assertEqual(self.post("/api/lots", component_id=1, batch_no="B", quantity=bad,
                                       location="A").status_code, 400)


if __name__ == "__main__":
    unittest.main()
