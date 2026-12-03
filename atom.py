import requests
import re
import os
import warnings
from concurrent.futures import ThreadPoolExecutor

warnings.filterwarnings('ignore')

# --- AYARLAR ---
OUTPUT_FILE = "atom.m3u"          # Tek çıktı dosyası (osi klasörüne gerek yok)
DEBUG = False                     # Sorun olursa True yap
SCAN_RANGE = range(480, 1500)
FALLBACK_DOMAIN = "https://www.atomsportv520.top"
PRIMARY_API = "https://teletv15.top/load/yayinlink.php?id="
BACKUP_API = "https://streamsport365.com/cinema"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Referer": "https://www.google.com/"
}

# Bilinen kanallar (site ana sayfasından bulunamazsa yedek liste olarak da kullanılır)
KNOWN_CHANNELS = {
    "bein-sports-1":     "beIN Sports 1",
    "bein-sports-2":     "beIN Sports 2",
    "bein-sports-3":     "beIN Sports 3",
    "bein-sports-4":     "beIN Sports 4",
    "bein-sports-5":     "beIN Sports 5",
    "bein-sports-max-1": "beIN Sports Max 1",
    "bein-sports-max-2": "beIN Sports Max 2",
    "s-sport":           "S Sport",
    "s-sport-2":         "S Sport 2",
    "trt-spor":          "TRT Spor",
    "trt-1":             "TRT 1",
    "a-spor":            "A Spor",
    "tivibu-spor-1":     "Tivibu Spor 1",
    "tivibu-spor-2":     "Tivibu Spor 2",
    "tivibu-spor-3":     "Tivibu Spor 3",
    "tivibu-spor-4":     "Tivibu Spor 4",
}

DISCOVER_PAGES = ["/", "/channels", "/kanallar", "/canli-tv", "/tv"]

M3U8_ANY = re.compile(r'https?:(?:\\?/){2}[^"\'\s<>\\]*(?:\\/[^"\'\s<>\\]*)*?\.m3u8[^"\'\s<>]*')


def log(*a):
    if DEBUG:
        print("   [debug]", *a)


def clean(url):
    return url.replace('\\/', '/').replace('\\', '')


def fix_edge(url):
    return url.replace("edge4.", "edge3.")


def extract_m3u8(text):
    for pattern in (
        r'"deismackanal"\s*:\s*"(.*?)"',
        r'"(?:stream|url|source|src|file|link)"\s*:\s*"(.*?\.m3u8.*?)"',
    ):
        m = re.search(pattern, text)
        if m and m.group(1):
            return clean(m.group(1))
    m = M3U8_ANY.search(text)
    return clean(m.group(0)) if m else None


# --- MEVCUT DOSYAYI OKU (domain önbelleği + eski linkler) ---

def read_existing():
    domain, links = "", {}
    if not os.path.exists(OUTPUT_FILE):
        return domain, links
    with open(OUTPUT_FILE, encoding="utf-8") as f:
        lines = [l.rstrip("\n") for l in f]
    for i, line in enumerate(lines):
        if line.startswith("#ATOMDOMAIN:"):
            domain = line.split(":", 1)[1].strip()
        m = re.match(r'#EXTINF:.*tvg-id="([^"]+)"', line)
        if m and i + 1 < len(lines) and lines[i + 1].startswith("http"):
            links[m.group(1)] = lines[i + 1].strip()
    return domain, links


# --- DOMAIN BULMA ---

def is_valid_domain(base):
    try:
        r = requests.get(f"{base}/matches?id=bein-sports-1",
                         headers={**HEADERS, "Referer": base},
                         timeout=4, allow_redirects=True)
        if r.status_code == 200 and "fetch(" in r.text:
            return r.url.split("/matches")[0].rstrip("/")
    except Exception:
        pass
    return None


def domain_number(url):
    m = re.search(r"atomsportv(\d+)", url)
    return int(m.group(1)) if m else 0


def find_active_domain(cached):
    if cached:
        valid = is_valid_domain(cached)
        if valid:
            print(f"✅ Kayıtlı domain hâlâ aktif: {valid}")
            return valid

    print(f"🔍 Yeni domain aranıyor ({SCAN_RANGE.start}-{SCAN_RANGE.stop - 1})...")
    candidates = [f"https://www.atomsportv{i}.top" for i in SCAN_RANGE]
    with ThreadPoolExecutor(max_workers=32) as ex:
        results = [r for r in ex.map(is_valid_domain, candidates) if r]
    if results:
        best = max(results, key=domain_number)
        print(f"✅ Aktif Domain: {best}")
        return best

    print(f"❌ Domain bulunamadı, varsayılan: {FALLBACK_DOMAIN}")
    return FALLBACK_DOMAIN


# --- KANAL LİNKİ ÇEKME ---

def find_api_prefix(html):
    m = re.search(r'["\'`](https?://[^"\'`\s]+/yayinlink\.php\?id=)', html)
    return m.group(1) if m else PRIMARY_API


def get_channel_m3u8(channel_id, base_domain):
    h = HEADERS.copy()
    h['Referer'] = base_domain + "/"
    h['Origin'] = base_domain
    api_prefix = PRIMARY_API

    try:
        page = requests.get(f"{base_domain}/matches?id={channel_id}", headers=h, timeout=10)
        log(f"{channel_id}: sayfa {page.status_code}, {len(page.text)} bayt")
        api_prefix = find_api_prefix(page.text)
        direct = extract_m3u8(page.text)
        if direct:
            return fix_edge(direct)
    except Exception as e:
        log(f"{channel_id}: sayfa hatası: {e}")

    try:
        url = api_prefix + channel_id
        r = requests.get(url, headers=h, timeout=10)
        log(f"GET {url} -> {r.status_code}, {len(r.text)} bayt")
        found = None
        try:
            val = r.json().get("deismackanal", "")
            if "m3u8" in val:
                found = val
        except Exception:
            found = extract_m3u8(r.text)
        if found:
            return fix_edge(clean(found))
        log("yanıt başı:", r.text[:300].replace("\n", " "))
    except Exception as e:
        log(f"ana kaynak hatası: {e}")

    try:
        r = requests.post(
            BACKUP_API,
            headers={"Content-Type": "application/json", "Accept": "*/*",
                     "User-Agent": HEADERS["User-Agent"]},
            json={"AppId": "5000", "AppVer": "1", "VpcVer": "1.0.12",
                  "Language": "en", "Token": "", "VideoId": channel_id},
            timeout=10,
        )
        log(f"POST {BACKUP_API} -> {r.status_code}")
        try:
            val = r.json().get("URL", "")
        except Exception:
            val = ""
        if val:
            return fix_edge(clean(val))
    except Exception as e:
        log(f"yedek kaynak hatası: {e}")

    return None


def pretty_name(cid):
    if cid in KNOWN_CHANNELS:
        return KNOWN_CHANNELS[cid]
    words = cid.replace("_", "-").split("-")
    return " ".join(w.upper() if w in ("tv", "hd", "fhd") else w.capitalize() for w in words)


def discover_channels(base_domain):
    """Sitedeki TÜM kanalları (matches?id=...) bul. Bilinenler de listeye eklenir."""
    h = HEADERS.copy()
    h['Referer'] = base_domain + "/"
    found = []
    for path in DISCOVER_PAGES:
        try:
            r = requests.get(base_domain + path, headers=h, timeout=10)
            if r.status_code != 200:
                continue
            for cid in re.findall(r'matches\?id=([A-Za-z0-9_.\-]+)', r.text):
                if cid not in found:
                    found.append(cid)
            log(f"{path}: toplam {len(found)} kanal id")
        except Exception as e:
            log(f"{path} hatası: {e}")
    for cid in KNOWN_CHANNELS:
        if cid not in found:
            found.append(cid)
    print(f"📺 {len(found)} kanal bulundu")
    return found


def main():
    print("--- Atom Bot (AtomSporTV) Başlatıldı ---")

    cached_domain, old_links = read_existing()
    base_domain = find_active_domain(cached_domain)
    channel_ids = discover_channels(base_domain)

    print(f"\n⚡ Linkler '{OUTPUT_FILE}' dosyasına yazılıyor...")

    with ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(lambda c: get_channel_m3u8(c, base_domain), channel_ids))

    out = ["#EXTM3U", f"#ATOMDOMAIN:{base_domain}"]
    fresh = kept = 0

    for site_id, url in zip(channel_ids, results):
        name = pretty_name(site_id)
        if url:
            fresh += 1
            print(f"💾 {name}")
        elif site_id in old_links:
            url = old_links[site_id]
            kept += 1
            print(f"♻️ {name}: yeni link yok, eskisi korundu")
        else:
            print(f"⚠️ Bulunamadı: {name} ({site_id})")
            continue
        out.append(f'#EXTINF:-1 tvg-id="{site_id}" tvg-name="{name}",{name}')
        out.append(url)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")

    print(f"\n✅ TAMAM! {fresh} yeni, {kept} eski link korundu. Dosya: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
