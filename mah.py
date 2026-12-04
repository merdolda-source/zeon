import requests
import re
import urllib3
import warnings
import os
import concurrent.futures
import json

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
warnings.filterwarnings('ignore')

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
}

OUTPUT_FILENAME = "mah.m3u"
STATIC_LOGO = "https://i.hizliresim.com/ogiz7xbm.jpg"


def get_andro_content():
    print("--- Andro Panel ---")
    results = []
    base_pattern = "https://mahsunsports{}.xyz"
    headers = HEADERS.copy()

    def check_domain(index):
        url = base_pattern.format(index)
        try:
            response = requests.get(url, headers=headers, timeout=5, verify=False)
            if response.status_code == 200:
                return url
        except:
            return None
        return None

    print("Andro Panel icin aktif domain araniyor (10-99)...")
    active_site = None
    with concurrent.futures.ThreadPoolExecutor(max_workers=20) as executor:
        futures = [executor.submit(check_domain, i) for i in range(10, 100)]
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            if result:
                active_site = result
                executor.shutdown(wait=False, cancel_futures=True)
                break

    if not active_site:
        print("Andro Panel: 10 ile 99 arasinda aktif site bulunamadi.")
        return results

    print(f"Andro Panel Guncel Domain Bulundu: {active_site}")

    # Sayfadaki matches verisini bulmak icin ilk once event.html?id=... sayfasini aciyoruz
    event_url = f"{active_site}/event.html?id=androstreamlivebs1"
    print(f"Event sayfasi kontrol ediliyor: {event_url}")

    try:
        r2 = requests.get(event_url, headers=headers, verify=False, timeout=10)
        h2_text = r2.text
    except Exception as e:
        print(f"Andro Panel: Event sayfasi alinamadi. Hata: {e}")
        return results

    # 1) baseurls dizisini al
    baseurl_match = re.search(r'baseurls\s*=\s*\[(.*?)\]', h2_text, re.DOTALL | re.IGNORECASE)
    if not baseurl_match:
        print("Andro Panel: baseurls dizisi event sayfasinda bulunamadi.")
        return results

    urls_text = baseurl_match.group(1).replace('"', '').replace("'", "").replace("\n", "").replace("\r", "")
    servers = [url.strip() for url in urls_text.split(',') if url.strip().startswith("http")]
    servers = list(set(servers))
    print(f"Bulunan Sunucular: {servers}")

    # 2) matches / channels verisini otomatik al
    channels = []

    # matches = [...] seklinde JS dizisi
    matches_match = re.search(r'matches\s*=\s*(\[.*?\])\s*;', h2_text, re.DOTALL | re.IGNORECASE)
    if matches_match:
        try:
            matches_data = json.loads(matches_match.group(1))
            for m in matches_data:
                cid = m.get("id") or m.get("channel_id") or m.get("cid") or ""
                cname = m.get("name") or m.get("title") or m.get("channel_name") or cid
                if cid:
                    channels.append((cid, cname))
        except Exception as e:
            print(f"Andro Panel: matches JSON parse edilemedi: {e}")

    # Eger matches yoksa, event.html sayfasindaki id=... linklerinden kanal listesi cikart
    if not channels:
        id_links = re.findall(r'event\.html\?id=([a-zA-Z0-9_\-]+)', h2_text)
        id_links = list(dict.fromkeys(id_links))  # sirayi koruyarak tekil yap
        for cid in id_links:
            channels.append((cid, cid))

    # Hala yoksa, ana sayfada kanal listesi olabilir
    if not channels:
        try:
            r_home = requests.get(active_site, headers=headers, verify=False, timeout=10)
            home_text = r_home.text
            id_links = re.findall(r'event\.html\?id=([a-zA-Z0-9_\-]+)', home_text)
            id_links = list(dict.fromkeys(id_links))
            for cid in id_links:
                channels.append((cid, cid))
        except Exception as e:
            print(f"Andro Panel: Ana sayfa alinamadi: {e}")

    if not channels:
        print("Andro Panel: Hic kanal bulunamadi.")
        return results

    print(f"Bulunan Kanal Sayisi: {len(channels)}")

    # 3) Aktif sunuculari test et
    active_servers = []
    test_id = channels[0][0]
    for server in servers:
        server = server.rstrip('/')
        test_url = f"{server}/{test_id}.m3u8" if "checklist" in server else f"{server}/checklist/{test_id}.m3u8"
        test_url = test_url.replace("checklist//", "checklist/")
        try:
            temp_response = requests.get(test_url, headers={'Referer': active_site + "/"}, verify=False, timeout=5)
            if temp_response.status_code == 200:
                active_servers.append(server)
        except:
            continue

    if not active_servers:
        print("Andro Panel: Aktif sunucu bulunamadi.")
        return results

    # 4) M3U listesini olustur
    for server in active_servers:
        server = server.rstrip('/')
        for cid, cname in channels:
            final_url = f"{server}/{cid}.m3u8" if "checklist" in server else f"{server}/checklist/{cid}.m3u8"
            final_url = final_url.replace("checklist//", "checklist/")
            entry = f'#EXTINF:-1 tvg-logo="{STATIC_LOGO}" group-title="TineTv", {cname}\n#EXTVLCOPT:http-referrer={active_site}/\n{final_url}'
            results.append(entry)

    return results


def main():
    print(" AndroTV Bot Başladı...")
    all_content = ["#EXTM3U"]
    all_content.extend(get_andro_content())

    try:
        with open(OUTPUT_FILENAME, "w", encoding="utf-8") as f:
            f.write("\n".join(all_content))
        full_path = os.path.abspath(OUTPUT_FILENAME)
        total_channels = len(all_content) - 1
        print("\nTamamlandı!")
        print(f"Dosya: {OUTPUT_FILENAME}")
        print(f"Kanal Sayısı: {total_channels}")
        print(f"Yol: {full_path}")
    except IOError as e:
        print(f"\nHata: {e}")


if __name__ == "__main__":
    main()
