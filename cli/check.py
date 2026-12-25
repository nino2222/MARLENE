"""Local regression checks. Only the three public dependencies are needed."""
import csv
import math
import subprocess

from cli.evaluate import evaluate
from cli.setup import ROOT


def check(java, work):
    target = ROOT / "examples" / "target.arff"
    source = ROOT / "examples" / "source.arff"

    def execute(method="brpw", data=target, sources=(), count=0, drift="none", reset="", error=None):
        path = work / "test.csv"
        cmd = java + ["marlene4.cli.RunStream", str(data), str(path), method, "1", str(count),
                      drift, reset] + list(map(str, sources))
        r = subprocess.run(cmd, text=True, capture_output=True)
        if error is not None:
            if not r.returncode or error not in r.stderr:
                raise AssertionError(f"Expected {error!r}, received {r.stderr!r}")
            return
        if r.returncode or r.stdout.strip() != f"120,3,{96 * len(sources)}":
            raise AssertionError(r.stderr + r.stdout)
        return path

    for method in ("br", "brpw"):
        path = execute(method)
        ref = subprocess.check_output(java + ["marlene4.learners.LeakageTest", str(path)], text=True)
        actual = evaluate(path, 120, 3, 7, 12)
        if not all(math.isclose(a, float(b), abs_tol=1e-12, rel_tol=0)
                   for a, b in zip(actual.values(), ref.strip().split(","))):
            raise AssertionError("Mismatch against SWEvaluation")
        print(f"PASS {method.upper()} sliding metrics vs. SWEvaluation")
    print("PASS condition and response columns, training labels, vote slots and caller inputs")
    with path.open() as f:
        predictions = list(csv.DictReader(f))
    changed = work / "changed.arff"
    header, body = target.read_text().split("@data\n")
    rows = body.splitlines()
    # Only flip the final target's labels. Training history and all features stay fixed.
    last = rows[-1].split(",")
    rows[-1] = ",".join([str(1-int(v)) for v in last[:3]] + last[3:])
    changed.write_text(header + "@data\n" + "\n".join(rows) + "\n")
    with execute(data=changed).open() as f:
        other = list(csv.DictReader(f))
    if predictions[-1]["truth"] == other[-1]["truth"] or any(
            a["prediction"] != b["prediction"] for a, b in zip(predictions, other)):
        raise AssertionError("Current truth changed a prediction")
    print("PASS flipping the last target's labels leaves every prediction unchanged")
    execute(sources=[source], reset="61:3")
    execute(drift="ddm")
    execute(count=2, error="Check -C")
    execute(reset="121:1", error="Reset after last target row")
    changed.write_text(header + "@data\n" + "?,0,1,0.3,0.4\n")
    execute(data=changed, error="Expected 0 or 1")
    print("PASS transfer, manual reset, MOA DDM, invalid label count, missing labels and late reset")
