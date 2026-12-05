#!/usr/bin/env python3
"""
Cloud Phone / Remote Device Controller  —  schlanke Desktop-GUI (customtkinter)
================================================================================
Kompaktes, immer-im-Vordergrund-Fenster, das einen Video-Stream eines Cloud-
Handys (oder eines via ADB/scrcpy verbundenen Geräts) spiegelt und per Maus
steuerbar macht. Kein lokaler Emulator — nur Stream-Rendering + Touch-Input.

Features
--------
* 400x700, rahmenlos (Windows: echte abgerundete Ecken), OLED-Schwarz #121212,
  Neon-Akzente Cyan #00FFFF & Lila #B026FF
* Video-Bereich (obere ~80%): Frame-Thread rendert Streams in die GUI,
  Demo-Modus zeigt animiertes Testbild, wenn kein Server erreichbar ist
* Transparente Overlay-Controls: virtueller Joystick (unten links),
  Home / Back / Recents (unten Mitte)
* Settings-Panel (Zahnrad): IP/Port des Cloud-Phones, Connect-Toggle,
  Always-on-Top-Toggle
* Pulsierender Statuspunkt oben rechts (gruen = connected, rot = getrennt)
* Alles I/O-seitige laeuft in Daemons-Threads; Queue-Pipeline haelt die GUI
  thread-safe am Leben (kein Einfrieren)

Platzhalter fuer echte Anbindung (unten im Code kommentiert):
  - Stream : cv2.VideoCapture(rtsp://...) / scrcpy / WebSocket-Frames
  - Touch  : TCP-Socket JSON {"type":"touch","x":..,"y":..,"action":..}
             oder   adb shell input tap X Y
"""

import base64
import ctypes
import json
import math
import queue
import socket
import struct
import sys
import threading
import time

import tkinter as tk

import customtkinter as ctk

try:  # OpenCV ist optional -> ohne cv2 laeuft der Demo-Modus trotzdem
    import cv2
except Exception:
    cv2 = None

import numpy as np

# ----------------------------------------------------------------------------
# Design-Konstanten
# ----------------------------------------------------------------------------
WIN_W, WIN_H   = 400, 700
VIDEO_H        = int(WIN_H * 0.80)          # obere 80% = Stream
BG             = "#121212"                  # OLED-Schwarz
BG_PANEL       = "#1B1B1B"
CYAN           = "#00FFFF"
PURPLE         = "#B026FF"
GREEN          = "#00FF66"
RED            = "#FF3B3B"
GRAY           = "#9E9E9E"
OVERLAY_FILL   = "#0A0A0A"                  # halbtransparent ueber Video
FONT           = "Segoe UI" if sys.platform == "win32" else "Helvetica"


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _ppm(w, h, arr):
    """numpy-RGB -> P6-PPM-Bytes (Notformat fuer Tk ohne JPEG)."""
    return f"P6\n{w} {h}\n255\n".encode() + arr.astype(np.uint8).tobytes()


# ----------------------------------------------------------------------------
# StreamClient — Platzhalter fuer die fiktive Cloud-API / scrcpy / VNC
# ----------------------------------------------------------------------------
class StreamClient:
    """Verbindet sich mit einem Cloud-Phone-Streaming-Server.

    Protokoll-Platzhalter (TCP):
      -> Client sendet Zeilen als JSON:
         {"type":"hello", "token":"..."}                 # handshake
         {"type":"touch", "x":0.5, "y":0.5, "action":"down|move|up"}
         {"type":"key",   "key":"home|back|recents"}
      <- Server sendet Frames als JPEGbytes, laeng-praefixiert:
         [4 byte big-endian Laenge][JPEG-Daten] ...

    Fuer echtes scrcpy/RTSP stattdessen z.B.:
         cap = cv2.VideoCapture("rtsp://host:8554/scrcpy")
    """

    def __init__(self, host: str, port: int, demo_fallback: bool = True):
        self.host, self.port = host, port
        self.demo_fallback = demo_fallback
        self._sock = None
        self._stop = threading.Event()
        self._thread = None
        self.connected = False
        self.on_frame = lambda w, h, data: None     # RGB-bytes
        self.on_status = lambda ok, msg: None

    # -- lifecycle -----------------------------------------------------------
    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="stream-client")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        self.connected = False

    # -- worker --------------------------------------------------------------
    def _run(self):
        # 1) Echten Server versuchen (kurzer Timeout, blockiert GUI nie)
        try:
            s = socket.create_connection((self.host, self.port), timeout=3.0)
            s.sendall(json.dumps({"type": "hello", "client": "cloudphone-ui"}).encode() + b"\n")
            self._sock = s
            self.connected = True
            self.on_status(True, f"Live-Stream {self.host}:{self.port}")
            self._read_frames()
            return
        except OSError:
            self.on_status(False, "Server nicht erreichbar")

        # 2) Demo-Fallback: simulierter Stream, damit die App sofort nutzbar ist
        if self.demo_fallback and not self._stop.is_set():
            self.connected = True
            self.on_status(True, "Demo-Stream (Platzhalter)")
            self._demo_frames()

    def _read_frames(self):
        buf = b""
        while not self._stop.is_set():
            try:
                chunk = self._sock.recv(65536)
            except OSError:
                break
            if not chunk:
                break
            buf += chunk
            while len(buf) >= 4:
                (flen,) = struct.unpack(">I", buf[:4])
                if len(buf) < 4 + flen:
                    break
                jpeg, buf = buf[4:4 + flen], buf[4 + flen:]
                if cv2 is not None:
                    arr = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
                    if arr is not None:
                        rgb = cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)
                        self.on_frame(rgb.shape[1], rgb.shape[0], rgb.tobytes())
        self.connected = False
        self.on_status(False, "Stream beendet")

    def _demo_frames(self):
        """Animiertes Platzhalter-Testbild (~24 fps) statt echtem Stream."""
        W, H = 360, 640
        t0 = time.time()
        while not self._stop.is_set():
            t = time.time() - t0
            img = np.zeros((H, W, 3), np.uint8)
            img[:] = (18, 18, 18)
            # wandernder Neon-Ball + Scanline als "Live"-Indikator
            cx = int(W / 2 + math.sin(t * 1.7) * (W / 2 - 40))
            cy = int(H / 2 + math.cos(t * 1.1) * (H / 2 - 60))
            yy, xx = np.ogrid[:H, :W]
            mask = (xx - cx) ** 2 + (yy - cy) ** 2 <= 30 ** 2
            img[mask] = (0, 255, 255)
            line = int((t * 120) % H)
            img[line:line + 2] = (176, 38, 255)
            self.on_frame(W, H, img.tobytes())
            time.sleep(1 / 24)
        self.connected = False

    # -- input ---------------------------------------------------------------
    def send_touch(self, nx: float, ny: float, action: str):
        """nx/ny = normalisierte Koordinaten (0..1) -> Server rechnet in
        Geraete-Pixel um.  Im Demo-Modus wird nur geloggt."""
        payload = json.dumps({"type": "touch", "x": round(nx, 4),
                              "y": round(ny, 4), "action": action})
        self._send(payload)

    def send_key(self, key: str):
        self._send(json.dumps({"type": "key", "key": key}))

    def _send(self, payload: str):
        if self._sock is not None:
            def _w():
                try:
                    self._sock.sendall(payload.encode() + b"\n")
                except OSError:
                    pass
            threading.Thread(target=_w, daemon=True).start()
        else:
            print(f"[demo-input] {payload}")


# ----------------------------------------------------------------------------
# Hauptanwendung
# ----------------------------------------------------------------------------
class CloudPhoneApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")

        # ---- Fenster: kompakt & rahmenlos ---------------------------------
        # Hinweis: unter X11 ignorierten manche Window-Manager "-topmost" fuer
        # override-redirect-Fenster -> auf Linux/Mac bleibt der normale Rand
        # erhalten (duestinn, dunkel); nur Windows wird wirklich rahmenlos.
        self._frameless = sys.platform == "win32"
        if self._frameless:
            self.overrideredirect(True)                  # randlos
        x = (self.winfo_screenwidth() - WIN_W) // 2
        y = (self.winfo_screenheight() - WIN_H) // 2 - 40
        self.geometry(f"{WIN_W}x{WIN_H}+{x}+{y}")
        self.title("Cloud Phone")
        try:
            self.resizable(False, False)
        except tk.TclError:
            pass
        self.configure(fg_color=BG)
        self.always_on_top = True                        # immer im Vordergrund
        self._round_windows_corners()

        # ---- Thread-safe Event-Pipeline (Worker -> Main-Thread) -----------
        self.ev = queue.Queue()
        self.shutdown = threading.Event()

        # ---- State ---------------------------------------------------------
        self.client = None
        self.connected = False
        self.always_on_top = True
        self.stream_size = (360, 640)                    # native Stream-Auflösung

        # ---- Root-Container (abgerundet) -----------------------------------
        self.root = ctk.CTkFrame(self, fg_color=BG_PANEL, corner_radius=18,
                                 border_width=1, border_color=CYAN)
        self.root.pack(fill="both", expand=True, padx=2, pady=2)

        self._build_titlebar()
        self._build_video()
        self._build_overlays()
        self._build_bottom_panel()

        # ---- Events ---------------------------------------------------------
        self.bind("<Button-1>", self._drag_move)         # Titelbereich-Drag
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.after(50, self._drain_events)
        self.after(80, self._pulse_status)

        # topmost erst NACH overrideredirect setzen (Linux-WMs ignorieren es
        # sonst fuer override-redirect-Fenster); dann erneut nach Map.
        self._apply_topmost()
        # Nur auf Windows erneut nach dem Map erzwingen: dort stoert ein
        # spaeteres Setzen nicht.  Auf Linux/X11 wirft ein Topmost-Wechsel
        # nach dem Map einen TclError ("window can't be re-mapped"), den wir
        # bewusst ignorieren -> einmal setzen reicht dort zuverlaessig.
        if sys.platform == "win32":
            self.bind("<Map>", lambda e: self._apply_topmost(), add="+")
        self.after_idle(self._apply_topmost)

        # Auto-Connect im Demo-Modus, damit die App sofort "lebt"
        self.after(300, self._connect)

    # ------------------------------------------------------------------ misc
    def _round_windows_corners(self):
        """Echte abgerundete Ecken unter Windows 11 (best effort)."""
        if sys.platform != "win32":
            return
        try:
            hwnd = self.winfo_id()
            pref = struct.pack("i", 2)                   # DWMWCP_ROUND
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, pref, 4)
        except Exception:
            pass                                          # ctk-Ecken bleiben

    # ------------------------------------------------------------- title bar
    def _build_titlebar(self):
        bar = ctk.CTkFrame(self.root, fg_color="transparent", height=44)
        bar.pack(fill="x", padx=12, pady=(8, 0))
        bar.pack_propagate(False)

        ctk.CTkLabel(bar, text="◉ CLOUD PHONE", text_color=CYAN,
                     font=(FONT, 14, "bold")).pack(side="left")

        # pulsierender Statuspunkt (Canvas => sauberes Kreismaelen)
        self.status_canvas = tk.Canvas(bar, width=18, height=18, bg=BG_PANEL,
                                       highlightthickness=0, bd=0)
        self.status_canvas.pack(side="right", padx=(6, 0))
        self._status_ring = self.status_canvas.create_oval(2, 2, 16, 16,
                                                           outline="", fill=RED)
        self._status_core = self.status_canvas.create_oval(5, 5, 13, 13,
                                                           outline="", fill=RED)
        self.status_label = ctk.CTkLabel(bar, text="Getrennt", width=90,
                                         text_color=GRAY, anchor="e",
                                         font=(FONT, 11))
        self.status_label.pack(side="right")

        close = ctk.CTkButton(bar, text="✕", width=28, height=28,
                              corner_radius=14, fg_color="#2A2A2A",
                              hover_color=RED, text_color="#DDDDDD",
                              font=(FONT, 12), command=self.on_close)
        close.pack(side="right", padx=(6, 0))

    # ------------------------------------------------------------ video area
    def _build_video(self):
        wrap = ctk.CTkFrame(self.root, fg_color="#000000", corner_radius=14)
        wrap.pack(fill="none", padx=10, pady=8)
        self.video_w = WIN_W - 24
        self.video_h = VIDEO_H - 60
        self.canvas = tk.Canvas(wrap, width=self.video_w, height=self.video_h,
                                bg="#000000", highlightthickness=0, bd=0)
        self.canvas.pack(padx=2, pady=2)
        self._photo = None
        self._img_id = None
        self._img_fmt = "jpeg" if cv2 is not None else "png"
        self.canvas.create_text(self.video_w / 2, self.video_h / 2,
                                text="▚\nkein Signal", fill="#333333",
                                font=(FONT, 22, "bold"), tags="placeholder")

        # Maus -> Touch
        self.canvas.bind("<ButtonPress-1>",   lambda e: self._touch(e, "down"))
        self.canvas.bind("<B1-Motion>",      lambda e: self._touch(e, "move"))
        self.canvas.bind("<ButtonRelease-1>", lambda e: self._touch(e, "up"))

    def _touch(self, event, action):
        """Mauskoordinaten -> normalisierte Touch-Koords -> Cloud-Server."""
        if not self.connected:
            return
        nx = clamp(event.x / self.video_w, 0.0, 1.0)
        ny = clamp(event.y / self.video_h, 0.0, 1.0)
        self.client.send_touch(nx, ny, action)
        # kleiner visueller Ripple an der Klickposition
        r = 12
        cid = self.canvas.create_oval(event.x - r, event.y - r,
                                      event.x + r, event.y + r,
                                      outline=CYAN, width=2)
        self.canvas.after(220, lambda: self.canvas.delete(cid))

    # ------------------------------------------------------------- overlays
    def _build_overlays(self):
        # --- virtueller Joystick (unten links, "schwebt" ueber dem Video) ---
        jsize = 96
        self.joy = tk.Canvas(self.canvas, width=jsize, height=jsize,
                             bg="#000000", highlightthickness=0, bd=0)
        self.joy.place(relx=0.02, rely=0.98, anchor="sw")
        c = jsize / 2
        self.joy.create_oval(4, 4, jsize - 4, jsize - 4,
                             outline=CYAN, width=2)
        self.joy.create_line(c, 10, c, jsize - 10, fill="#1F3D3D")
        self.joy.create_line(10, c, jsize - 10, c, fill="#1F3D3D")
        self._knob = self.joy.create_oval(c - 16, c - 16, c + 16, c + 16,
                                          fill=PURPLE, outline="#E6B8FF",
                                          width=2)
        self.joy.bind("<ButtonPress-1>",   lambda e: self._joy_update(e))
        self.joy.bind("<B1-Motion>",       lambda e: self._joy_update(e))
        self.joy.bind("<ButtonRelease-1>", lambda e: self._joy_release())
        self._joy_home = (c, c)

        # --- Android-Navigation: Home / Back / Recents (unten Mitte) -------
        nav = tk.Frame(self.canvas, bg=OVERLAY_FILL, highlightbackground=CYAN,
                       highlightthickness=1, bd=0)
        nav.place(relx=0.62, rely=0.98, anchor="se")
        for txt, key in (("◁", "back"), ("○", "home"), ("□", "recents")):
            b = tk.Label(nav, text=txt, fg=CYAN, bg=OVERLAY_FILL,
                         font=(FONT, 15, "bold"), width=3, cursor="hand2")
            b.pack(side="left", padx=2, pady=3)
            b.bind("<Button-1>", lambda e, k=key: self._nav_key(k))

    def _nav_key(self, key):
        if self.connected and self.client:
            self.client.send_key(key)
        print(f"[ui] Taste: {key.upper()}")

    def _joy_update(self, e):
        c = 48
        dx, dy = e.x - c, e.y - c
        d = math.hypot(dx, dy)
        if d > 30:
            dx, dy = dx / d * 30, dy / d * 30
        self.joy.coords(self._knob, c + dx - 16, c + dy - 16,
                        c + dx + 16, c + dy + 16)
        # Beispiel: Joystick-Vektor als Drag-Touch ans Game senden
        if self.connected and self.client:
            self.client.send_touch(clamp(0.5 + dx / 96, 0, 1),
                                   clamp(0.85 + dy / 96, 0, 1), "move")

    def _joy_release(self):
        hx, hy = self._joy_home
        self.joy.coords(self._knob, hx - 16, hy - 16, hx + 16, hy + 16)

    # ---------------------------------------------------------- bottom panel
    def _build_bottom_panel(self):
        panel = ctk.CTkFrame(self.root, fg_color="transparent")
        panel.pack(fill="both", expand=True, padx=12, pady=(0, 10))

        row1 = ctk.CTkFrame(panel, fg_color="transparent")
        row1.pack(fill="x")
        ctk.CTkLabel(row1, text="⚙", text_color=PURPLE,
                     font=(FONT, 16)).grid(row=0, column=0, padx=(2, 6))
        self.ip_entry = ctk.CTkEntry(row1, placeholder_text="IP / URL",
                                     fg_color="#0E0E0E", border_color="#333",
                                     text_color="#EEE", height=30,
                                     font=(FONT, 12))
        self.ip_entry.insert(0, "demo.cloudphone.gg")
        self.ip_entry.grid(row=0, column=1, sticky="ew", padx=(0, 6))
        self.port_entry = ctk.CTkEntry(row1, placeholder_text="Port",
                                       width=64, fg_color="#0E0E0E",
                                       border_color="#333", text_color="#EEE",
                                       height=30, font=(FONT, 12))
        self.port_entry.insert(0, "8000")
        self.port_entry.grid(row=0, column=2, padx=(0, 2))
        row1.columnconfigure(1, weight=1)

        row2 = ctk.CTkFrame(panel, fg_color="transparent")
        row2.pack(fill="x", pady=(8, 4))
        self.connect_sw = ctk.CTkSwitch(row2, text="Connect",
                                        progress_color=CYAN,
                                        font=(FONT, 12),
                                        command=self._toggle_connect)
        self.connect_sw.select()
        self.connect_sw.pack(side="left")
        self.top_sw = ctk.CTkSwitch(row2, text="Always on Top",
                                    progress_color=PURPLE,
                                    font=(FONT, 12),
                                    command=self._toggle_topmost)
        self.top_sw.select()
        self.top_sw.pack(side="right")

        self.hint = ctk.CTkLabel(panel, text="Klicke ins Bild = Touch · Ziehen = Swipe",
                                 text_color="#5A5A5A", font=(FONT, 10))
        self.hint.pack(anchor="w")

    # ------------------------------------------------------------ connect IO
    def _parse_host(self):
        raw = self.ip_entry.get().strip() or "demo.cloudphone.gg"
        host = raw.split("://")[-1].split("/")[0]
        try:
            port = int(self.port_entry.get().strip() or 8000)
        except ValueError:
            port = 8000
        return host, port

    def _toggle_connect(self):
        if self.connect_sw.get():
            self._connect()
        else:
            self._disconnect()

    def _connect(self):
        host, port = self._parse_host()
        self._set_status(None, "Verbinde…")
        self.client = StreamClient(host, port)
        self.client.on_frame = lambda w, h, d: self.ev.put(("frame", w, h, d))
        self.client.on_status = lambda ok, m: self.ev.put(("status", ok, m))
        self.client.start()

    def _disconnect(self):
        if self.client:
            self.client.stop()
            self.client = None
        self.connected = False
        self._set_status(False, "Getrennt")
        self.canvas.itemconfigure("placeholder", state="normal")

    def _apply_topmost(self):
        try:
            self.attributes("-topmost", self.always_on_top)
        except tk.TclError:
            pass

    def _toggle_topmost(self):
        self.always_on_top = bool(self.top_sw.get())
        self._apply_topmost()

    def is_topmost(self) -> bool:
        """Robust lesen (Tk liefert '0'/'1'-Strings; customtkinter 6.x kann
        nach overrideredirect das Attribut im dict verlieren)."""
        try:
            val = self.tk.call("wm", "attributes", self, "-topmost")
            return str(val).lower() in ("1", "true")
        except tk.TclError:
            return bool(self.attributes("-topmost"))

    # ----------------------------------------------------- worker -> GUI loop
    def _drain_events(self):
        if self.shutdown.is_set():
            return
        try:
            for _ in range(60):                           # Burst, aber fair
                kind = self.ev.get_nowait()
                if kind[0] == "frame":
                    _, w, h, data = kind
                    self._render_frame(w, h, data)
                elif kind[0] == "status":
                    _, ok, msg = kind
                    self.connected = bool(ok)
                    if ok:
                        self.connect_sw.select()
                    self._set_status(ok, msg)
        except queue.Empty:
            pass
        self.after(50, self._drain_events)

    def _render_frame(self, w, h, data):
        """Skaliert RGB-Rohdaten passend zum Canvas und zeichnet sie."""
        tw, th = self.video_w, self.video_h
        arr = np.frombuffer(data, np.uint8).reshape((h, w, 3))
        scale = min(tw / w, th / h)
        nw, nh = max(1, int(w * scale)), max(1, int(h * scale))
        if cv2 is not None:
            small = cv2.resize(arr, (nw, nh), interpolation=cv2.INTER_AREA)
        else:                                             # numpy-Fallback
            ys = (np.arange(nh) * h // nh).astype(int)
            xs = (np.arange(nw) * w // nw).astype(int)
            small = arr[np.ix_(ys, xs)]
        # Codec-Pipeline: JPEG -> PNG -> PPM (PPM kann jedes Tk).  Ein
        # "pending"-Codec wird nur am ERSTEN Frame getestet; schlaegt er fehl,
        # rueckt er einmalig weiter vor -> danach pro Frame genau ein Decode.
        raw = None
        tried = False
        while True:
            c = self._img_fmt
            if c == "jpeg" and cv2 is not None and not tried:
                tried = True
                ok, enc = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])
                if ok:
                    raw = enc.tobytes()
                    break
                self._img_fmt = "png"
            elif c == "png" and not tried:
                tried = True
                try:
                    import io
                    from PIL import Image
                    buf = io.BytesIO()
                    Image.fromarray(small).save(buf, "PNG")
                    raw = buf.getvalue()
                    break
                except Exception:
                    self._img_fmt = "ppm"
            else:
                raw = _ppm(nw, nh, small)
                self._img_fmt = "ppm"
                break
        b64 = base64.b64encode(raw).decode()
        photo = self._make_photo(b64)
        if photo is None:
            return
        if self._img_id is not None:
            try:                                    # bestehenden Frame tauschen
                self.canvas.itemconfigure(self._img_id, image=photo)
                self._photo = photo                 # Referenz halten (GC!)
            except tk.TclError:
                pass
        else:
            self._photo = photo
            self._img_id = self.canvas.create_image(
                self.video_w / 2, self.video_h / 2, image=self._photo,
                anchor="center", tags="stream")
        self.canvas.tag_lower("stream")                   # Overlays bleiben oben
        self.canvas.itemconfigure("placeholder", state="hidden")

    def _make_photo(self, b64: str) -> tk.PhotoImage | None:
        """PhotoImage aus base64; bei Decoder-Fehlschlag Codec weiterschalten."""
        try:
            return tk.PhotoImage(master=self, data=b64)
        except tk.TclError:
            nxt = {"jpeg": "png", "png": "ppm", "ppm": None}.get(self._img_fmt)
            if nxt:
                self._img_fmt = nxt        # naechster Frame nutzt neuen Codec
            return None

    # ------------------------------------------------------- status & pulse
    def _set_status(self, ok, msg):
        color = GREEN if ok else (RED if ok is False else CYAN)
        self.status_canvas.itemconfigure(self._status_ring, fill=color)
        self.status_canvas.itemconfigure(self._status_core, fill=color)
        self.status_label.configure(text=msg,
                                    text_color=color if ok else GRAY)

    def _pulse_status(self):
        """Sanftes Pulsieren des aeusseren Rings (sinusfoermige Groesse)."""
        if self.shutdown.is_set():
            return
        t = time.time()
        phase = (math.sin(t * 4) + 1) / 2                # 0..1
        r_out = 7 + phase * 1.8
        col = GREEN if self.connected else RED
        self.status_canvas.coords(self._status_ring,
                                  9 - r_out, 9 - r_out, 9 + r_out, 9 + r_out)
        self.status_canvas.itemconfigure(self._status_ring,
                                         stipple="gray50" if phase > .5 else "")
        self.status_canvas.itemconfigure(self._status_ring, fill=col)
        self.after(80, self._pulse_status)

    # ------------------------------------------------------ drag the window
    def _drag_move(self, e):
        if e.y < 46:                                       # nur Titelbar
            self._dx, self._dy = e.x_root - self.winfo_x(), \
                                 e.y_root - self.winfo_y()
            self.bind("<B1-Motion>", self._drag_follow)
        else:
            self.unbind("<B1-Motion>")

    def _drag_follow(self, e):
        self.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    # ------------------------------------------------------------- shutdown
    def on_close(self):
        self.shutdown.set()
        if self.client:
            self.client.stop()
        self.destroy()
        sys.exit(0)


if __name__ == "__main__":
    app = CloudPhoneApp()
    app.mainloop()
