"""Sliding G-Means in one pass, in the order emitted by RunStream."""
import csv
import math
from collections import deque


def gmean(tp, tn, positives, total):
    if positives == 0 or positives == total:
        return 0.0
    return math.sqrt((tp / positives) * (tn / (total - positives)))


def evaluate(path, n, labels, skip, window):
    if not 0 <= skip < n or window < 1:
        raise ValueError(f"Require 0 <= warmup < {n} and a positive window.")
    history = deque()
    tp, tn, pos = [0]*labels, [0]*labels, [0]*labels
    totals = [0.0, 0.0, 0.0]
    ls = 0.0
    count = 0
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        if next(reader, None) != ["row", "prediction", "truth"]:
            raise ValueError("Invalid prediction header")
        for count, (number, prediction, truth) in enumerate(reader, 1):
            if (count != int(number) or len(prediction) != labels or len(truth) != labels
                    or set(prediction + truth) - set("01")):
                raise ValueError(f"Invalid prediction on row {count}")
            if count <= skip:
                continue
            p, y = int(prediction, 2), int(truth, 2)
            t, z = p & y, ((1 << labels) - 1) ^ (p | y)
            item = gmean(t.bit_count(), z.bit_count(), y.bit_count(), labels)
            history.append((t, z, y, item))
            ls += item
            old_t = old_z = old_y = 0
            if len(history) > window:
                old_t, old_z, old_y, old_item = history.popleft()
                ls -= old_item
            size = len(history)
            macro = 0.0
            for j in range(labels):
                tp[j] += ((t >> j) & 1) - ((old_t >> j) & 1)
                tn[j] += ((z >> j) & 1) - ((old_z >> j) & 1)
                pos[j] += ((y >> j) & 1) - ((old_y >> j) & 1)
                macro += gmean(tp[j], tn[j], pos[j], size)
            totals[0] += macro / labels
            totals[1] += gmean(sum(tp), sum(tn), sum(pos), size * labels)
            totals[2] += ls / size
    if count != n:
        raise ValueError(f"Expected {n} predictions, found {count}")
    return dict(zip(("macro", "micro", "ls"), (v / (n - skip) for v in totals)))
