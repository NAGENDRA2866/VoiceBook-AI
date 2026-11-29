export default function TranscriptViewer({ transcript, onClose }) {
  if (!transcript) return null;

  return (
    <div className="transcript-panel" role="dialog" aria-modal="true" aria-label="Call transcript">
      <div className="transcript-header">
        <div>
          <div className="eyebrow">Voice call</div>
          <strong>Conversation transcript</strong>
        </div>
        <button type="button" onClick={onClose} className="transcript-close">
          Close
        </button>
      </div>
      <pre>{transcript}</pre>
    </div>
  );
}