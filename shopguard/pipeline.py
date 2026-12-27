"""One thread per camera: read video, find people, follow them, apply the rules, save clips."""
import collections
import os
import threading
import time

import cv2

from .detector import make_detector
from .logic import Rules
from .picks import PickCounter
from .tracker import Tracker

COLORS = {"shelf": (255, 160, 60), "products": (200, 80, 200), "billing": (90, 200, 90), "exit": (60, 140, 255)}


class Camera(threading.Thread):
    def __init__(self, cfg, app):
        super().__init__(daemon=True)
        self.app, self.name_ = app, str(cfg["name"])
        self.source = cfg["source"]
        self.is_file = isinstance(self.source, str) and os.path.exists(self.source)
        self.realtime = bool(cfg.get("realtime", True))
        self.fps = float(app.cfg.get("process_fps", 5))
        self.max_w = int(app.cfg.get("max_width", 960))
        clip = app.cfg.get("clip", {})
        self.after = float(clip.get("after_seconds", 3))
        self.buf = collections.deque(maxlen=max(1, int(float(clip.get("before_seconds", 8)) * self.fps)))
        self.detector = make_detector(app.cfg.get("detector"))
        self.tracker = Tracker()
        self.zone_cam = str(cfg.get("zones_from", self.name_))      # whose zones to use
        self.recording = bool(cfg.get("recording", False))
        rules_cfg = dict(app.cfg.get("rules") or {}, **(cfg.get("rules_override") or {}))
        self.rules = Rules(self.zone_cam, app.zones, cfg.get("bills") or app.bills, rules_cfg)
        self.picks = PickCounter(self.zone_cam, app.zones, rules_cfg)
        self.progress, self.failed = 0.0, False
        self.pending, self.prev, self.last_t = [], None, None
        self.latest = self.latest_raw = None
        self.status, self.done, self.frames, self.alerts = "starting", False, 0, 0
        self.rate, self._rate_t, self._rate_n = 0.0, time.time(), 0     # pictures analysed per second

    # ---- reading ----
    def _open(self):
        src = int(self.source) if str(self.source).isdigit() else self.source
        return cv2.VideoCapture(src)

    def run(self):
        while not self.app.stop.is_set():
            cap = self._open()
            if cap.isOpened():
                self.status = "running"
                self._loop(cap)
            elif self.is_file:
                self.failed = True
            cap.release()
            if self.is_file:
                break
            self.status = "no signal, retrying"
            self.app.stop.wait(5)
        self._flush(force=True)
        self.status, self.done = "stopped", True

    def _loop(self, cap):
        src_fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        if not 1 < src_fps < 121:
            src_fps = 25.0
        step, idx, fails, last, t0 = max(1, round(src_fps / self.fps)), 0, 0, 0.0, time.time()
        total = (cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0) if self.is_file else 0
        while not self.app.stop.is_set():
            if not cap.grab():
                if self.is_file:
                    return
                fails += 1
                if fails > 50:
                    return
                time.sleep(0.05)
                continue
            fails = 0
            if self.is_file:
                idx += 1
                if total > 0:
                    self.progress = min(1.0, idx / total)
                if idx % step:
                    continue
                t = idx / src_fps
                if self.realtime:
                    time.sleep(max(0.0, t0 + t - time.time()))
            else:
                t = time.time()
                if t - last < 1.0 / self.fps:
                    continue
                last = t
            ok, frame = cap.retrieve()
            if ok and frame is not None:
                self._process(frame, t)

    # ---- per frame ----
    def _process(self, frame, t):
        h, w = frame.shape[:2]
        if w > self.max_w:
            frame = cv2.resize(frame, (self.max_w, int(h * self.max_w / w)))
        small = cv2.cvtColor(cv2.resize(frame, (160, 90)), cv2.COLOR_BGR2GRAY)
        moving = self.prev is None or cv2.absdiff(small, self.prev).mean() > 0.6
        self.prev = small
        # Skip the heavy model when the shop is empty and nothing moves.
        dets = self.detector.detect(frame) if (moving or self.tracker.tracks or self.detector.always) else []
        tracks = self.tracker.update(dets)
        dt = 0.0 if self.last_t is None else min(1.0, max(0.0, t - self.last_t))
        self.last_t = t
        alerts = self.rules.update(tracks, t, dt, frame.shape)
        self.picks.update(frame, tracks, t, self.rules.people)
        if self.frames % 10 == 0:
            self.latest_raw = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
        jpg = cv2.imencode(".jpg", self._draw(frame, tracks), [cv2.IMWRITE_JPEG_QUALITY, 75])[1].tobytes()
        self.latest = jpg
        self.frames += 1
        self._rate_n += 1
        now = time.time()
        if now - self._rate_t >= 3.0:
            self.rate = self._rate_n / (now - self._rate_t)
            self._rate_t, self._rate_n = now, 0
        for p in self.pending:
            p["frames"].append(jpg)
        self.buf.append(jpg)
        for a in alerts:
            self.pending.append({"alert": a, "frames": list(self.buf), "until": t + self.after})
        self._flush(t=t)

    def _flush(self, t=None, force=False):
        keep = []
        for p in self.pending:
            if force or t >= p["until"]:
                if self.recording and "at" not in p["alert"]:
                    at = int(p["alert"]["t"])
                    p["alert"]["at"] = at
                    p["alert"]["message"] += " At %d:%02d in the recording." % (at // 60, at % 60)
                aid = self.app.store.add(self.name_, p["alert"], p["frames"], self.fps)
                self.alerts += 1
                print("[ALERT %d] %s: %s" % (aid, self.name_, p["alert"]["message"]), flush=True)
            else:
                keep.append(p)
        self.pending = keep

    def _draw(self, frame, tracks):
        img = frame.copy()
        h, w = img.shape[:2]
        for name, kind, poly in self.app.zones.get(self.zone_cam):
            pts = (poly * (w, h)).astype("int32")
            cv2.polylines(img, [pts], True, COLORS[kind], 2)
            cv2.putText(img, name, (int(pts[0][0]) + 4, int(pts[0][1]) + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.5, COLORS[kind], 1)
        for tr in tracks:
            bad = tr.id in self.rules.flagged
            col = (0, 0, 255) if bad else (255, 200, 0)
            x1, y1, x2, y2 = [int(v) for v in tr.box]
            cv2.rectangle(img, (x1, y1), (x2, y2), col, 3 if bad else 2)
            label = "P%d" % tr.id
            person = self.rules.people.get(tr.id)
            if self.picks.active and person is not None:
                label += " picks:%d" % person.picks
            cv2.putText(img, label + (" CHECK" if bad else ""), (x1, max(14, y1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2)
        for (bx1, by1, bx2, by2), n, _ in self.picks.boxes.values():      # where each pick happened
            cv2.rectangle(img, (bx1 - 3, by1 - 3), (bx2 + 3, by2 + 3), (0, 255, 255), 2)
            cv2.putText(img, "pick %d" % n, (bx2 + 8, by1 + 12), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 2)
        return img
