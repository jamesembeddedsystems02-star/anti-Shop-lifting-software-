"""Start ShopGuard:  python -m shopguard --config config.yaml"""
import argparse
import os
import signal
import threading
import time

import yaml

from . import __version__
from .logic import Bills
from .pipeline import Camera
from .recordings import Recordings
from .store import Store
from .web import make_server
from .zones import ZoneStore


class App:
    def __init__(self, cfg):
        self.cfg = cfg
        data = cfg.get("data_dir", "data")
        os.makedirs(data, exist_ok=True)
        self.stop = threading.Event()
        self.zones = ZoneStore(cfg.get("zones_file") or os.path.join(data, "zones.json"))
        self.store = Store(data, cfg.get("retention_days", 14))
        self.bills = Bills(cfg.get("bills_file") or os.path.join(data, "bills.csv"))
        self.cameras = {}
        for c in cfg.get("cameras", []):
            cam = Camera(c, self)
            self.cameras[cam.name_] = cam
        self.snapshots = {}                 # pictures from uploaded recordings, for the zone editor
        self.recordings = Recordings(self)


def main():
    ap = argparse.ArgumentParser(description="ShopGuard: offline shop theft alerts from CCTV")
    ap.add_argument("--config", default=None, help="settings file (default: config.yaml)")
    ap.add_argument("--demo", action="store_true", help="make the cartoon demo video and run it")
    ap.add_argument("--exit-when-done", action="store_true", help="stop after video files finish (for tests)")
    ap.add_argument("--no-web", action="store_true")
    ap.add_argument("--version", action="version", version="ShopGuard " + __version__)
    args = ap.parse_args()
    if args.config is None and not args.demo:
        if os.path.exists("config.yaml"):
            args.config = "config.yaml"
        else:
            print("No config.yaml found here, so the cartoon demo will run. See README.md for real cameras.", flush=True)
            args.demo = True
    if args.demo:
        from .demo import main as make_demo
        make_demo("demo")
        args.config = os.path.join("demo", "config.yaml")
    with open(args.config) as f:
        cfg = yaml.safe_load(f) or {}
    app = App(cfg)
    if not app.cameras:
        raise SystemExit("No cameras in %s" % args.config)
    signal.signal(signal.SIGINT, lambda *a: app.stop.set())
    signal.signal(signal.SIGTERM, lambda *a: app.stop.set())
    server = None
    if not args.no_web:
        server = make_server(app)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print("ShopGuard is running. Open http://<this-computer>:%d on the shop network." % server.server_address[1], flush=True)
    for cam in app.cameras.values():
        cam.start()
    last_clean = 0.0
    while not app.stop.is_set():
        if time.time() - last_clean > 3600:
            app.store.cleanup()
            last_clean = time.time()
        if args.exit_when_done and all(c.done for c in app.cameras.values()):
            break
        app.stop.wait(0.5)
    app.stop.set()
    for cam in app.cameras.values():
        cam.join(timeout=10)
    if server:
        server.shutdown()
    total = sum(c.alerts for c in app.cameras.values())
    print("Stopped. Frames: %s. Alerts: %d." % ({c.name_: c.frames for c in app.cameras.values()}, total), flush=True)


if __name__ == "__main__":
    main()
