import { useEffect, useRef, useState } from "react";
import { api, GenerateStatus } from "../api";

const STAGE_LABELS: Record<string, string> = {
  starting: "Starting",
  collecting: "Collecting",
  classifying: "Classifying",
  ranking: "Ranking",
  summarizing: "Summarizing",
  briefing: "Writing briefing",
  done: "Done",
  failed: "Failed",
};

export default function GenerateButton() {
  const [status, setStatus] = useState<GenerateStatus | null>(null);
  const timer = useRef<number | null>(null);

  const poll = () => {
    timer.current = window.setInterval(async () => {
      const s = await api.generateStatus();
      setStatus(s);
      if (!s.running) {
        if (timer.current) window.clearInterval(timer.current);
        timer.current = null;
        if (s.stage === "done") window.location.href = "/";
      }
    }, 1500);
  };

  // If a run is already in flight when the page loads, resume polling it
  useEffect(() => {
    api.generateStatus().then((s) => {
      if (s.running) {
        setStatus(s);
        poll();
      }
    });
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const start = async () => {
    const s = await api.generate();
    setStatus(s);
    if (s.running) poll();
  };

  const running = status?.running ?? false;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 10 }}>
      <button className="generate-btn" onClick={start} disabled={running}>
        {running ? "Printing…" : "Generate Edition"}
      </button>
      {running && status?.stage && (
        <span className="generate-progress">
          {STAGE_LABELS[status.stage] ?? status.stage}
          {status.detail ? ` — ${status.detail}` : ""}
        </span>
      )}
      {!running && status?.stage === "failed" && (
        <span className="generate-progress">Failed: {status.error}</span>
      )}
    </span>
  );
}
