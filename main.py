import json
import ssl
import threading
import time
from datetime import datetime
import urllib.request
import flet as ft

# Konteks SSL agar request HTTPS berjalan lancar di Android tanpa paket tambahan
SSL_CTX = ssl.create_default_context()
SSL_CTX.check_hostname = False
SSL_CTX.verify_mode = ssl.CERT_NONE

# Daftar dompet dormant terkenal era awal Bitcoin (2010-2014)
DEFAULT_DORMANT_WALLETS = [
    {
        "label": "Whale Era 2011 (79.9K BTC)",
        "address": "1FeexV6bAHb8ybZjqQMjJrcCrHGW9sb6uF",
    },
    {
        "label": "Whale Era 2014 (53.8K BTC)",
        "address": "1LdRcdxfbSnmCYYNdeYpUnztiYzVfBEQeC",
    },
    {
        "label": "Whale Era 2010 (31.0K BTC)",
        "address": "12ib7dApVFvg82TXKycWBNpN8kFyiAN1dr",
    },
    {
        "label": "Whale Era 2010 (28.1K BTC)",
        "address": "12tkqA9xSoowkzoERHMWNKsTey55YEBqkv",
    },
]


def make_border(width=1, color="#334155"):
    if hasattr(ft, "Border"):
        return ft.Border.all(width, color)
    return ft.border.all(width, color)


def fetch_json(url, timeout=10):
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 OnChainRadar/1.0"},
    )
    with urllib.request.urlopen(req, context=SSL_CTX, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def short_hash(text, head=8, tail=6):
    if not text or len(text) <= head + tail:
        return text or "-"
    return f"{text[:head]}...{text[-tail:]}"


def main(page: ft.Page):
    page.title = "On-Chain Radar BTC"
    page.bgcolor = "#0B1120"
    page.padding = 12
    page.scroll = "auto"
    page.horizontal_alignment = "center"

    # State aplikasi
    state = {
        "btc_price": 0.0,
        "block_height": 0,
        "min_btc": 25.0,
        "auto_scan": False,
        "scanning": False,
        "active_tab": "whale",
        "seen_txids": set(),
        "watchlist": [dict(w) for w in DEFAULT_DORMANT_WALLETS],
    }

    def show_banner(msg, bg="#EF4444"):
        sb = ft.SnackBar(
            content=ft.Text(msg, color="#FFFFFF", weight="bold", size=13),
            bgcolor=bg,
        )
        if hasattr(page, "open"):
            page.open(sb)
        else:
            page.snack_bar = sb
            sb.open = True
            page.update()

    # --- KOMPONEN HEADER ---
    price_text = ft.Text("BTC: Memuat...", color="#F59E0B", weight="bold", size=14)
    block_text = ft.Text("Blok: #...", color="#38BDF8", weight="bold", size=13)
    status_text = ft.Text("Siap memindai jaringan Bitcoin", color="#94A3B8", size=12)

    header_card = ft.Container(
        width=420,
        bgcolor="#111827",
        border=make_border(1, "#1E293B"),
        border_radius=14,
        padding=14,
        content=ft.Column(
            spacing=6,
            horizontal_alignment="center",
            controls=[
                ft.Text(
                    "📡 BTC ON-CHAIN RADAR",
                    size=18,
                    weight="bold",
                    color="#F8FAFC",
                ),
                ft.Row(
                    alignment="center",
                    spacing=16,
                    controls=[price_text, block_text],
                ),
                status_text,
            ],
        ),
    )

    # --- TOMBOL NAVIGASI TAB ---
    whale_section = ft.Column(spacing=10, horizontal_alignment="center")
    dormant_section = ft.Column(spacing=10, horizontal_alignment="center", visible=False)

    tab_whale_btn = ft.Container(
        expand=True,
        bgcolor="#F59E0B",
        border_radius=10,
        padding=10,
        alignment=ft.Alignment(0, 0),
        content=ft.Text("🐋 Radar Paus Live", color="#0B1120", weight="bold", size=13),
    )
    tab_dormant_btn = ft.Container(
        expand=True,
        bgcolor="#1E293B",
        border_radius=10,
        padding=10,
        alignment=ft.Alignment(0, 0),
        content=ft.Text("💤 Dompet Dormant", color="#CBD5E1", weight="bold", size=13),
    )

    def switch_tab(tab_name):
        state["active_tab"] = tab_name
        if tab_name == "whale":
            whale_section.visible = True
            dormant_section.visible = False
            tab_whale_btn.bgcolor = "#F59E0B"
            tab_whale_btn.content.color = "#0B1120"
            tab_dormant_btn.bgcolor = "#1E293B"
            tab_dormant_btn.content.color = "#CBD5E1"
        else:
            whale_section.visible = False
            dormant_section.visible = True
            tab_whale_btn.bgcolor = "#1E293B"
            tab_whale_btn.content.color = "#CBD5E1"
            tab_dormant_btn.bgcolor = "#38BDF8"
            tab_dormant_btn.content.color = "#0B1120"
        page.update()

    tab_whale_btn.on_click = lambda e: switch_tab("whale")
    tab_dormant_btn.on_click = lambda e: switch_tab("dormant")

    tab_bar = ft.Container(
        width=420,
        content=ft.Row(spacing=8, controls=[tab_whale_btn, tab_dormant_btn]),
    )

    # --- SECTION 1: RADAR PAUS LIVE ---
    threshold_label = ft.Text("Filter Minimal: ≥ 25 BTC", color="#E2E8F0", size=13, weight="bold")
    whale_list_col = ft.Column(spacing=8, horizontal_alignment="center")

    def set_threshold(val):
        state["min_btc"] = val
        threshold_label.value = f"Filter Minimal: ≥ {int(val)} BTC"
        for btn, bval in threshold_buttons:
            btn.bgcolor = "#F59E0B" if bval == val else "#1E293B"
            btn.content.color = "#0B1120" if bval == val else "#CBD5E1"
        page.update()

    threshold_buttons = []
    filter_row_controls = []
    for amt in [10.0, 25.0, 50.0, 100.0]:
        b = ft.Container(
            expand=True,
            bgcolor="#F59E0B" if amt == 25.0 else "#1E293B",
            border_radius=8,
            padding=8,
            alignment=ft.Alignment(0, 0),
            content=ft.Text(
                f"{int(amt)} BTC",
                size=12,
                weight="bold",
                color="#0B1120" if amt == 25.0 else "#CBD5E1",
            ),
            on_click=lambda e, v=amt: set_threshold(v),
        )
        threshold_buttons.append((b, amt))
        filter_row_controls.append(b)

    scan_now_btn = ft.Container(
        expand=True,
        bgcolor="#10B981",
        border_radius=10,
        padding=11,
        alignment=ft.Alignment(0, 0),
        content=ft.Text("⚡ Scan Sekarang", color="#0B1120", weight="bold", size=13),
    )

    auto_scan_btn = ft.Container(
        expand=True,
        bgcolor="#1E293B",
        border=make_border(1, "#334155"),
        border_radius=10,
        padding=11,
        alignment=ft.Alignment(0, 0),
        content=ft.Text("🔄 Auto-Scan: OFF", color="#CBD5E1", weight="bold", size=13),
    )

    def check_utxo_dormancy(txid):
        """Mengecek umur koin (dalam tahun) dari transaksi input sebelumnya."""
        try:
            tx_data = fetch_json(f"https://mempool.space/api/tx/{txid}", timeout=6)
            vins = tx_data.get("vin", [])
            if not vins:
                return 0.0
            prev_txid = vins[0].get("txid")
            if not prev_txid:
                return 0.0
            prev_tx = fetch_json(f"https://mempool.space/api/tx/{prev_txid}", timeout=6)
            block_time = prev_tx.get("status", {}).get("block_time")
            if not block_time:
                return 0.0
            age_days = (time.time() - block_time) / 86400.0
            return round(age_days / 365.25, 1)
        except Exception:
            return 0.0

    def run_whale_scan():
        if state["scanning"]:
            return
        state["scanning"] = True
        status_text.value = "Memindai transaksi paus di mempool & blok..."
        page.update()

        try:
            # 1. Ambil harga BTC & tinggi blok terkini
            try:
                prices = fetch_json("https://mempool.space/api/v1/prices", timeout=8)
                state["btc_price"] = float(prices.get("USD", 0))
                tip = fetch_json("https://mempool.space/api/blocks/tip/height", timeout=8)
                state["block_height"] = int(tip)
                price_text.value = f"BTC: ${state['btc_price']:,.0f}"
                block_text.value = f"Blok: #{state['block_height']:,}"
            except Exception:
                pass

            # 2. Ambil transaksi unconfirmed dari blockchain.info
            whales_found = []
            try:
                raw_mempool = fetch_json(
                    "https://blockchain.info/unconfirmed-transactions?format=json",
                    timeout=10,
                )
                for tx in raw_mempool.get("txs", []):
                    total_sats = sum(o.get("value", 0) for o in tx.get("out", []))
                    btc_val = total_sats / 1e8
                    if btc_val >= state["min_btc"]:
                        whales_found.append(
                            {
                                "txid": tx.get("hash", ""),
                                "btc": btc_val,
                                "source": "MEMPOOL LIVE",
                                "in_cnt": len(tx.get("inputs", [])),
                                "out_cnt": len(tx.get("out", [])),
                                "time": tx.get("time", int(time.time())),
                            }
                        )
            except Exception:
                # Fallback jika blockchain.info sibuk: cek blok terkonfirmasi terakhir di mempool.space
                tip_hash = fetch_json("https://mempool.space/api/blocks/tip/hash", timeout=8)
                block_txs = fetch_json(
                    f"https://mempool.space/api/block/{tip_hash}/txs/0", timeout=10
                )
                for tx in block_txs:
                    total_sats = sum(o.get("value", 0) for o in tx.get("vout", []))
                    btc_val = total_sats / 1e8
                    if btc_val >= state["min_btc"]:
                        whales_found.append(
                            {
                                "txid": tx.get("txid", ""),
                                "btc": btc_val,
                                "source": f"BLOK #{state['block_height']}",
                                "in_cnt": len(tx.get("vin", [])),
                                "out_cnt": len(tx.get("vout", [])),
                                "time": tx.get("status", {}).get("block_time", int(time.time())),
                            }
                        )

            # Urutkan dari nilai BTC terbesar
            whales_found.sort(key=lambda x: x["btc"], reverse=True)
            top_whales = whales_found[:12]

            # 3. Cek umur koin (dormancy) untuk 5 transaksi terbesar
            new_alert = False
            cards = []
            for idx, item in enumerate(top_whales):
                dormant_years = check_utxo_dormancy(item["txid"]) if idx < 5 else 0.0
                is_dormant_wake = dormant_years >= 1.0
                usd_val = item["btc"] * state["btc_price"]

                if item["txid"] not in state["seen_txids"]:
                    state["seen_txids"].add(item["txid"])
                    new_alert = True

                badge_bg = "#EF4444" if is_dormant_wake else "#1E293B"
                badge_txt = (
                    f"🔥 DORMANT BANGUN ({dormant_years} Thn!)"
                    if is_dormant_wake
                    else f"⚡ {item['source']}"
                )
                badge_color = "#FFFFFF" if is_dormant_wake else "#38BDF8"
                border_col = "#EF4444" if is_dormant_wake else "#334155"

                ts_str = datetime.fromtimestamp(item["time"]).strftime("%H:%M:%S")
                cards.append(
                    ft.Container(
                        width=420,
                        bgcolor="#111827",
                        border=make_border(1, border_col),
                        border_radius=12,
                        padding=12,
                        content=ft.Column(
                            spacing=6,
                            controls=[
                                ft.Row(
                                    alignment="spaceBetween",
                                    controls=[
                                        ft.Container(
                                            bgcolor=badge_bg,
                                            border_radius=6,
                                            padding=ft.Padding(8, 3, 8, 3)
                                            if hasattr(ft, "Padding")
                                            else 5,
                                            content=ft.Text(
                                                badge_txt,
                                                size=11,
                                                weight="bold",
                                                color=badge_color,
                                            ),
                                        ),
                                        ft.Text(ts_str, size=11, color="#94A3B8"),
                                    ],
                                ),
                                ft.Text(
                                    f"🐋 {item['btc']:,.2f} BTC  (~${usd_val:,.0f})",
                                    size=16,
                                    weight="bold",
                                    color="#F59E0B",
                                ),
                                ft.Text(
                                    f"TXID: {short_hash(item['txid'], 12, 10)}  |  In: {item['in_cnt']} → Out: {item['out_cnt']}",
                                    size=11,
                                    color="#94A3B8",
                                ),
                            ],
                        ),
                    )
                )

            if not cards:
                cards.append(
                    ft.Container(
                        width=420,
                        bgcolor="#111827",
                        border=make_border(1, "#1E293B"),
                        border_radius=12,
                        padding=20,
                        alignment=ft.Alignment(0, 0),
                        content=ft.Text(
                            f"Belum ada transaksi ≥ {int(state['min_btc'])} BTC pada batch ini.\nCoba turunkan filter ke 10 BTC atau klik Scan lagi.",
                            color="#94A3B8",
                            size=12,
                            text_align="center",
                        ),
                    )
                )

            whale_list_col.controls = cards
            now_str = datetime.now().strftime("%H:%M:%S")
            status_text.value = f"Update terakhir: {now_str} | Ditemukan: {len(top_whales)} paus"

            if new_alert and top_whales:
                biggest = top_whales[0]["btc"]
                show_banner(f"🚨 PAUS TERDETEKSI: {biggest:,.2f} BTC bergerak!", "#D97706")

        except Exception as err:
            status_text.value = f"Gagal koneksi jaringan: {str(err)[:45]}"
        finally:
            state["scanning"] = False
            page.update()

    def trigger_scan_thread(e=None):
        threading.Thread(target=run_whale_scan, daemon=True).start()

    def toggle_auto_scan(e):
        state["auto_scan"] = not state["auto_scan"]
        if state["auto_scan"]:
            auto_scan_btn.bgcolor = "#065F46"
            auto_scan_btn.content.value = "🔄 Auto-Scan: ON (20d)"
            auto_scan_btn.content.color = "#A7F3D0"
            show_banner("Auto-Scan aktif setiap 20 detik", "#059669")
            threading.Thread(target=auto_scan_loop, daemon=True).start()
        else:
            auto_scan_btn.bgcolor = "#1E293B"
            auto_scan_btn.content.value = "🔄 Auto-Scan: OFF"
            auto_scan_btn.content.color = "#CBD5E1"
        page.update()

    def auto_scan_loop():
        while state["auto_scan"]:
            run_whale_scan()
            for _ in range(20):
                if not state["auto_scan"]:
                    return
                time.sleep(1)

    scan_now_btn.on_click = trigger_scan_thread
    auto_scan_btn.on_click = toggle_auto_scan

    whale_controls_card = ft.Container(
        width=420,
        bgcolor="#111827",
        border=make_border(1, "#1E293B"),
        border_radius=12,
        padding=12,
        content=ft.Column(
            spacing=10,
            horizontal_alignment="center",
            controls=[
                threshold_label,
                ft.Row(spacing=6, controls=filter_row_controls),
                ft.Row(spacing=8, controls=[scan_now_btn, auto_scan_btn]),
            ],
        ),
    )

    whale_section.controls = [whale_controls_card, whale_list_col]

    # --- SECTION 2: PANTAU DOMPET TUA (DORMANT WATCHLIST) ---
    dormant_list_col = ft.Column(spacing=8, horizontal_alignment="center")
    addr_input = ft.TextField(
        hint_text="Tempel alamat BTC (1..., 3..., bc1...)",
        bgcolor="#0F172A",
        color="#F8FAFC",
        border_color="#334155",
        text_size=12,
        expand=True,
    )
    label_input = ft.TextField(
        hint_text="Label dompet (opsional)",
        bgcolor="#0F172A",
        color="#F8FAFC",
        border_color="#334155",
        text_size=12,
        expand=True,
    )

    def refresh_dormant_wallets():
        status_text.value = "Memeriksa status saldo dompet dormant..."
        page.update()
        cards = []
        for idx, w in enumerate(state["watchlist"]):
            addr = w["address"]
            try:
                info = fetch_json(f"https://mempool.space/api/address/{addr}", timeout=8)
                c_stats = info.get("chain_stats", {})
                m_stats = info.get("mempool_stats", {})

                funded = c_stats.get("funded_txo_sum", 0)
                spent = c_stats.get("spent_txo_sum", 0)
                spent_cnt = c_stats.get("spent_txo_count", 0)
                mempool_tx = m_stats.get("tx_count", 0)

                bal_btc = (funded - spent) / 1e8
                usd_bal = bal_btc * state["btc_price"]

                is_moving = mempool_tx > 0 or spent_cnt > 0
                st_bg = "#EF4444" if mempool_tx > 0 else ("#D97706" if spent_cnt > 0 else "#065F46")
                st_txt = (
                    "🚨 TRANSAKSI MEMPOOL AKTIF!"
                    if mempool_tx > 0
                    else (f"⚠️ PERNAH KELUAR ({spent_cnt}x)" if spent_cnt > 0 else "💤 TIDUR (0 Keluar)")
                )

                cards.append(
                    ft.Container(
                        width=420,
                        bgcolor="#111827",
                        border=make_border(1, "#EF4444" if mempool_tx > 0 else "#334155"),
                        border_radius=12,
                        padding=12,
                        content=ft.Column(
                            spacing=6,
                            controls=[
                                ft.Row(
                                    alignment="spaceBetween",
                                    controls=[
                                        ft.Text(w["label"], weight="bold", size=13, color="#F8FAFC"),
                                        ft.Container(
                                            bgcolor=st_bg,
                                            border_radius=6,
                                            padding=5,
                                            content=ft.Text(
                                                st_txt, size=10, weight="bold", color="#FFFFFF"
                                            ),
                                        ),
                                    ],
                                ),
                                ft.Text(
                                    f"💰 {bal_btc:,.4f} BTC  (~${usd_bal:,.0f})",
                                    size=15,
                                    weight="bold",
                                    color="#38BDF8",
                                ),
                                ft.Row(
                                    alignment="spaceBetween",
                                    controls=[
                                        ft.Text(short_hash(addr, 14, 10), size=11, color="#94A3B8"),
                                        ft.Container(
                                            bgcolor="#1E293B",
                                            border_radius=6,
                                            padding=5,
                                            on_click=lambda e, i=idx: remove_wallet(i),
                                            content=ft.Text("🗑️ Hapus", size=11, color="#FCA5A5"),
                                        ),
                                    ],
                                ),
                            ],
                        ),
                    )
                )
            except Exception:
                cards.append(
                    ft.Container(
                        width=420,
                        bgcolor="#111827",
                        border=make_border(1, "#334155"),
                        border_radius=12,
                        padding=12,
                        content=ft.Text(
                            f"{w['label']} ({short_hash(addr)}) - Gagal memuat data",
                            color="#FCA5A5",
                            size=12,
                        ),
                    )
                )

        dormant_list_col.controls = cards
        status_text.value = f"Selesai memeriksa {len(state['watchlist'])} dompet dormant"
        page.update()

    def trigger_dormant_thread(e=None):
        threading.Thread(target=refresh_dormant_wallets, daemon=True).start()

    def add_wallet(e):
        addr = (addr_input.value or "").strip()
        lbl = (label_input.value or "").strip() or f"Dompet Pantauan #{len(state['watchlist']) + 1}"
        if len(addr) < 26:
            show_banner("Alamat BTC tidak valid!", "#EF4444")
            return
        state["watchlist"].insert(0, {"label": lbl, "address": addr})
        addr_input.value = ""
        label_input.value = ""
        show_banner("Alamat ditambahkan ke watchlist!", "#059669")
        trigger_dormant_thread()

    def remove_wallet(index):
        if 0 <= index < len(state["watchlist"]):
            state["watchlist"].pop(index)
            trigger_dormant_thread()

    add_wallet_btn = ft.Container(
        bgcolor="#38BDF8",
        border_radius=8,
        padding=10,
        alignment=ft.Alignment(0, 0),
        on_click=add_wallet,
        content=ft.Text("➕ Tambah Alamat", color="#0B1120", weight="bold", size=12),
    )

    check_dormant_btn = ft.Container(
        bgcolor="#10B981",
        border_radius=8,
        padding=10,
        alignment=ft.Alignment(0, 0),
        on_click=trigger_dormant_thread,
        content=ft.Text("🔍 Cek Semua Saldo & Pergerakan", color="#0B1120", weight="bold", size=12),
    )

    dormant_controls_card = ft.Container(
        width=420,
        bgcolor="#111827",
        border=make_border(1, "#1E293B"),
        border_radius=12,
        padding=12,
        content=ft.Column(
            spacing=8,
            controls=[
                ft.Text("Tambah Dompet Target Pantauan", weight="bold", size=13, color="#E2E8F0"),
                ft.Row(spacing=6, controls=[addr_input]),
                ft.Row(spacing=6, controls=[label_input, add_wallet_btn]),
                check_dormant_btn,
            ],
        ),
    )

    dormant_section.controls = [dormant_controls_card, dormant_list_col]

    # Susun tampilan utama terpusat
    page.add(
        ft.Column(
            spacing=12,
            horizontal_alignment="center",
            controls=[
                header_card,
                tab_bar,
                whale_section,
                dormant_section,
            ],
        )
    )

    # Jalankan pemindaian awal saat aplikasi dibuka
    trigger_scan_thread()
    trigger_dormant_thread()


if hasattr(ft, "run"):
    ft.run(main)
else:
    ft.app(target=main)
