"""Pin downloads to verified bytes. The cache is private to this checkout."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".marlene"
MAVEN = "https://repo.maven.apache.org/maven2/"
LIBRARIES = {
    "nz/ac/waikato/cms/moa/moa/2018.6.0/moa-2018.6.0.jar":
        "8445e43e55c53dd05fdd664f7b791f903aca84cd4962e4940530fb732a655457",
    "nz/ac/waikato/cms/weka/weka-dev/3.9.2/weka-dev-3.9.2.jar":
        "efc12171fdc5a3a1733f586c55de36666ec330d12001f67a808ff6c603a69815",
    "org/apache/commons/commons-lang3/3.12.0/commons-lang3-3.12.0.jar":
        "d919d904486c037f8d193412da0c92e22a9fa24230b9d67a57855c5c31c7e94e",
}
YEAST = ("https://raw.githubusercontent.com/nino2222/gooweml/"
         "f931f8d5eea99dee0b12677d4ab96f0f138127d1/datasets/Yeast.arff",
         "71ffb9a0992d01b3387ef72203f44fb006e51ff79ca00c3ed57bb5e04d154d6d")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(url, expected):
    CACHE.mkdir(exist_ok=True)
    dest = CACHE / url.rsplit("/", 1)[1]
    if dest.exists():
        if digest(dest) != expected:
            raise ValueError(f"SHA-256 mismatch. Check or remove {dest} and retry.")
        return dest
    print(f"Downloading {dest.name} ...", flush=True)
    with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as tmp:
        path = Path(tmp.name)
    try:
        try:
            with urllib.request.urlopen(url, timeout=90) as response, path.open("wb") as f:
                shutil.copyfileobj(response, f)
        except urllib.error.URLError:
            if not shutil.which("curl"):
                raise
            subprocess.run(["curl", "-fsSL", "--max-time", "120", "--retry", "2", "-o", str(path), url],
                           check=True)
        if digest(path) != expected:
            raise ValueError(f"Unexpected content from {url}. File discarded.")
        path.replace(dest)
    finally:
        path.unlink(missing_ok=True)
    return dest


def build(classes, tests=False):
    for tool in ("java", "javac"):
        if not shutil.which(tool):
            raise ValueError(f"Missing {tool}. Install a JDK (17 or newer) and put its bin folder on PATH.")
    jars = [fetch(MAVEN + name, sha) for name, sha in LIBRARIES.items()]
    sources = (sorted((ROOT / "learners").glob("*.java")) +
               [ROOT / "evaluation" / "Evaluation.java", ROOT / "cli" / "RunStream.java"])
    if tests:
        sources += [ROOT / "evaluation" / "SWEvaluation.java", ROOT / "tests" / "LeakageTest.java"]
    cp = os.pathsep.join(map(str, jars))
    cmd = ["javac", "-encoding", "UTF-8", "--release", "17", "-cp", cp, "-d", str(classes)]
    result = subprocess.run(cmd + list(map(str, sources)), capture_output=True, text=True)
    if result.returncode:
        raise ValueError("Compilation failed. Use JDK 17 or newer.\n" + result.stderr)
    return ["java", "-Xmx2g", "-cp", str(classes) + os.pathsep + cp]
