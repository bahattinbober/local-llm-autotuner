"""Make a publication copy of a harness JSON or JSONL file. The original is never changed.

    python experiments/sanitize.py SOURCE TARGET

Removes the names of background programs (their memory sizes stay) and replaces the home
directory and host name. Measurements are not touched.
"""

import json
import re
import socket
import sys
from pathlib import Path


def clean(value, key=None):
    if isinstance(value, dict):
        return {k: clean(v, k) for k, v in value.items()}
    if isinstance(value, list):
        if key == "external_top":
            return [f"program:{str(v).rpartition(':')[2]}" for v in value]
        return [clean(v) for v in value]
    if isinstance(value, str):
        for form in (str(Path.home()), Path.home().as_posix()):
            value = re.sub(re.escape(form), "%USERPROFILE%", value, flags=re.IGNORECASE)
        return re.sub(re.escape(socket.gethostname()), "<host>", value, flags=re.IGNORECASE)
    return value


def main(source, target):
    source, target = Path(source), Path(target)
    if target.exists():
        raise SystemExit(f"{target} already exists")
    text = source.read_text("utf-8")
    target.parent.mkdir(parents=True, exist_ok=True)
    if source.suffix == ".jsonl":
        out = "".join(json.dumps(clean(json.loads(line))) + "\n" for line in text.splitlines())
    else:
        out = json.dumps(clean(json.loads(text)), indent=1) + "\n"
    target.write_text(out, "utf-8", newline="\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
