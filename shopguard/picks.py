"""Count how many times each person reaches into the shelf ("picks").

This is a motion heuristic, not object recognition. A "products" zone is drawn over the front of
the shelf, where the goods are and where nobody walks. While a person stands still in a shelf zone,
a burst of movement inside the products zone next to them counts as one pick. The movement's
bounding box is kept so it can be drawn on the picture.

Known weak points: putting an item back counts as a pick, two items taken in one reach count
as one, and movement by someone else close by can be counted for the wrong person.
"""
import math

import cv2
import numpy as np


class PickCounter:
    def __init__(self, cam, zones, cfg):
        cfg = cfg or {}
        self.cam, self.zones = cam, zones
        self.enabled = bool(cfg.get("count_picks", True))
        self.min_motion = float(cfg.get("pick_min_motion", 0.0002))   # share of the picture that must move
        self.gap = float(cfg.get("pick_gap_seconds", 0.8))            # quiet time that ends one pick
        self.show = float(cfg.get("pick_show_seconds", 2.0))
        self.prev, self.boxes = None, {}          # boxes: track id -> (box, pick number, show until)
        self._polys = self._mask = None
        self.active = False                       # True when a products zone exists

    def _products_mask(self, shape):
        polys = self.zones.get(self.cam)
        if polys is not self._polys or self._mask is None or self._mask.shape != shape:
            self._polys = polys
            h, w = shape
            mask = np.zeros(shape, np.uint8)
            found = False
            for _, kind, poly in polys:
                if kind == "products":
                    cv2.fillPoly(mask, [(poly * (w, h)).astype(np.int32)], 255)
                    found = True
            self._mask, self.active = mask, found and self.enabled
        return self._mask if self.active else None

    def update(self, frame, tracks, t, people):
        """people: the Rules.people dict (track id -> Person). Updates Person.picks in place."""
        gray = cv2.GaussianBlur(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (5, 5), 0)
        prev, self.prev = self.prev, gray
        self.boxes = {k: v for k, v in self.boxes.items() if v[2] > t}
        mask = self._products_mask(gray.shape)
        if mask is None or prev is None or prev.shape != gray.shape:
            return
        moved_px = cv2.bitwise_and(cv2.threshold(cv2.absdiff(gray, prev), 25, 255, cv2.THRESH_BINARY)[1], mask)
        h, w = gray.shape
        need = max(12.0, self.min_motion * h * w)
        for tr in tracks:
            p = people.get(tr.id)
            if p is None:
                continue
            x1, y1, x2, y2 = tr.box
            bw, bh = x2 - x1, y2 - y1
            fx, fy = tr.foot
            still = p.foot is not None and math.hypot(fx - p.foot[0], fy - p.foot[1]) < max(4.0, 0.2 * bw)
            p.foot = (fx, fy)
            box = None
            if p.in_shelf and still:
                ex1, ex2 = int(max(0, x1 - 0.5 * bw)), int(min(w, x2 + 0.5 * bw))
                ey1, ey2 = int(max(0, y1 - 0.3 * bh)), int(min(h, y2))
                crop = moved_px[ey1:ey2, ex1:ex2]
                if crop.size and cv2.countNonZero(crop) >= need:
                    bx, by, cw, ch = cv2.boundingRect(cv2.findNonZero(crop))
                    box = (ex1 + bx, ey1 + by, ex1 + bx + cw, ey1 + by + ch)
            if box:
                if not p.reaching:
                    p.reaching, p.picks, p.pick_box = True, p.picks + 1, box
                else:
                    b = p.pick_box
                    p.pick_box = (min(b[0], box[0]), min(b[1], box[1]), max(b[2], box[2]), max(b[3], box[3]))
                p.reach_t = t
                self.boxes[tr.id] = (p.pick_box, p.picks, t + self.show)
            elif p.reaching and t - p.reach_t >= self.gap:
                p.reaching = False
