import asyncio
import csv
import hashlib
import json
import os
import platform
import random
import re
import shutil
import sys
import threading
import time
import uuid
import requests
import sys
import subprocess
from datetime import datetime, timezone, timedelta
from tkinter import filedialog, messagebox
import tkinter as tk
from urllib.parse import urlparse

import customtkinter as ctk
import requests
from telethon import TelegramClient
from telethon.errors import (
    AuthKeyUnregisteredError,
    ChannelPrivateError,
    ChatAdminRequiredError,
    FloodWaitError,
    PeerFloodError,
    SessionPasswordNeededError,
    UserAlreadyParticipantError,
    UserChannelsTooMuchError,
    UserDeactivatedBanError,
    UserNotMutualContactError,
    UserPrivacyRestrictedError,
)
from telethon.tl.functions.channels import InviteToChannelRequest
from telethon.tl.types import (
    UserStatusLastMonth,
    UserStatusLastWeek,
    UserStatusOffline,
    UserStatusOnline,
    UserStatusRecently,
)

# ================= CONFIG =================
LICENSE_SERVER_URL = "https://script.google.com/macros/s/AKfycbz-kWA_rIyYpSX2HtEPO_T6alHu1-r_ORDVbeKMpkUtMyHxtyQPCs3vSGZcbtXJ87ab/exec"
APP_VERSION = "2.0"
VERSION_JSON_URL = "https://raw.githubusercontent.com/tgscraper/gramscrape_v2/main/version.json"

def check_for_updates():
    try:
        res = requests.get(VERSION_JSON_URL, timeout=5)
        if res.status_code != 200:
            return
        data = res.json()
        latest_ver = str(data.get("version", "")).strip()
        download_url = data.get("url", "").strip()

        if latest_ver and latest_ver != APP_VERSION and download_url:
            if getattr(sys, 'frozen', False):
                current_exe = sys.executable
                new_exe = current_exe + ".new"
                r = requests.get(download_url, stream=True, timeout=60)
                with open(new_exe, "wb") as f:
                    for chunk in r.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                bat_path = current_exe + "_update.bat"
                with open(bat_path, "w") as bat:
                    bat.write(f"""@echo off
timeout /t 2 /nobreak >nul
move /y "{new_exe}" "{current_exe}" >nul
start "" "{current_exe}"
del "%~f0"
""")
                subprocess.Popen([bat_path], shell=True)
                sys.exit(0)
    except Exception:
        pass
API_ID = 28046897
API_HASH = "8c4c29bab105c5857e1931e9ed7ca9d5"
# ==========================================

if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SESSIONS_DIR = os.path.join(BASE_DIR, "sessions")
DEAD_DIR = os.path.join(BASE_DIR, "dead_sessions")
LOGS_DIR = os.path.join(BASE_DIR, "logs")
EXPORTS_DIR = os.path.join(BASE_DIR, "exports")
LICENSE_FILE = os.path.join(BASE_DIR, "license.key")
STATE_FILE = os.path.join(BASE_DIR, "system_state.json")
ADDED_FILE = os.path.join(BASE_DIR, "added_history.json")
CONFIG_FILE = os.path.join(BASE_DIR, "config.json")

for d in (SESSIONS_DIR, DEAD_DIR, LOGS_DIR, EXPORTS_DIR):
    os.makedirs(d, exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def get_hwid():
    raw = f"{platform.node()}-{platform.machine()}-{uuid.getnode()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()
    return f"GS-{digest[:4]}-{digest[4:8]}-{digest[8:12]}-{digest[12:16]}"


def now_ts():
    return datetime.now(IST).strftime("%H:%M:%S")


def today_str():
    return datetime.now(IST).strftime("%Y-%m-%d")


def load_json(path, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass


def clean_tg_link(raw):
    s = (raw or "").strip()
    if not s:
        return ""
    s = re.sub(r"^https?://(www\.)?(t\.me|telegram\.me)/", "", s, flags=re.I)
    s = s.split("?")[0].strip("/")
    if s.startswith("+") or s.startswith("joinchat/"):
        return f"https://t.me/{s}"
    return s.lstrip("@")


def parse_proxy(proxy_str):
    p = (proxy_str or "").strip()
    if not p:
        return None
    try:
        import socks
        if "://" not in p:
            p = "socks5://" + p
        u = urlparse(p)
        scheme = u.scheme.lower()
        ptype = socks.SOCKS5 if "socks5" in scheme else (socks.SOCKS4 if "socks4" in scheme else socks.HTTP)
        if not u.hostname or not u.port:
            return None
        return (ptype, u.hostname, u.port, True, u.username, u.password)
    except Exception:
        return None


def verify_key_online(key, hwid):
    try:
        r = requests.post(
            LICENSE_SERVER_URL,
            json={"key": key, "hwid": hwid},
            timeout=15,
        )
        ct = r.headers.get("content-type", "")
        data = r.json() if ct.startswith("application/json") else {}
        if r.status_code == 200 and data.get("ok"):
            return True, data.get("msg", "Active")
        return False, f"Cloud Authorization Denied. {data.get('msg', 'Invalid HWID/Key pairing.')}"
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        return False, "Check your internet connection and try again."
    except Exception:
        return False, "Check your internet connection and try again."


class LicenseWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Cloud Verification Guard")
        self.geometry("460x310")
        self.resizable(False, False)
        self.configure(fg_color="#1c1c1c")
        self.hwid = get_hwid()
        self.verified = False

        ctk.CTkLabel(
            self,
            text="Live License Activation Check",
            font=("Segoe UI", 18, "bold"),
            text_color="#f0f0f0",
        ).pack(pady=(22, 16))

        ctk.CTkLabel(
            self,
            text="Your Machine Hardware Code (HWID):",
            font=("Segoe UI", 12),
            text_color="#cccccc",
        ).pack()

        hwid_entry = ctk.CTkEntry(
            self, width=380, height=34, justify="center", font=("Consolas", 13)
        )
        hwid_entry.insert(0, self.hwid)
        hwid_entry.configure(state="readonly")
        hwid_entry.pack(pady=(6, 12))

        ctk.CTkLabel(
            self,
            text="Enter Cloud License Registration Key:",
            font=("Segoe UI", 12),
            text_color="#cccccc",
        ).pack()

        self.key_entry = ctk.CTkEntry(
            self, width=380, height=34, justify="center", font=("Consolas", 13)
        )
        self.key_entry.pack(pady=(6, 8))

        self.status_lbl = ctk.CTkLabel(
            self, text="", font=("Segoe UI", 12), text_color="#ff5c5c", wraplength=400
        )
        self.status_lbl.pack(pady=(2, 8))

        self.verify_btn = ctk.CTkButton(
            self,
            text="Verify License Online",
            width=220,
            height=36,
            fg_color="#2ecc71",
            hover_color="#27ae60",
            text_color="#ffffff",
            font=("Segoe UI", 13, "bold"),
            command=self.on_verify,
        )
        self.verify_btn.pack(pady=(4, 16))

        if os.path.exists(LICENSE_FILE):
            try:
                saved = open(LICENSE_FILE, "r", encoding="utf-8").read().strip()
                if saved:
                    self.key_entry.insert(0, saved)
                    self.after(200, self.on_verify)
            except Exception:
                pass

    def on_verify(self):
        key = self.key_entry.get().strip()
        if not key:
            self.status_lbl.configure(text="Please enter your license key.", text_color="#ff5c5c")
            return
        self.verify_btn.configure(state="disabled", text="Checking...")
        self.status_lbl.configure(text="Contacting cloud server...", text_color="#aaaaaa")

        def worker():
            ok, msg = verify_key_online(key, self.hwid)
            self.after(0, lambda: self.finish_verify(ok, msg, key))

        threading.Thread(target=worker, daemon=True).start()

    def finish_verify(self, ok, msg, key):
        self.verify_btn.configure(state="normal", text="Verify License Online")
        if ok:
            try:
                with open(LICENSE_FILE, "w", encoding="utf-8") as f:
                    f.write(key)
            except Exception:
                pass
            self.verified = True
            self.destroy()
        else:
            self.status_lbl.configure(text=msg, text_color="#ff5c5c")


class OTPLoginDialog(ctk.CTkToplevel):
    def __init__(self, parent, on_success):
        super().__init__(parent)
        self.title("Login with Phone + OTP")
        self.geometry("420x390")
        self.resizable(False, False)
        self.grab_set()
        self.on_success = on_success
        self.parent = parent

        self.loop = asyncio.new_event_loop()
        self.loop_thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.loop_thread.start()

        self.client = None
        self.phone = ""
        self.phone_code_hash = None
        self.session_path = None

        ctk.CTkLabel(self, text="Add Telegram Account (OTP)", font=("Segoe UI", 16, "bold")).pack(pady=(16, 8))

        self.phone_entry = ctk.CTkEntry(self, width=320, height=34, placeholder_text="Phone with country code (e.g. +919876543210)")
        self.phone_entry.pack(pady=6)

        self.proxy_entry = ctk.CTkEntry(self, width=320, height=32, placeholder_text="Optional Proxy (socks5://user:pass@ip:port)")
        self.proxy_entry.pack(pady=6)

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.pack(pady=6)
        self.send_btn = ctk.CTkButton(btn_row, text="Send OTP", width=150, command=lambda: self.send_otp(False))
        self.send_btn.pack(side="left", padx=5)
        self.sms_btn = ctk.CTkButton(btn_row, text="Force SMS!", width=150, fg_color="#e67e22", hover_color="#d35400", state="disabled", command=lambda: self.send_otp(True))
        self.sms_btn.pack(side="left", padx=5)

        self.otp_entry = ctk.CTkEntry(self, width=320, height=34, placeholder_text="Enter OTP Code")
        self.otp_entry.pack(pady=6)

        self.pw_entry = ctk.CTkEntry(self, width=320, height=34, placeholder_text="2FA Password (only if enabled)", show="*")
        self.pw_entry.pack(pady=6)

        self.verify_btn = ctk.CTkButton(self, text="Verify & Save Session", width=220, height=36, fg_color="#2ecc71", hover_color="#27ae60", state="disabled", command=self.verify_otp)
        self.verify_btn.pack(pady=10)

        self.status_lbl = ctk.CTkLabel(self, text="", font=("Segoe UI", 12), wraplength=380)
        self.status_lbl.pack(pady=4)

        self.protocol("WM_DELETE_WINDOW", self._close)

    def _run_coro(self, coro, cb):
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        def waiter():
            try:
                res = fut.result()
                self.after(0, lambda: cb(True, res))
            except Exception as e:
                self.after(0, lambda: cb(False, e))
        threading.Thread(target=waiter, daemon=True).start()

    def send_otp(self, force_sms=False):
        phone = self.phone_entry.get().strip()
        if not phone.startswith("+") or len(phone) < 8:
            self.status_lbl.configure(text="Enter valid phone with country code (e.g. +91...)", text_color="#ff5c5c")
            return
        self.phone = phone
        clean_name = phone.replace("+", "").replace(" ", "")
        self.session_path = os.path.join(SESSIONS_DIR, clean_name)
        proxy = parse_proxy(self.proxy_entry.get().strip())

        self.send_btn.configure(state="disabled")
        self.sms_btn.configure(state="disabled")
        self.status_lbl.configure(text="Sending OTP code...", text_color="#aaaaaa")

        async def _send():
            if self.client is None:
                self.client = TelegramClient(self.session_path, API_ID, API_HASH, proxy=proxy)
                await self.client.connect()
            sent = await self.client.send_code_request(phone, force_sms=force_sms)
            return sent.phone_code_hash

        def _done(ok, res):
            self.send_btn.configure(state="normal")
            self.sms_btn.configure(state="normal")
            if ok:
                self.phone_code_hash = res
                self.verify_btn.configure(state="normal")
                txt = "OTP sent via SMS!" if force_sms else "OTP sent! Check Telegram / SMS."
                self.status_lbl.configure(text=txt, text_color="#2ecc71")
            else:
                self.status_lbl.configure(text=f"Error: {res}", text_color="#ff5c5c")

        self._run_coro(_send(), _done)

    def verify_otp(self):
        code = self.otp_entry.get().strip()
        pw = self.pw_entry.get().strip()
        if not code:
            self.status_lbl.configure(text="Please enter the OTP code.", text_color="#ff5c5c")
            return
        self.verify_btn.configure(state="disabled")
        self.status_lbl.configure(text="Verifying...", text_color="#aaaaaa")

        async def _verify():
            try:
                await self.client.sign_in(phone=self.phone, code=code, phone_code_hash=self.phone_code_hash)
            except SessionPasswordNeededError:
                if not pw:
                    return "2FA_REQUIRED"
                await self.client.sign_in(password=pw)
            me = await self.client.get_me()
            await self.client.disconnect()
            return f"OK:{me.phone or self.phone}"

        def _done(ok, res):
            if ok and res == "2FA_REQUIRED":
                self.verify_btn.configure(state="normal")
                self.status_lbl.configure(text="2FA password required. Enter it above & click Verify again.", text_color="#f39c12")
            elif ok:
                proxy_val = self.proxy_entry.get().strip()
                fname = os.path.basename(self.session_path) + ".session"
                if proxy_val:
                    self.parent.gs_state.setdefault("proxies", {})[fname] = proxy_val
                    save_json(STATE_FILE, self.parent.gs_state)
                self.on_success(fname)
                self._close()
            else:
                self.verify_btn.configure(state="normal")
                self.status_lbl.configure(text=f"Failed: {res}", text_color="#ff5c5c")

        self._run_coro(_verify(), _done)

    def _close(self):
        try:
            if self.client and self.client.is_connected():
                asyncio.run_coroutine_threadsafe(self.client.disconnect(), self.loop)
        except Exception:
            pass
        try:
            self.loop.call_soon_threadsafe(self.loop.stop)
        except Exception:
            pass
        self.destroy()


class GramScrapeApp(ctk.CTk):
    def __init__(self, hwid):
        super().__init__()
        self.title("GramScrape V2 - Telegram Scraper & Channel Adder")
        self.geometry("1120x680")
        self.minsize(960, 600)
        self.hwid = hwid

        self.stop_flag = False
        self.pause_flag = False
        self.running = False
        self.compact_mode = False
        self.last_scraped_users = []

        self.config_data = load_json(CONFIG_FILE, {
            "delay_min": 6,
            "delay_max": 12,
            "daily_limit": 40,
            "theme": "dark",
            "from_link": "",
            "to_link": "",
        })
        self.gs_state = load_json(STATE_FILE, {
            "cooldowns": {},
            "notes": {},
            "proxies": {},
            "daily_counts": {},
            "health": {},
        })
        self.added_history = set(load_json(ADDED_FILE, []))
        self.log_file_path = os.path.join(LOGS_DIR, f"gramscrape_{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}.log")

        ctk.set_appearance_mode(self.config_data.get("theme", "dark"))
        self._build_ui()
        self.refresh_sessions()
        self._startup_check()

    def _startup_check(self):
        self.log(f"System Ready. Cloud link active for HWID: {self.hwid}")
        def _net_check():
            try:
                requests.get("https://api.telegram.org", timeout=6)
                self.log("Startup Check: Internet & folders OK.")
            except Exception:
                self.log("Warning: Internet connection seems slow/offline.")
        threading.Thread(target=_net_check, daemon=True).start()

    def _build_ui(self):
        # Top Header Bar
        header = ctk.CTkFrame(self, height=42, corner_radius=0)
        header.pack(fill="x", padx=0, pady=0)
        ctk.CTkLabel(header, text="GramScrape V2", font=("Segoe UI", 16, "bold")).pack(side="left", padx=14, pady=8)

        self.compact_btn = ctk.CTkButton(header, text="Mini Mode", width=90, height=28, command=self.toggle_compact)
        self.compact_btn.pack(side="right", padx=(4, 12), pady=7)

        self.theme_btn = ctk.CTkButton(header, text="Light / Dark", width=95, height=28, command=self.toggle_theme)
        self.theme_btn.pack(side="right", padx=4, pady=7)

        ctk.CTkButton(header, text="Desktop Shortcut", width=120, height=28, command=self.create_shortcut).pack(side="right", padx=4, pady=7)

        self.main_container = ctk.CTkFrame(self, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True)

        top_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        top_frame.pack(fill="x", padx=12, pady=(10, 6))
        top_frame.grid_columnconfigure((0, 1, 2), weight=1, uniform="col")

        # --- Column 1: Sessions Management ---
        col1 = ctk.CTkFrame(top_frame, corner_radius=8)
        col1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        ctk.CTkLabel(col1, text="Sessions Management", font=("Segoe UI", 14, "bold")).pack(pady=(10, 6))

        s_btn_row = ctk.CTkFrame(col1, fg_color="transparent")
        s_btn_row.pack(fill="x", padx=12, pady=(0, 6))
        ctk.CTkButton(s_btn_row, text="OTP Login", fg_color="#2d8ad4", hover_color="#3498db", height=32, command=self.open_otp_login).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ctk.CTkButton(s_btn_row, text="Import .session", fg_color="#2d8ad4", hover_color="#3498db", height=32, command=self.add_session_file).pack(side="left", expand=True, fill="x", padx=(3, 0))

        s_btn_row2 = ctk.CTkFrame(col1, fg_color="transparent")
        s_btn_row2.pack(fill="x", padx=12, pady=(0, 6))
        ctk.CTkButton(s_btn_row2, text="Check Health", fg_color="#2d8ad4", hover_color="#3498db", height=30, command=self.check_all_sessions).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ctk.CTkButton(s_btn_row2, text="Clean Dead", fg_color="#2d8ad4", hover_color="#3498db", height=30, command=self.clean_dead_sessions).pack(side="left", expand=True, fill="x", padx=(3, 0))

        s_btn_row3 = ctk.CTkFrame(col1, fg_color="transparent")
        s_btn_row3.pack(fill="x", padx=12, pady=(0, 6))
        ctk.CTkButton(s_btn_row3, text="Note / Proxy", fg_color="#2d8ad4", hover_color="#3498db", height=28, command=self.edit_session_meta).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ctk.CTkButton(s_btn_row3, text="Remove!", fg_color="#d94436", hover_color="#c0392b", height=28, command=self.remove_session).pack(side="left", expand=True, fill="x", padx=(3, 0))

        self.search_entry = ctk.CTkEntry(col1, placeholder_text="Search session...", height=30)
        self.search_entry.pack(fill="x", padx=12, pady=(0, 6))
        self.search_entry.bind("<KeyRelease>", lambda e: self.refresh_sessions())

        self.session_listbox = tk.Listbox(
            col1,
            bg="#1b2633",
            fg="#ffffff",
            selectbackground="#2980b9",
            selectforeground="#ffffff",
            bd=0,
            highlightthickness=0,
            font=("Consolas", 10),
            height=9,
        )
        self.session_listbox.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        # --- Column 2: Configuration Settings ---
        col2 = ctk.CTkFrame(top_frame, corner_radius=8)
        col2.grid(row=0, column=1, sticky="nsew", padx=6)
        ctk.CTkLabel(col2, text="Configuration Settings", font=("Segoe UI", 14, "bold")).pack(pady=(10, 6))

        delay_row = ctk.CTkFrame(col2, fg_color="transparent")
        delay_row.pack(fill="x", padx=14, pady=(0, 8))
        self.delay_min_entry = ctk.CTkEntry(delay_row, placeholder_text="Min sec", height=32)
        self.delay_min_entry.insert(0, str(self.config_data.get("delay_min", 6)))
        self.delay_min_entry.pack(side="left", expand=True, fill="x", padx=(0, 4))

        self.delay_max_entry = ctk.CTkEntry(delay_row, placeholder_text="Max sec", height=32)
        self.delay_max_entry.insert(0, str(self.config_data.get("delay_max", 12)))
        self.delay_max_entry.pack(side="left", expand=True, fill="x", padx=(4, 0))

        self.limit_entry = ctk.CTkEntry(col2, placeholder_text="Daily Limit per Account (e.g. 40)", height=32)
        self.limit_entry.insert(0, str(self.config_data.get("daily_limit", 40)))
        self.limit_entry.pack(fill="x", padx=14, pady=(0, 8))

        self.from_entry = ctk.CTkEntry(col2, placeholder_text="From Channel / Group Link", height=32)
        self.from_entry.insert(0, self.config_data.get("from_link", ""))
        self.from_entry.pack(fill="x", padx=14, pady=(0, 8))

        self.to_entry = ctk.CTkEntry(col2, placeholder_text="To Channel / Target Link", height=32)
        self.to_entry.insert(0, self.config_data.get("to_link", ""))
        self.to_entry.pack(fill="x", padx=14, pady=(0, 8))

        util_row = ctk.CTkFrame(col2, fg_color="transparent")
        util_row.pack(fill="x", padx=14, pady=(0, 8))
        ctk.CTkButton(util_row, text="Preview Count", height=30, command=self.preview_count).pack(side="left", expand=True, fill="x", padx=(0, 3))
        ctk.CTkButton(util_row, text="Save Config", height=30, command=self.save_settings).pack(side="left", expand=True, fill="x", padx=(3, 0))

        ctrl_row = ctk.CTkFrame(col2, fg_color="transparent")
        ctrl_row.pack(fill="x", padx=14, pady=(0, 10))
        self.pause_btn = ctk.CTkButton(ctrl_row, text="PAUSE", fg_color="#7f8c8d", height=34, state="disabled", command=self.toggle_pause)
        self.pause_btn.pack(side="left", expand=True, fill="x", padx=(0, 3))
        self.stop_btn = ctk.CTkButton(ctrl_row, text="STOP", fg_color="#a3adb0", text_color="#111111", font=("Segoe UI", 12, "bold"), height=34, state="disabled", command=self.stop_action)
        self.stop_btn.pack(side="left", expand=True, fill="x", padx=(3, 0))

        # --- Column 3: Extraction & Auto-Add ---
        col3 = ctk.CTkFrame(top_frame, corner_radius=8)
        col3.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        ctk.CTkLabel(col3, text="Extraction & Auto-Add", font=("Segoe UI", 14, "bold")).pack(pady=(10, 6))

        self.action_buttons = []
        modes = [
            ("Get all!", "all"),
            ("Get recently!", "recently"),
            ("Get week!", "week"),
            ("Get month!", "month"),
            ("Get offline!", "offline"),
        ]
        for label, mode in modes:
            btn = ctk.CTkButton(
                col3,
                text=label,
                fg_color="#2d8ad4",
                hover_color="#3498db",
                height=34,
                command=lambda m=mode: self.start_pipeline(m),
            )
            btn.pack(fill="x", padx=16, pady=(0, 7))
            self.action_buttons.append(btn)

        exp_row = ctk.CTkFrame(col3, fg_color="transparent")
        exp_row.pack(fill="x", padx=16, pady=(4, 10))
        ctk.CTkButton(exp_row, text="Export CSV", height=30, command=lambda: self.export_users("csv")).pack(side="left", expand=True, fill="x", padx=2)
        ctk.CTkButton(exp_row, text="JSON", height=30, command=lambda: self.export_users("json")).pack(side="left", expand=True, fill="x", padx=2)
        ctk.CTkButton(exp_row, text="TXT", height=30, command=lambda: self.export_users("txt")).pack(side="left", expand=True, fill="x", padx=2)

        # --- Progress Bar ---
        prog_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        prog_frame.pack(fill="x", padx=14, pady=(2, 4))
        self.progress_bar = ctk.CTkProgressBar(prog_frame, height=12)
        self.progress_bar.set(0)
        self.progress_bar.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.progress_lbl = ctk.CTkLabel(prog_frame, text="0 / 0 | ETA: --", font=("Consolas", 11))
        self.progress_lbl.pack(side="right")

        # --- Bottom Log Console ---
        log_frame = ctk.CTkFrame(self.main_container, corner_radius=8)
        log_frame.pack(fill="both", expand=True, padx=12, pady=(2, 12))

        log_top = ctk.CTkFrame(log_frame, fg_color="transparent")
        log_top.pack(fill="x", padx=8, pady=(6, 2))
        ctk.CTkLabel(log_top, text="Live Activity Logs (auto-saved to /logs)", font=("Segoe UI", 12, "bold")).pack(side="left")
        ctk.CTkButton(log_top, text="Copy Logs", width=85, height=24, command=self.copy_logs).pack(side="right", padx=3)
        ctk.CTkButton(log_top, text="Clear", width=65, height=24, command=lambda: self.log_box.delete("1.0", tk.END)).pack(side="right", padx=3)

        self.log_box = tk.Text(
            log_frame,
            bg="#151722",
            fg="#38d39f",
            font=("Consolas", 10),
            bd=0,
            highlightthickness=0,
            wrap="word",
            padx=10,
            pady=8,
        )
        self.log_box.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def log(self, msg):
        line = f"[{now_ts()}] {msg}\n"
        try:
            with open(self.log_file_path, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass

        def _append():
            self.log_box.insert(tk.END, line)
            self.log_box.see(tk.END)

        self.after(0, _append)

    def copy_logs(self):
        txt = self.log_box.get("1.0", tk.END).strip()
        self.clipboard_clear()
        self.clipboard_append(txt)
        messagebox.showinfo("Copied", "Logs copied to clipboard!")

    def toggle_theme(self):
        cur = ctk.get_appearance_mode().lower()
        nxt = "light" if cur == "dark" else "dark"
        ctk.set_appearance_mode(nxt)
        self.config_data["theme"] = nxt
        save_json(CONFIG_FILE, self.config_data)

    def toggle_compact(self):
        self.compact_mode = not self.compact_mode
        if self.compact_mode:
            self.geometry("420x160")
            self.compact_btn.configure(text="Full View")
        else:
            self.geometry("1120x680")
            self.compact_btn.configure(text="Mini Mode")

    def create_shortcut(self):
        if os.name != "nt":
            messagebox.showinfo("Info", "Desktop shortcut creation works on Windows.")
            return
        try:
            desktop = os.path.join(os.path.expanduser("~"), "Desktop")
            bat_path = os.path.join(desktop, "GramScrape_V2.bat")
            target = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
            with open(bat_path, "w", encoding="utf-8") as f:
                f.write(f'@echo off\nstart "" "{target}"\n')
            messagebox.showinfo("Shortcut Created", "Desktop shortcut (GramScrape_V2.bat) created!")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def save_settings(self):
        try:
            dmin = max(1, int(self.delay_min_entry.get().strip() or "6"))
            dmax = max(dmin, int(self.delay_max_entry.get().strip() or str(dmin + 4)))
            dlim = max(1, int(self.limit_entry.get().strip() or "40"))
        except ValueError:
            dmin, dmax, dlim = 6, 12, 40
        self.config_data.update({
            "delay_min": dmin,
            "delay_max": dmax,
            "daily_limit": dlim,
            "from_link": self.from_entry.get().strip(),
            "to_link": self.to_entry.get().strip(),
        })
        save_json(CONFIG_FILE, self.config_data)
        self.log(f"Settings saved (Delay: {dmin}-{dmax}s, Daily Limit: {dlim}/acc).")

    def get_session_files(self):
        return sorted(f for f in os.listdir(SESSIONS_DIR) if f.endswith(".session"))

    def get_session_paths(self):
        return [os.path.join(SESSIONS_DIR, f) for f in self.get_session_files()]

    def _get_daily_count(self, fname):
        dc = self.gs_state.setdefault("daily_counts", {})
        day_map = dc.setdefault(today_str(), {})
        return int(day_map.get(fname, 0))

    def _inc_daily_count(self, fname):
        dc = self.gs_state.setdefault("daily_counts", {})
        day_map = dc.setdefault(today_str(), {})
        day_map[fname] = int(day_map.get(fname, 0)) + 1
        save_json(STATE_FILE, self.gs_state)

    def refresh_sessions(self):
        query = self.search_entry.get().strip().lower() if hasattr(self, "search_entry") else ""
        self.session_listbox.delete(0, tk.END)
        dlim = int(self.config_data.get("daily_limit", 40))
        now = time.time()
        self._listed_files = []
        for f in self.get_session_files():
            name = f.replace(".session", "")
            note = self.gs_state.get("notes", {}).get(f, "")
            if query and query not in name.lower() and query not in note.lower():
                continue
            cd = self.gs_state.get("cooldowns", {}).get(f, 0)
            health = self.gs_state.get("health", {}).get(f, "ok")
            cnt = self._get_daily_count(f)
            if health == "dead":
                badge = "🔴"
            elif now < cd:
                badge = "🟡"
            else:
                badge = "🟢"
            note_txt = f" [{note}]" if note else ""
            self.session_listbox.insert(tk.END, f"{badge} {name} ({cnt}/{dlim}){note_txt}")
            self._listed_files.append(f)

    def _selected_session_file(self):
        sel = self.session_listbox.curselection()
        if not sel or sel[0] >= len(getattr(self, "_listed_files", [])):
            return None
        return self._listed_files[sel[0]]

    def open_otp_login(self):
        OTPLoginDialog(self, lambda fname: (self.refresh_sessions(), self.log(f"OTP login saved session: {fname}")))

    def add_session_file(self):
        paths = filedialog.askopenfilenames(
            title="Select .session file(s)",
            filetypes=[("Telegram Session", "*.session")],
        )
        if not paths:
            return
        added = 0
        for p in paths:
            dest = os.path.join(SESSIONS_DIR, os.path.basename(p))
            try:
                shutil.copy2(p, dest)
                added += 1
            except Exception as e:
                self.log(f"Failed to import {os.path.basename(p)}: {e}")
        self.refresh_sessions()
        self.log(f"Imported {added} session file(s) locally.")

    def remove_session(self):
        fname = self._selected_session_file()
        if not fname:
            messagebox.showinfo("Info", "Select a session to remove.")
            return
        path = os.path.join(SESSIONS_DIR, fname)
        if os.path.exists(path):
            os.remove(path)
        self.refresh_sessions()
        self.log(f"Removed session: {fname}")

    def edit_session_meta(self):
        fname = self._selected_session_file()
        if not fname:
            messagebox.showinfo("Info", "Select a session first.")
            return
        win = ctk.CTkToplevel(self)
        win.title(f"Edit Meta - {fname}")
        win.geometry("380x220")
        win.grab_set()
        ctk.CTkLabel(win, text="Note / Label:").pack(pady=(14, 2))
        note_e = ctk.CTkEntry(win, width=320)
        note_e.insert(0, self.gs_state.get("notes", {}).get(fname, ""))
        note_e.pack(pady=2)

        ctk.CTkLabel(win, text="Proxy (socks5://user:pass@ip:port):").pack(pady=(10, 2))
        prx_e = ctk.CTkEntry(win, width=320)
        prx_e.insert(0, self.gs_state.get("proxies", {}).get(fname, ""))
        prx_e.pack(pady=2)

        def _save():
            self.gs_state.setdefault("notes", {})[fname] = note_e.get().strip()
            self.gs_state.setdefault("proxies", {})[fname] = prx_e.get().strip()
            save_json(STATE_FILE, self.gs_state)
            self.refresh_sessions()
            self.log(f"Updated note/proxy for {fname}")
            win.destroy()

        ctk.CTkButton(win, text="Save", command=_save).pack(pady=14)

    def check_all_sessions(self):
        files = self.get_session_files()
        if not files:
            messagebox.showinfo("Info", "No sessions found.")
            return
        self.log(f"Checking health of {len(files)} session(s)...")

        async def _check():
            for f in files:
                p = os.path.join(SESSIONS_DIR, f)
                proxy = parse_proxy(self.gs_state.get("proxies", {}).get(f, ""))
                c = TelegramClient(p, API_ID, API_HASH, proxy=proxy)
                try:
                    await c.connect()
                    if await c.is_user_authorized():
                        self.gs_state.setdefault("health", {})[f] = "ok"
                        self.log(f"Health OK: {f}")
                    else:
                        self.gs_state.setdefault("health", {})[f] = "dead"
                        self.log(f"Health DEAD (Unauthorized): {f}")
                except (UserDeactivatedBanError, AuthKeyUnregisteredError):
                    self.gs_state.setdefault("health", {})[f] = "dead"
                    self.log(f"Health DEAD (Banned/Revoked): {f}")
                except Exception as e:
                    self.log(f"Health WARN ({f}): {e}")
                finally:
                    try:
                        await c.disconnect()
                    except Exception:
                        pass
            save_json(STATE_FILE, self.gs_state)
            self.after(0, self.refresh_sessions)
            self.log("Health check finished.")

        threading.Thread(target=lambda: asyncio.run(_check()), daemon=True).start()

    def clean_dead_sessions(self):
        moved = 0
        for f in list(self.get_session_files()):
            if self.gs_state.get("health", {}).get(f) == "dead":
                shutil.move(os.path.join(SESSIONS_DIR, f), os.path.join(DEAD_DIR, f))
                moved += 1
        self.refresh_sessions()
        self.log(f"Moved {moved} dead session(s) to dead_sessions/ folder.")

    def preview_count(self):
        src = clean_tg_link(self.from_entry.get())
        sessions = self.get_session_paths()
        if not src or not sessions:
            messagebox.showwarning("Missing", "Add a session and enter a source group link first.")
            return
        self.log(f"Previewing member count for: {src} ...")

        async def _prev():
            fname = os.path.basename(sessions[0])
            proxy = parse_proxy(self.gs_state.get("proxies", {}).get(fname, ""))
            c = TelegramClient(sessions[0], API_ID, API_HASH, proxy=proxy)
            try:
                await c.connect()
                if not await c.is_user_authorized():
                    self.log("First session is not authorized.")
                    return
                ent = await c.get_entity(src)
                total = 0
                with_un = 0
                async for u in c.iter_participants(ent):
                    total += 1
                    if not u.bot and not u.deleted and u.username:
                        with_un += 1
                self.log(f"Preview [{src}]: Total={total}, Valid @usernames={with_un}")
            except Exception as e:
                self.log(f"Preview failed: {e}")
            finally:
                await c.disconnect()

        threading.Thread(target=lambda: asyncio.run(_prev()), daemon=True).start()

    def export_users(self, fmt):
        if not self.last_scraped_users:
            messagebox.showinfo("No Data", "Run a scrape first to export members.")
            return
        ts = datetime.now(IST).strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join(EXPORTS_DIR, f"members_{ts}.{fmt}")
        try:
            if fmt == "csv":
                with open(out_path, "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=["username", "id", "first_name", "status"])
                    w.writeheader()
                    w.writerows(self.last_scraped_users)
            elif fmt == "json":
                save_json(out_path, self.last_scraped_users)
            else:
                with open(out_path, "w", encoding="utf-8") as f:
                    for u in self.last_scraped_users:
                        f.write(f"@{u['username']}\n")
            self.log(f"Exported {len(self.last_scraped_users)} users -> {out_path}")
            messagebox.showinfo("Exported", f"Saved to:\n{out_path}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def set_running_ui(self, running):
        self.running = running

        def _update():
            for b in self.action_buttons:
                b.configure(state="disabled" if running else "normal")
            if running:
                self.pause_btn.configure(state="normal", text="PAUSE", fg_color="#f39c12")
                self.stop_btn.configure(state="normal", fg_color="#e74c3c", text_color="#ffffff")
            else:
                self.pause_btn.configure(state="disabled", text="PAUSE", fg_color="#7f8c8d")
                self.stop_btn.configure(state="disabled", fg_color="#a3adb0", text_color="#111111")

        self.after(0, _update)

    def toggle_pause(self):
        self.pause_flag = not self.pause_flag
        self.pause_btn.configure(text="RESUME" if self.pause_flag else "PAUSE")
        self.log("Paused by user." if self.pause_flag else "Resumed by user.")

    def stop_action(self):
        self.stop_flag = True
        self.pause_flag = False
        self.log("Stop signal sent. Finishing current step cleanly...")

    def _update_progress(self, done, total, start_t):
        def _upd():
            pct = (done / total) if total > 0 else 0
            self.progress_bar.set(pct)
            elapsed = max(1, time.time() - start_t)
            if done > 0 and done < total:
                eta = int((elapsed / done) * (total - done))
                eta_s = f"{eta}s"
            else:
                eta_s = "0s" if done == total else "--"
            self.progress_lbl.configure(text=f"{done} / {total} | ETA: {eta_s}")
        self.after(0, _upd)

    def start_pipeline(self, mode):
        if self.running:
            return
        self.save_settings()
        sessions = self.get_session_paths()
        if not sessions:
            messagebox.showwarning("No Sessions", "Please add at least one session first.")
            return

        src = clean_tg_link(self.from_entry.get())
        dst = clean_tg_link(self.to_entry.get())
        if not src or not dst:
            messagebox.showwarning("Missing Links", "Enter both From and To Channel/Group links.")
            return

        dmin = int(self.config_data.get("delay_min", 6))
        dmax = int(self.config_data.get("delay_max", 12))
        dlim = int(self.config_data.get("daily_limit", 40))

        self.stop_flag = False
        self.pause_flag = False
        self.set_running_ui(True)
        threading.Thread(
            target=self._run_async_pipeline,
            args=(sessions, src, dst, mode, dmin, dmax, dlim),
            daemon=True,
        ).start()

    def _run_async_pipeline(self, sessions, src, dst, mode, dmin, dmax, dlim):
        start_t = time.time()
        stats = {"added": 0, "skipped": 0, "failed": 0, "total": 0}
        try:
            asyncio.run(self._pipeline(sessions, src, dst, mode, dmin, dmax, dlim, start_t, stats))
        except Exception as e:
            self.log(f"Pipeline error: {e}")
        finally:
            elapsed = int(time.time() - start_t)
            self.log("Pipeline operations finished cleanly.")
            self.set_running_ui(False)
            self.after(0, self.refresh_sessions)
            self.after(0, lambda: self.bell())
            self.after(0, lambda: messagebox.showinfo(
                "Summary Report",
                f"Done in {elapsed}s\n\n"
                f"Total Targets: {stats['total']}\n"
                f"Added: {stats['added']}\n"
                f"Skipped: {stats['skipped']}\n"
                f"Failed/Errors: {stats['failed']}",
            ))

    def _matches_mode(self, user, mode):
        if mode == "all":
            return True
        st = getattr(user, "status", None)
        if mode == "recently":
            return isinstance(st, (UserStatusOnline, UserStatusRecently))
        if mode == "week":
            return isinstance(st, (UserStatusOnline, UserStatusRecently, UserStatusLastWeek))
        if mode == "month":
                        return isinstance(st, (UserStatusOnline, UserStatusRecently, UserStatusLastWeek, UserStatusLastMonth))
        if mode == "offline":
            return isinstance(st, UserStatusOffline)
        return True

    async def _pipeline(self, sessions, src, dst, mode, dmin, dmax, dlim, start_t, stats):
        self.log(f"Starting extraction [{mode}] from {src} ...")
        users = []
        self.last_scraped_users = []

        scraper_path = sessions[0]
        scraper_fname = os.path.basename(scraper_path)
        scraper_proxy = parse_proxy(self.gs_state.get("proxies", {}).get(scraper_fname, ""))
        scraper = TelegramClient(scraper_path, API_ID, API_HASH, proxy=scraper_proxy)
        try:
            await scraper.connect()
            if not await scraper.is_user_authorized():
                self.log(f"Scraper session unauthorized: {scraper_fname}")
                return
            src_entity = await scraper.get_entity(src)
            async for u in scraper.iter_participants(src_entity):
                if self.stop_flag:
                    return
                if u.bot or u.deleted or not u.username:
                    continue
                if u.username.lower() in self.added_history:
                    continue
                if self._matches_mode(u, mode):
                    users.append(u.username)
                    self.last_scraped_users.append({
                        "username": u.username,
                        "id": u.id,
                        "first_name": u.first_name or "",
                        "status": type(getattr(u, "status", None)).__name__,
                    })
        except Exception as e:
            self.log(f"Scrape failed: {e}")
            return
        finally:
            await scraper.disconnect()

        stats["total"] = len(users)
        self._update_progress(0, len(users), start_t)
        self.log(f"Scraped {len(users)} valid @username target(s).")
        if not users:
            return

        clients = {}
        idx = 0
        s_idx = 0
        try:
            while idx < len(users) and not self.stop_flag:
                while self.pause_flag and not self.stop_flag:
                    await asyncio.sleep(0.5)
                if self.stop_flag:
                    return

                now = time.time()
                chosen = None
                for _ in range(len(sessions)):
                    cand = sessions[s_idx % len(sessions)]
                    s_idx += 1
                    fname = os.path.basename(cand)
                    cd_until = self.gs_state.get("cooldowns", {}).get(fname, 0)
                    cnt = self._get_daily_count(fname)
                    if now >= cd_until and cnt < dlim:
                        chosen = cand
                        break

                if not chosen:
                    self.log("All sessions on cooldown or hit daily limit. Waiting 15s...")
                    for _ in range(15):
                        if self.stop_flag:
                            return
                        await asyncio.sleep(1)
                    continue

                fname = os.path.basename(chosen)
                sname = fname.replace(".session", "")
                uname = users[idx]

                if chosen not in clients:
                    prx = parse_proxy(self.gs_state.get("proxies", {}).get(fname, ""))
                    c = TelegramClient(chosen, API_ID, API_HASH, proxy=prx)
                    await c.connect()
                    if not await c.is_user_authorized():
                        self.log(f"Session [{sname}] expired/unauthorized. Marked dead.")
                        self.gs_state.setdefault("health", {})[fname] = "dead"
                        self.gs_state.setdefault("cooldowns", {})[fname] = time.time() + 86400
                        save_json(STATE_FILE, self.gs_state)
                        await c.disconnect()
                        continue
                    clients[chosen] = c

                client = clients[chosen]
                try:
                    dst_entity = await client.get_entity(dst)
                    target_user = await client.get_entity(uname)
                    self.log(f"[{sname}] -> Adding @{uname}")
                    await client(InviteToChannelRequest(channel=dst_entity, users=[target_user]))
                    self.log(f"Successfully Added: @{uname}")
                    self.added_history.add(uname.lower())
                    save_json(ADDED_FILE, list(self.added_history))
                    self._inc_daily_count(fname)
                    stats["added"] += 1
                    idx += 1
                    self._update_progress(idx, len(users), start_t)
                    wait_t = random.randint(dmin, dmax)
                    self.log(f"Cooling down {wait_t}s...")
                    await asyncio.sleep(wait_t)
                except FloodWaitError as e:
                    self.log(f"FloodWait [{sname}]: locked {e.seconds}s.")
                    self.gs_state.setdefault("cooldowns", {})[fname] = time.time() + e.seconds
                    save_json(STATE_FILE, self.gs_state)
                    stats["failed"] += 1
                except PeerFloodError:
                    self.log(f"PeerFlood [{sname}]: locked 3600s. Swapping...")
                    self.gs_state.setdefault("cooldowns", {})[fname] = time.time() + 3600
                    save_json(STATE_FILE, self.gs_state)
                    stats["failed"] += 1
                except (UserDeactivatedBanError, AuthKeyUnregisteredError):
                    self.log(f"Session [{sname}] banned/logged out. Marked dead.")
                    self.gs_state.setdefault("health", {})[fname] = "dead"
                    self.gs_state.setdefault("cooldowns", {})[fname] = time.time() + 86400
                    save_json(STATE_FILE, self.gs_state)
                    stats["failed"] += 1
                except (
                    UserPrivacyRestrictedError,
                    UserNotMutualContactError,
                    UserChannelsTooMuchError,
                    UserAlreadyParticipantError,
                ) as e:
                    self.log(f"Skipped @{uname} ({type(e).__name__}).")
                    stats["skipped"] += 1
                    idx += 1
                    self._update_progress(idx, len(users), start_t)
                except (ChatAdminRequiredError, ChannelPrivateError) as e:
                    self.log(f"Destination permission error ({type(e).__name__}). Check group rights.")
                    stats["failed"] += 1
                    break
                except (ConnectionError, OSError):
                    self.log("Internet drop detected. Reconnecting in 12s...")
                    await asyncio.sleep(12)
                except Exception as e:
                    self.log(f"Exception @{uname}: {e}")
                    stats["failed"] += 1
                    idx += 1
                    self._update_progress(idx, len(users), start_t)
        finally:
            for c in clients.values():
                try:
                    await c.disconnect()
                except Exception:
                    pass


if __name__ == "__main__":
    check_for_updates()
    guard = LicenseWindow()
    guard.mainloop()
    if guard.verified:
        app = GramScrapeApp(guard.hwid)
        app.mainloop()
        
    
