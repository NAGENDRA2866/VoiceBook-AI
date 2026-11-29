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
  const [activeSection, setActiveSection] = useState("overview");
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
    setRescheduleTargets({});
  }, [date]);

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
    if (!slotTime || !slots.includes(slotTime)) {
      setNotice("Choose a date and available time before rescheduling.");
      return;
    }
    if (!window.confirm(
      `Reschedule ${appointment.customer_name}'s appointment to ${slotTime.replace("T", " ")}?`,
    )) return;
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
  const activeView = {
    overview: { eyebrow: "Daily operations", title: "Reception overview" },
    appointments: { eyebrow: "Scheduling", title: "Appointments" },
    "call-logs": { eyebrow: "Voice activity", title: "Call logs" },
  }[activeSection];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">VB</div>
          <div className="brand-copy">
            <div className="brand-name">VoiceBook</div>
            <div className="brand-subtitle">Reception console</div>
          </div>
        </div>
        <nav className="nav-list" aria-label="Main navigation">
          {[
            ["overview", "Overview"],
            ["appointments", "Appointments"],
            ["call-logs", "Call logs"],
          ].map(([section, label]) => (
            <button
              type="button"
              key={section}
              className={`nav-item${activeSection === section ? " active" : ""}`}
              aria-current={activeSection === section ? "page" : undefined}
              onClick={() => setActiveSection(section)}
            >
              <span className="nav-dot" />
              <span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-status">
          <span className="status-dot" />
          {loading ? "Syncing dashboard" : "Systems operational"}
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar" id="overview">
          <div>
            <div className="eyebrow">{activeView.eyebrow}</div>
            <h1 className="page-title">{activeView.title}</h1>
          </div>
          <div className="topbar-actions">
            <span className="live-pill">Live updates</span>
          </div>
        </header>

        {authRequired && (
          <form
            className="auth-form"
            onSubmit={(event) => {
              event.preventDefault();
              setApiToken(tokenDraft.trim());
              setLoadError("");
              loadAll();
              loadSlots(date);
            }}
          >
            <input
              aria-label="API access token"
              autoComplete="current-password"
              placeholder="Backend API access token"
              type="password"
              value={tokenDraft}
              onChange={(event) => setTokenDraft(event.target.value)}
            />
            <button type="submit" className="primary-button">Connect</button>
          </form>
        )}
        {loadError && (
          <p className="error-banner" role="alert">
            {loadError}
          </p>
        )}
        {notice && (
          <p className="notice" role="status">{notice}</p>
        )}

        {activeSection === "overview" && (
          <>
            <section className="metrics-grid" aria-label="Project metrics">
              <MetricsCard title="Confirmed appointments" value={activeAppointments.length} subtitle="In the local database" />
              <MetricsCard title="Voice calls" value={logs.length} subtitle="Recorded conversations" />
              <MetricsCard
                title="Average turn latency"
                value={logs.length ? `${avgLatency} ms` : "—"}
                subtitle="Processed voice turns"
                highlight={avgLatency > 0 && avgLatency < 800}
              />
              <MetricsCard title="Calendar" value={calendar.mode} subtitle={calendar.provider || "Local schedule"} />
            </section>

            <section className="panel providers-panel" aria-label="Connected providers">
              <div className="panel-header">
                <h2 className="panel-title">Connected providers</h2>
                <span className="status-pill">Integration health</span>
              </div>
              <div className="panel-body provider-grid">
                {[
                  ["Google Calendar", integrations.calendar?.configured],
                  ["Twilio SMS", integrations.sms?.configured],
                  ["Twilio calls", integrations.telephony?.configured],
                  ["Deepgram", integrations.voice_engine?.deepgram],
                  ["Groq", integrations.voice_engine?.llm],
                  ["Cartesia", integrations.voice_engine?.tts],
                ].map(([name, configured]) => (
                  <div className={`provider${configured ? " connected" : ""}`} key={name}>
                    <span className="status-dot" />
                    <span className="provider-name">{name}</span>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}

        {activeSection === "appointments" && (
          <>
            <section className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Book an appointment</h2>
            <span className="status-pill">Tomorrow onward</span>
          </div>
          <div className="panel-body">
            <form onSubmit={onSubmit} className="booking-grid">
              <label className="field">
                Customer name
                <input
                  required
                  maxLength={200}
                  value={form.customer_name}
                  placeholder="Customer name"
                  onChange={(event) => setForm({ ...form, customer_name: event.target.value })}
                />
              </label>
              <label className="field">
                Phone number
                <input
                  required
                  type="tel"
                  maxLength={40}
                  value={form.customer_phone}
                  placeholder="+1 555 000 0000"
                  onChange={(event) => setForm({ ...form, customer_phone: event.target.value })}
                />
              </label>
              <label className="field">
                Service
                <input
                  required
                  maxLength={200}
                  value={form.service_type}
                  onChange={(event) => setForm({ ...form, service_type: event.target.value })}
                />
              </label>
              <label className="field">
                Appointment date
                <input
                  required
                  type="date"
                  min={tomorrow()}
                  value={date}
                  onChange={(event) => setDate(event.target.value)}
                />
              </label>
              <label className="field">
                Available time ({slots.length} available)
                <select
                  required
                  value={form.slot_time}
                  onChange={(event) => setForm({ ...form, slot_time: event.target.value })}
                >
                  <option value="">Select a time</option>
                  {slots.map((slot) => (
                    <option key={slot} value={slot}>
                      {new Date(slot).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}
                    </option>
                  ))}
                </select>
              </label>
              <div className="check-grid">
                <label className="check-field">
                  <input
                    type="checkbox"
                    checked={form.sms_consent}
                    onChange={(event) => setForm({ ...form, sms_consent: event.target.checked })}
                  />
                  SMS confirmations and reminders
                </label>
                <label className="check-field">
                  <input
                    type="checkbox"
                    checked={form.reminder_call_consent}
                    onChange={(event) => setForm({ ...form, reminder_call_consent: event.target.checked })}
                  />
                  Automated reminder calls
                </label>
              </div>
              <button type="submit" className="primary-button booking-submit" disabled={saving || !slots.length}>
                {saving ? "Booking…" : "Book appointment"}
              </button>
            </form>
            {!slots.length && <p className="notice" role="status">No open times for this date. Select another date.</p>}
          </div>
            </section>

            <section className="panel content-section" id="appointments">
          <div className="panel-header">
            <h2 className="panel-title">Appointments</h2>
            <label className="reschedule-date-control">
              Reschedule date
              <input
                className="reschedule-date"
                type="date"
                min={tomorrow()}
                value={date}
                onChange={(event) => setDate(event.target.value)}
              />
            </label>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  {["Customer", "Phone", "Service", "Date & time", "Status", "Actions"].map((item) => (
                    <th key={item}>{item}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {appointments.map((appointment) => (
                  <tr key={appointment.id}>
                    <td className="customer-cell">{appointment.customer_name}</td>
                    <td>{appointment.customer_phone}</td>
                    <td>{appointment.service_type}</td>
                    <td>{new Date(appointment.slot_time).toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}</td>
                    <td>
                      <span className={`status-pill ${appointment.status === "CONFIRMED" ? "confirmed" : "cancelled"}`}>
                        {appointment.status}
                      </span>
                    </td>
                    <td>
                      {appointment.status === "CONFIRMED" && (
                        <div className="action-row">
                          <select
                            aria-label={`Reschedule time for ${appointment.customer_name}`}
                            value={rescheduleTargets[appointment.id] || ""}
                            onChange={(event) => setRescheduleTargets({
                              ...rescheduleTargets,
                              [appointment.id]: event.target.value,
                            })}
                          >
                            <option value="">Select new time</option>
                            {slots.map((slot) => (
                              <option key={slot} value={slot}>
                                {new Date(slot).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}
                              </option>
                            ))}
                          </select>
                          <button
                            type="button"
                            className="secondary-button"
                            disabled={!rescheduleTargets[appointment.id] || !slots.includes(rescheduleTargets[appointment.id])}
                            onClick={() => onReschedule(appointment)}
                          >
                            Reschedule
                          </button>
                          <button type="button" className="danger-button" onClick={() => onCancel(appointment)}>Cancel</button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
                {!loading && appointments.length === 0 && (
                  <tr><td colSpan="6" className="empty-state">No appointments scheduled yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
            </section>
          </>
        )}

        {activeSection === "call-logs" && (
          <section className="panel content-section" id="call-logs">
          <div className="panel-header">
            <h2 className="panel-title">Recent call logs</h2>
            <span className="status-pill">{logs.length} calls</span>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  {["Caller", "Direction", "Average latency", "Outcome", "Transcript"].map((item) => (
                    <th key={item}>{item}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td className="customer-cell">{log.caller_phone}</td>
                    <td>{log.direction}</td>
                    <td>{log.avg_latency_ms} ms</td>
                    <td>{log.outcome}</td>
                    <td>
                      <button
                        type="button"
                        className="view-button"
                        onClick={() => setSelectedTranscript(log.transcript || "No transcript captured.")}
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))}
                {!loading && logs.length === 0 && (
                  <tr><td colSpan="5" className="empty-state">No calls recorded yet.</td></tr>
                )}
              </tbody>
            </table>
          </div>
          </section>
        )}

        <TranscriptViewer transcript={selectedTranscript} onClose={() => setSelectedTranscript(null)} />
      </main>
    </div>
  );
}
