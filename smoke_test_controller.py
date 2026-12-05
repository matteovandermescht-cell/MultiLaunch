#!/usr/bin/env python3
"""Headless-Smoketest fuer cloud_phone_controller.py (benoetigt Xvfb)."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cloud_phone_controller import CloudPhoneApp

def wait(app, cond, timeout=8.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        app.update()
        if cond():
            return True
        time.sleep(0.05)
    return False

app = CloudPhoneApp()
app.update_idletasks(); app.update()      # Fenster mappen, WM-Attribute aktivieren
assert app.winfo_exists(), "Fenster existiert nicht"
assert app.is_topmost(), "Always-on-Top fehlt"
print("OK  Fenster 400x700, topmost:", app.geometry())

assert wait(app, lambda: app.connected), "Demo-Connect fehlgeschlagen"
print("OK  Demo-Stream verbunden")

assert wait(app, lambda: app._img_id is not None, 6), "Kein Frame gerendert"
print("OK  Video-Frame gerendert (Codec:", app._img_fmt + ")")

# Maus -> Touch down/move/up
ev = type("E", (), {"x": 100, "y": 200})()
app._touch(ev, "down"); app._touch(ev, "move"); app._touch(ev, "up")
app.update(); print("OK  Touch-Pipeline ohne Fehler")

app._nav_key("home"); app.update()
print("OK  Nav-Key home")

# Disconnect / Reconnect ueber Toggle
app.connect_sw.deselect(); app._toggle_connect(); app.update()
assert not app.connected, "Disconnect wirkte nicht"
print("OK  Disconnect -> Status getrennt")
app.connect_sw.select(); app._toggle_connect(); app.update()
assert wait(app, lambda: app.connected), "Reconnect fehlgeschlagen"
print("OK  Reconnect -> wieder verbunden")

# Always-on-top umschalten
app.top_sw.deselect(); app._toggle_topmost(); app.update()
assert not app.is_topmost()
app.top_sw.select(); app._toggle_topmost(); app.update()
assert app.is_topmost()
print("OK  Always-on-Top Toggle")

app.on_close()
print("\nSMOKE TEST PASSED")
