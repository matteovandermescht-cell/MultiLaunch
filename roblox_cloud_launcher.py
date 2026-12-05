#!/usr/bin/env python3
"""
Roblox Cloud Phone Launcher
===========================
Desktop-Anwendung (customtkinter) zum Starten und Verwalten von
kostenlosen Cloud-Handy-Instanzen fuer Roblox auf dem PC.

Features:
    * Dunkles Gaming-Design (schwarz/dunkelgrau mit roten & blauen Akzenten)
    * Karten-Liste der Cloud-Handys mit Status (Offline / Startet... / Online)
    * "Launch" & "Stop" Buttons pro Karte
    * Launch simuliert einen API-Request in einem Thread (GUI gefriert nicht)
    * Live-Log, Statistiken, "Alle starten / alle stoppen"

Start:
    pip install customtkinter
    python roblox_cloud_launcher.py
"""

import queue
import random
import threading
import time
from datetime import datetime

import customtkinter as ctk

# --------------------------------------------------------------------------- #
#  Design / Farbpalette                                                       #
# --------------------------------------------------------------------------- #
BG_MAIN      = "#0d0d12"   # App-Hintergrund (fast schwarz)
BG_CARD      = "#17171f"   # Karten-Hintergrund (dunkelgrau)
BG_SIDEBAR   = "#121218"
BG_INPUT     = "#1e1e28"
ACCENT_RED   = "#e62429"   # Roblox-Rot
ACCENT_BLUE  = "#00a8ff"   # Gaming-Blau
TEXT_MAIN    = "#eaeaea"
TEXT_DIM     = "#8b8b98"

STATUS_COLORS = {           # (Textfarbe, Punkt-/Badge-Farbe)
    "Offline":    ("#8b8b98", "#55555f"),
    "Startet...": ("#00a8ff", "#00a8ff"),
    "Online":     ("#2ecc71", "#2ecc71"),
    "Fehler":     ("#e62429", "#e62429"),
}

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")


# --------------------------------------------------------------------------- #
#  Datenmodell                                                                #
# --------------------------------------------------------------------------- #
class CloudPhone:
    """Repraesentiert eine einzelne Cloud-Handy-Instanz."""

    _id_counter = 0

    def __init__(self, name, region, specs):
        CloudPhone._id_counter += 1
        self.id = CloudPhone._id_counter
        self.name = name
        self.region = region
        self.specs = specs          # z.B. "8x Cortex-A55 | 4 GB RAM | Android 13"
        self.status = "Offline"
        self.uptime_since = None    # datetime, wenn Online

    @property
    def uptime_text(self):
        if self.status == "Online" and self.uptime_since:
            delta = datetime.now() - self.uptime_since
            secs = int(delta.total_seconds())
            return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}:{secs % 60:02d}"
        return "--:--:--"


def default_phones():
    return [
        CloudPhone("Nebula Phone X1",  "EU-West (Frankfurt)", "8-Core A55 • 4 GB RAM • Android 13"),
        CloudPhone("Volt Droid S2",    "US-East (Virginia)",  "8-Core A76 • 6 GB RAM • Android 14"),
        CloudPhone("Phantom Mobile P9","EU-North (Stockholm)","6-Core A55 • 4 GB RAM • Android 13"),
        CloudPhone("CyberDroid Lite",  "Asia (Tokio)",        "4-Core A53 • 3 GB RAM • Android 12"),
        CloudPhone("Titan Cloud T100", "US-West (Oregon)",    "8-Core A78 • 8 GB RAM • Android 14"),
    ]


# --------------------------------------------------------------------------- #
#  "API"-Simulation                                                           #
# --------------------------------------------------------------------------- #
class CloudApi:
    """Simuliert REST-Aufrufe an einen Cloud-Handy-Anbieter.

    Fuer echte Nutzung koennte hier z.B. requests.post(...) stehen:
        POST https://api.example-cloud.com/v1/devices/<id>/boot
    """

    @staticmethod
    def boot(phone_id, on_progress=None):
        """Blockierend (in eigenem Thread aufrufen!). Gibt True/False zurueck."""
        steps = [
            ("Verbinde mit Cloud-Rechenzentrum ...", 0.6),
            ("Reserviere GPU-Ressourcen ...",       0.7),
            ("Lade Android-Image ...",              0.9),
            ("Starte Roblox-Client ...",            0.8),
            ("Stream wird aufgebaut ...",           0.6),
        ]
        try:
            for text, dur in steps:
                if on_progress:
                    on_progress(text)
                time.sleep(dur * random.uniform(0.7, 1.3))
            # Kleine Chance, dass ein Boot fehlschlaegt (realistischer Fehlerfall)
            if random.random() < 0.08:
                raise ConnectionError("Zeitueberschreitung beim Stream-Aufbau")
            return True
        except Exception as exc:                      # noqa: BLE001
            if on_progress:
                on_progress(f"FEHLER: {exc}")
            return False

    @staticmethod
    def shutdown(phone_id):
        time.sleep(random.uniform(0.3, 0.8))
        return True


# --------------------------------------------------------------------------- #
#  UI: Karte fuer ein Cloud-Handy                                             #
# --------------------------------------------------------------------------- #
class PhoneCard(ctk.CTkFrame):
    def __init__(self, master, phone, launcher):
        super().__init__(master, fg_color=BG_CARD, corner_radius=14,
                         border_width=1, border_color="#26262f")
        self.phone = phone
        self.launcher = launcher
        self._busy = False

        # --- Kopfzeile: Name + Status ------------------------------------- #
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(14, 4))

        ctk.CTkLabel(head, text=f"📱  {phone.name}",
                     font=ctk.CTkFont(size=18, weight="bold"),
                     text_color=TEXT_MAIN).pack(side="left")

        self.status_dot = ctk.CTkLabel(head, text="●",
                                       font=ctk.CTkFont(size=16),
                                       text_color=STATUS_COLORS["Offline"][1])
        self.status_dot.pack(side="right", padx=(8, 0))

        self.status_label = ctk.CTkLabel(head, text=phone.status,
                                         font=ctk.CTkFont(size=14, weight="bold"),
                                         text_color=STATUS_COLORS["Offline"][0])
        self.status_label.pack(side="right")

        # --- Details ------------------------------------------------------- #
        info = ctk.CTkFrame(self, fg_color="transparent")
        info.pack(fill="x", padx=18, pady=(0, 6))
        ctk.CTkLabel(info, text=f"Region: {phone.region}",
                     font=ctk.CTkFont(size=12), text_color=TEXT_DIM,
                     anchor="w").pack(fill="x")
        ctk.CTkLabel(info, text=phone.specs,
                     font=ctk.CTkFont(size=12), text_color=TEXT_DIM,
                     anchor="w").pack(fill="x")
        self.uptime_label = ctk.CTkLabel(info, text="Uptime: --:--:--",
                                         font=ctk.CTkFont(size=12, family="Monospace"),
                                         text_color=ACCENT_BLUE, anchor="w")
        self.uptime_label.pack(fill="x")

        # --- Buttons -------------------------------------------------------- #
        btns = ctk.CTkFrame(self, fg_color="transparent")
        btns.pack(fill="x", padx=16, pady=(4, 14))

        self.btn_launch = ctk.CTkButton(
            btns, text="▶  Launch", height=36, corner_radius=8,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=ACCENT_RED, hover_color="#b81c21", text_color="white",
            command=self._on_launch)
        self.btn_launch.pack(side="left", expand=True, fill="x", padx=(0, 6))

        self.btn_stop = ctk.CTkButton(
            btns, text="■  Stop", height=36, corner_radius=8,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color=BG_INPUT, hover_color="#2a2a38", text_color=TEXT_MAIN,
            border_width=1, border_color="#33333f",
            command=self._on_stop)
        self.btn_stop.pack(side="left", expand=True, fill="x", padx=(6, 0))

        self.set_status(phone.status)

    # ---------------- Callbacks ---------------- #
    def _on_launch(self):
        if self._busy or self.phone.status == "Online":
            return
        self.launcher.launch_phone(self)

    def _on_stop(self):
        if self.phone.status in ("Offline", "Fehler"):
            self.launcher.log(f"[{self.phone.name}] Ist bereits offline.")
            return
        self.launcher.stop_phone(self)

    # ---------------- Status-UI ---------------- #
    def set_busy(self, busy):
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.btn_launch.configure(state=state)
        self.btn_stop.configure(state=state)

    def set_status(self, status):
        self.phone.status = status
        color, dot = STATUS_COLORS.get(status, STATUS_COLORS["Offline"])
        self.status_label.configure(text=status, text_color=color)
        self.status_dot.configure(text_color=dot)
        if status == "Online":
            self.btn_launch.configure(fg_color="#2a2a38", text="🎮  Reconnect")
        else:
            self.btn_launch.configure(fg_color=ACCENT_RED, text="▶  Launch")

    def update_uptime(self, text):
        self.uptime_label.configure(text=f"Uptime: {text}")


# --------------------------------------------------------------------------- #
#  Haupt-App                                                                  #
# --------------------------------------------------------------------------- #
class RobloxCloudLauncher(ctk.CTk):
    LOG_MAX_LINES = 300

    def __init__(self):
        super().__init__()
        self.title("Roblox Cloud Launcher")
        self.geometry("1000x720")
        self.minsize(820, 560)
        self.configure(fg_color=BG_MAIN)

        self.phones = default_phones()
        self.cards = {}
        self._shutdown_flag = threading.Event()

        # Thread-sichere Event-/Log-Pipeline:
        # Worker-Threads schreiben NUR in diese Queue; der Main-Thread (bzw.
        # der _pump_events-Loop) verarbeitet sie und ruft Tk-Funktionen auf.
        # (Tk ist NICHT thread-safe -> niemals from a worker thread call.)
        self._events = queue.Queue()

        self._build_header()
        self._build_body()
        self._build_log()

        # Timer fuer Uptime-Anzeige & Statistik-Refresh.
        # _drain_events wird von _tick (alle 1000 ms) mit-aufgerufen und
        # zusaetzlich per schneller Schleife alle 50 ms angestossen – so
        # erscheinen Log-Zeilen der Boot-Threads sofort, ohne dass die GUI
        # blockiert.
        self._pipeline_running = False
        self.after(1000, self._tick)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._start_pipeline()
        self.log("System bereit. 5 Cloud-Geraete gefunden. Wähle 'Launch' um zu starten.")

    # ---------------- Aufbau ---------------- #
    def _build_header(self):
        header = ctk.CTkFrame(self, fg_color=BG_SIDEBAR, corner_radius=0,
                              height=90)
        header.pack(fill="x")
        header.pack_propagate(False)

        title_box = ctk.CTkFrame(header, fg_color="transparent")
        title_box.pack(side="left", padx=24)
        ctk.CTkLabel(title_box, text="ROBLOX CLOUD LAUNCHER",
                     font=ctk.CTkFont(size=26, weight="bold"),
                     text_color=TEXT_MAIN).pack(anchor="w")
        ctk.CTkLabel(title_box, text="Kostenlose Cloud-Handy-Instanzen für PC",
                     font=ctk.CTkFont(size=13),
                     text_color=ACCENT_BLUE).pack(anchor="w")

        # Status-Kennzahlen (rechts oben)
        self.stats_label = ctk.CTkLabel(header, text="",
                                        font=ctk.CTkFont(size=13),
                                        text_color=TEXT_DIM, justify="right")
        self.stats_label.pack(side="right", padx=24)

        # Akzentlinie
        ctk.CTkFrame(self, fg_color=ACCENT_RED, height=3, corner_radius=0)\
            .pack(fill="x")

    def _build_body(self):
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(14, 6))

        bar = ctk.CTkFrame(body, fg_color="transparent")
        bar.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(bar, text="Verfügbare Cloud Handys",
                     font=ctk.CTkFont(size=17, weight="bold"),
                     text_color=TEXT_MAIN).pack(side="left")

        ctk.CTkButton(bar, text="⏻  Alle stoppen", width=120, height=30,
                      fg_color=BG_INPUT, hover_color="#2a2a38",
                      border_width=1, border_color="#33333f",
                      command=self.stop_all).pack(side="right", padx=(8, 0))
        ctk.CTkButton(bar, text="🚀  Alle starten", width=120, height=30,
                      fg_color=ACCENT_BLUE, hover_color="#0086cc",
                      text_color="white",
                      command=self.launch_all).pack(side="right")

        # Scrollbarer Karten-Bereich
        self.card_frame = ctk.CTkScrollableFrame(
            body, fg_color="transparent", scrollbar_button_color="#2a2a38")
        self.card_frame.pack(fill="both", expand=True)

        for i, phone in enumerate(self.phones):
            card = PhoneCard(self.card_frame, phone, self)
            card.grid(row=i, column=0, sticky="ew", pady=6)
            self.cards[phone.id] = card
        self.card_frame.grid_columnconfigure(0, weight=1)

    def _build_log(self):
        log_frame = ctk.CTkFrame(self, fg_color=BG_SIDEBAR, corner_radius=0)
        log_frame.pack(fill="x", side="bottom")

        top = ctk.CTkFrame(log_frame, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(8, 0))
        ctk.CTkLabel(top, text="◉ AKTIVITÄTS-LOG",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color=ACCENT_RED).pack(side="left")
        ctk.CTkButton(top, text="Clear", width=60, height=22,
                      fg_color="transparent", hover_color="#2a2a38",
                      text_color=TEXT_DIM,
                      command=self._clear_log).pack(side="right")

        self.log_box = ctk.CTkTextbox(log_frame, height=120, fg_color=BG_MAIN,
                                      text_color="#9fe8b8",
                                      font=ctk.CTkFont(size=12, family="Monospace"),
                                      wrap="word")
        self.log_box.pack(fill="x", padx=12, pady=(4, 12))
        self.log_box.configure(state="disabled")

    # ---------------- Log (thread-safe) ---------------- #
    def log(self, message):
        """Darf aus JEDEM Thread aufgerufen werden (nur Queue-Push)."""
        ts = datetime.now().strftime("%H:%M:%S")
        self._events.put(("log", f"[{ts}] {message}"))

    def _clear_log(self):
        try:
            self.log_box.configure(state="normal")
            self.log_box.delete("1.0", "end")
            self.log_box.configure(state="disabled")
        except Exception:                       # noqa: BLE001
            pass

    def _append_log(self, line):
        try:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", line + "\n")
            # Alte Zeilen abschneiden
            lines = int(float(self.log_box.index("end-1c").split(".")[0]))
            if lines > self.LOG_MAX_LINES:
                self.log_box.delete("1.0", f"{lines - self.LOG_MAX_LINES}.0")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")
        except Exception:                       # noqa: BLE001
            pass                                # Fenster wird gerade geschlossen

    # ---------------- Event-Pipeline ---------------- #
    def _drain_events(self, max_items=200):
        """Einmal alle wartenden Events abarbeiten (MAIN-THREAD, Tk-konform)."""
        for _ in range(max_items):
            try:
                kind, payload = self._events.get_nowait()
            except queue.Empty:
                break
            if kind == "log":
                self._append_log(payload)
            elif kind == "call":
                try:
                    payload()
                except Exception:               # noqa: BLE001
                    pass

    def _start_pipeline(self):
        """50-ms-Schleife: holt Worker-Events schnellstmoeglich in die GUI."""
        if self._shutdown_flag.is_set() or self._pipeline_running:
            return
        self._pipeline_running = True

        def loop():
            if self._shutdown_flag.is_set():
                self._pipeline_running = False
                return
            self._drain_events()
            self.after(50, loop)

        self.after(50, loop)

    def _run_in_main(self, fn):
        """Fuehrt fn im Main-Thread aus (thread-safe, auch ohne mainloop)."""
        self._events.put(("call", fn))

    def _pump_events(self):
        """Fallback-Schleife fuer Umgebungen ohne klassischen mainloop."""
        while not self._shutdown_flag.is_set():
            try:
                self.update_idletasks()
                self.update()
            except Exception:                   # noqa: BLE001
                break
            time.sleep(0.03)

    # ---------------- Launch / Stop (threaded) ---------------- #
    def launch_phone(self, card):
        phone = card.phone
        card.set_status("Startet...")
        card.set_busy(True)
        self.log(f"[{phone.name}] Boot-Vorgang gestartet ...")

        def worker():
            ok = CloudApi.boot(
                phone.id,
                on_progress=lambda msg: self.log(f"[{phone.name}] {msg}"))
            def done():
                if ok:
                    phone.uptime_since = datetime.now()
                    card.set_status("Online")
                    self.log(f"[{phone.name}] ✔ ONLINE – Stream verfügbar "
                             f"(https://stream.cloudphone.gg/{phone.id})")
                else:
                    card.set_status("Fehler")
                    self.log(f"[{phone.name}] ✘ Boot fehlgeschlagen – erneut versuchen.")
                card.set_busy(False)
            self._run_in_main(done)

        threading.Thread(target=worker, daemon=True,
                         name=f"Boot-{phone.id}").start()

    def stop_phone(self, card):
        phone = card.phone
        card.set_busy(True)
        self.log(f"[{phone.name}] Instanz wird beendet ...")

        def worker():
            CloudApi.shutdown(phone.id)
            def done():
                phone.uptime_since = None
                card.set_status("Offline")
                card.set_busy(False)
                self.log(f"[{phone.name}] Instanz gestoppt und Ressourcen freigegeben.")
            self._run_in_main(done)

        threading.Thread(target=worker, daemon=True,
                         name=f"Stop-{phone.id}").start()

    def launch_all(self):
        for card in self.cards.values():
            if card.phone.status == "Offline":
                self.launch_phone(card)

    def stop_all(self):
        for card in self.cards.values():
            if card.phone.status in ("Online", "Startet..."):
                self.stop_phone(card)

    # ---------------- Tick (Uptime & Stats) ---------------- #
    def _tick(self):
        if self._shutdown_flag.is_set():
            return
        try:
            online = starting = 0
            for phone in self.phones:
                card = self.cards[phone.id]
                if phone.status == "Online":
                    online += 1
                    card.update_uptime(phone.uptime_text)
                elif phone.status == "Startet...":
                    starting += 1
            self.stats_label.configure(
                text=("● Online: {}   ● Startet: {}   ● Offline: {}"
                      .format(online, starting,
                              len(self.phones) - online - starting)))
            self._drain_events()
        except Exception:                       # noqa: BLE001
            return                              # Fenster wird geschlossen
        self.after(1000, self._tick)

    def _on_close(self):
        self._shutdown_flag.set()
        try:
            self.destroy()
        except Exception:                       # noqa: BLE001
            pass


# --------------------------------------------------------------------------- #
def run_app():
    app = RobloxCloudLauncher()
    app.protocol("WM_DELETE_WINDOW", app._on_close)
    try:
        app.mainloop()
    except KeyboardInterrupt:
        pass
    finally:
        app._shutdown_flag.set()


if __name__ == "__main__":
    run_app()
