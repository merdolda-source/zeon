#!/usr/bin/env python3
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

import requests
from urllib.parse import quote

TOTAL = 1000
WORKERS = 20
TIMEOUT = 8
RETRIES = 2
OUTPUT = "channels5.json"
OUTPUT_M3U = "channels5.m3u"
ORIGIN = "https://www.ginikoturkish.com"

# Doluysa m3u'daki adresler PHP proxy'den geçer (örn. https://site.com/proxy.php)
PROXY_URL = os.environ.get("PROXY_URL", "https://viptine.site/gin.php").strip()
PROXY_KEY = os.environ.get("PROXY_KEY", "BURAYA_UZUN_RASTGELE_BIR_ANAHTAR_YAZIN").strip()
ALLOWED_DOMAIN = "trn03.tulix.tv"

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Referer": "https://www.ginikoturkish.com/",
}

session = requests.Session()
session.headers.update(HEADERS)


def fetch(url):
    for _ in range(RETRIES + 1):
        try:
            r = session.get(url, timeout=TIMEOUT)
            if r.status_code == 200:
                return r.text
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
    return None


def next_value(lines, key, must_http=False, exclude_http=False):
    for i, line in enumerate(lines):
        if line == key and i + 1 < len(lines):
            v = lines[i + 1]
            if must_http and not v.startswith("http"):
                continue
            if exclude_http and v.startswith("http"):
                continue
            return v
    return None


def check_channel(ch_id):
    url = f"https://ginikoturkish.com/xml/secure/plist.php?ch={ch_id}"
    text = fetch(url)
    if not text or "HlsStreamURL" not in text:
        return None

    lines = [l.strip() for l in text.split("\n") if l.strip()]

    stream_url = None
    last_isvod = None
    for i, line in enumerate(lines):
        if line == "isVOD" and i + 1 < len(lines):
            last_isvod = lines[i + 1]
        if line == "HlsStreamURL" and i + 1 < len(lines):
            u = lines[i + 1]
            if u.startswith("http") and last_isvod == "false":
                stream_url = u
                break

    if not stream_url:
        m = re.search(
            r"<key>isVOD</key>\s*<string>false</string>.*?"
            r"<key>HlsStreamURL</key>\s*<string>(.*?)</string>",
            text, re.DOTALL)
        if m:
            stream_url = m.group(1)

    if not stream_url or ALLOWED_DOMAIN not in stream_url:
        return None

    name = next_value(lines, "name", exclude_http=True)
    if not name:
        m = re.search(r"<key>name</key>\s*<string>(.*?)</string>", text)
        name = m.group(1) if m else f"Kanal {ch_id}"
    name = name.replace(" - Live", "").strip()

    logo = next_value(lines, "logoUrlHD", must_http=True)
    if not logo:
        m = re.search(r"<key>logoUrlHD</key>\s*<string>(.*?)</string>", text)
        logo = m.group(1) if m else f"https://www.giniko.com/logos/190x110/{ch_id}.jpg"

    print(f"✓ {ch_id}: {name}", flush=True)
    return {"id": ch_id, "name": name, "logo": logo,
            "stream": stream_url, "xmlUrl": url}


def write_m3u(results):
    ua = HEADERS["User-Agent"]
    ref = HEADERS["Referer"]
    lines = ["#EXTM3U"]
    for ch in results:
        name = ch["name"].replace(",", " ")
        lines.append(
            f'#EXTINF:-1 tvg-id="{ch["id"]}" tvg-name="{name}" '
            f'tvg-logo="{ch["logo"]}" group-title="Giniko",{name}')
        if PROXY_URL:
            lines.append(f'{PROXY_URL}?k={quote(PROXY_KEY)}&ch={ch["id"]}')
        else:
            lines.append(f"#EXTVLCOPT:http-user-agent={ua}")
            lines.append(f"#EXTVLCOPT:http-referrer={ref}")
            lines.append(f"#EXTVLCOPT:http-origin={ORIGIN}")
            lines.append(ch["stream"])
    with open(OUTPUT_M3U, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    print(f"Tarama başlıyor: 1-{TOTAL}", flush=True)
    results = []

    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = [ex.submit(check_channel, i) for i in range(1, TOTAL + 1)]
        for done, fut in enumerate(as_completed(futures), 1):
            try:
                res = fut.result()
            except Exception as e:
                print(f"Hata: {e}", file=sys.stderr)
                res = None
            if res:
                results.append(res)
            if done % 50 == 0:
                print(f"[{done}/{TOTAL}] Bulunan: {len(results)} kanal", flush=True)

    # Boş sonuçla mevcut dosyanın ezilmesini engelle
    if not results:
        print("Hiç kanal bulunamadı, dosya yazılmadı.", file=sys.stderr)
        sys.exit(1)

    results.sort(key=lambda x: x["id"])
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    write_m3u(results)
    print(f"\nToplam {len(results)} kanal bulundu")


if __name__ == "__main__":
    main()
