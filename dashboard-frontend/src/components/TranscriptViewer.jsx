export default function TranscriptViewer({ transcript, onClose }) {
  if (!transcript) return null;

  return (
    <div style={{ marginTop: "1.5rem", padding: "1.25rem", background: "#18181b", color: "#f4f4f5", borderRadius: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
        <strong>Call Conversation Transcript</strong>
        <button onClick={onClose} style={{ background: "#3f3f46", color: "#fff", border: "none", padding: "4px 10px", borderRadius: 6, cursor: "pointer" }}>
          Close
        </button>
      </div>
      <pre style={{ margin: 0, whiteSpace: "pre-wrap", fontFamily: "monospace", fontSize: 13 }}>{transcript}</pre>
    </div>
  );
}