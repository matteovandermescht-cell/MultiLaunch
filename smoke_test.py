#!/usr/bin/env python3
"""Headless-Rauchtest: startet die App, klickt Launch/Stop durch, prueft Status."""
import sys
import time

import roblox_cloud_launcher as rcl


def pump():
    app.update_idletasks()
    app.update()
    app._drain_events(reschedule=False)

def wait_for(cond, timeout=15.0, msg=""):
    end = time.time() + timeout
    while time.time() < end:
        pump()  # Events der Worker-Threads im Main-Thread abarbeiten
        if cond():
            return True
        time.sleep(0.05)
    raise AssertionError(f"Timeout: {msg}")


app = rcl.RobloxCloudLauncher()
app.update_idletasks()

# 1) Grundzustand
assert len(app.cards) == 5, "Erwartet 5 Karten"
assert all(c.phone.status == "Offline" for c in app.cards.values())
print("OK: 5 Karten, alle Offline")

# 2) Launch klicken (Thread) -> Startet... -> Online
card = app.cards[1]
card._on_launch()
assert card.phone.status == "Startet...", "Status sollte 'Startet...' sein"
print("OK: Status wechselt sofort auf 'Startet...' (GUI blockiert nicht)")

wait_for(lambda: card.phone.status in ("Online", "Fehler"),
         msg="Boot sollte fertig sein")
if card.phone.status == "Fehler":
    print("Hinweis: simulierter Boot-Fehler aufgetreten – Retry...")
    time.sleep(0.2)
    pump()
    card._on_launch()
    wait_for(lambda: card.phone.status == "Online", msg="Retry-Boot")
assert card.phone.status == "Online"
print("OK: Status 'Online' nach simuliertem API-Boot")

# 3) Uptime-Tick laeuft
for _ in range(25):
    pump()
    time.sleep(0.05)
assert "Uptime:" in card.uptime_label.cget("text")
print("OK: Live-Uptime-Anzeige:", card.uptime_label.cget("text"))

# 4) Stop
card._on_stop()
wait_for(lambda: card.phone.status == "Offline", msg="Stop")
print("OK: Nach Stop wieder 'Offline'")

# 5) Alle starten / alle stoppen
app.launch_all()
n_starting = sum(1 for c in app.cards.values()
                 if c.phone.status in ("Startet...", "Online"))
assert n_starting == 5
wait_for(lambda: all(c.phone.status in ("Online", "Fehler")
                     for c in app.cards.values()),
         timeout=25, msg="Alle Boote fertig")
app.stop_all()
wait_for(lambda: all(c.phone.status != "Startet..."
                     for c in app.cards.values()),
         timeout=20, msg="Stop-All")
wait_for(lambda: all(c.phone.status == "Offline"
                     for c in app.cards.values()),
         timeout=20, msg="Alle offline")
print("OK: 'Alle starten' / 'Alle stoppen' funktioniert")

# 6) Sauberes Schliessen
app._on_close()
print("SMOKE TEST PASSED")
