import { useCallback, useEffect, useState } from "react";
import {
  bookAppointment,
  cancelAppointment,
  fetchAppointments,
  fetchCalendarStatus,
  fetchCallLogs,
  fetchIntegrations,
  fetchSlots,
  rescheduleAppointment,
  setApiToken,
} from "../services/api";
import MetricsCard from "../components/MetricsCard";
import TranscriptViewer from "../components/TranscriptViewer";

function tomorrow() {
  const date = new Date();
  date.setDate(date.getDate() + 1);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

const pageStyle = {
  maxWidth: 1180,
  margin: "0 auto",
  padding: "2rem",
  fontFamily: "system-ui, sans-serif",
  color: "#18181b",
};
const inputStyle = {
  padding: "10px 12px",
  border: "1px solid #d4d4d8",
  borderRadius: 6,
  minHeight: 40,
};
const buttonStyle = {
  padding: "10px 14px",
  border: 0,
  borderRadius: 6,
  background: "#0f766e",
  color: "#fff",
  fontWeight: 600,
  cursor: "pointer",
};
const tableStyle = {
  width: "100%",
  borderCollapse: "collapse",
  background: "#fff",
  marginBottom: "2rem",
};

export default function Dashboard() {
  const [appointments, setAppointments] = useState([]);
  const [logs, setLogs] = useState([]);
  const [calendar, setCalendar] = useState({ mode: "LOADING" });
  const [integrations, setIntegrations] = useState({});
  const [selectedTranscript, setSelectedTranscript] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [authRequired, setAuthRequired] = useState(false);
  const [tokenDraft, setTokenDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [date, setDate] = useState(tomorrow);
  const [slots, setSlots] = useState([]);
  const [rescheduleTargets, setRescheduleTargets] = useState({});
  const [form, setForm] = useState({
    customer_name: "",
    customer_phone: "",
    service_type: "General Consultation",
    slot_time: "",
    sms_consent: false,
    reminder_call_consent: false,
  });

  const loadAll = useCallback(async () => {
    try {
      const [nextAppointments, nextLogs, nextCalendar, nextIntegrations] = await Promise.all([
        fetchAppointments(),
        fetchCallLogs(),
        fetchCalendarStatus(),
        fetchIntegrations(),
      ]);
      setAppointments(nextAppointments);
      setLogs(nextLogs);
      setCalendar(nextCalendar);
      setIntegrations(nextIntegrations);
      setLoadError("");
      setAuthRequired(false);
    } catch (error) {
      setLoadError(error.message || "Could not connect to the backend API.");
      setAuthRequired(error.status === 401);
    } finally {
      setLoading(false);
    }
  }, []);

  const loadSlots = useCallback(async (selectedDate) => {
    if (!selectedDate) {
      setSlots([]);
      return;
    }
    try {
      const response = await fetchSlots(selectedDate);
      setSlots(response.available_slots);
    } catch (error) {
      setSlots([]);
      setLoadError(error.message || "Could not load appointment availability.");
      setAuthRequired(error.status === 401);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const timer = setInterval(loadAll, 10000);
    return () => clearInterval(timer);
  }, [loadAll]);

  useEffect(() => {
    loadSlots(date);
  }, [date, loadSlots]);

  useEffect(() => {
    if (form.slot_time && !slots.includes(form.slot_time)) {
      setForm((current) => ({ ...current, slot_time: "" }));
    }
  }, [form.slot_time, slots]);

  const onSubmit = async (event) => {
    event.preventDefault();
    setSaving(true);
    setNotice("");
    try {
      const result = await bookAppointment(form);
      setNotice(
        `Appointment booked. SMS: ${result.integrations.sms}; calendar: ${result.integrations.calendar}.` +
          (result.integration_errors.length ? ` ${result.integration_errors.join(" ")}` : ""),
      );
      setForm((current) => ({
        ...current,
        customer_name: "",
        customer_phone: "",
        slot_time: "",
        sms_consent: false,
        reminder_call_consent: false,
      }));
      await Promise.all([loadAll(), loadSlots(date)]);
    } catch (error) {
      setNotice(error.message || "Booking failed.");
    } finally {
      setSaving(false);
    }
  };

  const onCancel = async (appointment) => {
    if (!window.confirm(`Cancel ${appointment.customer_name}'s appointment?`)) return;
    setNotice("");
    try {
      const result = await cancelAppointment(appointment.id);
      setNotice(`Appointment cancelled. Calendar: ${result.integrations.calendar}; SMS: ${result.integrations.sms}.`);
      await Promise.all([loadAll(), loadSlots(date)]);
    } catch (error) {
      setNotice(error.message || "Cancellation failed.");
    }
  };

  const onReschedule = async (appointment) => {
    const slotTime = rescheduleTargets[appointment.id];
    if (!slotTime) {
      setNotice("Choose a date and available time before rescheduling.");
      return;
    }
    setNotice("");
    try {
      const result = await rescheduleAppointment(appointment.id, slotTime);
      setNotice(`Appointment rescheduled. Calendar: ${result.integrations.calendar}; SMS: ${result.integrations.sms}.`);
      setRescheduleTargets((current) => ({ ...current, [appointment.id]: "" }));
      await Promise.all([loadAll(), loadSlots(date)]);
    } catch (error) {
      setNotice(error.message || "Rescheduling failed.");
    }
  };

  const avgLatency = logs.length
    ? Math.round(logs.reduce((sum, log) => sum + (log.avg_latency_ms || 0), 0) / logs.length)
    : 0;
  const activeAppointments = appointments.filter((appointment) => appointment.status === "CONFIRMED");

  return (
    <main style={pageStyle}>
      <header style={{ marginBottom: "1.5rem" }}>
        <h1 style={{ margin: 0 }}>VoiceBook AI — Reception Console</h1>
        <p style={{ color: "#52525b", marginTop: 6 }}>
          Appointment operations, call transcripts, and integration status
        </p>
      </header>

      {authRequired && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            setApiToken(tokenDraft.trim());
            setLoadError("");
            loadAll();
          }}
          style={{ display: "flex", gap: 8, marginBottom: 16 }}
        >
          <input
            aria-label="API access token"
            autoComplete="current-password"
            placeholder="Backend API access token"
            type="password"
            value={tokenDraft}
            onChange={(event) => setTokenDraft(event.target.value)}
            style={{ ...inputStyle, minWidth: 280 }}
          />
          <button type="submit" style={buttonStyle}>Connect</button>
        </form>
      )}
      {loadError && (
        <p role="alert" style={{ padding: 12, background: "#fef2f2", color: "#b91c1c", borderRadius: 8 }}>
          {loadError} Start the backend with <code>uvicorn app.main:app --reload</code> from <code>backend-api</code>.
        </p>
      )}
      {notice && (
        <p role="status" style={{ padding: 12, background: "#f0fdfa", color: "#115e59", borderRadius: 8 }}>
          {notice}
        </p>
      )}

      <section aria-label="Project metrics" style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 28 }}>
        <MetricsCard title="Confirmed Appointments" value={activeAppointments.length} subtitle="Local database" />
        <MetricsCard title="Voice Calls" value={logs.length} subtitle="Call logs" />
        <MetricsCard
          title="Average Turn Latency"
          value={logs.length ? `${avgLatency} ms` : "—"}
          subtitle="Measured from processed turns"
          highlight={avgLatency > 0 && avgLatency < 800}
        />
        <MetricsCard title="Calendar" value={calendar.mode} subtitle={calendar.provider} />
      </section>

      <section style={{ marginBottom: 28 }}>
        <h2>Connected Providers</h2>
        <p style={{ color: "#52525b" }}>
          Google Calendar: {integrations.calendar?.configured ? "configured" : "local database only"} ·
          {" "}Twilio SMS: {integrations.sms?.configured ? "configured" : "not configured"} ·
          {" "}Twilio calls: {integrations.telephony?.configured ? "configured" : "not configured"} ·
          {" "}Deepgram: {integrations.voice_engine?.deepgram ? "configured" : "not configured"} ·
          {" "}Groq: {integrations.voice_engine?.llm ? "configured" : "not configured"} ·
          {" "}Cartesia: {integrations.voice_engine?.tts ? "configured" : "not configured"}
        </p>
      </section>

      <section style={{ padding: 20, background: "#fff", border: "1px solid #e4e4e7", borderRadius: 10, marginBottom: 28 }}>
        <h2 style={{ marginTop: 0 }}>Book an appointment</h2>
        <form onSubmit={onSubmit} style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))", gap: 12 }}>
          <label>
            Customer name
            <input
              required
              maxLength={200}
              value={form.customer_name}
              onChange={(event) => setForm({ ...form, customer_name: event.target.value })}
              style={{ ...inputStyle, display: "block", width: "100%", boxSizing: "border-box" }}
            />
          </label>
          <label>
            Phone number
            <input
              required
              type="tel"
              maxLength={40}
              value={form.customer_phone}
              onChange={(event) => setForm({ ...form, customer_phone: event.target.value })}
              style={{ ...inputStyle, display: "block", width: "100%", boxSizing: "border-box" }}
            />
          </label>
          <label>
            Service
            <input
              required
              maxLength={200}
              value={form.service_type}
              onChange={(event) => setForm({ ...form, service_type: event.target.value })}
              style={{ ...inputStyle, display: "block", width: "100%", boxSizing: "border-box" }}
            />
          </label>
          <label>
            Appointment date
            <input
              required
              type="date"
              min={tomorrow()}
              value={date}
              onChange={(event) => setDate(event.target.value)}
              style={{ ...inputStyle, display: "block", width: "100%", boxSizing: "border-box" }}
            />
          </label>
          <label>
            Available time
            <select
              required
              value={form.slot_time}
              onChange={(event) => setForm({ ...form, slot_time: event.target.value })}
              style={{ ...inputStyle, display: "block", width: "100%", boxSizing: "border-box" }}
            >
              <option value="">Select a time</option>
              {slots.map((slot) => (
                <option key={slot} value={slot}>{new Date(slot).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}</option>
              ))}
            </select>
          </label>
          <label style={{ alignSelf: "end", padding: "10px 0" }}>
            <input
              type="checkbox"
              checked={form.sms_consent}
              onChange={(event) => setForm({ ...form, sms_consent: event.target.checked })}
            />{" "}
            Caller agreed to SMS confirmations and reminders
          </label>
          <label style={{ alignSelf: "end", padding: "10px 0" }}>
            <input
              type="checkbox"
              checked={form.reminder_call_consent}
              onChange={(event) => setForm({ ...form, reminder_call_consent: event.target.checked })}
            />{" "}
            Caller agreed to automated reminder calls
          </label>
          <button type="submit" disabled={saving || !slots.length} style={{ ...buttonStyle, alignSelf: "end" }}>
            {saving ? "Booking…" : "Book appointment"}
          </button>
        </form>
        {!slots.length && <p role="status">No open times for this date. Select another date.</p>}
      </section>

      <section style={{ marginBottom: 32 }}>
        <h2>Appointments</h2>
        <p>
          Reschedule target date:{" "}
          <input
            type="date"
            min={tomorrow()}
            value={date}
            onChange={(event) => setDate(event.target.value)}
            style={inputStyle}
          />
        </p>
        <div style={{ overflowX: "auto" }}>
          <table style={tableStyle}>
            <thead>
              <tr style={{ background: "#f4f4f5", textAlign: "left" }}>
                {["Customer", "Phone", "Service", "Date & time", "Status", "Actions"].map((item) => (
                  <th key={item} style={{ padding: 12 }}>{item}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {appointments.map((appointment) => (
                <tr key={appointment.id} style={{ borderBottom: "1px solid #e4e4e7" }}>
                  <td style={{ padding: 12, fontWeight: 600 }}>{appointment.customer_name}</td>
                  <td style={{ padding: 12 }}>{appointment.customer_phone}</td>
                  <td style={{ padding: 12 }}>{appointment.service_type}</td>
                  <td style={{ padding: 12 }}>{new Date(appointment.slot_time).toLocaleString()}</td>
                  <td style={{ padding: 12 }}>{appointment.status}</td>
                  <td style={{ padding: 12, whiteSpace: "nowrap" }}>
                    {appointment.status === "CONFIRMED" && (
                      <>
                        <select
                          aria-label={`New time for ${appointment.customer_name}`}
                          value={rescheduleTargets[appointment.id] || ""}
                          onChange={(event) => setRescheduleTargets({
                            ...rescheduleTargets,
                            [appointment.id]: event.target.value,
                          })}
                          style={{ ...inputStyle, marginRight: 6 }}
                        >
                          <option value="">New time</option>
                          {slots.map((slot) => (
                            <option key={slot} value={slot}>
                              {new Date(slot).toLocaleString()}
                            </option>
                          ))}
                        </select>
                        <button type="button" onClick={() => onReschedule(appointment)} style={buttonStyle}>
                          Move
                        </button>{" "}
                        <button
                          type="button"
                          onClick={() => onCancel(appointment)}
                          style={{ ...buttonStyle, background: "#b91c1c" }}
                        >
                          Cancel
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
              {!loading && appointments.length === 0 && (
                <tr><td colSpan="6" style={{ padding: 16 }}>No appointments yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <h2>Call logs</h2>
        <div style={{ overflowX: "auto" }}>
          <table style={tableStyle}>
            <thead>
              <tr style={{ background: "#f4f4f5", textAlign: "left" }}>
                {["Caller", "Direction", "Average latency", "Outcome", "Transcript"].map((item) => (
                  <th key={item} style={{ padding: 12 }}>{item}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {logs.map((log) => (
                <tr key={log.id} style={{ borderBottom: "1px solid #e4e4e7" }}>
                  <td style={{ padding: 12 }}>{log.caller_phone}</td>
                  <td style={{ padding: 12 }}>{log.direction}</td>
                  <td style={{ padding: 12 }}>{log.avg_latency_ms} ms</td>
                  <td style={{ padding: 12 }}>{log.outcome}</td>
                  <td style={{ padding: 12 }}>
                    <button
                      type="button"
                      onClick={() => setSelectedTranscript(log.transcript || "No transcript captured.")}
                    >
                      View
                    </button>
                  </td>
                </tr>
              ))}
              {!loading && logs.length === 0 && (
                <tr><td colSpan="5" style={{ padding: 16 }}>No calls recorded yet.</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      <TranscriptViewer transcript={selectedTranscript} onClose={() => setSelectedTranscript(null)} />
    </main>
  );
}
