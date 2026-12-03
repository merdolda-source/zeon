import requests
import re
import os
import warnings
from concurrent.futures import ThreadPoolExecutor

# --- AYARLAR ---
warnings.filterwarnings('ignore')

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Referer": "https://www.google.com/"
}

# --- KLASÖR ADI ---
OUTPUT_FOLDER = "osi"
DOMAIN_CACHE = os.path.join(OUTPUT_FOLDER, "domain.txt")
SCAN_RANGE = range(480, 1500)
FALLBACK_DOMAIN = "https://www.atomsportv522.top"

# --- SABİT M3U8 BAŞLIĞI ---
M3U8_HEADER = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-STREAM-INF:BANDWIDTH=5500000,AVERAGE-BANDWIDTH=8976000,RESOLUTION=1920x1080,CODECS="avc1.640028,mp4a.40.2",FRAME-RATE=25"""

# --- KANAL HARİTASI (Site ID -> Dosya Adı) ---
CHANNEL_MAP = [
    ("bein-sports-1", "umitmod1"),
    ("bein-sports-2", "umitmod2"),
    ("bein-sports-3", "umitmod3"),
    ("bein-sports-4", "umitmod4"),
    ("s-sport",       "ceydus1"),
    ("s-sport-2",     "ceydus2"),
    ("tivibu-spor-1", "ceydut1"),
    ("tivibu-spor-2", "ceydut2"),
    ("tivibu-spor-3", "ceydut3"),
    ("tivibu-spor-4", "ceydut4"),
]


# --- DOMAIN BULMA ---

def is_valid_domain(base):
    """Domain gerçekten AtomSporTV kanal sayfası sunuyor mu?"""
    try:
        r = requests.get(
            f"{base}/matches?id=bein-sports-1",
            headers={**HEADERS, "Referer": base},
            timeout=4,
            allow_redirects=True,
        )
        if r.status_code == 200 and "fetch(" in r.text:
            return r.url.split("/matches")[0].rstrip("/")
    except Exception:
        pass
    return None


def domain_number(url):
    m = re.search(r"atomsportv(\d+)", url)
    return int(m.group(1)) if m else 0


def find_active_atomsportv_domain():
    # 1. Son çalışan domain
    if os.path.exists(DOMAIN_CACHE):
        with open(DOMAIN_CACHE, encoding="utf-8") as f:
            cached = f.read().strip()
        if cached:
            valid = is_valid_domain(cached)
            if valid:
                print(f"✅ Kayıtlı domain hâlâ aktif: {valid}")
                return valid

    # 2. Paralel tarama
    print(f"🔍 Yeni AtomSporTV domaini aranıyor ({SCAN_RANGE.start}-{SCAN_RANGE.stop - 1})...")
    candidates = [f"https://www.atomsportv{i}.top" for i in SCAN_RANGE]
    with ThreadPoolExecutor(max_workers=32) as ex:
        results = [r for r in ex.map(is_valid_domain, candidates) if r]

    if results:
        best = max(results, key=domain_number)  # en yüksek numara = en yeni
        print(f"✅ Aktif Domain: {best}")
        os.makedirs(OUTPUT_FOLDER, exist_ok=True)
        with open(DOMAIN_CACHE, "w", encoding="utf-8") as f:
            f.write(best)
        return best

    print(f"❌ Domain bulunamadı, varsayılan deneniyor: {FALLBACK_DOMAIN}")
    return FALLBACK_DOMAIN


# --- KANAL M3U8 ÇEKME ---

DEBUG = True
M3U8_ANY = re.compile(r'https?:(?:\\?/){2}[^"\'\s<>\\]*(?:\\/[^"\'\s<>\\]*)*?\.m3u8[^"\'\s<>]*')


def log(*a):
    if DEBUG:
        print("   [debug]", *a)


def clean(url):
    return url.replace('\\/', '/').replace('\\', '')


def extract_m3u8(text):
    """Metin içinden m3u8 linki bul (bilinen anahtarlar, sonra genel arama)."""
    for pattern in (
        r'"deismackanal"\s*:\s*"(.*?)"',
        r'"(?:stream|url|source|src|file|link)"\s*:\s*"(.*?\.m3u8.*?)"',
    ):
        m = re.search(pattern, text)
        if m and m.group(1):
            return clean(m.group(1))
    m = M3U8_ANY.search(text)
    if m:
        return clean(m.group(0))
    return None


PRIMARY_API = "https://teletv15.top/load/yayinlink.php?id="
BACKUP_API = "https://streamsport365.com/cinema"


def fix_edge(url):
    # Sayfadaki player de edge4 -> edge3 çeviriyor
    return url.replace("edge4.", "edge3.")


def find_api_prefix(html):
    """Sayfa kaynağında yayinlink.php adresi değişmişse onu yakala."""
    m = re.search(r'["\'`](https?://[^"\'`\s]+/yayinlink\.php\?id=)', html)
    return m.group(1) if m else PRIMARY_API


def get_channel_m3u8(channel_id, base_domain):
    local_headers = HEADERS.copy()
    local_headers['Referer'] = base_domain + "/"
    local_headers['Origin'] = base_domain

    api_prefix = PRIMARY_API

    # 0. Sayfayı çek (API adresi değişmişse yakalamak için)
    try:
        page = requests.get(f"{base_domain}/matches?id={channel_id}",
                            headers=local_headers, timeout=10)
        log(f"{channel_id}: sayfa {page.status_code}, {len(page.text)} bayt")
        api_prefix = find_api_prefix(page.text)
        direct = extract_m3u8(page.text)
        if direct:
            return fix_edge(direct)
    except Exception as e:
        log(f"{channel_id}: sayfa hatası: {e}")

    # 1. Ana kaynak: teletv15 yayinlink.php
    try:
        url = api_prefix + channel_id
        r = requests.get(url, headers=local_headers, timeout=10)
        log(f"GET {url} -> {r.status_code}, {len(r.text)} bayt")
        found = None
        try:
            data = r.json()
            val = data.get("deismackanal", "")
            if "m3u8" in val:
                found = val
        except Exception:
            found = extract_m3u8(r.text)
        if found:
            return fix_edge(clean(found))
        log("yanıt başı:", r.text[:300].replace("\n", " "))
    except Exception as e:
        log(f"ana kaynak hatası: {e}")

    # 2. Yedek kaynak: streamsport365 cinema
    try:
        r = requests.post(
            BACKUP_API,
            headers={"Content-Type": "application/json", "Accept": "*/*",
                     "User-Agent": HEADERS["User-Agent"]},
            json={"AppId": "5000", "AppVer": "1", "VpcVer": "1.0.12",
                  "Language": "en", "Token": "", "VideoId": channel_id},
            timeout=10,
        )
        log(f"POST {BACKUP_API} -> {r.status_code}, {len(r.text)} bayt")
        try:
            val = r.json().get("URL", "")
        except Exception:
            val = ""
        if val:
            return fix_edge(clean(val))
        log("yedek yanıt başı:", r.text[:300].replace("\n", " "))
    except Exception as e:
        log(f"yedek kaynak hatası: {e}")

    return None


def main():
    os.makedirs(OUTPUT_FOLDER, exist_ok=True)

    print("--- umitmod Bot (AtomSporTV) Başlatıldı ---")

    base_domain = find_active_atomsportv_domain()

    print(f"\n⚡ Linkler '{OUTPUT_FOLDER}' klasörüne yazılıyor...")

    count = 0
    for site_id, file_name in CHANNEL_MAP:
        m3u8_url = get_channel_m3u8(site_id, base_domain)

        if m3u8_url:
            file_content = f"{M3U8_HEADER}\n{m3u8_url}"
            file_path = os.path.join(OUTPUT_FOLDER, f"{file_name}.m3u8")

            with open(file_path, "w", encoding="utf-8") as f:
                f.write(file_content)

            print(f"💾 Kaydedildi: {file_name}.m3u8")
            count += 1
        else:
            print(f"⚠️ Bulunamadı: {file_name} (Kaynak: {site_id})")

    print(f"\n✅ İŞLEM TAMAM! Toplam {count} dosya güncellendi.")


if __name__ == "__main__":
    main()
