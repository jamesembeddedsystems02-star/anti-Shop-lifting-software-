"""Check past recordings: upload a video file on the web page and ShopGuard analyses it.

Each recording is tied to a "camera name". The zones drawn for that name are used. If no zones
exist for it yet, a picture from the recording is offered in the zone editor so they can be drawn.
Recordings are analysed one at a time, as fast as the computer allows. Without bills the walk-out
rule is used. With a bills CSV for the recording (time,items; time counted from the start of the
video) the no-bill and under-billed rules are used too.
The uploaded video is deleted after the check unless keep_uploads is true; alert clips are kept.
"""
import os
import queue
import re
import threading
import time

import cv2

from .logic import Bills
from .pipeline import Camera


class Recordings:
    def __init__(self, app):
        self.app = app
        self.dir = os.path.join(app.cfg.get("data_dir", "data"), "uploads")
        os.makedirs(self.dir, exist_ok=True)
        for f in os.listdir(self.dir):                 # leftovers from an earlier run
            try:
                os.remove(os.path.join(self.dir, f))
            except OSError:
                pass
        self.keep = bool(app.cfg.get("keep_uploads", False))
        self.items, self.lock, self.q, self.next = [], threading.Lock(), queue.Queue(), 1
        self.bill_sets = {}                            # token -> bill rows waiting for their video
        threading.Thread(target=self._run, daemon=True).start()

    @staticmethod
    def safe_name(name):
        return re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(str(name)))[-80:] or "recording"

    def new_path(self, name):
        return os.path.join(self.dir, "%d_%s" % (int(time.time() * 1000), self.safe_name(name)))

    def _picture(self, path):
        cap = cv2.VideoCapture(path)
        frame = None
        if cap.isOpened():
            n = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            if n > 30:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * 0.1))
            ok, frame = cap.read()
            if not ok:
                frame = None
        cap.release()
        return frame

    def put_bills(self, rows):
        with self.lock:
            token = "b%d" % int(time.time() * 1000000)
            self.bill_sets[token] = rows
            for old in list(self.bill_sets)[:-20]:     # forget sets that were never used
                self.bill_sets.pop(old, None)
        return token

    def take_bills(self, token):
        with self.lock:
            return self.bill_sets.pop(token, None)

    def ready(self, label):
        return {"shelf", "exit"} <= {kind for _, kind, _ in self.app.zones.get(label)}

    def add(self, path, filename, label, bills=None):
        frame = self._picture(path)
        if frame is None:
            os.remove(path)
            raise ValueError("ShopGuard cannot read this video. Convert it to MP4 and try again.")
        if label not in self.app.cameras:
            h, w = frame.shape[:2]
            mw = int(self.app.cfg.get("max_width", 960))
            if w > mw:
                frame = cv2.resize(frame, (mw, int(h * mw / w)))
            self.app.snapshots[label] = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
        with self.lock:
            item = {"id": self.next, "file": self.safe_name(filename), "label": label, "path": path,
                    "state": "needs zones", "cam": None, "bills": list(bills or [])}
            self.next += 1
            self.items.append(item)
        if self.ready(label):
            self._queue(item)
        return self._public(item)

    def start(self, rid):
        with self.lock:
            item = next((i for i in self.items if i["id"] == rid), None)
        if not item or item["state"] != "needs zones" or not self.ready(item["label"]):
            return False
        self._queue(item)
        return True

    def _queue(self, item):
        item["state"] = "queued"
        self.q.put(item)

    def _run(self):
        while True:
            item = self.q.get()
            cam = Camera({"name": "recording: " + item["file"], "source": item["path"], "realtime": False,
                          "zones_from": item["label"], "recording": True,
                          "bills": Bills(rows=item["bills"]),
                          "rules_override": {"use_bills": bool(item["bills"])}}, self.app)
            item["cam"], item["state"] = cam, "running"
            cam.start()
            cam.join()
            item["state"] = "failed" if (cam.failed or cam.frames == 0) else "done"
            if not self.keep:
                try:
                    os.remove(item["path"])
                except OSError:
                    pass

    @staticmethod
    def _public(i):
        cam = i["cam"]
        return {"id": i["id"], "file": i["file"], "label": i["label"], "state": i["state"],
                "progress": 1.0 if i["state"] == "done" else (cam.progress if cam else 0.0),
                "alerts": cam.alerts if cam else 0, "bills": len(i["bills"])}

    def status(self):
        with self.lock:
            return [self._public(i) for i in reversed(self.items)]
