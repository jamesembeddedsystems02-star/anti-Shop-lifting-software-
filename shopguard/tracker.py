"""A small IoU tracker: gives each detected person a number that stays the same from frame to frame."""


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0:
        return 0.0
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


class Track:
    __slots__ = ("id", "box", "hits", "missed")

    def __init__(self, tid, box):
        self.id, self.box, self.hits, self.missed = tid, box, 1, 0

    @property
    def foot(self):
        """Bottom-centre of the box: where the person stands on the floor."""
        return ((self.box[0] + self.box[2]) / 2.0, self.box[3])


class Tracker:
    def __init__(self, min_iou=0.15, max_missed=8, min_hits=2):
        self.min_iou, self.max_missed, self.min_hits = min_iou, max_missed, min_hits
        self.tracks, self.next_id = [], 1

    def update(self, dets):
        pairs = []
        for ti, t in enumerate(self.tracks):
            for di, d in enumerate(dets):
                v = iou(t.box, d)
                if v >= self.min_iou:
                    pairs.append((v, ti, di))
        pairs.sort(reverse=True)
        used_t, used_d = set(), set()
        for v, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti)
            used_d.add(di)
            t = self.tracks[ti]
            t.box, t.hits, t.missed = tuple(dets[di][:4]), t.hits + 1, 0
        for ti, t in enumerate(self.tracks):
            if ti not in used_t:
                t.missed += 1
        for di, d in enumerate(dets):
            if di not in used_d:
                self.tracks.append(Track(self.next_id, tuple(d[:4])))
                self.next_id += 1
        self.tracks = [t for t in self.tracks if t.missed <= self.max_missed]
        return [t for t in self.tracks if t.hits >= self.min_hits and t.missed == 0]
