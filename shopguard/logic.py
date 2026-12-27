"""The rules that turn tracked people into alerts.

Rule 1  walk-out : stood at a shelf, did not stop at billing, reached the exit.
Rule 2  no-bill  : stood at a shelf and at billing, but the billing system recorded no bill
                   around that time. Only active when rules.use_bills is true.

The software never decides that someone is a thief. It sends a clip for the owner to judge.
"""
import csv
import datetime
import os
import threading
import time


class Bills:
    """Bill times from the billing system: a CSV file (time,items) and/or POST /api/bill."""

    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        self.rows, self.mtime = [], 0

    @staticmethod
    def parse_time(s):
        s = str(s).strip()
        try:
            return float(s)                     # seconds: video time (tests) or Unix time
        except ValueError:
            return datetime.datetime.fromisoformat(s).timestamp()

    def add(self, t, items):
        with self.lock:
            self.rows.append((float(t), int(items)))

    def _reload(self):
        if not self.path or not os.path.exists(self.path):
            return
        m = os.path.getmtime(self.path)
        if m == self.mtime:
            return
        rows = []
        with open(self.path, newline="") as f:
            for r in csv.reader(f):
                if len(r) < 2 or r[0].strip().lower() == "time":
                    continue
                try:
                    rows.append((self.parse_time(r[0]), int(float(r[1]))))
                except ValueError:
                    continue
        with self.lock:
            self.rows = [x for x in self.rows if x not in rows] + rows
            self.mtime = m

    def any_between(self, t0, t1):
        self._reload()
        with self.lock:
            return any(t0 <= t <= t1 and n > 0 for t, n in self.rows)


class Person:
    __slots__ = ("shelf_run", "shelf_stops", "bill_time", "bill_in", "bill_out", "judged", "seen")

    def __init__(self):
        self.shelf_run = 0.0
        self.shelf_stops = 0
        self.bill_time = 0.0
        self.bill_in = self.bill_out = None
        self.judged = False
        self.seen = 0.0


class Rules:
    def __init__(self, cam, zones, bills, cfg):
        cfg = cfg or {}
        self.cam, self.zones, self.bills = cam, zones, bills
        self.min_shelf = float(cfg.get("min_shelf_seconds", 2.0))
        self.min_bill = float(cfg.get("min_billing_seconds", 2.0))
        self.window = float(cfg.get("bill_window_seconds", 60))
        self.use_bills = bool(cfg.get("use_bills", False))
        self.people, self.flagged = {}, set()

    def update(self, tracks, t, dt, shape):
        h, w = shape[:2]
        alerts = []
        for tr in tracks:
            p = self.people.setdefault(tr.id, Person())
            p.seen = t
            fx, fy = tr.foot
            kinds = self.zones.kinds_at(self.cam, (fx / w, fy / h))
            if "shelf" in kinds:
                before = p.shelf_run
                p.shelf_run += dt
                if before < self.min_shelf <= p.shelf_run:
                    p.shelf_stops += 1
            else:
                p.shelf_run = 0.0
            if "billing" in kinds:
                p.bill_time += dt
                if p.bill_in is None:
                    p.bill_in = t
                p.bill_out = t
            if "exit" in kinds and not p.judged:
                p.judged = True
                a = self._judge(tr.id, p, t)
                if a:
                    self.flagged.add(tr.id)
                    alerts.append(a)
        for tid in [k for k, p in self.people.items() if t - p.seen > 30]:
            self.people.pop(tid)
            self.flagged.discard(tid)
        return alerts

    def _judge(self, tid, p, t):
        if p.shelf_stops < 1:
            return None
        if p.bill_time < self.min_bill:
            return {"rule": "walk-out", "track": tid, "t": t,
                    "message": "Person %d stood at a shelf and left without stopping at billing." % tid}
        if self.use_bills and not self.bills.any_between(p.bill_in - self.window, p.bill_out + self.window):
            return {"rule": "no-bill", "track": tid, "t": t,
                    "message": "Person %d stood at billing but no bill was recorded." % tid}
        return None


def now():
    return time.time()
