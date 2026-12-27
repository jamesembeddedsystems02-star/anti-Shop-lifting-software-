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


def check(config_path):
    """Self-test used by Install.bat and Repair.bat. Prints one line per check.

    Exit code: 0 all good, 1 libraries, 2 settings file, 3 detector model, 4 port in use,
    5 data folder, 6 a camera could not be opened.
    """
    import socket

    def line(good, text):
        print(("  [OK]   " if good else "  [FAIL] ") + text, flush=True)

    try:
        import cv2
        import numpy  # noqa: F401
        import onnxruntime
        line(True, "Program libraries load (OpenCV %s, ONNX Runtime %s)" % (cv2.__version__, onnxruntime.__version__))
    except Exception as e:                      # pragma: no cover - only on a broken install
        line(False, "A program library cannot load: %s" % e)
        return 1
    cfg = {}
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path) as f:
                cfg = yaml.safe_load(f) or {}
            if not isinstance(cfg, dict):
                raise ValueError("the file is not a list of settings")
            line(True, "Settings file reads correctly: %s" % config_path)
        except Exception as e:
            line(False, "Settings file %s has an error: %s" % (config_path, str(e).splitlines()[0]))
            return 2
    else:
        line(True, "No settings file yet, so the cartoon demo will run")
    code = 0
    det = dict(cfg.get("detector") or {})
    if det.get("type", "yolox") == "yolox" and cfg:
        model = det.get("model", "models/yolox_tiny.onnx")
        if not os.path.exists(model) or os.path.getsize(model) < 1_000_000:
            line(False, "Detector model is missing or damaged: %s" % model)
            code = code or 3
    model = "models/yolox_tiny.onnx"
    if os.path.exists(model) and os.path.getsize(model) >= 1_000_000:
        try:
            import numpy as np
            from .detector import make_detector
            d = make_detector({"type": "yolox", "model": model, "device": det.get("device", "auto")})
            d.detect(np.zeros((360, 640, 3), np.uint8))
            line(True, "Person detector works, running on: %s" % d.device)
        except Exception as e:
            line(False, "Person detector cannot run: %s" % str(e).splitlines()[0])
            code = code or 3
    elif not cfg:
        line(False, "Detector model is missing or damaged: %s" % model)
        code = code or 3
    data = cfg.get("data_dir", "data")
    try:
        os.makedirs(data, exist_ok=True)
        probe = os.path.join(data, "write-test.tmp")
        with open(probe, "w") as f:
            f.write("ok")
        os.remove(probe)
        line(True, "Data folder is writable: %s" % data)
    except OSError as e:
        line(False, "Data folder is not writable: %s (%s)" % (data, e))
        code = code or 5
    web = cfg.get("web") or {}
    port = int(web.get("port", 8080))
    s = socket.socket()
    try:
        s.bind((web.get("host", "0.0.0.0"), port))
        line(True, "Port %d is free" % port)
    except OSError:
        line(False, "Port %d is already used by another program (or ShopGuard is still running)" % port)
        code = code or 4
    finally:
        s.close()
    for c in cfg.get("cameras") or []:
        src = c.get("source")
        cap = cv2.VideoCapture(int(src) if str(src).isdigit() else src)
        ok = cap.isOpened() and cap.read()[0]
        cap.release()
        line(bool(ok), "Camera '%s' %s" % (c.get("name"), "gives a picture" if ok else "could not be opened: check its address, user name and password"))
        if not ok:
            code = code or 6
    return code


def main():
    ap = argparse.ArgumentParser(description="ShopGuard: offline shop theft alerts from CCTV")
    ap.add_argument("--config", default=None, help="settings file (default: config.yaml)")
    ap.add_argument("--demo", action="store_true", help="make the cartoon demo video and run it")
    ap.add_argument("--exit-when-done", action="store_true", help="stop after video files finish (for tests)")
    ap.add_argument("--no-web", action="store_true")
    ap.add_argument("--check", action="store_true", help="test this installation and the settings, then exit")
    ap.add_argument("--version", action="version", version="ShopGuard " + __version__)
    args = ap.parse_args()
    if args.check:
        raise SystemExit(check(args.config or "config.yaml"))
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
