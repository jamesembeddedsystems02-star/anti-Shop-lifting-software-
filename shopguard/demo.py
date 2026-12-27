"""Make a cartoon test video so you can see ShopGuard work without a camera.

    python -m shopguard.demo            # writes demo/ with video, zones, bills and config
    python -m shopguard --config demo/config.yaml

Four "customers" (moving blobs) walk through a drawn shop. At the shelf each one reaches in a
known number of times; every reach is one pick.

  A  3 picks -> billing, bill for 3 items -> exit     expected: no alert
  B  2 picks -> straight to the exit                  expected: walk-out alert
  C  2 picks -> billing, no bill recorded -> exit     expected: no-bill alert
  D  5 picks -> billing, bill for 3 items -> exit     expected: under-billed alert (5 picks, 3 billed)
"""
import json
import os

import cv2
import numpy as np
import yaml

W, H, FPS, SPEED = 640, 360, 10, 90.0
SHELF, BILL, EXIT = (300, 112), (450, 260), (615, 270)
REACH_EVERY, REACH_FIRST = 2.2, 0.8           # seconds between reaches, and before the first one
ZONES = [
    {"name": "shelf 1", "kind": "shelf", "points": [[150, 85], [500, 85], [500, 150], [150, 150]]},
    {"name": "products 1", "kind": "products", "points": [[150, 38], [500, 38], [500, 78], [150, 78]]},
    {"name": "billing 1", "kind": "billing", "points": [[380, 240], [520, 240], [520, 320], [380, 320]]},
    {"name": "exit 1", "kind": "exit", "points": [[590, 200], [639, 200], [639, 340], [590, 340]]},
]
# name, colour, picks, goes to billing, bill items (None = no bill)
PEOPLE = [
    ("A", (80, 200, 255), 3, True, 3),
    ("B", (120, 255, 140), 2, False, None),
    ("C", (255, 150, 200), 2, True, None),
    ("D", (90, 220, 220), 5, True, 3),
]
ARM = [0.35, 0.7, 1.0, 1.0, 1.0, 0.7, 0.35, 0.0]   # how far the arm is out, frame by frame


def path(points):
    """points: list of (x, y, pause_seconds). Returns a position for every frame."""
    out, (x, y, _) = [], points[0]
    for nx, ny, pause in points[1:]:
        steps = max(1, int(np.hypot(nx - x, ny - y) / SPEED * FPS))
        out += [(x + (nx - x) * i / steps, y + (ny - y) * i / steps) for i in range(1, steps + 1)]
        out += [(nx, ny)] * int(pause * FPS)
        x, y = nx, ny
    return out


def background():
    img = np.full((H, W, 3), (60, 52, 48), np.uint8)
    cv2.rectangle(img, (150, 40), (500, 80), (120, 110, 100), -1)
    for i in range(17):                               # goods on the shelf
        col = [(70, 90, 200), (70, 170, 90), (200, 150, 60), (60, 190, 210)][i % 4]
        cv2.rectangle(img, (158 + i * 20, 46), (170 + i * 20, 62), col, -1)
    cv2.rectangle(img, (400, 325), (500, 350), (120, 110, 100), -1)
    cv2.putText(img, "BILLING", (408, 344), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (30, 30, 30), 2)
    cv2.putText(img, "EXIT", (585, 190), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)
    return img


def main(out="demo"):
    os.makedirs(out, exist_ok=True)
    start = (-40, 300, 0)
    tracks, bills, t = [], [], 2.0
    for name, col, picks, pays, items in PEOPLE:
        pause = REACH_FIRST + picks * REACH_EVERY
        pts = [start, (*SHELF, pause)]
        pts += [(*BILL, 4)] if pays else [(560, 180, 0)]
        pts += [(*EXIT, 0), (720, 270, 0)]
        p = path(pts)
        f0 = int(t * FPS)
        at_shelf = next(i for i, q in enumerate(p) if q == SHELF)
        reaches = [at_shelf + int((REACH_FIRST + k * REACH_EVERY) * FPS) for k in range(picks)]
        if items is not None:
            at_bill = next(i for i, q in enumerate(p) if q == BILL)
            bills.append(((f0 + at_bill) / FPS + 2.0, items))
        tracks.append((f0, col, p, reaches))
        t += len(p) / FPS + 2.0
    total = int(t * FPS)
    bg = background()
    vw = cv2.VideoWriter(os.path.join(out, "demo.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for f in range(total):
        img = bg.copy()
        for f0, col, p, reaches in tracks:
            if not f0 <= f < f0 + len(p):
                continue
            i = f - f0
            x, y = int(p[i][0]), int(p[i][1])
            for r in reaches:                         # the arm goes into the shelf and comes back
                if 0 <= i - r < len(ARM) and ARM[i - r] > 0:
                    top = int(y - 20 - ARM[i - r] * 42)
                    cv2.rectangle(img, (x + 4, top), (x + 14, y - 10), col, -1)
                    if i - r >= 3:                    # coming back with an item in the hand
                        cv2.rectangle(img, (x + 3, top - 8), (x + 15, top + 2), (60, 190, 210), -1)
            cv2.ellipse(img, (x, y), (15, 30), 0, 0, 360, col, -1)
            cv2.circle(img, (x - 4, y - 22), 10, (230, 230, 230), -1)
        vw.write(img)
    vw.release()
    zones = [{**z, "points": [[x / W, y / H] for x, y in z["points"]]} for z in ZONES]
    with open(os.path.join(out, "zones.json"), "w") as fh:
        json.dump({"demo": zones}, fh, indent=1)
    with open(os.path.join(out, "bills.csv"), "w") as fh:
        fh.write("time,items\n" + "".join("%.1f,%d\n" % b for b in bills))
    cfg = {
        "data_dir": os.path.join(out, "data"), "zones_file": os.path.join(out, "zones.json"),
        "bills_file": os.path.join(out, "bills.csv"), "process_fps": 5,
        "detector": {"type": "motion"},
        "rules": {"min_shelf_seconds": 2, "min_billing_seconds": 2, "bill_window_seconds": 8,
                  "use_bills": True, "count_picks": True},
        "clip": {"before_seconds": 8, "after_seconds": 2}, "web": {"host": "0.0.0.0", "port": 8080},
        "cameras": [{"name": "demo", "source": os.path.join(out, "demo.mp4"), "realtime": True}],
    }
    with open(os.path.join(out, "config.yaml"), "w") as fh:
        yaml.safe_dump(cfg, fh, sort_keys=False)
    print("Wrote %s/ (%.0f s of cartoon video, 3 alerts expected)." % (out, total / FPS))


if __name__ == "__main__":
    main()
