"""The rules that turn tracked people into alerts.

Rule 1  walk-out     : stood at a shelf, did not stop at billing, reached the exit.
Rule 2  no-bill      : stood at a shelf and at billing, but the billing system recorded no bill
                       around that time. Only active when rules.use_bills is true.
Rule 3  under-billed : the bill has fewer items than the picks counted for that person.
                       Needs rules.use_bills and pick counting (a "products" zone).

The software never decides that someone is a thief. It sends a clip for the owner to judge.
"""
import csv
import datetime
import io
import math
import os
import re
import threading


class Bills:
    """Bills from the billing system: a CSV file (time,items) and/or POST /api/bill.

    Each bill is matched to one person only, so one bill cannot cover two customers.
    """

    def __init__(self, path=None, rows=None):
        self.path, self.lock = path, threading.Lock()
        self.rows, self.used, self.mtime = list(rows or []), [], 0

    @staticmethod
    def parse_time(s):
        """Seconds (video time or Unix time), mm:ss or h:mm:ss from the start of a video,
        or a full date-time such as 2026-12-27T10:15:30."""
        s = str(s).strip()
        try:
            return float(s)
        except ValueError:
            pass
        if re.fullmatch(r"\d+(:\d{1,2}){1,2}(\.\d+)?", s):
            sec = 0.0
            for part in s.split(":"):
                sec = sec * 60 + float(part)
            return sec
        return datetime.datetime.fromisoformat(s).timestamp()

    @classmethod
    def _row(cls, time_value, items):
        try:
            t = cls.parse_time(time_value)
        except (OverflowError, OSError) as exc:
            raise ValueError("invalid bill time") from exc
        # Accept whole counts exported as e.g. 3.0 without rounding fractions.
        count = str(items).strip()
        if not math.isfinite(t) or not re.fullmatch(r"[0-9]+(?:\.0+)?", count):
            raise ValueError("invalid bill time or item count")
        n = int(count.split(".")[0])
        if n < 1:
            raise ValueError("item count must be positive")
        return t, n

    @classmethod
    def parse_csv(cls, text):
        rows = []
        for r in csv.reader(io.StringIO(text)):
            if len(r) < 2:
                continue
            try:
                rows.append(cls._row(r[0], r[1]))
            except ValueError:
                continue                         # header line or a broken line
        return rows

    def add(self, t, items):
        with self.lock:
            self.rows.append(self._row(t, items))

    def _reload(self):
        if not self.path or not os.path.exists(self.path):
            return
        m = os.path.getmtime(self.path)
        if m == self.mtime:
            return
        with open(self.path, newline="") as f:
            rows = self.parse_csv(f.read())
        with self.lock:
            self.rows = [x for x in self.rows if x not in rows] + rows
            self.mtime = m

    def claim(self, t0, t1, near):
        """Take the unused bill between t0 and t1 that is closest to `near`.
        Returns its item count, or None when there is no such bill."""
        self._reload()
        with self.lock:
            pool = list(self.rows)
            for u in self.used:
                if u in pool:
                    pool.remove(u)
            cands = [r for r in pool if t0 <= r[0] <= t1 and r[1] > 0]
            if not cands:
                return None
            best = min(cands, key=lambda r: abs(r[0] - near))
            self.used.append(best)
            return best[1]


class Person:
    __slots__ = ("shelf_run", "shelf_stops", "bill_time", "bill_in", "bill_out", "judged", "seen",
                 "in_shelf", "picks", "foot", "reaching", "reach_t", "pick_box")

    def __init__(self):
        self.shelf_run = 0.0
        self.shelf_stops = 0
        self.bill_time = 0.0
        self.bill_in = self.bill_out = None
        self.judged = False
        self.seen = 0.0
        self.in_shelf = False
        self.picks = 0                # counted by picks.PickCounter
        self.foot = None
        self.reaching = False
        self.reach_t = 0.0
        self.pick_box = None


def _n(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


class Rules:
    def __init__(self, cam, zones, bills, cfg):
        cfg = cfg or {}
        self.cam, self.zones, self.bills = cam, zones, bills
        self.min_shelf = float(cfg.get("min_shelf_seconds", 2.0))
        self.min_bill = float(cfg.get("min_billing_seconds", 2.0))
        self.window = float(cfg.get("bill_window_seconds", 60))
        self.use_bills = bool(cfg.get("use_bills", False))
        self.count_picks = bool(cfg.get("count_picks", True))
        self.tolerance = int(cfg.get("pick_tolerance", 0))
        self.people, self.flagged = {}, set()

    def update(self, tracks, t, dt, shape):
        h, w = shape[:2]
        alerts = []
        for tr in tracks:
            p = self.people.setdefault(tr.id, Person())
            p.seen = t
            fx, fy = tr.foot
            kinds = self.zones.kinds_at(self.cam, (fx / w, fy / h))
            was_in_shelf = p.in_shelf
            p.in_shelf = "shelf" in kinds
            if p.in_shelf:
                before = p.shelf_run
                p.shelf_run += dt
                if (before < self.min_shelf <= p.shelf_run or
                        (self.min_shelf <= 0 and not was_in_shelf)):
                    p.shelf_stops += 1
            else:
                p.shelf_run = 0.0
            # The same door can be crossed on entry. Start checkout and
            # exit evaluation only once this track has stopped at a shelf.
            if not p.shelf_stops:
                continue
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
        counted = self.count_picks and p.picks > 0
        if p.bill_in is None or p.bill_time < self.min_bill:
            seen = " (%s seen)" % _n(p.picks, "pick") if counted else ""
            return {"rule": "walk-out", "track": tid, "t": t, "picks": p.picks,
                    "message": "Person %d stood at a shelf%s and left without stopping at billing." % (tid, seen)}
        if not self.use_bills:
            return None
        items = self.bills.claim(p.bill_in - self.window, p.bill_out + self.window, p.bill_out)
        if items is None:
            seen = " %s seen." % _n(p.picks, "pick").capitalize() if counted else ""
            return {"rule": "no-bill", "track": tid, "t": t, "picks": p.picks,
                    "message": "Person %d stood at billing but no bill was recorded.%s" % (tid, seen)}
        if counted and p.picks - self.tolerance > items:
            return {"rule": "under-billed", "track": tid, "t": t, "picks": p.picks, "billed": items,
                    "message": "Person %d: %s seen, %s billed." % (tid, _n(p.picks, "pick"), _n(items, "item"))}
        return None
