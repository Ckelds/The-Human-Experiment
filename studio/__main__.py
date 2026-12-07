"""The Human Experiment studio (built on the owner's shared video pipeline).

  python -m studio research-check <slug>                  confirm every claim's evidence in its paper's full text
  python -m studio check <slug> --script short.json        claims, numbers, rights, labels (blocks rendering)
  python -m studio make <slug> --script short.json [--dry] [--skip-voice] [--refresh]
  python -m studio review <slug> --script NAME [--findings f.json]   combined post-render review into REVIEW.md
  python -m studio archive list | approve <id> "<why>" | block <id> "<why>"
  python -m studio auth youtube                            once, on the owner's computer
  python -m studio channel setup|whoami
  python -m studio upload <slug> --script NAME             rendered job -> PRIVATE upload (refused while check blocks)
  python -m studio publish <slug> --script NAME [--at RFC3339]   only when every box in published/<job>.md is ticked
"""
from __future__ import annotations

import argparse
import sys

from . import archive, hx, ledger


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="studio", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("research-check"); p.add_argument("slug")
    p = sub.add_parser("check"); p.add_argument("slug"); p.add_argument("--script", required=True)
    p = sub.add_parser("make"); p.add_argument("slug"); p.add_argument("--script", required=True)
    p.add_argument("--skip-voice", action="store_true"); p.add_argument("--refresh", action="store_true")
    p.add_argument("--dry", action="store_true", help="voice + quality gate only, no render")
    p = sub.add_parser("review"); p.add_argument("slug"); p.add_argument("--script", required=True)
    p.add_argument("--findings")
    p = sub.add_parser("archive"); p.add_argument("action", choices=["list", "approve", "block"])
    p.add_argument("id", nargs="?"); p.add_argument("why", nargs="?")
    p = sub.add_parser("auth"); p.add_argument("service", choices=["youtube"])
    p = sub.add_parser("channel"); p.add_argument("action", choices=["setup", "whoami"])
    p = sub.add_parser("upload"); p.add_argument("slug"); p.add_argument("--script", required=True)
    p = sub.add_parser("publish"); p.add_argument("slug"); p.add_argument("--script", required=True)
    p.add_argument("--at")
    a = ap.parse_args(argv)

    if a.cmd == "auth":
        from . import youtube
        return youtube.authorize()
    if a.cmd in ("channel", "upload", "publish"):
        from . import channel, youtube
        if a.cmd == "channel" and a.action == "whoami":
            print(youtube.my_channels(), "configured:", channel.cfg()["youtube"]["channel_id"] or "(not set)")
        elif a.cmd == "channel":
            channel.setup()
        elif a.cmd == "upload":
            channel.upload(a.slug, a.script)
        else:
            channel.publish(a.slug, a.script, a.at)
        return
    if a.cmd == "research-check":
        probs = ledger.check(hx.episode_dir(a.slug) / "ledger.json")
        print("\n".join(probs) or "every claim's evidence found in its source")
        sys.exit(1 if probs else 0)
    if a.cmd == "check":
        probs, warns = hx.check(a.slug, a.script)
        for w in warns:
            print("warning:", w)
        for pr in probs:
            print("BLOCKING:", pr)
        print(f"{len(probs)} blocking, {len(warns)} warnings")
        sys.exit(1 if probs else 0)
    if a.cmd == "archive":
        reg = archive.registry()["assets"]
        if a.action == "list":
            for k, v in reg.items():
                print(f"{v['status']:8} {k:24} {v['license_code']:10} {v['source_page']}")
            return
        if not a.id or not a.why:
            raise SystemExit("approve/block need an id and a reason")
        archive.set_status(a.id, "approved" if a.action == "approve" else "blocked", a.why)
        return
    if a.cmd == "review":
        from . import review
        f = review.run(a.slug, a.script, a.findings)
        print(f"{len(f)} findings, {sum(x['severity'] == 'high' and x.get('status') != 'fixed' for x in f)} high open")
        return
    if a.cmd == "make":
        print(hx.make(a.slug, a.script, refresh=a.refresh, skip_voice=a.skip_voice, dry=a.dry))


if __name__ == "__main__":
    main()
