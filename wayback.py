#!/usr/bin/env python
"""Fill wayback_url in catalog.json from the Internet Archive (standard library only).

For each entry with an official_url and an empty wayback_url:
  1. ask https://archive.org/wayback/available?url=<url> for an existing snapshot;
  2. if none, request https://web.archive.org/save/<url>, then ask again.
Requests are spaced 6 seconds apart. On HTTP 429 or 5xx (or a network /
protocol error) the script waits 60 seconds and retries once, then skips the
entry. Availability responses of an unexpected shape, a snapshot URL that is
not a web.archive.org address, or a non-2xx recorded status are skipped (logged).
Each result is written by re-reading the catalog and setting only that entry's
wayback_url, via a unique temp file. This assumes a single run at a time: a
lock file (wayback.lock, next to the catalog) makes a second concurrent run
exit with code 1. Edits to other fields or entries made meanwhile (e.g. by
hand in an editor) are merged in, but an edit saved during the instant of the
re-read/replace itself can still be lost, so avoid editing while it runs.

  python wayback.py                 # update catalog.json
  python wayback.py --pdf           # also ask the Archive to save our own PDF URLs
                                    # (logged only, not written to the catalog)
  python wayback.py --catalog X     # use another catalog file
"""
import argparse
import http.client
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
BASE_URL = "https://repokr.github.io/doc/"
USER_AGENT = "Mozilla/5.0 (compatible; catalog-wayback-script/1.0)"
DELAY = 6
RETRY_WAIT = 60
TIMEOUT = 120

_last = [0.0]


class Skip(Exception):
    pass


def _pause():
    wait = DELAY - (time.monotonic() - _last[0])
    if wait > 0:
        time.sleep(wait)


def fetch(url):
    """GET url with spacing and one retry on 429/5xx. Returns (final_url, headers, body)."""
    for attempt in (1, 2):
        _pause()
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                body = resp.read()
                _last[0] = time.monotonic()
                return resp.geturl(), resp.headers, body
        except urllib.error.HTTPError as ex:
            _last[0] = time.monotonic()
            if ex.code == 429 or 500 <= ex.code < 600:
                if attempt == 1:
                    print(f"    HTTP {ex.code}; waiting {RETRY_WAIT}s and retrying once")
                    time.sleep(RETRY_WAIT)
                    continue
                raise Skip(f"HTTP {ex.code} after retry")
            raise Skip(f"HTTP {ex.code}")
        except (urllib.error.URLError, TimeoutError, OSError,
                http.client.HTTPException) as ex:
            # HTTPException covers protocol/read failures such as IncompleteRead
            # and RemoteDisconnected that are not OSError subclasses.
            _last[0] = time.monotonic()
            if attempt == 1:
                print(f"    network error ({ex}); waiting {RETRY_WAIT}s and retrying once")
                time.sleep(RETRY_WAIT)
                continue
            raise Skip(f"network error after retry: {ex}")
    raise Skip("unreachable")


def to_https(u):
    return "https://" + u[len("http://"):] if u.startswith("http://") else u


def available(url):
    q = "https://archive.org/wayback/available?url=" + urllib.parse.quote(url, safe="")
    _, _, body = fetch(q)
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError:
        raise Skip("availability API returned non-JSON")
    return parse_available(data)


SNAPSHOT_RE = re.compile(r"^https?://web\.archive\.org/web/\d+")


def parse_available(data):
    """Validate an availability-API JSON value. Returns a snapshot URL, '' for
    'no snapshot', or raises Skip if the response has an unexpected shape."""
    if not isinstance(data, dict):
        raise Skip(f"availability API: unexpected response type {type(data).__name__}")
    if "archived_snapshots" not in data:
        raise Skip("availability API: response has no 'archived_snapshots'")
    snaps = data["archived_snapshots"]
    if not isinstance(snaps, dict):
        raise Skip(f"availability API: 'archived_snapshots' is {type(snaps).__name__}, not an object")
    closest = snaps.get("closest")
    if closest is None:
        return ""
    if not isinstance(closest, dict):
        raise Skip(f"availability API: 'closest' is {type(closest).__name__}, not an object")
    if closest.get("available") is not True:
        return ""
    url = closest.get("url")
    if not isinstance(url, str) or not SNAPSHOT_RE.match(url):
        raise Skip(f"availability API: snapshot url is not a web.archive.org address: {url!r}")
    if "status" in closest:
        status = str(closest["status"]).strip()
        if not re.fullmatch(r"2\d\d", status):
            raise Skip(f"availability API: snapshot status {status!r} is not 2xx")
    return to_https(url)


def save(url):
    """Ask the Archive to save url. Returns a snapshot URL if the response reveals one."""
    final, headers, _ = fetch("https://web.archive.org/save/" + url)
    loc = headers.get("Content-Location") or ""
    if loc.startswith("/web/"):
        return "https://web.archive.org" + loc
    if re.match(r"^https?://web\.archive\.org/web/\d+", final):
        return to_https(final)
    return ""


def archive(url):
    snap = available(url)
    if snap:
        return snap, "existing"
    print("    no snapshot yet; requesting save")
    snap = save(url)
    if snap:
        return snap, "saved"
    snap = available(url)
    if snap:
        return snap, "saved"
    raise Skip("save requested but no snapshot reported yet (try again later)")


class Conflict(Exception):
    pass


def write_catalog(path, data):
    """Write data to path atomically via a unique temp file in the same folder."""
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def merge_wayback(path, file_name, official_url, snap):
    """Re-read the catalog from disk and set wayback_url on the one matching
    entry only, so edits made to other fields/entries since the run started
    are merged in (single-run assumption; see the lock in main()).
    Raises Conflict if that entry changed meanwhile."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            current = json.load(fh)
    except (OSError, ValueError) as ex:
        raise Conflict(f"cannot re-read catalog before writing: {ex}")
    if not isinstance(current, list):
        raise Conflict("catalog on disk is no longer a JSON array")
    matches = [e for e in current if isinstance(e, dict) and e.get("file") == file_name]
    if len(matches) != 1:
        raise Conflict(f"entry '{file_name}' found {len(matches)} times in the catalog on disk")
    entry = matches[0]
    if entry.get("official_url") != official_url:
        raise Conflict("official_url was changed on disk meanwhile")
    if entry.get("wayback_url"):
        raise Conflict(f"wayback_url was already filled on disk: {entry['wayback_url']}")
    entry["wayback_url"] = snap
    write_catalog(path, current)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catalog", default=os.path.join(ROOT, "catalog.json"))
    ap.add_argument("--pdf", action="store_true", help="also request saves of our own PDF URLs (log only)")
    args = ap.parse_args(argv)

    lock = acquire_lock(args.catalog)
    if lock is None:
        return 1
    try:
        return run(args)
    finally:
        release_lock(lock)


LOCK_NAME = "wayback.lock"


def acquire_lock(catalog_path):
    """Create wayback.lock next to the catalog exclusively and write our PID.
    Returns the lock path, or None (after printing a message) if it exists."""
    path = os.path.join(os.path.dirname(os.path.abspath(catalog_path)), LOCK_NAME)
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        print(f"{path} exists: another run is in progress (or a stale lock: delete {LOCK_NAME})",
              file=sys.stderr)
        return None
    try:
        os.write(fd, (str(os.getpid()) + "\n").encode("ascii"))
    finally:
        os.close(fd)
    return path


def release_lock(path):
    try:
        os.remove(path)
    except OSError as ex:
        print(f"WARNING: could not delete {path}: {ex}", file=sys.stderr)


def run(args):
    with open(args.catalog, "r", encoding="utf-8") as fh:
        data = json.load(fh)

    todo = [e for e in data if e.get("official_url") and not e.get("wayback_url")]
    print(f"{len(todo)} entries need a Wayback link")
    ok = fail = 0
    for i, e in enumerate(todo, 1):
        url = e["official_url"]
        print(f"[{i}/{len(todo)}] {e.get('file')}  {url}")
        try:
            snap, how = archive(url)
        except Skip as ex:
            fail += 1
            print(f"    FAILED: {ex}")
            continue
        try:
            merge_wayback(args.catalog, e.get("file"), url, snap)
        except Conflict as ex:
            fail += 1
            print(f"    NOT WRITTEN ({ex}); snapshot was {snap}")
            continue
        e["wayback_url"] = snap
        ok += 1
        print(f"    OK ({how}): {snap}")

    pok = pfail = 0
    if args.pdf:
        files = [e["file"] for e in data if e.get("file")]
        print(f"\nRequesting saves of {len(files)} PDF URLs on {BASE_URL}")
        for i, name in enumerate(files, 1):
            url = BASE_URL + urllib.parse.quote(name)
            print(f"[{i}/{len(files)}] {url}")
            try:
                snap = save(url)
                pok += 1
                print(f"    OK: {snap or 'save requested'}")
            except Skip as ex:
                pfail += 1
                print(f"    FAILED: {ex}")

    print(f"\nDone. catalog: {ok} succeeded, {fail} failed")
    if args.pdf:
        print(f"PDF saves: {pok} succeeded, {pfail} failed")
    return 0 if fail == 0 and pfail == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
