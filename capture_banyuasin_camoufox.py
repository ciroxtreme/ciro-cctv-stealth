#!/usr/bin/env python3
"""
capture_banyuasin_camoufox.py
Bypass Cloudflare Turnstile di cctv.banyuasinkab.go.id menggunakan Camoufox Stealth Browser
(Firefox anti-detect engine) dengan auto-solving Turnstile dan unduh snapshot stream kamera Banyuasin.
Adopsi strategi precision-click dari Theyka/Sophomoresty Turnstile bypass.
"""

import os
import sys
import time
import socket
import urllib.parse
from camoufox.sync_api import Camoufox

def get_warp_or_proxy():
    # 1. Cek local Cloudflare WARP tunnel di port 40000
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1)
    try:
        s.connect(("127.0.0.1", 40000))
        s.close()
        print("✅ [WARP] Terdeteksi Cloudflare WARP SOCKS5 Tunnel aktif di 127.0.0.1:40000!")
        return {"server": "socks5://127.0.0.1:40000"}
    except Exception:
        pass

    # 2. Cek env CF_PROXY atau PROXY_URL
    env_proxy = os.environ.get("CF_PROXY", "").strip() or os.environ.get("PROXY_URL", "").strip()
    if env_proxy:
        try:
            p = urllib.parse.urlparse(env_proxy)
            if p.hostname and p.port:
                cfg = {"server": f"{p.scheme or 'http'}://{p.hostname}:{p.port}"}
                if p.username:
                    cfg["username"] = urllib.parse.unquote(p.username)
                if p.password:
                    cfg["password"] = urllib.parse.unquote(p.password)
                print(f"✅ [PROXY] Menggunakan proxy dari env: {cfg['server']}")
                return cfg
        except Exception:
            pass

    print("ℹ️ [DIRECT] Menggunakan koneksi langsung tanpa proxy.")
    return None

def click_turnstile(page):
    """
    Klik Turnstile ala Uvuvew (download_bmkg_radar.py): klik elemen
    checkbox/label langsung di dalam iframe challenges.cloudflare.com,
    dipanggil tiap polling. Bukan precision-click koordinat mouse.
    """
    clicked = False
    try:
        for frame in page.frames:
            if "challenges.cloudflare.com" in (frame.url or ""):
                cb = frame.query_selector("input[type='checkbox'], #challenge-stage, .ctp-checkbox-label, label, div.cb-lb")
                if cb:
                    print("👆 [CLICK] Mengklik elemen Turnstile di dalam iframe (ala Uvuvew)...")
                    cb.click()
                    clicked = True
    except Exception:
        pass
    if clicked:
        return True
    # Elemen checkbox tidak ketemu: SATU klik presisi koordinat sebagai
    # pengganti (bukan klik kedua) — total tetap satu klik per attempt.
    try:
        iframe_el = page.query_selector('iframe[src*="challenges.cloudflare.com"]')
        if iframe_el:
            box = iframe_el.bounding_box()
            if box and box.get("width", 0) > 0 and box.get("height", 0) > 0:
                px = box["x"] + 28
                py = box["y"] + box["height"] / 2.0
                print(f"🖱️ [CLICK] Precision click iframe Turnstile ({px:.0f}, {py:.0f}) box={box}...")
                page.mouse.move(px, py)
                time.sleep(0.2)
                page.mouse.click(px, py)
                clicked = True
    except Exception as e:
        print(f"🧩 [CLICK-DIAG] precision gagal: {e}")
    if not clicked:
        try:
            el = page.query_selector('iframe[src*="challenges.cloudflare.com"]')
            if el:
                print(f"🧩 [CLICK-DIAG] iframe ada tapi tidak bisa diklik, box={el.bounding_box()}")
        except Exception:
            pass
    return clicked

def _try_config(output_dir, cam_ids, label, extra_kwargs, use_proxy):
    """Satu percobaan konfigurasi Camoufox ala Uvuvew. Return jumlah kamera berhasil."""
    kwargs = {
        "headless": True,
        "humanize": True,
        "i_know_what_im_doing": True,
        "window": (1280, 800),
    }
    kwargs.update(extra_kwargs)
    if use_proxy:
        proxy_cfg = get_warp_or_proxy()
        if proxy_cfg:
            kwargs["proxy"] = proxy_cfg
            if "geoip" not in kwargs:
                kwargs["geoip"] = True
    print(f"\n🧪 [VARIAN] {label}: proxy={'ya' if use_proxy else 'tidak'}, kwargs={ {k: v for k, v in kwargs.items() if k != 'proxy'} }")
    try:
        browser_ctx = Camoufox(**kwargs)
        browser = browser_ctx.__enter__()
    except Exception as e:
        print(f"[-] Varian {label} gagal launch: {e}")
        return 0
    try:
        page = browser.new_page()
        portal_url = "https://cctv.banyuasinkab.go.id/"
        print(f"📡 [NAVIGASI] Mengakses portal {portal_url} ...")
        page.goto(portal_url, timeout=60000)
        solved = False
        for attempt in range(1, 3):
            if attempt > 1:
                print(f"🔄 [RETRY] Percobaan ke-{attempt}/2 (Reload)...")
                try:
                    page.reload(timeout=45000)
                except Exception as e:
                    print(f"⚠️ Reload error: {e}")
                    page.goto(portal_url, timeout=60000)
            clicked_this_attempt = False
            for i in range(23):
                time.sleep(2)
                try:
                    title = page.title()
                    html_content = page.content()
                except Exception:
                    continue
                challenge_markers = ("just a moment", "un momento", "security verification",
                                     "attention required", "tunggu sebentar", "un instant")
                is_challenge = any(m in title.lower() for m in challenge_markers)
                has_portal = ("/stream/" in html_content or "leaflet" in html_content.lower())
                try:
                    cookie_names = [c.get("name") for c in page.context.cookies()]
                except Exception:
                    cookie_names = []
                has_clearance = "cf_clearance" in cookie_names
                print(f"⏳ [TUNGGU {label} Try {attempt}] Detik ke-{(i+1)*2}: Title='{title}', challenge={is_challenge}, portal={has_portal}, cf_clearance={has_clearance}")
                if not is_challenge and title.strip() and (has_portal or has_clearance):
                    time.sleep(5)
                    print(f"🎉 [BERHASIL] Varian {label} lolos! Judul: '{title}'")
                    solved = True
                    break
                if i == 2:
                    try:
                        print(f"🧩 [FRAMES {label}] {[f.url[:90] for f in page.frames]}")
                    except Exception:
                        pass
                # Panduan Ciro: manusia klik SEKALI, lalu tunggu spin
                # sampai centang. Maksimal 2 klik (1 per attempt x 2
                # attempt); kalau tetap gagal, browser terdeteksi palsu
                # — masalah fingerprint, bukan kurang klik.
                if not clicked_this_attempt:
                    if click_turnstile(page):
                        clicked_this_attempt = True
                        print(f"🖱️ [KLIK TUNGGAL {label} Try {attempt}] Sudah klik sekali, sekarang menunggu dengan sabar...")
            if solved:
                break
        if not solved:
            print(f"❌ [GAGAL] Varian {label} tidak menembus challenge.")
            return 0
        print(f"\n📸 [CAPTURE] Mengambil snapshot {len(cam_ids)} kamera...")
        success_count = 0
        for cid in cam_ids:
            out_file = os.path.join(output_dir, f"banyuasin_{cid}.jpg")
            stream_url = f"https://cctv.banyuasinkab.go.id/stream/{cid}"
            print(f"[*] Mengambil feed Cam ID {cid}: {stream_url} ...")
            js_fetch = """async (url) => {
                try {
                    const controller = new AbortController();
                    const timeoutId = setTimeout(() => controller.abort(), 12000);
                    const res = await fetch(url, {
                        headers: {
                            'Referer': 'https://cctv.banyuasinkab.go.id/',
                            'Accept': 'image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8'
                        },
                        signal: controller.signal
                    });
                    if (!res.ok) return { ok: false, status: res.status };

                    const reader = res.body.getReader();
                    let chunks = [];
                    let totalBytes = 0;

                    while (totalBytes < 1500000) {
                        const { done, value } = await reader.read();
                        if (done) break;
                        chunks.push(value);
                        totalBytes += value.length;

                        let merged = new Uint8Array(totalBytes);
                        let offset = 0;
                        for (const c of chunks) {
                            merged.set(c, offset);
                            offset += c.length;
                        }

                        let soi = -1;
                        for (let j = 0; j < merged.length - 1; j++) {
                            if (merged[j] === 0xFF && merged[j+1] === 0xD8) {
                                soi = j;
                                break;
                            }
                        }

                        if (soi !== -1) {
                            let eoi = -1;
                            for (let k = soi + 2; k < merged.length - 1; k++) {
                                if (merged[k] === 0xFF && merged[k+1] === 0xD9) {
                                    eoi = k + 2;
                                    break;
                                }
                            }

                            if (eoi !== -1) {
                                clearTimeout(timeoutId);
                                reader.cancel();
                                const jpegBytes = merged.slice(soi, eoi);
                                let binary = '';
                                const len = jpegBytes.byteLength;
                                for (let b = 0; b < len; b++) {
                                    binary += String.fromCharCode(jpegBytes[b]);
                                }
                                return { ok: true, base64: btoa(binary), size: jpegBytes.length };
                            }
                        }
                    }
                    clearTimeout(timeoutId);
                    return { ok: false, error: 'Frame marker not found' };
                } catch (e) {
                    return { ok: false, error: String(e) };
                }
            }"""
            try:
                result = page.evaluate(js_fetch, stream_url)
                if result.get("ok") and result.get("base64"):
                    import base64
                    raw_data = base64.b64decode(result["base64"])
                    with open(out_file, "wb") as f:
                        f.write(raw_data)
                    print(f"  [✓] Cam {cid} tersimpan ({len(raw_data)} bytes) ➔ {out_file}")
                    success_count += 1
                else:
                    print(f"  [-] Cam {cid} gagal: {result.get('error') or result.get('status')}")
            except Exception as e:
                print(f"  [-] Exception saat capture Cam {cid}: {e}")
            time.sleep(0.5)
        print(f"\n🏁 [SELESAI] Varian {label}: {success_count}/{len(cam_ids)} kamera.")
        return success_count
    finally:
        try:
            browser_ctx.__exit__(None, None, None)
        except Exception:
            pass


def capture_banyuasin(output_dir="output", cam_ids=None):
    os.makedirs(output_dir, exist_ok=True)
    if not cam_ids:
        cam_ids = ["1", "2", "6", "11", "3", "10", "9", "5", "12", "4", "13"]
    print(f"🚀 [INIT] Camoufox ala Uvuvew untuk {len(cam_ids)} kamera Banyuasin...")
    # Urutan varian: persis Uvuvew dulu (WARP+geoip), lalu tanpa proxy,
    # lalu WARP dengan locale Indonesia tanpa geoip (egress WARP sempat
    # terdeteksi Spanyol: judul challenge "Un momento…").
    # Klik tunggal 2x gagal = browser terdeteksi palsu (panduan Ciro),
    # jadi yang diganti fingerprint-nya: OS windows/macos/linux, headed
    # + disable_coop (satu-satunya mode yang memunculkan iframe Turnstile).
    variants = [
        ("headed-os-windows", {"headless": False, "disable_coop": True, "os": "windows"}, True),
        ("headed-os-macos", {"headless": False, "disable_coop": True, "os": "macos"}, True),
        ("headed-os-linux", {"headless": False, "disable_coop": True, "os": "linux"}, True),
    ]
    only = os.environ.get("CAMOUFOX_VARIANT", "").strip()
    if only:
        variants = [v for v in variants if v[0] == only] or variants
    for label, extra, use_proxy in variants:
        if _try_config(output_dir, cam_ids, label, extra, use_proxy) > 0:
            return True
    print("❌ Semua varian Camoufox gagal menembus challenge Banyuasin.")
    return False


if __name__ == "__main__":
    try:
        cams = sys.argv[1:] if len(sys.argv) > 1 else None
        ok = capture_banyuasin("output", cams)
        sys.exit(0 if ok else 1)
    except Exception as e:
        import traceback
        print(f"❌ [CRASH] Fatal Camoufox exception: {e}", file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)
