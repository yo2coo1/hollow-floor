"""TikTok via the official Content Posting API (Direct Post). NOT YET TESTED: needs the TikTok account + app approval
(planned after 25 Nov 2026). Written against TikTok's v2 API docs; verify field names when the app is approved.

Flow: creator_info -> video/init (FILE_UPLOAD, AI-generated label on) -> PUT the bytes -> poll status.
Note: until TikTok audits the app, Direct Post only allows private (SELF_ONLY) posts.
Tokens: access token lasts ~24 h, refresh token ~1 year; refreshed on every run."""
import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .config import get_logger, secret
from .youtube import _set_env

log = get_logger("tiktok")
API = "https://open.tiktokapis.com/v2"
SCOPES = "user.info.basic,video.publish,video.upload"  # exactly the scopes the app is approved for
REDIRECT = "https://yo2coo1.github.io/hollow-floor-site/callback.html"  # shows the code to paste back (TikTok needs an https redirect)


def _call(method, path, token=None, body=None, form=None, data=None, headers=None):
    h = dict(headers or {})
    if token:
        h["Authorization"] = f"Bearer {token}"
    if body is not None:
        data, h["Content-Type"] = json.dumps(body).encode(), "application/json; charset=UTF-8"
    if form is not None:
        data, h["Content-Type"] = urllib.parse.urlencode(form).encode(), "application/x-www-form-urlencoded"
    url = path if path.startswith("http") else API + path
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h, method=method), timeout=300) as r:
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:  # TikTok explains refusals in the body (e.g. unaudited_client_can_only_post_to_private_accounts)
        err = (json.loads(e.read() or b"{}").get("error") or {})
        raise RuntimeError(f"TikTok {e.code}: {err.get('code', '')} {err.get('message', '')}".strip()) from None


def connect_url():
    return "https://www.tiktok.com/v2/auth/authorize/?" + urllib.parse.urlencode({
        "client_key": secret("TIKTOK_CLIENT_KEY"), "scope": SCOPES, "response_type": "code", "redirect_uri": REDIRECT, "state": "hollowfloor"})


def connect(code):
    """One-time: exchange the code shown on the callback page for tokens (stored in .env, never printed)."""
    tok = _call("POST", "/oauth/token/", form={"client_key": secret("TIKTOK_CLIENT_KEY"), "client_secret": secret("TIKTOK_CLIENT_SECRET"),
                                               "code": code, "grant_type": "authorization_code", "redirect_uri": REDIRECT})
    _set_env("TIKTOK_REFRESH_TOKEN", tok["refresh_token"])
    print("Saved the TikTok connection to .env (TIKTOK_REFRESH_TOKEN).")


def access_token():
    tok = _call("POST", "/oauth/token/", form={"client_key": secret("TIKTOK_CLIENT_KEY"), "client_secret": secret("TIKTOK_CLIENT_SECRET"),
                                               "grant_type": "refresh_token", "refresh_token": secret("TIKTOK_REFRESH_TOKEN")})
    if tok.get("refresh_token") and tok["refresh_token"] != secret("TIKTOK_REFRESH_TOKEN"):
        log.warning("TikTok issued a new refresh token; update the TIKTOK_REFRESH_TOKEN secret")  # the pipeline alerts on this
    return tok["access_token"]


def creator_info(token=None):
    """The account posts will go to, its allowed privacy levels and which interactions it has switched off."""
    return _call("POST", "/post/publish/creator_info/query/", token or access_token(), body={})["data"]


def upload(path, caption, cover_ms=1000, private=True, privacy=None, comments=True, duet=True, stitch=True):
    """Direct Post with the AI-generated content label. Returns the publish id. privacy=None picks from `private`."""
    from .qc import assert_short
    assert_short(path)  # never over 60 s (owner 2026-12-20)
    token = access_token()
    info = creator_info(token)
    if privacy is None:
        privacy = "SELF_ONLY" if private or "PUBLIC_TO_EVERYONE" not in info.get("privacy_level_options", []) else "PUBLIC_TO_EVERYONE"
    if privacy not in info.get("privacy_level_options", []):
        raise ValueError(f"privacy {privacy} not allowed for this account: {info.get('privacy_level_options')}")
    size = Path(path).stat().st_size
    chunk = min(size, 10_000_000)
    init = _call("POST", "/post/publish/video/init/", token, body={
        "post_info": {"title": caption[:2200], "privacy_level": privacy, "disable_comment": not comments or info.get("comment_disabled", False),
                      "disable_duet": not duet or info.get("duet_disabled", False), "disable_stitch": not stitch or info.get("stitch_disabled", False), "video_cover_timestamp_ms": cover_ms, "is_aigc": True},  # is_aigc = TikTok's AI-generated label
        "source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": math.ceil(size / chunk)}})["data"]
    with open(path, "rb") as f:
        for i in range(math.ceil(size / chunk)):
            part = f.read(chunk)
            start = i * chunk
            _call("PUT", init["upload_url"], data=part, headers={"Content-Type": "video/mp4",
                                                                  "Content-Range": f"bytes {start}-{start + len(part) - 1}/{size}"})
    pid = init["publish_id"]
    for _ in range(40):  # TikTok processes asynchronously
        st = _call("POST", "/post/publish/status/fetch/", token, body={"publish_id": pid})["data"]
        if st.get("status") in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"):
            log.info("TikTok post done: %s", pid)
            return pid
        if st.get("status") == "FAILED":
            raise RuntimeError(f"TikTok publish failed: {st.get('fail_reason')}")
        time.sleep(15)
    raise TimeoutError("TikTok still processing after 10 minutes")


def stats(video_ids):
    token = access_token()
    d = _call("POST", "/video/query/?fields=id,view_count,like_count,comment_count,share_count", token, body={"filters": {"video_ids": video_ids}})
    return {v["id"]: v for v in d.get("data", {}).get("videos", [])}


def serve(port=8765):
    """The Hollow Floor Uploader's local helper: the page on our website (uploader.html) talks to it, so the client
    secret and tokens never leave this computer. Only our own site may call it."""
    import http.server
    from .config import ROOT
    site = "https://yo2coo1.github.io"
    videos = lambda: sorted((ROOT / "out" / "hand").glob("*.mp4"), key=lambda f: f.stat().st_mtime, reverse=True)[:6]

    class H(http.server.BaseHTTPRequestHandler):
        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            for k, v in (("Content-Type", "application/json"), ("Access-Control-Allow-Origin", site),
                         ("Access-Control-Allow-Headers", "Content-Type"), ("Access-Control-Allow-Private-Network", "true")):
                self.send_header(k, v)
            self.end_headers(); self.wfile.write(body)

        def do_OPTIONS(self):
            self._send(204, {})

        def do_GET(self):
            if self.path == "/creator":
                i = creator_info()
                return self._send(200, {k: i.get(k) for k in ("creator_nickname", "creator_username", "creator_avatar_url", "privacy_level_options",
                                                             "comment_disabled", "duet_disabled", "stitch_disabled", "max_video_post_duration_sec")})
            if self.path == "/videos":
                return self._send(200, [f.name for f in videos()])
            self._send(404, {})

        def do_POST(self):
            if self.path == "/connect":
                connect(json.loads(self.rfile.read(int(self.headers["Content-Length"])))["code"])
                return self._send(200, {"ok": True})
            if self.path != "/post":
                return self._send(404, {})
            b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            f = next(v for v in videos() if v.name == b["file"])
            try:
                pid = upload(f, b["caption"], privacy=b["privacy"], comments=b["comments"], duet=b["duet"], stitch=b["stitch"])
                self._send(200, {"publish_id": pid})
            except Exception as e:
                self._send(500, {"error": str(e)[:300]})

    print(f"Hollow Floor Uploader helper on http://127.0.0.1:{port} (Ctrl+C to stop)")
    http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()


if __name__ == "__main__":
    import sys
    {"serve": serve, "connect-url": lambda: print(connect_url())}[sys.argv[1]]()
