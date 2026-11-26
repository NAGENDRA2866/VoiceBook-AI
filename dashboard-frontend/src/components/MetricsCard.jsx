export default function MetricsCard({ title, value, subtitle, highlight = false }) {
  return (
    <div
      style={{
        padding: "16px 20px",
        borderRadius: 10,
        background: highlight ? "#ecfdf5" : "#ffffff",
        border: "1px solid #e4e4e7",
        minWidth: 180,
      }}
    >
      <div style={{ fontSize: 12, color: "#71717a", fontWeight: 600 }}>{title}</div>
      <div style={{ fontSize: 24, fontWeight: 700, color: highlight ? "#065f46" : "#18181b", marginTop: 4 }}>
        {value}
      </div>
      {subtitle && <div style={{ fontSize: 12, color: "#52525b", marginTop: 2 }}>{subtitle}</div>}
    </div>
  );
}