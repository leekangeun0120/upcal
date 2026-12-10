"""매일 블로그 RSS(+인스타 API 토큰이 있으면 인스타)를 읽어 data.json과 썸네일을 갱신한다."""
import json, os, re, io, urllib.request, urllib.parse, urllib.error, xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone, timedelta
from PIL import Image

BLOG_ID = "e76oz"
IG_USER_ID = "17841409320406514"  # 인스타 e76oz
KST = timezone(timedelta(hours=9))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data.json")
UA = {"User-Agent": "Mozilla/5.0 (upcal bot)"}

def get(url):
    url = urllib.parse.quote(url, safe=":/?&=%#+,;@~")
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.read()

def save_thumb(url, name, ratio=5/3):
    path = f"thumbs2/{name}.jpg"
    full = os.path.join(ROOT, path)
    if os.path.exists(full):
        return path
    try:
        im = Image.open(io.BytesIO(get(url))).convert("RGB")
        w, h = im.size
        tw = 360  # 세로로 긴 칸(3:5)에 맞춰 가운데를 잘라 저장
        th = int(tw * ratio)
        sc = max(tw / w, th / h)
        im = im.resize((max(tw, round(w * sc)), max(th, round(h * sc))), Image.LANCZOS)
        W, H = im.size
        im = im.crop(((W - tw) // 2, (H - th) // 2, (W - tw) // 2 + tw, (H - th) // 2 + th))
        im.save(full, "JPEG", quality=80)
        return path
    except Exception as e:
        print("thumb fail", name, e)
        return ""

def load():
    try:
        return json.load(open(DATA, encoding="utf-8"))
    except Exception:
        return {"blog": [], "ig": []}

def merge(old, new):
    m = {p["link"]: p for p in old}
    for p in new:
        m[p["link"]] = {**m.get(p["link"], {}), **p}
    return sorted(m.values(), key=lambda p: (p["date"], p.get("time", "")), reverse=True)

def blog():
    root = ET.fromstring(get(f"https://rss.blog.naver.com/{BLOG_ID}.xml"))
    out = []
    for it in root.iter("item"):
        d = parsedate_to_datetime(it.findtext("pubDate")).astimezone(KST)
        link = it.findtext("link").split("?")[0]
        pid = link.rstrip("/").split("/")[-1]
        m = re.search(r'src="([^"]+)"', it.findtext("description") or "")
        th = save_thumb(m.group(1).split("?")[0] + "?type=w2", f"bq{pid}", ratio=1) if m else ""
        out.append({"src": "blog", "date": d.strftime("%Y-%m-%d"), "time": d.strftime("%H:%M"),
                    "title": it.findtext("title"), "link": link, "thumb": th})
    return out

def ig():
    tok = (os.environ.get("IG_TOKEN") or "").strip()
    if not tok:
        print("IG_TOKEN 없음 - 인스타 건너뜀")
        return None
    fields = "id,caption,media_type,media_product_type,media_url,thumbnail_url,permalink,timestamp,like_count"
    if tok.startswith("IG"):  # 인스타 로그인 토큰
        url = f"https://graph.instagram.com/me/media?fields={fields}&limit=50&access_token={tok}"
    else:  # 통합 로그인(페이스북 비즈니스) 토큰
        url = f"https://graph.facebook.com/v21.0/{IG_USER_ID}/media?fields={fields}&limit=50&access_token={tok}"
    out, pages = [], 0
    while url and pages < 10:
        j = json.loads(get(url)); pages += 1
        for m in j.get("data", []):
            d = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(KST)
            src = m.get("thumbnail_url") or m.get("media_url")
            out.append({"src": "ig", "date": d.strftime("%Y-%m-%d"), "time": d.strftime("%H:%M"),
                        "title": (m.get("caption") or "").split("\n")[0][:60], "link": m["permalink"],
                        "reel": m.get("media_product_type") == "REELS", "like": m.get("like_count"),
                        "thumb": save_thumb(src, f"i{m['id']}") if src else ""})
        url = j.get("paging", {}).get("next")
    return out

if __name__ == "__main__":
    os.makedirs(os.path.join(ROOT, "thumbs2"), exist_ok=True)
    data = load()
    data["blog"] = merge(data.get("blog", []), blog())
    try:
        g = ig()
    except urllib.error.HTTPError as e:
        print("인스타 API 오류", e.code, e.read().decode("utf-8", "replace")[:500])
        g = None
    if g is not None:
        data["ig"] = merge(data.get("ig", []), g)
    data["updated"] = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    json.dump(data, open(DATA, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print("blog", len(data["blog"]), "ig", len(data.get("ig", [])))
