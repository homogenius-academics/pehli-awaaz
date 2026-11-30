# Pehli Awaaz — voice-first accident scene capture for traffic constables

> *Haadse ke baad, har pal keemti.* (After an accident, every moment counts.)

**Scaler x Wispr Flow · Build for Bharat Hackathon — working prototype**

The traffic constable who reaches a crash first has his hands on the injured and his eyes on the traffic. Pehli Awaaz ("the first voice") lets him **speak instead of type**, using **Wispr Flow** on his Android phone:

1. **Raise the alarm in one sentence.** The location goes to 108 and the control room.
2. **Talk while he works.** The app turns his words into structured fields and reads them back in Hindi. He answers by voice: *"Haan"*, or *"Nahi, number MP 07 HB 4512 hai"*.
3. **Record witnesses in their own language** before they leave, after they say *"haan"* to being recorded.
4. **Hand the investigating officer (IO) a draft case file:** iRAD first-report fields, a draft Form I (First Accident Report), witness leads, and a tamper-evident evidence log. All of it goes through a **dummy iRAD/eDAR API**.

| Home | Read-back + spoken reply | Corrected by voice | Witness consent by voice |
|---|---|---|---|
| ![](docs/screenshots/1_home.png) | ![](docs/screenshots/3_readback.png) | ![](docs/screenshots/4_scene.png) | ![](docs/screenshots/5_witness.png) |

---

## Run it (one command)

```bash
docker compose up --build
```

Open **http://localhost:3000** and the app's home page loads.

* **No `.env` file and no secret keys are needed.** Every setting has a default, and voice comes from Wispr Flow on the phone.
* Optional settings are in `.env.example`. To change any of them, run `cp .env.example .env` and edit the file.
* Stop: `docker compose down`. Wipe demo data: `docker compose down -v`.

| Service | URL | What it is |
|---|---|---|
| `app` | http://localhost:3000 | Mobile-responsive web app (Streamlit) |
| `backend` | http://localhost:8000/docs | Python backend service (FastAPI) |
| `mock-irad` | http://localhost:8001/docs | **Dummy** iRAD / eDAR / Vahan / 108 API |

---

## Voice input: Wispr Flow

Wispr Flow on Android is a **floating "Flow Bubble"** that works alongside your normal keyboard. When you tap into a text field and the keyboard opens, the bubble appears. Tap it, speak, and tap it again; Flow types clean, punctuated text into the field. It needs **Android 13 or later** and an internet connection. It supports 100+ languages, including **Hinglish**, which you must select explicitly in Flow's language settings.

The app is built around this:

| Step | What you do | What the app does |
|---|---|---|
| Any voice step | Tap the text box → tap the **Flow Bubble** → speak → tap the bubble | Wispr types the words into the box |
| Send it | Tap the red button under the box | Each box sits inside a form, so the text is sent even if Wispr just typed it and the box never lost focus |
| Read-back | Tap **🔊 Read back aloud** (the phone's own text-to-speech) | Speaks what it understood, in Hindi |
| Answer | Dictate *"Haan"*, or *"Nahi, number MP 07 HB 4512 hai"*, then **Send my answer** | *Haan* confirms. *Nahi, …* changes **only the detail you spoke**, then confirms. A bare *Nahi* asks you for the correction. |
| Witness consent | The witness dictates *"Haan"* | Consent is ticked and their reply is stored as proof |
| Witness account | The witness dictates in their own language | Stored word for word; violations they mention are logged as **allegations** |

Every entry records how it was captured (*Wispr Flow dictation* or *demo phrase*), and this shows in the scene log and the IO's handover pack.

**No microphone handy?** Each box has **"No mic? Tap a demo phrase"**, which fills in typical dictated text so you can still show the full flow.
**Optional audio evidence:** each form also has a collapsed *"also keep an audio clip"* recorder. Wispr Flow doesn't need it. Browsers only allow it on `https://` or `localhost`.

What the parser understands in Wispr's output (Hinglish, Hindi in Devanagari, or English; with punctuation and numerals):
* **Places:** *"Madhav Nagar chauraha"*, *"Accident at Station Road flyover"*
* **Vehicles:** truck, scooter, ऑटो, pedestrian
* **Plates:** `MP 07 HB 4521`, `MP-07-HB-4521`, spoken *"MP zero seven C D one two three four"*, and Bharat-series plates like `22 BH 1234 AA`
* **Casualties:** *"2 ghayal, 1 behosh"*, *"two people were killed"*, which also sets the severity
* **Conditions:** road surface, light, weather, junction type, traffic signal, divider, collision type
* **Alleged violations:** red light, wrong side, speeding, drunk driving, no helmet, mobile phone
* **Other details:** hit-and-run, hospitals, and CCTV leads

---

## Test it on Windows 11 with the Android Emulator

### 1. Install (once)

| Tool | Notes |
|---|---|
| **Docker Desktop for Windows** | Use the WSL 2 backend (the default). Start it and wait for *Engine running*. |
| **Android Studio** | Includes the Android Emulator and `adb` (SDK Platform-Tools). In *Settings → Languages & Frameworks → Android SDK → SDK Tools*, make sure **Android Emulator** and **Android SDK Platform-Tools** are ticked. |
| **Hardware acceleration** | Windows Features → turn on **Windows Hypervisor Platform**, then restart. This lets the emulator run alongside Docker Desktop. |

### 2. Create the virtual phone (once)

1. Android Studio → **Device Manager → Create Virtual Device** → choose a phone (e.g. *Pixel 8*).
2. Choose a system image with the **Google Play** icon at **API 34 (Android 14)** or newer. Wispr Flow needs Android 13+ and is installed from the Play Store.
3. Finish, then press ▶ to start it.

### 3. Give the emulator your PC's microphone (every time it starts)

* In the emulator's side toolbar, open **⋯ (Extended controls) → Microphone** and turn on **Virtual microphone uses host audio input**. It is off by default and **switches itself off whenever the emulator restarts**.
* On first use, Windows may ask for permission. Check *Settings → Privacy & security → Microphone* and allow **"Let desktop apps access your microphone."**
* Tip: a headset mic gives Wispr much cleaner audio than a laptop's built-in mic.

### 4. Install and set up Wispr Flow in the emulator (once)

1. Open the **Play Store**, sign in with a Google account, and install **Wispr Flow**.
2. Open Wispr Flow, sign in, and grant what it asks for: **microphone**, **display over other apps**, and its **accessibility service**. The accessibility service is how it inserts text.
3. In Wispr Flow's **Languages** settings, choose **Hinglish**, or **Hindi** if you want Devanagari. For a witness who speaks Tamil or Bengali, switch to that language or to *Auto-detect* before they speak.
4. Test it: open Chrome, tap the address bar, tap the Flow Bubble, and say something.

### 5. Start the app and open it in the emulator

With Docker Desktop running and the emulator started, **double-click `start-windows.cmd`** in the project folder. Or, from PowerShell in the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\windows\start-demo.ps1
#  -Port 3100   use another port if 3000 is busy
#  -NoBuild     faster restart after the first build
```

The script:
1. checks that Docker Desktop is running
2. runs `docker compose up -d --build`
3. waits until the app is healthy
4. runs **`adb reverse tcp:3000 tcp:3000`**
5. opens **http://localhost:3000** in the emulator's Chrome

`adb reverse` matters because the emulator's browser then treats the app as `localhost`. That is a secure origin, so browser GPS and the optional audio clip work too.

**Doing it by hand:** in the emulator's Chrome, open **http://10.0.2.2:3000**. `10.0.2.2` is the emulator's alias for your PC. Wispr Flow works there too; only browser GPS and the optional audio clip need the `adb reverse` route.

**Location (optional):** Extended controls → **Location** → search *Gwalior* (or anywhere) → **Set location**. Then in the app open **📍 Location → Use phone GPS** and allow it in Chrome.

### 6. Do the demo by voice

1. **🚨 New accident** → tap the box → Flow Bubble → *"Accident, Madhav Nagar chauraha. Truck aur scooter, do ghayal, ek behosh."* → **Raise alarm & open case**. You get a dummy 108 ticket and ETA.
2. **🔊 Read back aloud.** Then tap the answer box → bubble → *"Haan ji, sahi hai."* → **Send my answer**.
3. **Scene note:** *"Truck MP 07 HB 4521, signal ke aage ruka. Road geela hai, light nahi hai. Aamne saamne takkar."* → **Log this note**. Then answer *"Nahi, number MP 07 HB 4512 hai."* Only the plate changes.
4. **🧍 Witnesses:** **Play consent request**. The witness taps the reply box and says *"Haan"* → **Check consent**. Then they dictate what they saw, and their name and number if they want → **Save witness**.
5. **📤 Handover:**
   * fill any missing field
   * **Push first report to iRAD** to get an accident ID, then simulate station approval
   * **Send Form I via eDAR**
   * look up the plates in the dummy Vahan service
   * **Verify evidence chain**
   * hand over to the IO
   * download the **handover pack**

### 7. Stop

Double-click `scripts\windows\stop-demo.cmd`, or run `.\scripts\windows\stop-demo.ps1`. Add `-Wipe` to delete the demo data.

### Troubleshooting

| Problem | Fix |
|---|---|
| The Flow Bubble doesn't appear | It only shows while a text box is focused **and** the on-screen keyboard is open. Tap inside the box. If it still doesn't appear, open the Wispr Flow app once to restart it and check its accessibility service is on. |
| Wispr says it can't hear you | Turn on *Virtual microphone uses host audio input* again (it resets on every emulator restart). Check Windows microphone privacy settings. |
| Text appears but the app says "Nothing dictated yet" | Press the **red button under the box**, not a button elsewhere on the page. If Wispr couldn't paste, its text is on the clipboard: long-press the box → *Paste*. |
| `http://10.0.2.2:3000` doesn't load | Is Docker Desktop running? Does `docker compose ps` show three *healthy* services? Try the script's `adb reverse` route instead. |
| Port 3000 is busy | `.\scripts\windows\start-demo.ps1 -Port 3100`, or set `APP_PORT=3100` in `.env`. |
| Script blocked by execution policy | Use the `.cmd` files; they call PowerShell with `-ExecutionPolicy Bypass` for that run only. |
| Read-back is silent | Turn up the emulator's volume. Check Android *Settings → Accessibility → Text-to-speech* (Speech Services by Google); install the Hindi voice if offered. |
| Emulator is very slow | Turn on *Windows Hypervisor Platform*, use an x86_64 image, and give Docker Desktop and the emulator enough RAM (16 GB on the PC is comfortable). |
| `adb` not found | Install *Android SDK Platform-Tools* (step 1). The script also looks in `%LOCALAPPDATA%\Android\Sdk\platform-tools`. |

**On a real Android phone:** use the same Wi-Fi and open `http://<your-PC-IP>:3000`. Allow port 3000 through Windows Firewall when asked. Or connect the phone over USB with *USB debugging* on and run the start script; `adb reverse` works for real phones too.

---

## Evidence integrity

* **Append-only log.** Nothing captured at the scene is edited in place. Confirmations and spoken corrections are *new* entries that record exactly what was said (e.g. *"Nahi, number MP 07 HB 4512 hai"*) and what changed.
* **Hash chain.** Each entry's SHA-256 covers its content, its media file's hash and the previous entry's hash. `GET /api/cases/{id}/verify` re-computes the chain and reports exactly where it breaks if anything was changed later. This is tested in `backend/tests/test_api.py::test_tamper_detection`.
* **Status on every field.** Each draft field shows how it was filled: *confirmed* (read back and accepted), *unconfirmed*, *manual*, *inferred* or *auto*. Only the IO signs the final Form I.

## The dummy iRAD / eDAR integration

`backend/app/mock_irad.py` imitates the integration points from the product doc. It does **not** connect to any government system.

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/alerts/emergency` | 108 + control-room alert → ticket, ambulance, ETA |
| `POST /api/v1/accidents` | iRAD **first report** → unique accident ID `IRAD-MP-2026-000001` (idempotent per case) |
| `POST /api/v1/accidents/{id}/media` | Attach media metadata (hashes) |
| `POST /api/v1/accidents/{id}/witness-leads` | Attach witness leads |
| `POST /api/v1/accidents/{id}/approve` | Station-admin approval |
| `GET  /api/v1/vahan/{plate}` | Vehicle lookup (fake, deterministic data) |
| `POST /api/v1/edar/{id}/form-i` | Form I via eDAR → acknowledgement, recipients, check against the 48-hour deadline |

The backend reaches these through `backend/app/irad_client.py`. Moving to NIC's real services should only need a new base URL, authentication and field names. The iRAD field list and the Form I items in `drafts.py` are a **prototype subset** that needs confirming with NIC and the notified forms.

## Project layout

```
docker-compose.yml          3 services: app (3000), backend (8000), mock-irad (8001)
.env.example                optional settings with placeholder values
start-windows.cmd           double-click: start + open in the Android Emulator
scripts/windows/            start-demo / stop-demo (.ps1 and .cmd)
frontend/                   Streamlit mobile web app
  app.py                    screens; every voice step is a Wispr Flow text box inside a form
  ui.py                     mobile CSS, chips/cards, browser text-to-speech read-back
  api_client.py             backend client
  tests/test_app.py         full voice flow test (Streamlit AppTest)
backend/                    Python backend service (FastAPI)
  app/main.py               REST API (cases, notes, spoken replies, witnesses, iRAD/eDAR calls)
  app/parser.py             dictated text -> fields; "haan"/"nahi, ..." replies; read-back
  app/store.py              SQLite append-only, hash-chained evidence store
  app/drafts.py             merge notes -> iRAD fields, Form I draft, handover pack
  app/providers.py          languages + optional translation
  app/irad_client.py        integration client
  app/mock_irad.py          DUMMY iRAD / eDAR / Vahan / 108 API
  tests/                    parser (incl. Wispr-style text) + end-to-end API tests
```

## Tests

```bash
# backend (no services needed)
cd backend && pip install -r requirements.txt pytest && python -m pytest -q

# UI voice flow (needs the backend running, e.g. after docker compose up)
cd frontend && pip install -r requirements.txt pytest && BACKEND_URL=http://localhost:8000 python -m pytest -q
```

## Running without Docker (Windows PowerShell)

```powershell
cd backend;  pip install -r requirements.txt
Start-Process -NoNewWindow python -ArgumentList "-m uvicorn app.mock_irad:app --port 8001"
$env:IRAD_BASE_URL="http://localhost:8001"; Start-Process -NoNewWindow python -ArgumentList "-m uvicorn app.main:app --port 8000"
cd ..\frontend;  pip install -r requirements.txt
$env:BACKEND_URL="http://localhost:8000"; python -m streamlit run app.py --server.port 3000
```

## Limits of this prototype

* **No real integrations.** All 108, iRAD, eDAR and Vahan calls go to the dummy service.
* **Wispr Flow is needed for voice.** It needs its own account and an internet connection, and does the speech-to-text. The app receives text, not audio, unless the optional clip is recorded.
* **Rule-based parser.** It covers common phrasings and always asks for a spoken confirmation; it is not a general language model.
* **Prototype field mappings.** iRAD fields and Form I items are a subset, to be confirmed.
* **No login or offline mode yet.** In a pilot it would run on department-issued devices, with authentication and offline sync.
