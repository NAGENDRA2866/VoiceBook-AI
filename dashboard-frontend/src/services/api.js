const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

function getApiToken() {
  return sessionStorage.getItem("voicebook_api_token");
}

export function setApiToken(token) {
  if (token) {
    sessionStorage.setItem("voicebook_api_token", token);
  } else {
    sessionStorage.removeItem("voicebook_api_token");
  }
}

async function getJson(path) {
  const token = getApiToken();
  const headers = token ? { Authorization: `Bearer ${token}` } : {};
  const res = await fetch(`${API_BASE}${path}`, { headers });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const error = new Error(body.detail || `API request failed (${res.status}) for ${path}`);
    error.status = res.status;
    throw error;
  }
  return res.json();
}

async function postJson(path, payload) {
  const token = getApiToken();
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers,
    body: JSON.stringify(payload),
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const error = new Error(body.detail || `API request failed (${res.status}) for ${path}`);
    error.status = res.status;
    throw error;
  }
  return body;
}

export function fetchAppointments() {
  return getJson("/appointments");
}

export function fetchCallLogs() {
  return getJson("/telephony/logs");
}

export function fetchCalendarStatus() {
  return getJson("/calendar/status");
}

export function fetchIntegrations() {
  return getJson("/integrations");
}

export function fetchSlots(date) {
  return getJson(`/appointments/slots?date=${encodeURIComponent(date)}`);
}

export function bookAppointment(appointment) {
  return postJson("/appointments/book", appointment);
}

export function cancelAppointment(id) {
  return postJson(`/appointments/${id}/cancel`, {});
}

export function rescheduleAppointment(id, slotTime) {
  return postJson(`/appointments/${id}/reschedule`, { slot_time: slotTime });
}