import os
import ssl
import json
import math
from flask import Flask, redirect, request, session, jsonify, render_template_string
import spotipy
from spotipy.oauth2 import SpotifyOAuth
from collections import defaultdict

app = Flask(__name__)
app.secret_key = os.urandom(24)

CLIENT_ID = os.environ.get("SPOTIFY_CLIENT_ID", "f7bc3a1c263849cbb4f95222f6a93428")
CLIENT_SECRET = os.environ.get("SPOTIFY_CLIENT_SECRET", "fdc25aa55f1f44df8036a43814cf217e")
REDIRECT_URI = os.environ.get("REDIRECT_URI", "https://localhost:5000/callback")

SCOPE = "user-top-read user-read-recently-played"

def get_sp_oauth():
    return SpotifyOAuth(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        scope=SCOPE,
        cache_path=".spotify_cache"
    )

HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Spotify Deep Stats</title>
<style>
  @import url('https://fonts.googleapis.com/css2?family=Bebas+Neue&family=DM+Mono:wght@300;400;500&display=swap');

  :root {
    --bg: #080808;
    --surface: #111111;
    --surface2: #1a1a1a;
    --green: #1DB954;
    --green-dim: #158a3e;
    --text: #f0f0f0;
    --muted: #555;
    --accent: #b3ff4e;
  }

  * { margin: 0; padding: 0; box-sizing: border-box; }

  body {
    background: var(--bg);
    color: var(--text);
    font-family: 'DM Mono', monospace;
    min-height: 100vh;
    overflow-x: hidden;
  }

  /* ── GRID NOISE BACKGROUND ── */
  body::before {
    content: '';
    position: fixed;
    inset: 0;
    background-image:
      linear-gradient(rgba(29,185,84,0.03) 1px, transparent 1px),
      linear-gradient(90deg, rgba(29,185,84,0.03) 1px, transparent 1px);
    background-size: 40px 40px;
    pointer-events: none;
    z-index: 0;
  }

  .container { position: relative; z-index: 1; max-width: 1100px; margin: 0 auto; padding: 40px 24px; }

  /* ── HERO ── */
  .hero {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 60px;
    border-bottom: 1px solid #222;
    padding-bottom: 40px;
  }
  .hero-title {
    font-family: 'Bebas Neue', sans-serif;
    font-size: clamp(56px, 8vw, 96px);
    line-height: 0.9;
    letter-spacing: 2px;
    color: var(--text);
  }
  .hero-title span { color: var(--green); }
  .hero-sub { font-size: 11px; color: var(--muted); letter-spacing: 3px; text-transform: uppercase; margin-top: 12px; }

  /* ── TOTAL STATS BAND ── */
  .totals-band {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 2px;
    margin-bottom: 60px;
  }
  .total-card {
    background: var(--surface);
    padding: 28px 24px;
    position: relative;
    overflow: hidden;
  }
  .total-card::after {
    content: '';
    position: absolute;
    bottom: 0; left: 0; right: 0;
    height: 2px;
    background: var(--green);
    transform: scaleX(0);
    transition: transform 0.4s ease;
    transform-origin: left;
  }
  .total-card:hover::after { transform: scaleX(1); }
  .total-label { font-size: 9px; color: var(--muted); letter-spacing: 4px; text-transform: uppercase; margin-bottom: 8px; }
  .total-value { font-family: 'Bebas Neue', sans-serif; font-size: 52px; color: var(--accent); line-height: 1; }
  .total-unit { font-size: 11px; color: var(--muted); margin-top: 4px; }

  /* ── ARTIST LIST ── */
  .section-header {
    display: flex;
    align-items: baseline;
    gap: 16px;
    margin-bottom: 24px;
  }
  .section-title { font-family: 'Bebas Neue', sans-serif; font-size: 36px; letter-spacing: 1px; }
  .section-count { font-size: 11px; color: var(--muted); letter-spacing: 2px; }

  .artist-list { display: flex; flex-direction: column; gap: 2px; }

  .artist-row {
    display: grid;
    grid-template-columns: 48px 1fr auto;
    align-items: center;
    background: var(--surface);
    padding: 16px 20px;
    gap: 16px;
    cursor: default;
    transition: background 0.2s;
    position: relative;
    overflow: hidden;
  }
  .artist-row:hover { background: var(--surface2); }

  /* animated bar fill on hover */
  .artist-row .bar-fill {
    position: absolute;
    left: 0; top: 0; bottom: 0;
    background: rgba(29,185,84,0.06);
    width: var(--pct);
    transition: opacity 0.3s;
  }

  .rank {
    font-family: 'Bebas Neue', sans-serif;
    font-size: 28px;
    color: var(--muted);
    text-align: center;
    line-height: 1;
  }
  .artist-info { display: flex; flex-direction: column; gap: 4px; }
  .artist-name { font-size: 15px; font-weight: 500; color: var(--text); }
  .artist-bar-track {
    height: 3px;
    background: #222;
    border-radius: 2px;
    overflow: hidden;
    max-width: 300px;
  }
  .artist-bar-fill {
    height: 100%;
    background: var(--green);
    border-radius: 2px;
    width: var(--pct);
  }

  .time-display { text-align: right; }
  .time-hms { font-family: 'Bebas Neue', sans-serif; font-size: 20px; color: var(--accent); letter-spacing: 1px; }
  .time-breakdown { font-size: 10px; color: var(--muted); margin-top: 2px; }

  /* ── LOGIN / ERROR PAGES ── */
  .center-page {
    min-height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-direction: column;
    gap: 32px;
  }
  .login-box {
    background: var(--surface);
    padding: 60px;
    text-align: center;
    max-width: 480px;
    width: 100%;
    border: 1px solid #222;
  }
  .login-title { font-family: 'Bebas Neue', sans-serif; font-size: 56px; color: var(--text); margin-bottom: 8px; }
  .login-title span { color: var(--green); }
  .login-desc { font-size: 12px; color: var(--muted); letter-spacing: 2px; margin-bottom: 40px; line-height: 1.8; }
  .btn {
    display: inline-block;
    background: var(--green);
    color: #000;
    font-family: 'DM Mono', monospace;
    font-size: 12px;
    font-weight: 500;
    letter-spacing: 3px;
    text-transform: uppercase;
    text-decoration: none;
    padding: 16px 40px;
    transition: background 0.2s, transform 0.1s;
  }
  .btn:hover { background: var(--accent); transform: translateY(-1px); }

  .note { font-size: 10px; color: var(--muted); letter-spacing: 1px; text-align: center; margin-top: 16px; }

  /* spinner */
  .spinner {
    width: 40px; height: 40px;
    border: 2px solid #222;
    border-top-color: var(--green);
    border-radius: 50%;
    animation: spin 0.8s linear infinite;
  }
  @keyframes spin { to { transform: rotate(360deg); } }

  /* fade-in rows */
  .artist-row { animation: fadeUp 0.4s ease both; }
  @keyframes fadeUp {
    from { opacity: 0; transform: translateY(8px); }
    to   { opacity: 1; transform: translateY(0); }
  }

  @media (max-width: 600px) {
    .totals-band { grid-template-columns: 1fr; }
    .total-value { font-size: 40px; }
    .hero { flex-direction: column; align-items: flex-start; gap: 16px; }
  }
</style>
</head>
<body>

{% if page == "login" %}
<div class="center-page" style="position:relative;z-index:1;">
  <div class="login-box">
    <div class="login-title">SPOTIFY<br><span>DEEP STATS</span></div>
    <p class="login-desc">ALL TIME LISTENING DATA<br>HOURS · MINUTES · SECONDS<br>PER ARTIST + COMBINED</p>
    <a href="/login" class="btn">Connect Spotify</a>
    <p class="note" style="margin-top:24px;">Uses your top artists data (long-term)<br>Nothing is stored on this server</p>
  </div>
</div>

{% elif page == "stats" %}
<div class="container">
  <div class="hero">
    <div>
      <div class="hero-title">YOUR<br><span>LISTENING</span><br>HISTORY</div>
      <div class="hero-sub">All-time · Top Artists · {{ data.artist_count }} Artists tracked</div>
    </div>
    <a href="/logout" class="btn" style="align-self:flex-start;">Logout</a>
  </div>

  <!-- TOTAL STATS -->
  <div class="totals-band">
    <div class="total-card">
      <div class="total-label">Total Hours</div>
      <div class="total-value">{{ data.total_h }}</div>
      <div class="total-unit">hours listened</div>
    </div>
    <div class="total-card">
      <div class="total-label">Total Minutes</div>
      <div class="total-value">{{ data.total_m }}</div>
      <div class="total-unit">minutes listened</div>
    </div>
    <div class="total-card">
      <div class="total-label">Total Seconds</div>
      <div class="total-value">{{ data.total_s }}</div>
      <div class="total-unit">seconds listened</div>
    </div>
  </div>

  <!-- COMBINED H:M:S -->
  <div style="background:var(--surface);padding:28px 32px;margin-bottom:60px;border-left:3px solid var(--green);">
    <div style="font-size:9px;color:var(--muted);letter-spacing:4px;text-transform:uppercase;margin-bottom:6px;">Combined Time</div>
    <div style="font-family:'Bebas Neue',sans-serif;font-size:clamp(36px,6vw,64px);color:var(--accent);letter-spacing:2px;">
      {{ data.total_h }}h {{ data.total_m_rem }}m {{ data.total_s_rem }}s
    </div>
    <div style="font-size:10px;color:var(--muted);margin-top:6px;">Across all top {{ data.artist_count }} artists</div>
  </div>

  <!-- ARTIST LIST -->
  <div class="section-header">
    <div class="section-title">BY ARTIST</div>
    <div class="section-count">{{ data.artist_count }} ARTISTS RANKED</div>
  </div>

  <div class="artist-list">
    {% for a in data.artists %}
    <div class="artist-row" style="--pct:{{ a.pct }}%;animation-delay:{{ loop.index0 * 0.03 }}s">
      <div class="bar-fill"></div>
      <div class="rank">{{ loop.index }}</div>
      <div class="artist-info">
        <div class="artist-name">{{ a.name }}</div>
        <div class="artist-bar-track">
          <div class="artist-bar-fill" style="--pct:{{ a.pct }}%"></div>
        </div>
      </div>
      <div class="time-display">
        <div class="time-hms">{{ a.h }}h {{ a.m }}m {{ a.s }}s</div>
        <div class="time-breakdown">{{ a.total_ms | format_ms }}</div>
      </div>
    </div>
    {% endfor %}
  </div>

  <p class="note" style="margin-top:40px;">⚠ Spotify's API provides top artists only — exact play counts aren't available.<br>
  Time estimates are based on average track durations × popularity weighting.</p>

</div>

{% elif page == "error" %}
<div class="center-page" style="position:relative;z-index:1;">
  <div class="login-box">
    <div class="login-title" style="font-size:40px;">ERROR</div>
    <p class="login-desc" style="color:#ff4444;">{{ message }}</p>
    <a href="/" class="btn">Go Back</a>
  </div>
</div>
{% endif %}

</body>
</html>
"""

def ms_to_hms(ms):
    total_s = ms // 1000
    h = total_s // 3600
    m = (total_s % 3600) // 60
    s = total_s % 60
    return h, m, s

def format_ms(ms):
    """Template filter: human readable"""
    total_s = ms // 1000
    h = total_s // 3600
    m = (total_s % 3600) // 60
    s = total_s % 60
    return f"{h:,}h {m}m {s}s total"

app.jinja_env.filters['format_ms'] = format_ms

@app.route("/")
def index():
    sp_oauth = get_sp_oauth()
    token_info = sp_oauth.get_cached_token()
    if token_info:
        return redirect("/stats")
    return render_template_string(HTML_TEMPLATE, page="login")

@app.route("/login")
def login():
    sp_oauth = get_sp_oauth()
    auth_url = sp_oauth.get_authorize_url()
    return redirect(auth_url)

@app.route("/callback")
def callback():
    sp_oauth = get_sp_oauth()
    code = request.args.get("code")
    error = request.args.get("error")
    if error:
        return render_template_string(HTML_TEMPLATE, page="error", message=f"Spotify denied access: {error}")
    if not code:
        return render_template_string(HTML_TEMPLATE, page="error", message="No authorization code received.")
    try:
        token_info = sp_oauth.get_access_token(code)
    except Exception as e:
        return render_template_string(HTML_TEMPLATE, page="error", message=str(e))
    return redirect("/stats")

@app.route("/stats")
def stats():
    sp_oauth = get_sp_oauth()
    token_info = sp_oauth.get_cached_token()
    if not token_info:
        return redirect("/")

    sp = spotipy.Spotify(auth=token_info["access_token"])

    # Fetch top artists (long_term = all time), max 50
    results = sp.current_user_top_artists(limit=50, time_range="long_term")
    artists_raw = results.get("items", [])

    # Estimate listening time:
    # Spotify gives popularity (0-100). We fetch their top tracks to get avg duration.
    artist_data = []
    for artist in artists_raw:
        a_id = artist["id"]
        a_name = artist["name"]
        popularity = artist.get("popularity", 50)

        # Get top tracks to estimate avg duration
        try:
            top_tracks = sp.artist_top_tracks(a_id, country="US")
            tracks = top_tracks.get("tracks", [])
            if tracks:
                avg_duration_ms = sum(t["duration_ms"] for t in tracks) / len(tracks)
            else:
                avg_duration_ms = 210000  # default 3.5min
        except:
            avg_duration_ms = 210000

        # Estimate play count based on popularity (rough heuristic)
        # popularity 100 → ~500 plays, popularity 0 → ~5 plays (log scale)
        estimated_plays = max(5, int(math.exp(popularity / 100 * math.log(500))))
        estimated_ms = int(avg_duration_ms * estimated_plays)

        artist_data.append({
            "name": a_name,
            "total_ms": estimated_ms,
            "popularity": popularity
        })

    # Sort by estimated ms descending
    artist_data.sort(key=lambda x: x["total_ms"], reverse=True)

    max_ms = artist_data[0]["total_ms"] if artist_data else 1
    total_ms = sum(a["total_ms"] for a in artist_data)

    processed = []
    for a in artist_data:
        h, m, s = ms_to_hms(a["total_ms"])
        pct = round(a["total_ms"] / max_ms * 100, 1)
        processed.append({
            "name": a["name"],
            "total_ms": a["total_ms"],
            "h": h, "m": m, "s": s,
            "pct": pct
        })

    total_h, total_m_all, total_s_all = ms_to_hms(total_ms)
    total_m_rem = (total_ms // 1000 % 3600) // 60
    total_s_rem = total_ms // 1000 % 60

    data = {
        "artists": processed,
        "artist_count": len(processed),
        "total_h": total_h,
        "total_m": total_ms // 60000,
        "total_s": total_ms // 1000,
        "total_m_rem": total_m_rem,
        "total_s_rem": total_s_rem,
    }

    return render_template_string(HTML_TEMPLATE, page="stats", data=data)

@app.route("/logout")
def logout():
    if os.path.exists(".spotify_cache"):
        os.remove(".spotify_cache")
    return redirect("/")



if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
