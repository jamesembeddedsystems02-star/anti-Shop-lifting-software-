"""Zones are polygons drawn on the camera picture: shelf areas (the floor where people stand),
products areas (the front of the shelf, where hands reach), the billing counter, the exit.

Points are stored as fractions of the picture (0..1), so they survive a change of resolution.
"""
import json
import os
import threading

import cv2
import numpy as np

KINDS = ("shelf", "products", "billing", "exit")


class ZoneStore:
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        self.data = {}
        if os.path.exists(path):
            with open(path) as f:
                self.data = json.load(f)
        self._build()

    def _build(self):
        self.polys = {cam: [(z["name"], z["kind"], np.array(z["points"], np.float32)) for z in zs
                            if z.get("kind") in KINDS and len(z.get("points", [])) >= 3]
                      for cam, zs in self.data.items()}

    def get(self, cam):
        return self.polys.get(cam, [])

    def raw(self):
        with self.lock:
            return json.loads(json.dumps(self.data))

    def save(self, cam, zones):
        clean = []
        for z in zones:
            pts = [[min(1.0, max(0.0, float(x))), min(1.0, max(0.0, float(y)))] for x, y in z.get("points", [])]
            if z.get("kind") in KINDS and len(pts) >= 3:
                clean.append({"name": str(z.get("name") or z["kind"])[:40], "kind": z["kind"], "points": pts})
        with self.lock:
            self.data[cam] = clean
            self._build()
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.data, f, indent=1)
            os.replace(tmp, self.path)

    def kinds_at(self, cam, pt):
        """Kinds of all zones that contain the point (x, y given as 0..1 fractions)."""
        return {kind for _, kind, poly in self.get(cam)
                if cv2.pointPolygonTest(poly, (float(pt[0]), float(pt[1])), False) >= 0}
