import os
from flask import Flask, request, jsonify
import yt_dlp

app = Flask(__name__)

# Simple shared-secret protection so random visitors can't hammer this service.
# Set LISTER_API_KEY as an environment variable on Render; leave it unset to
# allow open access (fine for personal/testing use).
API_KEY = os.environ.get("LISTER_API_KEY", "")


def check_auth(req):
    if not API_KEY:
        return True
    provided = req.headers.get("X-Api-Key", "")
    return provided == API_KEY


@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "ok", "service": "bulkgrab-lister"})


@app.route("/list", methods=["GET"])
def list_videos():
    if not check_auth(request):
        return jsonify({"error": "unauthorized"}), 401

    url = request.args.get("url", "").strip()
    limit = request.args.get("limit", "30")
    offset = request.args.get("offset", "0")

    if not url:
        return jsonify({"error": "missing url parameter"}), 400

    try:
        limit = max(1, min(int(limit), 100))
    except ValueError:
        limit = 30

    try:
        offset = max(0, int(offset))
    except ValueError:
        offset = 0

    ydl_opts = {
        "quiet": True,
        "extract_flat": True,   # don't resolve each video fully, just list them
        "skip_download": True,
        "playliststart": offset + 1,   # yt-dlp uses 1-based indexing
        "playlistend": offset + limit,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as e:
        return jsonify({"error": "could not list this profile/url", "detail": str(e)}), 400

    entries = info.get("entries") if info and "entries" in info else None

    if entries is None:
        # No playlist entries at all — this wasn't recognized as a profile
        # with a video list (private account, no public videos, or the
        # platform blocked the request).
        return jsonify({
            "error": "no videos found for this profile",
            "detail": "This may be a private account, an account with no public videos, or the platform may be blocking automated access.",
        }), 400

    items = []

    for entry in entries or []:
        if not entry:
            continue
        video_url = entry.get("url") or entry.get("webpage_url")
        if not video_url:
            continue
        # yt-dlp sometimes returns just an ID for flat playlists; build a full TikTok URL if so.
        if not video_url.startswith("http"):
            uploader = entry.get("uploader") or entry.get("channel") or ""
            video_url = f"https://www.tiktok.com/@{uploader}/video/{video_url}"

        items.append({
            "url": video_url,
            "title": entry.get("title") or entry.get("id") or video_url,
        })

    return jsonify({"count": len(items), "items": items})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)
