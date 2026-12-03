import json
import re
import sys
import time
from collections import Counter
from urllib.parse import urlparse

import requests

# --- AYARLAR ---
M3U_FILE = "r2.m3u"

# r2.m3u bu listeden SIFIRDAN kurulur. Her satır: (kanal adı, domain sonrası yol)
# Örnek: ("Kanal 1", "/live/kanal1/playlist.m3u8")
# Liste boşsa mevcut r2.m3u'daki domain güncellenir (dosya yoksa hata verir).
CHANNELS = [
    ("Kanal 1", "/live/kanal1/playlist.m3u8"),
    ("Kanal 2", "/live/kanal2/playlist.m3u8"),
]
DOMAIN_KEY = "rectv_domain"           # Firebase config'teki güncel yayın domaini
FALLBACK_KEYS = ["fastly_tv"]         # DOMAIN_KEY boşsa sırayla denenir

FIREBASE_URL = ("https://firebaseremoteconfig.googleapis.com/v1/projects/"
                "791583031279/namespaces/firebase:fetch")
FIREBASE_HEADERS = {
    "X-Goog-Api-Key": "AIzaSyBbhpzG8Ecohu9yArfCO5tF13BQLhjLahc",
    "X-Android-Package": "com.rectv.shot",
    "User-Agent": "Dalvik/2.1.0 (Linux; U; Android 12)",
}
FIREBASE_BODY = {
    "platformVersion": "25",
    "appInstanceId": "fSrUnUPXQOCIN37mjVhnJo",
    "packageName": "com.rectv.shot",
    "appVersion": "19.3",
    "countryCode": "TR",
    "sdkVersion": "22.0.1",
    "appBuild": "104",
    "firstOpenTime": "2025-12-21T20:00:00.000Z",
    "analyticsUserProperties": {},
    "appId": "1:791583031279:android:244c3d507ab299fcabc01a",
    "languageCode": "tr-TR",
    "timeZone": "Africa/Nairobi",
}

# Sahte/yer tutucu görünen domainleri ele
PLACEHOLDER = re.compile(r"yeni-adres|guvenli-yayin|hizli-akis|izle-simdi|canli-yayin", re.I)


def to_https(domain):
    domain = domain.strip().replace("http://", "").replace("https://", "").rstrip("/")
    return "https://" + domain


def fetch_entries(retries=6):
    """Firebase geçici hata (503/429/5xx) verirse bekleyip tekrar dener."""
    last = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.post(FIREBASE_URL, headers=FIREBASE_HEADERS, json=FIREBASE_BODY, timeout=20)
            if r.status_code == 200:
                return r.json().get("entries", {})
            last = f"HTTP {r.status_code}"
            if r.status_code not in (429, 500, 502, 503, 504):
                break
        except requests.RequestException as e:
            last = f"{type(e).__name__}: {e}"
        wait = min(5 * attempt, 30)
        print(f"⏳ Deneme {attempt}/{retries} başarısız ({last}), {wait} sn sonra tekrar...")
        time.sleep(wait)
    raise RuntimeError(last)


def get_domain():
    entries = fetch_entries()

    for key in [DOMAIN_KEY] + FALLBACK_KEYS:
        val = entries.get(key, "").strip()
        if val and not PLACEHOLDER.search(val):
            print(f"✅ Güncel domain ({key}): {to_https(val)}")
            return to_https(val)

    # Son çare: dönen domain listesindeki yer tutucu olmayan ilk eleman
    try:
        for d in json.loads(entries.get("ab_rotating_live_tv_domains", "[]")):
            if not PLACEHOLDER.search(d):
                print(f"✅ Güncel domain (liste): {to_https(d)}")
                return to_https(d)
    except Exception:
        pass
    return None


def build_m3u(path, domain, channels):
    out = ["#EXTM3U"]
    for name, route in channels:
        out.append(f'#EXTINF:-1 tvg-name="{name}",{name}')
        out.append(domain + "/" + route.lstrip("/"))
    new = "\n".join(out) + "\n"

    try:
        with open(path, encoding="utf-8") as f:
            if f.read() == new:
                print("ℹ️ Değişiklik yok.")
                return False
    except FileNotFoundError:
        pass

    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
    print(f"✅ {path} sıfırdan oluşturuldu ({len(channels)} kanal).")
    return True


def update_m3u(path, new_domain):
    with open(path, encoding="utf-8") as f:
        lines = f.read().split("\n")

    # Yayın linklerinin (# ile başlamayan http satırları) en sık geçen domaini = eski domain
    hosts = Counter(
        urlparse(l.strip()).netloc for l in lines
        if l.strip().startswith("http")
    )
    if not hosts:
        print("⚠️ M3U içinde yayın linki bulunamadı.")
        return False

    old_host = hosts.most_common(1)[0][0]
    new_host = urlparse(new_domain).netloc
    print(f"🔎 Eski domain: {old_host} → Yeni: {new_host}")

    if old_host == new_host:
        print("ℹ️ Domain zaten güncel, değişiklik yok.")
        return False

    # Sadece yayın satırlarındaki o hostu değiştir (logo/EPG vb. dokunulmaz)
    out = [
        re.sub(r"^(\s*)https?://" + re.escape(old_host), r"\1" + new_domain, l)
        if l.strip().startswith("http") else l
        for l in lines
    ]

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    print("✅ M3U güncellendi.")
    return True


def main():
    try:
        domain = get_domain()
    except Exception as e:
        # Geçici kesinti: mevcut dosya olduğu gibi kalır, bir sonraki çalışmada tekrar denenir.
        print(f"⚠️ Domain alınamadı ({e}). Mevcut dosya korundu, sonraki çalışmada tekrar denenecek.")
        sys.exit(0)

    if not domain:
        print("❌ Geçerli domain bulunamadı.")
        sys.exit(1)

    if CHANNELS:
        build_m3u(M3U_FILE, domain, CHANNELS)
        return

    try:
        update_m3u(M3U_FILE, domain)
    except FileNotFoundError:
        print(f"❌ {M3U_FILE} yok ve CHANNELS listesi boş. rec.py içindeki CHANNELS'a kanal ekleyin.")
        sys.exit(1)


if __name__ == "__main__":
    main()
