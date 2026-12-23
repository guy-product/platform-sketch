"""python3 -m platform_sketch research example.com | design DIR | crop DIR ITEM x,y,w,h | start DIR | build DIR | check DIR"""
import argparse
import json
import shutil
import sys
from pathlib import Path

from .build import SketchError, build


def main(argv=None):
    ap = argparse.ArgumentParser(prog="platform_sketch", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("research", help="read the public pages, pictures and videos")
    r.add_argument("domain")
    r.add_argument("--out", help="folder for this company; default sketches/<domain>")
    r.add_argument("--name", help="the company's name, when it differs from the domain")
    r.add_argument("--page", action="append", default=[], help="another public page to read, such as a review or press page; repeatable")
    r.add_argument("--video", action="append", default=[], help="a YouTube id known to be about this company; repeatable")
    r.add_argument("--max-pages", type=int, default=120)
    r.add_argument("--max-images", type=int, default=1000)
    r.add_argument("--max-videos", type=int, default=6)
    r.add_argument("--no-browser", action="store_true", help="skip page screenshots")
    for name, text in (("design", "read colors and layout from every picture"), ("start", "write a generic sketch.json to edit"),
                       ("build", "check the proof and write the example"), ("check", "open the example and use it")):
        sub.add_parser(name, help=text).add_argument("dir")
    c = sub.add_parser("crop", help="cut the product out of a larger picture")
    c.add_argument("dir")
    c.add_argument("item", help="as listed in todo.json, such as screens/00-example.png")
    c.add_argument("box", help="x,y,width,height in the picture's own pixels")
    a = ap.parse_args(argv)
    for out in (sys.stdout, sys.stderr):  # Windows consoles may not be UTF-8
        if hasattr(out, "reconfigure"):
            out.reconfigure(encoding="utf-8", errors="replace")
    if a.cmd == "research":
        from .research import research
        out = a.out or str(Path("sketches") / a.domain.split("//")[-1].split("/")[0])
        done = research(a.domain, out, a.name, a.page, a.max_pages, a.max_images, a.max_videos, not a.no_browser, own_videos=a.video)
        done["not_read"] = len(done["not_read"])
        print(json.dumps(done, indent=1))
        return 0 if done["pages_read"] else 1
    if a.cmd == "design":
        from .design import design
        print(json.dumps(design(a.dir), indent=1))
    elif a.cmd == "crop":
        from .design import crop
        print(crop(a.dir, a.item, [int(v) for v in a.box.split(",")]))
    elif a.cmd == "start":
        f = Path(a.dir) / "sketch.json"
        if f.exists():
            print(f"{f} is already there; not replaced")
            return 1
        f.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(__file__).parent / "starter.json", f)
        print(f)
    elif a.cmd == "build":
        try:
            print(json.dumps(build(a.dir)))
        except SketchError as e:
            print(e, file=sys.stderr)
            return 1
        print(Path(a.dir) / "example" / "index.html")
    else:
        from .check import check
        r = check(a.dir)
        print(json.dumps(r, indent=1))
        return 0 if r["ok"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
