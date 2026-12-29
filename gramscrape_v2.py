import asyncio
import hashlib
import json
import os
import platform
import random
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone, timedelta
from tkinter import filedialog, messagebox
import tkinter as tk

import customtkinter as ctk
import requests
from telethon import TelegramClient
from telethon.errors import (
    AuthKeyUnregisteredError,
    ChannelPrivateError,
    ChatAdminRequiredError,
    FloodWaitError,
    PeerFloodError,
    UserAlreadyParticipantError,
    UserChannelsTooMuchError,
    UserDeactivatedBanError,
    UserNotMutualContactError,
    UserPrivacyRestrictedError,
)
from telethon.tl.functions.channels import InviteToChannelRequest
from telethon.tl.types import (
    UserStatusOffline,
    UserStatusOnline,
    UserStatusRecently,
    UserStatusLastWeek,
    UserStatusLastMonth,
)

# ================= CONFIG =================
LICENSE_SERVER_URL = "https://gramscrape-license.onrender.com/verify"
API_ID = 28046897
API_HASH = "8c4c29bab105c5857e1931e9ed7ca9d5"
# ==========================================

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SESSIONS_DIR = os.path.join(BASE_DIR, "sessions")
LICENSE_FILE = os.path.join(BASE_DIR, "license.key")
STATE_FILE = os.path.join(BASE_DIR, "system_state.json")
ADDED_FILE = os.path.join(BASE_DIR, "added_history.json")
os.makedirs(SESSIONS_DIR, exist_ok=True)

IST = timezone(timedelta(hours=5, minutes=30))
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


def get_hwid():
    raw = f"{platform.node()}-{platform.machine()}-{uuid.getnode()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest().upper()
    return f"GS-{digest[:4]}-{digest[4:8]}-{digest[8:12]}-{digest[12:16]}"


def now_ts():
    return datetime.now(IST).strftime("%H:%M:%S")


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


class GramScrapeApp(ctk.CTk):
    def __init__(self, hwid):
        super().__init__()
        self.title("GramScrape - Telegram Scraper & Channel Adder")
        self.geometry("1040x610")
        self.minsize(920, 560)
        self.configure(fg_color="#1e1e1e")
        self.hwid = hwid

        self.stop_flag = False
        self.running = False
        self.gs_state = load_json(STATE_FILE, {"cooldowns": {}})
        self.added_history = set(load_json(ADDED_FILE, []))

        self._build_ui()
        self.refresh_sessions()
        self.log(f"System Ready. Cloud link active for HWID: {self.hwid}")

    def _build_ui(self):
        top_frame = ctk.CTkFrame(self, fg_color="transparent")
        top_frame.pack(fill="x", padx=12, pady=(12, 8))
        top_frame.grid_columnconfigure((0, 1, 2), weight=1, uniform="col")

        # --- Column 1: Sessions Management ---
        col1 = ctk.CTkFrame(top_frame, fg_color="#2b2b2b", corner_radius=8)
        col1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        ctk.CTkLabel(
            col1, text="Sessions Management", font=("Segoe UI", 14, "bold"), text_color="#ffffff"
        ).pack(pady=(12, 10))

        ctk.CTkButton(
            col1,
            text="Add Session!",
            fg_color="#345678",
            hover_color="#416b94",
            height=34,
            command=self.add_session,
        ).pack(fill="x", padx=16, pady=(0, 8))

        ctk.CTkButton(
            col1,
            text="Remove Session!",
            fg_color="#d94436",
            hover_color="#c0392b",
            height=34,
            command=self.remove_session,
        ).pack(fill="x", padx=16, pady=(0, 10))

        self.session_listbox = tk.Listbox(
            col1,
            bg="#1b2633",
            fg="#ffffff",
            selectbackground="#2980b9",
            selectforeground="#ffffff",
            bd=0,
            highlightthickness=0,
            font=("Consolas", 11),
            height=10,
        )
        self.session_listbox.pack(fill="both", expand=True, padx=16, pady=(0, 14))

        # --- Column 2: Configuration Settings ---
        col2 = ctk.CTkFrame(top_frame, fg_color="#2b2b2b", corner_radius=8)
        col2.grid(row=0, column=1, sticky="nsew", padx=6)
        ctk.CTkLabel(
            col2, text="Configuration Settings", font=("Segoe UI", 14, "bold"), text_color="#ffffff"
        ).pack(pady=(12, 10))

        self.delay_entry = ctk.CTkEntry(col2, placeholder_text="Delay (sec)", height=34)
        self.delay_entry.insert(0, "6")
        self.delay_entry.pack(fill="x", padx=16, pady=(0, 10))

        self.from_entry = ctk.CTkEntry(col2, placeholder_text="From Channel / Group Link", height=34)
        self.from_entry.pack(fill="x", padx=16, pady=(0, 10))

        self.to_entry = ctk.CTkEntry(col2, placeholder_text="To Channel / Target Link", height=34)
        self.to_entry.pack(fill="x", padx=16, pady=(0, 14))

        self.stop_btn = ctk.CTkButton(
            col2,
            text="STOP ACTION",
            fg_color="#a3adb0",
            hover_color="#e67e22",
            text_color="#111111",
            font=("Segoe UI", 12, "bold"),
            height=36,
            state="disabled",
            command=self.stop_action,
        )
        self.stop_btn.pack(fill="x", padx=16, pady=(0, 14))

        # --- Column 3: Extraction & Auto-Add ---
        col3 = ctk.CTkFrame(top_frame, fg_color="#2b2b2b", corner_radius=8)
        col3.grid(row=0, column=2, sticky="nsew", padx=(6, 0))
        ctk.CTkLabel(
            col3, text="Extraction & Auto-Add", font=("Segoe UI", 14, "bold"), text_color="#ffffff"
        ).pack(pady=(12, 10))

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
            btn.pack(fill="x", padx=16, pady=(0, 8))
            self.action_buttons.append(btn)

        # --- Bottom Log Console ---
        log_frame = ctk.CTkFrame(self, fg_color="#2b2b2b", corner_radius=8)
        log_frame.pack(fill="both", expand=True, padx=12, pady=(4, 12))

        self.log_box = tk.Text(
            log_frame,
            bg="#151722",
            fg="#38d39f",
            font=("Consolas", 10),
            bd=0,
            highlightthickness=0,
            wrap="word",
            padx=12,
            pady=10,
        )
        self.log_box.pack(fill="both", expand=True, padx=8, pady=8)

    def log(self, msg):
        line = f"[{now_ts()}] {msg}\n"

        def _append():
            self.log_box.insert(tk.END, line)
            self.log_box.see(tk.END)

        self.after(0, _append)

    def refresh_sessions(self):
        self.session_listbox.delete(0, tk.END)
        files = sorted(f for f in os.listdir(SESSIONS_DIR) if f.endswith(".session"))
        for f in files:
            self.session_listbox.insert(tk.END, f.replace(".session", ""))

    def get_session_paths(self):
        return [
            os.path.join(SESSIONS_DIR, f)
            for f in sorted(os.listdir(SESSIONS_DIR))
            if f.endswith(".session")
        ]

    def add_session(self):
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
        sel = self.session_listbox.curselection()
        if not sel:
            messagebox.showinfo("Info", "Select a session to remove.")
            return
        name = self.session_listbox.get(sel[0])
        path = os.path.join(SESSIONS_DIR, f"{name}.session")
        if os.path.exists(path):
            os.remove(path)
        self.refresh_sessions()
        self.log(f"Removed session: {name}")

    def set_running_ui(self, running):
        self.running = running

        def _update():
            for b in self.action_buttons:
                b.configure(state="disabled" if running else "normal")
            if running:
                self.stop_btn.configure(state="normal", fg_color="#f39c12", text_color="#ffffff")
            else:
                self.stop_btn.configure(state="disabled", fg_color="#a3adb0", text_color="#111111")

        self.after(0, _update)

    def stop_action(self):
        self.stop_flag = True
        self.log("Stop signal sent. Finishing current step cleanly...")

    def start_pipeline(self, mode):
        if self.running:
            return
        sessions = self.get_session_paths()
        if not sessions:
            messagebox.showwarning("No Sessions", "Please add at least one .session file first.")
            return

        src = self.from_entry.get().strip()
        dst = self.to_entry.get().strip()
        if not src or not dst:
            messagebox.showwarning("Missing Links", "Enter both From and To Channel/Group links.")
            return

        try:
            delay = max(1, int(self.delay_entry.get().strip() or "6"))
        except ValueError:
            delay = 6

        self.stop_flag = False
        self.set_running_ui(True)
        threading.Thread(
            target=self._run_async_pipeline,
            args=(sessions, src, dst, mode, delay),
            daemon=True,
        ).start()

    def _run_async_pipeline(self, sessions, src, dst, mode, delay):
        try:
            asyncio.run(self._pipeline(sessions, src, dst, mode, delay))
        except Exception as e:
            self.log(f"Pipeline error: {e}")
        finally:
            self.log("Pipeline operations finished cleanly.")
            self.log("System architecture operation pipelines have been reset.")
            self.set_running_ui(False)

    def _matches_mode(self, user, mode):
        if mode == "all":
            return True
        st = getattr(user, "status", None)
        if mode == "recently":
            return isinstance(st, (UserStatusOnline, UserStatusRecently))
        if mode == "week":
            return isinstance(st, (UserStatusOnline, UserStatusRecently, UserStatusLastWeek))
        if mode == "month":
            return isinstance(
                st, (UserStatusOnline, UserStatusRecently, UserStatusLastWeek, UserStatusLastMonth)
            )
        if mode == "offline":
            return isinstance(st, UserStatusOffline)
        return True

    async def _pipeline(self, sessions, src, dst, mode, delay):
        self.log(f"Starting extraction [{mode}] from {src} ...")
        users = []
        scraper_path = sessions[0]
        scraper = TelegramClient(scraper_path, API_ID, API_HASH)
        try:
            await scraper.connect()
            if not await scraper.is_user_authorized():
                self.log(f"Scraper session unauthorized: {os.path.basename(scraper_path)}")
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
        except Exception as e:
            self.log(f"Scrape failed: {e}")
            return
        finally:
            await scraper.disconnect()

        self.log(f"Scraped {len(users)} valid @username target(s).")
        if not users:
            return

        clients = {}
        idx = 0
        s_idx = 0
        try:
            while idx < len(users) and not self.stop_flag:
                now = time.time()
                chosen = None
                for _ in range(len(sessions)):
                    cand = sessions[s_idx % len(sessions)]
                    s_idx += 1
                    cd_until = self.gs_state.get("cooldowns", {}).get(os.path.basename(cand), 0)
                    if now >= cd_until:
                        chosen = cand
                        break

                if not chosen:
                    soonest = min(
                        self.gs_state["cooldowns"].get(os.path.basename(p), now + 10) for p in sessions
                    )
                    wait_s = max(1, int(soonest - now))
                    self.log(f"All sessions on cooldown. Auto-resuming in {wait_s}s...")
                    for _ in range(wait_s):
                        if self.stop_flag:
                            return
                        await asyncio.sleep(1)
                    continue

                sname = os.path.basename(chosen).replace(".session", "")
                uname = users[idx]

                if chosen not in clients:
                    c = TelegramClient(chosen, API_ID, API_HASH)
                    await c.connect()
                    if not await c.is_user_authorized():
                        self.log(f"Session [{sname}] expired/unauthorized. Cooling 86400s.")
                        self.gs_state["cooldowns"][os.path.basename(chosen)] = time.time() + 86400
                        save_json(STATE_FILE, self.gs_state)
                        await c.disconnect()
                        continue
                    clients[chosen] = c

                client = clients[chosen]
                try:
                    dst_entity = await client.get_entity(dst)
                    target_user = await client.get_entity(uname)
                    self.log(f"Using Session [{sname}] -> Adding @{uname} to destination.")
                    await client(InviteToChannelRequest(channel=dst_entity, users=[target_user]))
                    self.log(f"Successfully Added: @{uname} to destination.")
                    self.added_history.add(uname.lower())
                    save_json(ADDED_FILE, list(self.added_history))
                    idx += 1
                    wait_t = random.randint(delay, delay + 4)
                    self.log(f"Cooling down API for {wait_t}s...")
                    await asyncio.sleep(wait_t)
                except FloodWaitError as e:
                    self.log(f"Throttling active: Session [{sname}] locked for {e.seconds}s.")
                    self.gs_state["cooldowns"][os.path.basename(chosen)] = time.time() + e.seconds
                    save_json(STATE_FILE, self.gs_state)
                except PeerFloodError:
                    self.log(f"Spam Limit: Session [{sname}] locked for 3600s. Swapping...")
                    self.gs_state["cooldowns"][os.path.basename(chosen)] = time.time() + 3600
                    save_json(STATE_FILE, self.gs_state)
                except (UserDeactivatedBanError, AuthKeyUnregisteredError):
                    self.log(f"Session [{sname}] banned/logged out. Skipping 24h.")
                    self.gs_state["cooldowns"][os.path.basename(chosen)] = time.time() + 86400
                    save_json(STATE_FILE, self.gs_state)
                except (
                    UserPrivacyRestrictedError,
                    UserNotMutualContactError,
                    UserChannelsTooMuchError,
                    UserAlreadyParticipantError,
                ) as e:
                    self.log(f"Skipped @{uname} ({type(e).__name__}).")
                    idx += 1
                except (ChatAdminRequiredError, ChannelPrivateError) as e:
                    self.log(f"Destination permission error ({type(e).__name__}). Check group rights.")
                    break
                except Exception as e:
                    self.log(f"Exception logged: {e}. Swapping...")
                    idx += 1
        finally:
            for c in clients.values():
                try:
                    await c.disconnect()
                except Exception:
                    pass


if __name__ == "__main__":
    guard = LicenseWindow()
    guard.mainloop()
    if guard.verified:
        app = GramScrapeApp(guard.hwid)
        app.mainloop()
