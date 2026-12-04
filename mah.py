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

    # SABIT KANAL LISTESI (KALDI)
    channels = [
        ("androstreamlivebiraz1", 'TR:citron 1 HD'),
        ("androstreamlivebs1", 'TR:citroen 1 HD'),
        ("androstreamlivebs2", 'TR:citroen 2 HD'),
        ("androstreamlivebs3", 'TR:citroen 3 HD'),
        ("androstreamlivebs4", 'TR:citroen 4 HD'),
        ("androstreamlivebs5", 'TR:citroen 5 HD'),
        ("androstreamlivebsm1", 'TR:citroen Max 1 HD'),
        ("androstreamlivebsm2", 'TR:citroen Max 2 HD'),
        ("androstreamlivess1", 'TR:Sami 1 HD'),
        ("androstreamlivess2", 'TR:Sami 2 HD'),
        ("androstreamlivets", 'TR:mokoko Sport HD'),
        ("androstreamlivets1", 'TR:mokoko Sport 1 HD'),
        ("androstreamlivets2", 'TR:mokoko Sport 2 HD'),
        ("androstreamlivets3", 'TR:mokoko Sport 3 HD'),
        ("androstreamlivets4", 'TR:mokoko Sport 4 HD'),
        ("androstreamlivesm1", 'TR:So 1 HD'),
        ("androstreamlivesm2", 'TR:So 2 HD'),
        ("androstreamlivees1", 'TR:Euro 1 HD'),
        ("androstreamlivees2", 'TR:Euro 2 HD'),
        ("androstreamliveexn", 'TR:exo HD'),
        ("androstreamliveexn1", 'TR:exo 1 HD'),
        ("androstreamliveexn2", 'TR:exo 2 HD'),
        ("androstreamliveexn3", 'TR:exo 3 HD'),
        ("androstreamliveexn4", 'TR:exo 4 HD'),
        ("androstreamliveexn5", 'TR:exo 5 HD'),
        ("androstreamliveexn6", 'TR:exo 6 HD'),
        ("androstreamliveexn7", 'TR:exo 7 HD'),
        ("androstreamliveexn8", 'TR:exo 8 HD'),
        ("androstreamlivelivetb", 'TR:tab HD'),
        ("androstreamlivetb1", 'TR:tab 1 HD'),
        ("androstreamlivetb2", 'TR:tab 2 HD'),
        ("androstreamlivetb3", 'TR:tab 3 HD'),
        ("androstreamlivetb4", 'TR:tab 4 HD'),
        ("androstreamlivetb5", 'TR:tab 5 HD'),
        ("androstreamlivetb6", 'TR:tab 6 HD'),
        ("androstreamlivetb7", 'TR:tab 7 HD'),
        ("androstreamlivetb8", 'TR:tab 8 HD'),
    ]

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

    # ========== MATCHES OTOMATIK CEKME ==========
    print("Matches verisi cekiliyor (script4.js)...")
    matches_channels = []

    try:
        script4_url = f"{active_site}/script4.js"
        r_script4 = requests.get(script4_url, headers=headers, verify=False, timeout=15)
        karsilasmalar_match = re.search(
            r'karsilasmalar\s*=\s*(\[.*?\])\s*;',
            r_script4.text,
            re.DOTALL
        )
        if karsilasmalar_match:
            matches_data = json.loads(karsilasmalar_match.group(1))
            print(f"Matches bulundu: {len(matches_data)} adet mac")

            for m in matches_data:
                url_field = m.get("url", "")
                # /event.html?id=androstreamlivebs1 -> androstreamlivebs1
                id_match = re.search(r'id=([a-zA-Z0-9_\-]+)', url_field)
                if id_match:
                    cid = id_match.group(1)
                    cname = m.get("title", cid)
                    # Tarih ve lig bilgisini de ekle
                    tarih = m.get("tarih", "")
                    league = m.get("league", "")
                    live = m.get("live", False)
                    live_tag = " [CANLI]" if live else ""
                    full_name = f"{cname}{live_tag} | {league} | {tarih}"
                    matches_channels.append((cid, full_name))
        else:
            print("Matches (karsilasmalar) bulunamadi.")
    except Exception as e:
        print(f"Matches cekme hatasi: {e}")

    # Channels + Matches birlestir (tekrar yok)
    all_channels = list(channels)  # Sabit kanallar once
    existing_ids = {c[0] for c in all_channels}
    for cid, cname in matches_channels:
        if cid not in existing_ids:
            all_channels.append((cid, cname))
            existing_ids.add(cid)

    print(f"Toplam kanal sayisi: {len(all_channels)}")
    # ========== MATCHES BITIS ==========

    # Event sayfasindan baseurls al
    event_url = f"{active_site}/event.html?id=androstreamlivebs1"
    print(f"Event sayfasi kontrol ediliyor: {event_url}")

    try:
        r2 = requests.get(event_url, headers=headers, verify=False, timeout=10)
        h2_text = r2.text
    except Exception as e:
        print(f"Andro Panel: Event sayfasi alinamadi. Hata: {e}")
        return results

    baseurl_match = re.search(r'baseurls\s*=\s*\[(.*?)\]', h2_text, re.DOTALL | re.IGNORECASE)
    if not baseurl_match:
        print("Andro Panel: baseurls dizisi event sayfasinda bulunamadi.")
        return results

    urls_text = baseurl_match.group(1).replace('"', '').replace("'", "").replace("\n", "").replace("\r", "")
    servers = [url.strip() for url in urls_text.split(',') if url.strip().startswith("http")]
    servers = list(set(servers))
    print(f"Bulunan Sunucular: {servers}")

    # Aktif sunuculari test et
    active_servers = []
    test_id = "androstreamlivebs1"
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

    # M3U olustur
    for server in active_servers:
        server = server.rstrip('/')
        for cid, cname in all_channels:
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
