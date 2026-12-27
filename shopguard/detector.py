"""Person detectors. All run fully offline.

yolox  - YOLOX ONNX model on CPU through ONNX Runtime (Apache-2.0 model). Recommended.
hog    - OpenCV's built-in HOG people detector. No model file needed. Weak, last resort.
motion - Background subtraction. Finds anything that moves. For the demo video and tests.

Each detector returns a list of (x1, y1, x2, y2, score) boxes in pixels.
"""
import cv2
import numpy as np


class YoloxDetector:
    always = False

    def __init__(self, model, conf=0.4, nms=0.45, threads=2):
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = int(threads)
        self.sess = ort.InferenceSession(model, so, providers=["CPUExecutionProvider"])
        inp = self.sess.get_inputs()[0]
        self.name = inp.name
        self.size = int(inp.shape[2]) if isinstance(inp.shape[2], int) else 416
        self.conf, self.nms = float(conf), float(nms)
        grids, strides = [], []
        for s in (8, 16, 32):
            n = self.size // s
            xv, yv = np.meshgrid(np.arange(n), np.arange(n))
            grids.append(np.stack((xv, yv), 2).reshape(-1, 2))
            strides.append(np.full((n * n, 1), s))
        self.grid = np.concatenate(grids).astype(np.float32)
        self.stride = np.concatenate(strides).astype(np.float32)

    def detect(self, frame):
        h, w = frame.shape[:2]
        r = min(self.size / h, self.size / w)
        img = np.full((self.size, self.size, 3), 114, np.uint8)
        rs = cv2.resize(frame, (max(1, int(w * r)), max(1, int(h * r))))
        img[: rs.shape[0], : rs.shape[1]] = rs
        blob = img.transpose(2, 0, 1)[None].astype(np.float32)
        out = self.sess.run(None, {self.name: blob})[0][0]
        score = out[:, 4] * out[:, 5]                     # objectness x "person" class
        keep = score > self.conf
        if not keep.any():
            return []
        out, score = out[keep], score[keep]
        xy = (out[:, :2] + self.grid[keep]) * self.stride[keep]
        wh = np.exp(out[:, 2:4]) * self.stride[keep]
        x1y1 = (xy - wh / 2) / r
        boxes = np.concatenate([x1y1, wh / r], 1)         # x, y, w, h
        idx = cv2.dnn.NMSBoxes(boxes.tolist(), score.tolist(), self.conf, self.nms)
        res = []
        for i in np.array(idx).reshape(-1):
            x, y, bw, bh = boxes[i]
            res.append((float(x), float(y), float(x + bw), float(y + bh), float(score[i])))
        return res


class HogDetector:
    always = False

    def __init__(self, **_):
        self.hog = cv2.HOGDescriptor()
        self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def detect(self, frame):
        rects, weights = self.hog.detectMultiScale(frame, winStride=(8, 8), padding=(8, 8), scale=1.05)
        return [(float(x), float(y), float(x + w), float(y + h), float(s))
                for (x, y, w, h), s in zip(rects, np.array(weights).reshape(-1)) if s > 0.3]


class MotionDetector:
    always = True          # background model needs every frame

    def __init__(self, min_area=0.004, **_):
        self.bg = cv2.createBackgroundSubtractorMOG2(history=500, varThreshold=40, detectShadows=False)
        self.min_area = float(min_area)
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))

    def detect(self, frame):
        mask = self.bg.apply(frame, learningRate=0.0003)   # slow, so a person standing still stays visible
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, self.kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, self.kernel)
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        area = frame.shape[0] * frame.shape[1]
        res = []
        for c in cnts:
            if cv2.contourArea(c) < self.min_area * area:
                continue
            x, y, w, h = cv2.boundingRect(c)
            res.append((float(x), float(y), float(x + w), float(y + h), 1.0))
        return res


def make_detector(cfg):
    cfg = dict(cfg or {})
    kind = cfg.pop("type", "yolox")
    if kind == "yolox":
        return YoloxDetector(cfg.get("model", "models/yolox_tiny.onnx"), cfg.get("conf", 0.4),
                             cfg.get("nms", 0.45), cfg.get("threads", 2))
    if kind == "hog":
        return HogDetector()
    if kind == "motion":
        return MotionDetector(cfg.get("min_area", 0.004))
    raise ValueError("unknown detector type: %s" % kind)
