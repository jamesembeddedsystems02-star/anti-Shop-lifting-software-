"""Make a cartoon test video so you can see ShopGuard work without a camera.

    python -m shopguard.demo            # writes demo/ with video, zones, bills and config
    python -m shopguard --config demo/config.yaml

Three "customers" (moving blobs) walk through a drawn shop:
  A  shelf -> billing (a bill is recorded) -> exit      expected: no alert
  B  shelf -> straight to the exit                      expected: walk-out alert
  C  shelf -> billing (no bill recorded) -> exit        expected: no-bill alert
"""
import json
import os

import cv2
import numpy as np
import yaml

W, H, FPS, SPEED = 640, 360, 10, 90.0
SHELF, BILL, EXIT = (300, 100), (450, 260), (615, 270)
ZONES = [
    {"name": "shelf 1", "kind": "shelf", "points": [[150, 85], [500, 85], [500, 150], [150, 150]]},
    {"name": "billing 1", "kind": "billing", "points": [[380, 240], [520, 240], [520, 320], [380, 320]]},
    {"name": "exit 1", "kind": "exit", "points": [[590, 200], [639, 200], [639, 340], [590, 340]]},
]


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
    cv2.putText(img, "SHELF", (290, 68), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (30, 30, 30), 2)
    cv2.rectangle(img, (400, 325), (500, 350), (120, 110, 100), -1)
    cv2.putText(img, "BILLING", (408, 344), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (30, 30, 30), 2)
    cv2.putText(img, "EXIT", (585, 190), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)
    return img


def main(out="demo"):
    os.makedirs(out, exist_ok=True)
    start = (-40, 300, 0)
    people = [
        ("A", 0.0, (80, 200, 255), [start, (*SHELF, 4), (*BILL, 4), (*EXIT, 0), (720, 270, 0)]),
        ("B", 0.0, (120, 255, 140), [start, (*SHELF, 4), (560, 180, 0), (*EXIT, 0), (720, 270, 0)]),
        ("C", 0.0, (255, 150, 200), [start, (*SHELF, 4), (*BILL, 4), (*EXIT, 0), (720, 270, 0)]),
    ]
    tracks, t, bill_time = [], 2.0, None
    for name, _, col, pts in people:
        p = path(pts)
        f0 = int(t * FPS)
        if name == "A":       # the moment A stands at the counter
            at = next(i for i, q in enumerate(p) if q == BILL)
            bill_time = (f0 + at) / FPS + 2.0
        tracks.append((f0, col, p))
        t += len(p) / FPS + 2.0
    total = int(t * FPS)
    bg = background()
    vw = cv2.VideoWriter(os.path.join(out, "demo.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for f in range(total):
        img = bg.copy()
        for f0, col, p in tracks:
            if f0 <= f < f0 + len(p):
                x, y = p[f - f0]
                cv2.ellipse(img, (int(x), int(y)), (15, 30), 0, 0, 360, col, -1)
                cv2.circle(img, (int(x), int(y) - 22), 10, (230, 230, 230), -1)
        vw.write(img)
    vw.release()
    zones = [{**z, "points": [[x / W, y / H] for x, y in z["points"]]} for z in ZONES]
    with open(os.path.join(out, "zones.json"), "w") as fh:
        json.dump({"demo": zones}, fh, indent=1)
    with open(os.path.join(out, "bills.csv"), "w") as fh:
        fh.write("time,items\n%.1f,3\n" % bill_time)
    cfg = {
        "data_dir": os.path.join(out, "data"), "zones_file": os.path.join(out, "zones.json"),
        "bills_file": os.path.join(out, "bills.csv"), "process_fps": 5,
        "detector": {"type": "motion"},
        "rules": {"min_shelf_seconds": 2, "min_billing_seconds": 2, "bill_window_seconds": 8, "use_bills": True},
        "clip": {"before_seconds": 8, "after_seconds": 2}, "web": {"host": "0.0.0.0", "port": 8080},
        "cameras": [{"name": "demo", "source": os.path.join(out, "demo.mp4"), "realtime": True}],
    }
    with open(os.path.join(out, "config.yaml"), "w") as fh:
        yaml.safe_dump(cfg, fh, sort_keys=False)
    print("Wrote %s/ (%.0f s of video). Now run:  python -m shopguard --config %s/config.yaml" % (out, total / FPS, out))


if __name__ == "__main__":
    main()
