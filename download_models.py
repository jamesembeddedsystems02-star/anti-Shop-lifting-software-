"""One-time download of the person detector. After this, ShopGuard needs no internet.

YOLOX-Tiny, Apache-2.0, from the official YOLOX GitHub release.
"""
import os
import urllib.request

URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx"
DEST = os.path.join("models", "yolox_tiny.onnx")

if __name__ == "__main__":
    os.makedirs("models", exist_ok=True)
    if os.path.exists(DEST) and os.path.getsize(DEST) > 1_000_000:
        print("Already there:", DEST)
    else:
        print("Downloading", URL)
        urllib.request.urlretrieve(URL, DEST)
        print("Saved", DEST, "(%.1f MB)" % (os.path.getsize(DEST) / 1e6))
