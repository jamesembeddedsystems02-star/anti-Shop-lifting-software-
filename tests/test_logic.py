import unittest
from types import SimpleNamespace

from shopguard.logic import Bills, Rules


class RulesTest(unittest.TestCase):
    def visit(self, path, bills=None, **config):
        zones = SimpleNamespace(kinds_at=lambda *_: [zone])
        rules = Rules("camera", zones, bills or Bills(), config)
        tracks = [SimpleNamespace(id=7, foot=(5, 5))]
        alerts = []
        for t, zone in enumerate(path.split()):
            alerts.extend(rules.update(tracks, t, 1, (10, 10)))
        return [a["rule"] for a in alerts]

    def test_shared_door(self):
        self.assertEqual(self.visit("exit shelf shelf exit exit"), ["walk-out"])

    def test_early_counter_visit(self):
        self.assertEqual(self.visit("billing billing shelf shelf exit"), ["walk-out"])

    def test_zero_shelf_threshold(self):
        self.assertEqual(self.visit("shelf exit", min_shelf_seconds=0), ["walk-out"])

    def test_zero_billing_threshold_still_requires_visit(self):
        self.assertEqual(self.visit("shelf shelf exit", min_billing_seconds=0,
                                    use_bills=True), ["walk-out"])

    def test_no_shelf_stop(self):
        self.assertEqual(self.visit("exit shelf exit"), [])

    def test_checkout_after_browsing(self):
        path = "exit shelf shelf billing billing exit exit"
        self.assertEqual(self.visit(path, use_bills=True), ["no-bill"])
        self.assertEqual(self.visit(path, Bills(rows=[(4, 2)]), use_bills=True), [])


class BillsTest(unittest.TestCase):
    def test_bad_rows_do_not_discard_valid_bills(self):
        csv = "time,items\n1,inf\n2,1.5\nnan,2\n3,0\n4,-1\n01:05,3.0"
        self.assertEqual(Bills.parse_csv(csv), [(65, 3)])

    def test_invalid_live_bills_rejected(self):
        bills = Bills()
        for t, items in [(1, 1.5), (1, True), (1, 0), (float("inf"), 2), (1, -2)]:
            with self.subTest(t=t, items=items), self.assertRaises(ValueError):
                bills.add(t, items)
        self.assertEqual(bills.rows, [])

    def test_one_bill_per_person(self):
        bills = Bills()
        bills.add("00:04", "2")
        self.assertEqual(bills.claim(3, 6, 5), 2)
        self.assertIsNone(bills.claim(3, 6, 5))

    def test_live_bill_endpoint(self):
        import http.client
        import threading
        from shopguard.web import make_server

        app = SimpleNamespace(cfg={"web": {"host": "127.0.0.1", "port": 0}}, bills=Bills())
        with make_server(app) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                for body, status in [('[]', 400), ('{"items":1.5}', 400),
                                     ('{"items":2,"time":4}', 200)]:
                    conn = http.client.HTTPConnection(*server.server_address, timeout=3)
                    try:
                        conn.request("POST", "/api/bill", body)
                        self.assertEqual(conn.getresponse().status, status)
                    finally:
                        conn.close()
            finally:
                server.shutdown()
                worker.join()
        self.assertEqual(app.bills.rows, [(4, 2)])
