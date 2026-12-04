import argparse, datetime, json, sys

from . import config, pipeline, publish as pub, release
from .store import Store


def main():
    ap = argparse.ArgumentParser(prog="regqa")
    ap.add_argument("command", choices=["run", "release", "publish", "all"])
    ap.add_argument("--config")
    a = ap.parse_args()
    cfg, store, now = config.load(a.config), Store("."), datetime.datetime.utcnow()
    code = 0
    if a.command in ("run", "all"):
        print(json.dumps(pipeline.run(cfg, store, pipeline.make_client(cfg), now)))
    if a.command in ("release", "all"):
        print(json.dumps(release.build(cfg, store, now)))
    if a.command in ("publish", "all"):
        msg = pub.publish(cfg, store)
        print(msg)
        code = 1 if "failed" in msg else 0
    sys.exit(code)
