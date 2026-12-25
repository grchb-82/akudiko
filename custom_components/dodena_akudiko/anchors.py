"""Opt-in, short-lived observations and conservative 3-D position estimates."""
from dataclasses import dataclass
import math
import time

MAX_AGE = 40.0
# A call may still go to the pod that received a person up to this long ago.
RECENT_AGE = 600.0


@dataclass(frozen=True)
class Sample:
    anchor: str
    beacon: str
    coordinates: tuple[float, float, float] | None
    rssi: float
    mean: float
    offset: float
    received: float


def distance(rssi: float, reference: float, exponent: float) -> float:
    return 10 ** ((reference-rssi)/(10*exponent))


def solve3(matrix, rhs):
    """Pivoted elimination; reject poorly constrained geometry."""
    rows = [list(row) + [rhs[i]] for i, row in enumerate(matrix)]
    scale = max(abs(v) for row in matrix for v in row)
    if not scale:
        return None
    for col in range(3):
        pivot = max(range(col, 3), key=lambda i: abs(rows[i][col]))
        if abs(rows[pivot][col]) < scale*0.02:
            return None
        rows[col], rows[pivot] = rows[pivot], rows[col]
        divisor = rows[col][col]
        rows[col] = [v/divisor for v in rows[col]]
        for i in range(3):
            if i != col:
                factor = rows[i][col]
                rows[i] = [a-factor*b for a,b in zip(rows[i],rows[col])]
    return tuple(row[-1] for row in rows)


class Anchors:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.samples: dict[tuple[str, str], Sample] = {}
        self.last: dict[str, float] = {}  # latest reception of a beacon by any anchor
        self.heard: dict[tuple[str, str], tuple[float, float]] = {}  # (anchor, beacon) -> time, level

    def record(self, anchor, beacon, coordinates, rssi, offset=0):
        if not math.isfinite(rssi) or not -127 <= rssi <= 0 or not math.isfinite(offset):
            self.samples.pop((anchor, beacon), None)
            return
        coords = tuple(coordinates) if coordinates is not None else None
        if coords is not None and (len(coords)!=3 or not all(math.isfinite(x) for x in coords)):
            return
        now = self.clock()
        old = self.samples.get((anchor, beacon))
        average = .75*old.mean+.25*rssi if old and now-old.received < MAX_AGE and old.coordinates==coords else rssi
        self.samples[anchor,beacon] = Sample(anchor,beacon,coords,rssi,average,offset,now)
        self.last[beacon] = now
        self.heard[anchor, beacon] = now, rssi + offset

    def latest_anchor(self, beacons, anchors) -> str | None:
        """Anchor that received one of these beacons last, within RECENT_AGE.

        Of receptions that are about equally recent the strongest one counts.
        """
        now = self.clock()
        found = [(at, level, anchor) for (anchor, beacon), (at, level) in self.heard.items()
                 if beacon in beacons and anchor in anchors and 0 <= now - at <= RECENT_AGE]
        if not found:
            return None
        newest = max(at for at, _, _ in found)
        return max((level, anchor) for at, level, anchor in found if newest - at <= MAX_AGE)[1]

    def fresh(self, beacon=None):
        now = self.clock()
        for key, sample in list(self.samples.items()):
            if not 0 <= now-sample.received <= MAX_AGE:
                del self.samples[key]
        return [s for s in self.samples.values() if beacon is None or s.beacon==beacon]

    def position(self, beacon, calibration):
        if not calibration.get("calibrated"):
            return None
        reference, exponent = calibration.get("reference"), calibration.get("exponent")
        if not isinstance(reference,(float,int)) or not isinstance(exponent,(float,int)):
            return None
        if not -100 <= reference <= -20 or not 1.5 <= exponent <= 5:
            return None
        samples = [s for s in self.fresh(beacon) if s.coordinates is not None]
        if len(samples)<4 or max(s.received for s in samples)-min(s.received for s in samples)>20:
            return None
        ranges = [distance(s.mean+s.offset,reference,exponent) for s in samples]
        if any(not .1 <= r <= 25 for r in ranges):
            return None
        base = samples[0].coordinates
        rows, rhs = [], []
        for s,r in zip(samples[1:],ranges[1:]):
            rows.append([2*(x-y) for x,y in zip(s.coordinates,base)])
            rhs.append(sum(x*x-y*y for x,y in zip(s.coordinates,base))+ranges[0]**2-r**2)
        matrix = [[sum(row[i]*row[j] for row in rows) for j in range(3)] for i in range(3)]
        vector = [sum(row[i]*b for row,b in zip(rows,rhs)) for i in range(3)]
        pos = solve3(matrix,vector)
        if pos is None:
            return None
        errors = [abs(math.dist(pos,s.coordinates)-r) for s,r in zip(samples,ranges)]
        if max(errors)>1.0 or any(not min(s.coordinates[i] for s in samples)-.5<=pos[i]<=max(s.coordinates[i] for s in samples)+.5 for i in range(3)):
            return None
        return pos

    def clear(self, registered=()):
        """Forget all measurements; registered beacons keep their last reception."""
        self.samples.clear()
        self.heard = {key: value for key, value in self.heard.items() if key[1] in registered}
        self.last = {beacon: at for beacon, at in self.last.items() if beacon in registered}
