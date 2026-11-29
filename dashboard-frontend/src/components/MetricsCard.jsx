export default function MetricsCard({ title, value, subtitle, highlight = false }) {
  return (
    <div className={`panel metric-card${highlight ? " highlighted" : ""}`}>
      <div className="metric-title">{title}</div>
      <div className="metric-value">
        {value}
      </div>
      {subtitle && <div className="metric-subtitle">{subtitle}</div>}
    </div>
  );
}