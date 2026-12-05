# 📱 Roblox Cloud Phone Launcher

Desktop-Anwendung (Python + **customtkinter**) zum Starten und Verwalten von
kostenlosen Cloud-Handy-Instanzen für Roblox auf dem PC.

> ⚠️ **Hinweis:** Diese Version nutzt eine *simulierte* Cloud-API
> (`CloudApi`-Klasse), damit die Oberfläche ohne echten Anbieter getestet
> werden kann. Für den Produktivbetrieb einfach die Methoden
> `CloudApi.boot()` / `CloudApi.shutdown()` durch echte HTTP-Requests
> (z. B. mit `requests`) ersetzen – die GUI bleibt unverändert.

---

## ✨ Features

- Dunkles Gaming-Design (schwarz/dunkelgrau mit **Rot-** & **Blau-Akzenten**)
- Große Titel-Leiste: **ROBLOX CLOUD LAUNCHER**
- Scrollbare Karten-Liste der Cloud-Handys mit Live-Status:
  `Offline` → `Startet...` → `Online` (plus Fehlerfall)
- Pro Karte: **▶ Launch**- und **■ Stop**-Button
- Launch läuft in einem **Thread** (GUI friert nicht ein), Statuswechsel
  nach simuliertem API-Boot
- Thread-sichere Event-/Log-Pipeline (Queue → Main-Thread, da Tk nicht
  thread-safe ist)
- Live-Uptime-Anzeige, Statistik-Header, Aktivitäts-Log
- Global-Buttons: **🚀 Alle starten** / **⏻ Alle stoppen**

---

## 🚀 Anleitung – So launchst du es

### 1. Voraussetzungen

- **Python 3.8+** installiert ([python.org/downloads](https://www.python.org/downloads/))
  - Windows: beim Installieren **„Add Python to PATH“** anhaken!
- Internet (für `pip install`)

### 2. Repository holen

```bash
git clone https://github.com/<DEIN-NAME>/roblox-cloud-launcher.git
cd roblox-cloud-launcher
```

(Alternativ: grünem **Code → Download ZIP**-Button klicken und entpacken.)

### 3. Abhängigkeit installieren

```bash
# Windows
py -m pip install -r requirements.txt

# macOS / Linux
python3 -m pip install -r requirements.txt
```

### 4. App starten

```bash
# Windows
py roblox_cloud_launcher.py

# macOS / Linux
python3 roblox_cloud_launcher.py
```

Es öffnet sich das Fenster **„Roblox Cloud Launcher“**.

### 5. Bedienung

| Aktion | Ergebnis |
|---|---|
| **▶ Launch** auf einer Karte | Status wird sofort `Startet...`, Boot läuft im Hintergrund-Thread, danach `Online` (grün) inkl. Log-Fortschritt |
| **■ Stop** | Instanz wird beendet → zurück auf `Offline` |
| **🚀 Alle starten / ⏻ Alle stoppen** | alle Geräte parallel |
| **Clear** | leert das Aktivitäts-Log |

Fehlerfall: gelegentlich schlägt ein (simulierter) Boot fehl → Status
`Fehler` (rot), Button heißt dann erneut **Launch** zum Retry.

### Optional: Virtuelle Umgebung

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python roblox_cloud_launcher.py
```

---

## 🧪 Test

Ein Headless-Rauchtest prüft Statusmaschine, Threads & Buttons
(Linux/CI mit `xvfb-run`, sonst einfach direkt):

```bash
python smoke_test.py
# oder: xvfb-run -a python smoke_test.py
```

## 🗂 Projektstruktur

```
roblox-cloud-launcher/
├── roblox_cloud_launcher.py   # Haupt-App (GUI + Threads + simulierte API)
├── smoke_test.py              # automatischer Funktionstest
├── requirements.txt           # customtkinter
└── README.md
```

## 🔌 Echte API anbinden

In `CloudApi.boot(phone_id, on_progress)` z. B.:

```python
import requests
resp = requests.post(f"https://api.dein-anbieter.de/v1/devices/{phone_id}/boot",
                     headers={"Authorization": "Bearer <TOKEN>"}, timeout=60)
return resp.ok
```
