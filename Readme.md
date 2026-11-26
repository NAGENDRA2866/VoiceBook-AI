# VoiceBook AI

VoiceBook AI is a prototype appointment receptionist. The repository now includes a runnable
booking dashboard and API, plus a provider-backed phone-call pipeline. Local API/dashboard
features can be tested without provider accounts. Real calls, real SMS, and Google Calendar
sync require valid credentials, a public HTTPS/WSS tunnel, and configuration; they have not
been verified against your provider accounts.

## Architecture

- `backend-api/`: FastAPI, SQLAlchemy/SQLite, appointment and call-log APIs, optional Google
  Calendar and Twilio adapters, and an opt-in reminder scheduler.
- `voice-engine/`: Twilio bidirectional Media Streams, Deepgram streaming transcription,
  Groq tool-based conversation, and Cartesia speech output.
- `dashboard-frontend/`: React/Vite operator console with booking, availability, cancellation,
  rescheduling, consent checkboxes, provider status, and call transcripts.

The app's default appointment hours are 9:00, 11:00, 14:00, and 16:00 in `CLINIC_TIMEZONE`.
Each appointment is 30 minutes. Change these in `backend-api/app/routes/appointments.py`
to match your actual business before using real customers.
The reminder scheduler is in-process; run a single backend worker when it is enabled.

## Windows setup

Run these commands from the repository root in PowerShell. Use one Python environment for both
Python services:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend-api\requirements.txt -r voice-engine\requirements.txt
```

The `.venv` is already ignored by Git. If PowerShell blocks activation, use the environment's
Python directly as shown below.

### Configure environment

The repository includes `.env.example` as a template. You already have a `.env`; do not overwrite
it. Add or correct only the settings you need. Never commit `.env`, provider credentials, or
Google service-account JSON.

For local booking/dashboard use, SQLite is the default and no provider API keys are needed.
Leave `REMINDER_CHANNELS` empty until the matching provider credentials and each customer's
explicit consent are configured.

### Start the three services

Open three PowerShell terminals at the repository root.

**Terminal 1 — backend API**

```powershell
Push-Location backend-api
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — voice engine** (provider API keys are required for an actual call)

```powershell
Push-Location voice-engine
..\.venv\Scripts\python.exe -m uvicorn main_agent:app --reload --port 8001
```

**Terminal 3 — dashboard**

```powershell
Push-Location dashboard-frontend
npm ci
npm run dev
```

Open `http://localhost:5173` for the console, `http://127.0.0.1:8000/docs` for the backend API,
`http://127.0.0.1:8000/health` for backend status, and `http://127.0.0.1:8001/health` for voice
provider readiness. Press `Ctrl+C` in each terminal to stop it. The default local database is
`backend-api\voicebook.db`.
Use Node.js `20.19+` or `22.12+` for the dashboard's Vite version.

### Test without any paid provider

From the repository root:

```powershell
Push-Location backend-api
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
Push-Location voice-engine
..\.venv\Scripts\python.exe -m unittest discover -s tests -v
Pop-Location
Push-Location dashboard-frontend
npm run build
Pop-Location
```

In the dashboard choose an available future date and time, enter test customer information,
and book. Test with fictional contact details; no SMS is sent unless you explicitly configure
Twilio and opt in. You can also use Swagger:

1. `GET /appointments/slots?date=2030-01-03`
2. `POST /appointments/book` with a returned `slot_time`, customer name, and phone.
3. `GET /appointments` to confirm the booking.

The scheduler is disabled unless `REMINDER_CHANNELS` is explicitly set. SMS and automated voice
reminders require per-channel consent on the appointment.

## Provider setup for live calls

Configure these only after the local tests pass. The services report which credentials are
present at their `/health` endpoints; credentials being present does not prove a provider call
will succeed.

1. **Deepgram:** set `DEEPGRAM_API_KEY` for streaming telephone audio transcription.
2. **Groq:** set `GROQ_API_KEY`; `GROQ_MODEL` optionally selects an available chat model.
3. **Cartesia:** set `CARTESIA_API_KEY` and a valid `CARTESIA_VOICE_ID`.
4. **Twilio:** set Account SID, auth token, and phone number. Expose backend port 8000 and voice
   port 8001 using public HTTPS/WSS tunnel URLs. Set `PUBLIC_BACKEND_URL`,
   `VOICE_ENGINE_PUBLIC_URL` (public HTTPS origin, without `/ws/call`), and
   `VOICE_ENGINE_WS_URL` (public WSS URL ending `/ws/call`). Configure the Twilio phone's inbound
   voice webhook as `POST https://<backend-host>/telephony/incoming` and inbound messaging webhook
   as `POST https://<backend-host>/telephony/sms`. The SMS webhook processes STOP/HELP; START does
   not re-subscribe a person without a new explicit consent.
5. **Google Calendar (optional):** create a service account, enable Calendar API, share the target
   calendar with its service-account email, and set `GOOGLE_CALENDAR_CREDENTIALS_FILE`,
   `GOOGLE_CALENDAR_ID`, and `CLINIC_TIMEZONE`. Store the credential file outside version control.
6. **Reminders:** set `REMINDER_HOURS` and explicitly enable `REMINDER_CHANNELS=sms`, `voice`, or
   both only after the provider setup, consent workflow, and test numbers are verified.

Set `VOICE_ENGINE_API_TOKEN` to protect call-log uploads. Set `API_ACCESS_TOKEN` to protect
appointment operations and dashboard logs; enter it into the dashboard when prompted. Use
different long random values for these tokens. In `APP_ENV=production`, the app fails closed if
the expected API token is missing. Keep both services behind HTTPS/WSS, restrict CORS origins,
and do not use real patient information until your organization has reviewed privacy,
retention, access, and regulatory requirements. This prototype is not a certified medical
records system.

Appointment ownership for phone changes is currently matched against Twilio's caller ID. Caller
ID is not strong identity verification; add an OTP or equivalent verification before enabling
remote cancellation/rescheduling for real customers.

## How the main flow works

1. Twilio sends the inbound-call webhook to the backend; the backend returns TwiML connecting the
   call to the voice engine WebSocket.
2. The voice engine relays Twilio's 8 kHz μ-law audio to Deepgram and receives final transcripts.
   The caller's audio is never sent to the browser dashboard.
3. Groq can call backend tools to check live availability or create, reschedule, and cancel a
   caller-owned booking. The backend enforces slot rules, consent fields, and conflicts.
4. Cartesia produces 8 kHz μ-law speech which is returned to Twilio. The dashboard can read
   persisted call summaries and transcripts.

Read `backend-api/app/main.py` first to see application startup and route registration; then
`backend-api/app/routes/appointments.py` for booking rules; then
`voice-engine/pipeline/llm_runner.py` for the tools that connect the conversation to the API.

The advertised sub-800 ms latency and business outcomes are goals, not guarantees. Measure
end-to-end latency and booking/reminder outcomes with your real providers and network before
making performance claims.
