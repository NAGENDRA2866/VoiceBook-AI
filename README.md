# VoiceBook AI

VoiceBook AI is a prototype appointment receptionist with a booking dashboard, a FastAPI
backend, and an optional real-time voice calling service. The dashboard and local booking API
can be run without external provider accounts. Live calls, SMS, and Google Calendar sync require
provider credentials and public HTTPS/WSS endpoints.

> **Prototype notice:** This project is not a certified medical-records system. Do not use real
> patient information until your organization has reviewed privacy, access, retention, consent,
> and regulatory requirements.

## Features

- View appointment bookings and call summaries in a React dashboard.
- Check availability, book, cancel, and reschedule appointments through the API.
- Optionally connect Google Calendar, Twilio, Deepgram, Groq, and Cartesia.
- Collect explicit SMS and voice reminder consent; reminders are disabled by default.
- Run backend and voice-engine unit tests locally without paid provider accounts.

## Project layout

```text
backend-api/          FastAPI application, database, integrations, and tests
dashboard-frontend/   React/Vite operator dashboard
voice-engine/         Twilio media-stream voice service and tests
.env.example          Environment-variable template (no real credentials)
```

## Requirements

- Windows PowerShell (commands below use PowerShell syntax)
- Python 3.10 or newer
- Node.js 20.19+ or 22.12+
- npm (included with Node.js)

SQLite is used by default, so no separate database server is needed for local development.

## Local setup

Run these commands from the repository root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend-api\requirements.txt -r voice-engine\requirements.txt
```

Create a local environment file from the template only if you do not already have one:

```powershell
if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
}
```

Edit `.env` only on your computer. Never commit `.env`, provider credentials, Google service
account JSON files, or real customer/patient data. The repository's `.gitignore` excludes `.env`,
the local SQLite database, virtual environments, and frontend build output.

Install the frontend dependencies:

```powershell
Push-Location dashboard-frontend
npm ci
Pop-Location
```

## Start the application

Open three PowerShell terminals at the repository root. Start one service in each terminal.

**Terminal 1 - backend API**

```powershell
Push-Location backend-api
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2 - voice engine**

```powershell
Push-Location voice-engine
..\.venv\Scripts\python.exe -m uvicorn main_agent:app --reload --port 8001
```

**Terminal 3 - dashboard**

```powershell
Push-Location dashboard-frontend
npm run dev
```

Open:

- Dashboard: <http://localhost:5173>
- Backend API documentation (Swagger): <http://127.0.0.1:8000/docs>
- Backend health: <http://127.0.0.1:8000/health>
- Voice-engine health: <http://127.0.0.1:8001/health>

Press `Ctrl+C` in each terminal to stop its service. The local database is created at
`backend-api\voicebook.db` by default.

If PowerShell prevents virtual-environment activation, skip activation and run the services
using the explicit `..\.venv\Scripts\python.exe` commands above.

## Environment configuration

The app loads values from `.env`. For local booking and dashboard development, provider keys
are optional. The defaults use SQLite, the local backend URL, and UTC for clinic time.

| Variable(s) | Purpose |
| --- | --- |
| `DATABASE_URL` | Database connection; defaults to `sqlite:///./voicebook.db`. |
| `CLINIC_NAME`, `CLINIC_TIMEZONE` | Name used by the voice agent and the clinic's IANA timezone, such as `America/New_York`. |
| `API_ACCESS_TOKEN` | Bearer token protecting appointment operations and protected API endpoints when set. Use a long, random value. |
| `VOICE_ENGINE_API_TOKEN` | Protects voice-engine call-log uploads. Use a different long, random value. |
| `CORS_ORIGINS` | Comma-separated dashboard origins allowed by the backend. |
| `BACKEND_API_URL` | Backend URL used by the voice engine; defaults to `http://127.0.0.1:8000`. |
| `DEEPGRAM_API_KEY` | Streaming speech-to-text for live calls. |
| `GROQ_API_KEY`, `GROQ_MODEL` | Conversation model credentials and optional model selection. |
| `CARTESIA_API_KEY`, `CARTESIA_VOICE_ID`, `CARTESIA_MODEL_ID` | Text-to-speech credentials and voice/model selection. |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER` | Twilio voice and messaging integration. |
| `PUBLIC_BACKEND_URL` | Public HTTPS URL of the backend for Twilio webhooks. |
| `VOICE_ENGINE_PUBLIC_URL`, `VOICE_ENGINE_WS_URL` | Public voice-engine HTTPS origin and WSS call URL. The WebSocket URL must end in `/ws/call`. |
| `GOOGLE_CALENDAR_CREDENTIALS_FILE`, `GOOGLE_CALENDAR_CREDENTIALS_JSON`, `GOOGLE_CALENDAR_ID` | Optional Google Calendar service-account credentials (a file path locally or JSON secret in Railway) and calendar ID. Keep credentials outside version control. |
| `REMINDER_HOURS`, `REMINDER_CHANNELS` | Reminder lead time and enabled channels (`sms`, `voice`, or both). Leave channels empty to keep the scheduler off. |
| `APP_ENV` | Set to `production` only after configuring required security tokens and HTTPS/WSS. |

Use the `.env.example` file as the complete variable template. Do not share token values or
provider keys in issues, screenshots, logs, or commits. In production, the backend requires
`API_ACCESS_TOKEN`; configure a strong value before exposing it. Restrict CORS to your real
dashboard origin, and do not expose development servers directly to the internet.

## Try local booking without provider accounts

1. Start the backend and dashboard as described above.
2. Open the dashboard and select a future date.
3. Choose an available slot and book using fictional test contact details.
4. Check the appointment in the dashboard or through the API docs.

The default appointment slots are 09:00, 10:00, 11:00, 13:00, 14:00, 15:00, 16:00, and 17:00
in `CLINIC_TIMEZONE` (12:00 is reserved for lunch). Booked appointments and Google Calendar busy
periods are excluded from the available-time list. Change the schedule in
`backend-api/app/routes/appointments.py` to match your business before use.
SMS confirmations are sent only when Twilio is configured and the customer has given SMS
consent. Reminder scheduling is disabled while `REMINDER_CHANNELS` is empty. Enable a channel
only after configuring its provider and collecting the customer's explicit consent.

Useful API routes:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Backend health check. |
| `GET` | `/integrations` | Integration readiness status. |
| `GET` | `/appointments/slots?date=YYYY-MM-DD` | Get available appointment times. |
| `POST` | `/appointments/book` | Create an appointment. |
| `GET` | `/appointments` | List appointments. |
| `POST` | `/appointments/{id}/cancel` | Cancel an appointment. |
| `POST` | `/appointments/{id}/reschedule` | Reschedule an appointment. |
| `GET` | `/calendar/status` | Check optional calendar configuration. |

See `/docs` for request and response schemas. When `API_ACCESS_TOKEN` is configured, send it as
an `Authorization: Bearer <token>` header to protected endpoints.

## Run tests and build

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

## Deploy on Railway (dashboard and booking API)

The repository includes Dockerfiles for the backend and dashboard. Deploy these two services
first; the real-time voice engine and live calls are a later deployment phase.

1. Push the repository to GitHub and create a Railway project from that repository.
2. Add a backend service using the repository with its **Root Directory** set to
   `/backend-api`. Railway will detect `backend-api/Dockerfile`.
3. Add a persistent volume to the backend service and set its mount path to `/data`. Configure
   these backend service variables in Railway (do not upload `.env`):

   ```text
   APP_ENV=production
   DATABASE_URL=sqlite:////data/voicebook.db
   API_ACCESS_TOKEN=<a strong, unique random secret>
   CLINIC_NAME=VoiceBook Clinic
   CLINIC_TIMEZONE=UTC
   ```

   Keep the backend to one replica when using SQLite. Set the health check path to `/health`.
   Generate a backend public domain and verify that `https://<backend-domain>/health` responds
   before continuing. Save the API token securely; the dashboard asks for it when you use
   protected API features.
4. Add a dashboard service from the same GitHub repository with **Root Directory** set to
   `/dashboard-frontend`. Railway will detect `dashboard-frontend/Dockerfile`. Add the
   `VITE_API_BASE_URL` variable with the backend's public HTTPS origin, for example
   `https://<backend-domain>` (no trailing path). This variable is required at build time.
   Generate a public domain for the dashboard and redeploy if you change the API URL.
5. Update the backend's `CORS_ORIGINS` variable to the exact dashboard origin,
   `https://<dashboard-domain>` (no trailing slash), then redeploy the backend.
6. Open the dashboard domain, enter the `API_ACCESS_TOKEN` when prompted, and test a booking
   using fictional customer details. Confirm the record remains after restarting the backend;
   this checks that the `/data` volume is mounted correctly.

Railway injects its `PORT` variable at runtime; the Dockerfiles bind to it. The frontend Dockerfile
also requires `VITE_API_BASE_URL` during its build. See Railway's documentation for
[Dockerfiles](https://docs.railway.com/builds/dockerfiles) and
[persistent volumes](https://docs.railway.com/volumes).

Do not set `REMINDER_CHANNELS` until the relevant provider is configured and each customer has
given the appropriate consent. Keep production secrets in Railway's service variables, not in
GitHub or `.env.example`. The Railway deployment described here does not enable phone calls;
live calls require deploying the voice engine as a third service and configuring its public
WSS URL, provider credentials, Twilio webhooks, and a separate `VOICE_ENGINE_API_TOKEN`.

## Configure live calls and integrations

These steps are optional. Provider accounts, usage charges, and public HTTPS/WSS endpoints may
be required.

1. Set `DEEPGRAM_API_KEY`, `GROQ_API_KEY`, `CARTESIA_API_KEY`, and `CARTESIA_VOICE_ID` for
   transcription, conversation, and speech generation.
2. Set the Twilio account SID, auth token, and phone number. Configure a public HTTPS tunnel or
   deployment for the backend and a public WSS endpoint for the voice engine.
3. Set `PUBLIC_BACKEND_URL`, `VOICE_ENGINE_PUBLIC_URL`, and `VOICE_ENGINE_WS_URL`. Configure the
   Twilio inbound voice webhook as `POST https://<backend-host>/telephony/incoming` and the
   messaging webhook as `POST https://<backend-host>/telephony/sms`.
4. Set distinct, strong values for `API_ACCESS_TOKEN` and `VOICE_ENGINE_API_TOKEN`. Set
   `APP_ENV=production` only after HTTPS/WSS, tokens, CORS, and provider settings are ready.
5. To use Google Calendar, enable its API, create a service account, and share the target
   calendar with its email address as an editor. Set `GOOGLE_CALENDAR_ID` to the target calendar
   ID and add the service-account JSON as the Railway `GOOGLE_CALENDAR_CREDENTIALS_JSON` secret.
   Locally, you can instead set `GOOGLE_CALENDAR_CREDENTIALS_FILE` to a credentials file kept
   outside the repository. Set `CLINIC_TIMEZONE` to the clinic's IANA timezone.
6. Test with provider-approved test numbers and explicit consent before enabling reminders.
   The scheduler runs inside the backend process; run only one backend worker when reminders
   are enabled.

The health endpoints report configured providers; that does not guarantee provider connectivity
or a successful call. Validate the complete flow with your provider accounts before relying on
it.

## Safety and limitations

- Use fictional data while developing and testing. Do not commit credentials, databases, call
  transcripts, or customer data.
- SMS and automated voice reminders require explicit consent for the corresponding channel.
- Appointment changes initiated by phone currently identify ownership using caller ID. Caller
  ID is not strong identity verification; add OTP or equivalent verification before using these
  operations with real customers.
- Configure production TLS, access controls, retention, monitoring, and applicable privacy and
  regulatory safeguards before deployment.
- This project does not include a license file. Add an appropriate license before inviting
  others to reuse or distribute the code.
