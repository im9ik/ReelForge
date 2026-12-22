r"""
Openverse API client (https://api.openverse.org) - CC-licensed sound effects.
Bina login (anonymous) chalta hai; limit kam ho to client_id/secret openverse_auth.json mein daalein:
  {"client_id": "...", "client_secret": "..."}

Usage:
    python dub\openverse.py search "crowd murmur"           # results dikhao
    python dub\openverse.py get "crowd cheering" --n 2       # top results download (sfx_library\)
Library mein har file ke saath <name>.json (title, creator, licence, link) - credit ke liye.
"""
import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIB = HERE / "sfx_library"
AUTH = HERE / "openverse_auth.json"
API = "https://api.openverse.org/v1"
UA = "ai-video-dub/1.0"
_token = {"value": None, "exp": 0}


def _headers():
    h = {"User-Agent": UA}
    if AUTH.exists():
        if time.time() > _token["exp"]:
            creds = json.loads(AUTH.read_text(encoding="utf-8"))
            data = urllib.parse.urlencode({"grant_type": "client_credentials", **creds}).encode()
            with urllib.request.urlopen(urllib.request.Request(f"{API}/auth_tokens/token/", data=data,
                                                               headers={"User-Agent": UA}), timeout=30) as r:
                tok = json.loads(r.read())
            _token.update(value=tok["access_token"], exp=time.time() + tok.get("expires_in", 3600) - 60)
        h["Authorization"] = f"Bearer {_token['value']}"
    return h


def search(q, license="cc0,by", category=None, min_sec=2, max_sec=120, n=10):
    params = {"q": q, "license": license, "page_size": 20, "mature": "false"}
    if category:
        params["category"] = category
    url = f"{API}/audio/?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=_headers()), timeout=30) as r:
        res = json.loads(r.read())["results"]
    out = []
    for it in res:
        dur = (it.get("duration") or 0) / 1000
        ft = (it.get("filetype") or Path(urllib.parse.urlparse(it["url"]).path).suffix.lstrip(".")).lower()
        if min_sec <= dur <= max_sec and ft in {"mp3", "wav", "ogg", "flac"}:
            out.append({"id": it["id"], "title": it["title"], "creator": it.get("creator"),
                        "license": it["license"], "license_version": it.get("license_version"),
                        "license_url": it.get("license_url"), "page": it.get("foreign_landing_url"),
                        "provider": it.get("provider"), "url": it["url"], "filetype": ft, "duration": dur})
    return out[:n]


def download(item) -> Path:
    LIB.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", item["title"])[:50].strip("_") or "sound"
    dest = LIB / f"{safe}_{item['id'][:8]}.{item['filetype']}"
    if not dest.exists():
        req = urllib.request.Request(item["url"], headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read()
        if len(data) < 5000:
            raise RuntimeError(f"Download chhota/kharab: {item['title']}")
        dest.write_bytes(data)
        dest.with_suffix(".json").write_text(json.dumps(item, indent=1, ensure_ascii=False), encoding="utf-8")
    return dest


def get_sfx(q, n=1, **kw):
    """Library mein ho to wahi, warna Openverse se download."""
    LIB.mkdir(parents=True, exist_ok=True)
    tag = re.sub(r"[^a-z0-9]+", "_", q.lower())
    index = LIB / "index.json"
    idx = json.loads(index.read_text(encoding="utf-8")) if index.exists() else {}
    files = [LIB / f for f in idx.get(tag, []) if (LIB / f).exists()]
    if len(files) >= n:
        return files[:n]
    for it in search(q, n=n * 3, **kw):
        try:
            p = download(it)
        except Exception as e:
            print(f"  skip {it['title']}: {e}")
            continue
        if p not in files:
            files.append(p)
        if len(files) >= n:
            break
    idx[tag] = [f.name for f in files]
    index.write_text(json.dumps(idx, indent=1), encoding="utf-8")
    return files


def credit(path: Path) -> str:
    m = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    lic = "CC0" if m["license"] == "cc0" else f"CC {m['license'].upper()} {m.get('license_version') or ''}".strip()
    return f'"{m["title"]}" by {m.get("creator") or "unknown"} ({m.get("provider")}), {lic} - {m.get("page")}'


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["search", "get"])
    ap.add_argument("query")
    ap.add_argument("--n", type=int, default=1)
    a = ap.parse_args()
    if a.cmd == "search":
        for it in search(a.query):
            print(f"{it['duration']:6.1f}s  {it['license']:4s}  {it['title']}  ({it['provider']})")
    else:
        for p in get_sfx(a.query, a.n):
            print(p, "\n   ", credit(p))
