#!/usr/bin/env python3
"""
dyt serve — expose a local video directory over the LAN (read-only) for the TV app.

Usage:
    dyt serve [DIR] [-p 8765] [--bind 0.0.0.0] [--no-beacon]

Endpoints:
    GET /                 plain web page, click to play in a browser
    GET /api/library      collections/videos as JSON (two directory levels max)
    GET /media/<relpath>  video file with Range support (seeking works)

Also broadcasts a UDP beacon every 2 seconds on port 41234:
    {"app":"dyt-serve","url":...}
The TV app's "LAN" page uses it to discover the server, no manual IP entry.

Read-only, no auth. Intended for a trusted home network only.
"""

import argparse
import html
import json
import mimetypes
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlparse

VIDEO_EXT = {".mp4", ".mkv", ".webm", ".m4v", ".mov", ".ts", ".avi", ".flv", ".wmv"}
BEACON_PORT = 41234
BEACON_INTERVAL = 2.0

# Playback progress, keyed by path relative to the library root.
PROGRESS = {}
PROGRESS_LOCK = threading.Lock()
PROGRESS_FILE = os.path.expanduser("~/.local/share/dyt/progress.json")


def load_progress(path: str):
    global PROGRESS
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            PROGRESS = data
    except (OSError, ValueError):
        PROGRESS = {}


def save_progress(path: str):
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with PROGRESS_LOCK:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(PROGRESS, f, ensure_ascii=False)
        os.replace(tmp, path)
    except OSError as e:
        sys.stderr.write(f"progress save failed: {e}\n")


# ---------------------------------------------------------------- scanning
def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def video_files(d: str):
    try:
        names = os.listdir(d)
    except OSError:
        return []
    out = []
    for n in names:
        if n.startswith("."):
            continue
        p = os.path.join(d, n)
        if os.path.isfile(p) and os.path.splitext(n)[1].lower() in VIDEO_EXT:
            out.append(n)
    out.sort(key=natural_key)
    return out


def video_entry(root: str, path: str):
    rel = os.path.relpath(path, root).replace(os.sep, "/")
    entry = {
        "name": os.path.splitext(os.path.basename(path))[0],
        "file": os.path.basename(path),
        "path": rel,
        "size": os.path.getsize(path),
        "url": "/media/" + quote(rel),
    }
    with PROGRESS_LOCK:
        p = PROGRESS.get(rel)
    if isinstance(p, dict):
        entry["progress"] = {
            "position": float(p.get("position") or 0),
            "duration": float(p.get("duration") or 0),
            "updated": float(p.get("updated") or 0),
        }
    # yt-dlp --write-thumbnail writes <stem>.jpg next to the video
    stem = os.path.splitext(path)[0]
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        cand = stem + ext
        if os.path.isfile(cand):
            entry["thumb"] = "/media/" + quote(os.path.relpath(cand, root).replace(os.sep, "/"))
            break
    return entry


def scan_library(root: str):
    """Two levels max: root/collection/videos, or root/group/collection/videos.

    Rule: any directory that directly contains video files is one collection;
    anything deeper than two levels is ignored.
    """
    collections = []
    root_videos = video_files(root)
    if root_videos:
        collections.append({
            "name": os.path.basename(os.path.abspath(root)) or "Unsorted",
            "group": "",
            "path": "",
            "videos": [video_entry(root, os.path.join(root, f)) for f in root_videos],
        })

    try:
        level1 = sorted((n for n in os.listdir(root)
                         if not n.startswith(".") and os.path.isdir(os.path.join(root, n))),
                        key=natural_key)
    except OSError:
        level1 = []

    for d1 in level1:
        p1 = os.path.join(root, d1)
        vids = video_files(p1)
        if vids:
            collections.append({
                "name": d1,
                "group": "",
                "path": d1,
                "videos": [video_entry(root, os.path.join(p1, f)) for f in vids],
            })
            continue
        # Second level: d1 is just a group (channel etc.), its children are collections.
        try:
            level2 = sorted((n for n in os.listdir(p1)
                             if not n.startswith(".") and os.path.isdir(os.path.join(p1, n))),
                            key=natural_key)
        except OSError:
            level2 = []
        for d2 in level2:
            p2 = os.path.join(p1, d2)
            vids2 = video_files(p2)
            if vids2:
                collections.append({
                    "name": d2,
                    "group": d1,
                    "path": f"{d1}/{d2}",
                    "videos": [video_entry(root, os.path.join(p2, f)) for f in vids2],
                })

    total = sum(len(c["videos"]) for c in collections)
    return {"root": os.path.abspath(root), "collections": collections,
            "collectionCount": len(collections), "videoCount": total}


# ---------------------------------------------------------------- HTTP
class Server(ThreadingHTTPServer):
    """HTTP server that stays quiet when a player disconnects mid-stream."""

    daemon_threads = True

    def handle_error(self, request, client_address):
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError,
                            BrokenPipeError, TimeoutError)):
            return  # TV paused/stopped playback and closed the socket: normal
        super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server_version = "dyt-serve/0.1"
    protocol_version = "HTTP/1.1"
    timeout = 30  # drop idle keep-alive connections
    root = "."

    def log_message(self, fmt, *args):  # keep it quiet except for errors
        if args and str(args[0]).startswith(("4", "5")):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def do_HEAD(self):
        self.route(head=True)

    def do_GET(self):
        self.route(head=False)

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/progress":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            data = json.loads(raw.decode("utf-8"))
            rel = str(data.get("path") or "").lstrip("/")
            pos = float(data.get("position") or 0)
            dur = float(data.get("duration") or 0)
        except (ValueError, UnicodeDecodeError):
            self.send_error(400)
            return
        if not rel or ".." in rel.split("/"):
            self.send_error(400)
            return
        with PROGRESS_LOCK:
            PROGRESS[rel] = {
                "position": max(0.0, pos),
                "duration": max(0.0, dur),
                "updated": time.time(),
            }
        save_progress(PROGRESS_FILE)
        self.send_json({"ok": True})

    def route(self, head: bool):
        path = urlparse(self.path).path
        if path == "/api/library":
            self.send_json(scan_library(self.root), head)
        elif path == "/api/progress":
            with PROGRESS_LOCK:
                self.send_json(dict(PROGRESS), head)
        elif path in ("/", "/index.html"):
            self.send_html(self.index_page(), head)
        elif path.startswith("/media/"):
            self.send_media(unquote(path[len("/media/"):]), head)
        else:
            self.send_error(404)

    def send_json(self, obj, head=False):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def send_html(self, text, head=False):
        body = text.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head:
            self.wfile.write(body)

    def send_media(self, rel: str, head=False):
        full = os.path.realpath(os.path.join(self.root, rel))
        if not full.startswith(os.path.realpath(self.root) + os.sep) or not os.path.isfile(full):
            self.send_error(404)
            return
        size = os.path.getsize(full)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        start, end = 0, size - 1
        status = 200
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
            if not m:
                self.send_error(416)
                return
            a, b = m.group(1), m.group(2)
            if a:
                start = int(a)
                if b:
                    end = min(int(b), size - 1)
            elif b:  # bytes=-N -> last N bytes
                start = max(0, size - int(b))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206

        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if head:
            return
        try:
            with open(full, "rb") as f:
                f.seek(start)
                remaining = end - start + 1
                while remaining > 0:
                    chunk = f.read(min(1 << 16, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def index_page(self):
        lib = scan_library(self.root)
        rows = []
        for c in lib["collections"]:
            title = html.escape(c["name"])
            group = html.escape(c["group"])
            head = f'<h2>{group + " / " if group else ""}{title} <span class="n">{len(c["videos"])} videos</span></h2>'
            items = "".join(
                f'<li><a href="{v["url"]}">{html.escape(v["name"])}</a>'
                f'<span class="sz">{v["size"] // 1048576} MB</span></li>'
                for v in c["videos"]
            )
            rows.append(f"{head}<ul>{items}</ul>")
        body = "".join(rows) or '<p class="empty">No video files found in this directory.</p>'
        return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>dyt serve</title>
<style>
 body{{background:#11131a;color:#f2f4f8;font:15px/1.6 -apple-system,sans-serif;margin:0;padding:24px}}
 h1{{font-size:20px;margin:0 0 4px}} .sub{{color:#9aa3b5;font-size:13px;margin-bottom:20px}}
 h2{{font-size:16px;margin:22px 0 8px}} .n{{color:#9aa3b5;font-size:12px;font-weight:400}}
 ul{{list-style:none;padding:0;margin:0}} li{{display:flex;gap:12px;padding:6px 10px;border-radius:8px}}
 li:hover{{background:#1e2130}} a{{color:#00a1d6;text-decoration:none;flex:1}}
 .sz{{color:#9aa3b5;font-size:12px}} .empty{{color:#9aa3b5}}
</style>
<h1>dyt serve</h1>
<div class="sub">{html.escape(lib["root"])} · {lib["collectionCount"]} collections · {lib["videoCount"]} videos</div>
{body}
</html>"""


# ---------------------------------------------------------------- discovery
def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("223.5.5.5", 53))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def beacon_loop(port: int, name: str, stop: threading.Event):
    payload = json.dumps({
        "app": "dyt-serve", "v": 1, "name": name,
        "url": f"http://{lan_ip()}:{port}",
    }, ensure_ascii=False).encode()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    while not stop.is_set():
        try:
            sock.sendto(payload, ("255.255.255.255", BEACON_PORT))
        except OSError:
            pass
        stop.wait(BEACON_INTERVAL)
    sock.close()


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(prog="dyt serve", description="read-only LAN video server")
    ap.add_argument("dir", nargs="?", default=os.path.expanduser("~/Movies/YouTube"))
    ap.add_argument("-p", "--port", type=int, default=8765)
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--no-beacon", action="store_true", help="do not send UDP discovery beacons")
    ap.add_argument("--state", default=os.path.expanduser("~/.local/share/dyt/progress.json"),
                    help="playback progress file")
    args = ap.parse_args()

    global PROGRESS_FILE
    PROGRESS_FILE = os.path.abspath(os.path.expanduser(args.state))
    load_progress(PROGRESS_FILE)

    root = os.path.abspath(os.path.expanduser(args.dir))
    if not os.path.isdir(root):
        sys.exit(f"not a directory: {root}")

    Handler.root = root
    httpd = Server((args.bind, args.port), Handler)

    ip = lan_ip()
    print(f"root:  {root}")
    print(f"tv:    http://{ip}:{args.port}")
    print(f"local: http://127.0.0.1:{args.port}")
    print("Ctrl-C to stop")

    stop = threading.Event()
    if not args.no_beacon:
        threading.Thread(target=beacon_loop,
                         args=(args.port, socket.gethostname(), stop), daemon=True).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        stop.set()
        httpd.server_close()


if __name__ == "__main__":
    main()
