"""Alerts and their clips, kept in a local SQLite file and a clips folder. Nothing leaves the machine."""
import os
import shutil
import sqlite3
import threading
import time

import cv2
import numpy as np


class Store:
    def __init__(self, data_dir, retention_days=14):
        self.dir = data_dir
        self.clips = os.path.join(data_dir, "clips")
        os.makedirs(self.clips, exist_ok=True)
        self.lock = threading.Lock()
        self.db = sqlite3.connect(os.path.join(data_dir, "alerts.db"), check_same_thread=False)
        self.db.execute("""CREATE TABLE IF NOT EXISTS alerts(
            id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL, camera TEXT, track INTEGER,
            rule TEXT, message TEXT, frames INTEGER, fps REAL, verdict TEXT DEFAULT '')""")
        self.db.commit()
        self.retention = float(retention_days) * 86400

    def add(self, camera, alert, jpegs, fps):
        with self.lock:
            cur = self.db.execute(
                "INSERT INTO alerts(created,camera,track,rule,message,frames,fps) VALUES(?,?,?,?,?,?,?)",
                (time.time(), camera, alert["track"], alert["rule"], alert["message"], len(jpegs), fps))
            self.db.commit()
            aid = cur.lastrowid
        d = os.path.join(self.clips, str(aid))
        os.makedirs(d, exist_ok=True)
        writer = None
        for i, j in enumerate(jpegs):
            with open(os.path.join(d, "%04d.jpg" % i), "wb") as f:
                f.write(j)
            img = cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            if writer is None:
                writer = cv2.VideoWriter(os.path.join(d, "clip.mp4"), cv2.VideoWriter_fourcc(*"mp4v"),
                                         max(1.0, fps), (img.shape[1], img.shape[0]))
            writer.write(img)
        if writer is not None:
            writer.release()
        return aid

    def list(self, limit=100):
        with self.lock:
            rows = self.db.execute(
                "SELECT id,created,camera,track,rule,message,frames,fps,verdict FROM alerts ORDER BY id DESC LIMIT ?",
                (int(limit),)).fetchall()
        keys = ("id", "created", "camera", "track", "rule", "message", "frames", "fps", "verdict")
        return [dict(zip(keys, r)) for r in rows]

    def verdict(self, aid, verdict):
        if verdict not in ("real", "false", ""):
            return False
        with self.lock:
            self.db.execute("UPDATE alerts SET verdict=? WHERE id=?", (verdict, int(aid)))
            self.db.commit()
        return True

    def frame_path(self, aid, n):
        return os.path.join(self.clips, str(int(aid)), "%04d.jpg" % int(n))

    def cleanup(self):
        """Delete alerts and clips older than the retention period."""
        cutoff = time.time() - self.retention
        with self.lock:
            old = [r[0] for r in self.db.execute("SELECT id FROM alerts WHERE created<?", (cutoff,))]
            self.db.execute("DELETE FROM alerts WHERE created<?", (cutoff,))
            self.db.commit()
        for aid in old:
            shutil.rmtree(os.path.join(self.clips, str(aid)), ignore_errors=True)
        return len(old)
