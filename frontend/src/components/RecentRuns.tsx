// The user's runs from the last 12 hours: back to any of them, whatever state it was left in.
import { useEffect, useState } from "react";
import { ApiError, useApi } from "../api/client";
import { Link } from "../router";
import type { RunStatus, RunTokens } from "../run/types";
import { fmt } from "../scene/TokenMeter";

type RunSummary = {
  run_id: string;
  status: RunStatus;
  title: string | null;
  created_at: string;
  expires_at: string;
  tokens: RunTokens;
};

const STATUS: Record<RunStatus, { tag: string; action: string }> = {
  running: { tag: "WORKING", action: "Watch it" },
  awaiting_confirmation: { tag: "YOUR TURN", action: "Make your decisions" },
  done: { tag: "DONE", action: "Download the DOCX" },
  failed: { tag: "FAILED", action: "See what happened" },
};

function ago(iso: string): string {
  const min = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60_000));
  return min < 1 ? "just now" : min < 60 ? `${min} min ago` : `${Math.floor(min / 60)} h ${min % 60} min ago`;
}

function left(iso: string): string {
  const min = Math.max(0, Math.round((Date.parse(iso) - Date.now()) / 60_000));
  return min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${min % 60} min`;
}

export function RecentRuns() {
  const { getJson } = useApi();
  const [runs, setRuns] = useState<RunSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    getJson<RunSummary[]>("/runs")
      .then((r) => live && setRuns(r))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : "Couldn't load your runs."));
    return () => { live = false; };
  }, [getJson]);

  if (error) return <p className="hint hint--bad" role="alert">{error}</p>;
  if (!runs?.length) return null;  // nothing yet: the form is all there is

  return (
    <section className="recent" aria-label="Your runs">
      <div className="stage__caption">
        <span className="tag">YOUR RUNS</span>
        <span>Pick up where you left off. Each run is deleted 12 hours after it started.</span>
      </div>
      <ul className="recent__list">
        {runs.map((r) => (
          <li key={r.run_id}>
            <Link to={`/runs/${r.run_id}`} className="recent__card px-box">
              <span className="recent__top">
                <span className="recent__title">{r.title ?? "Reading the job post..."}</span>
                <span className={`status status--${r.status}`}>{STATUS[r.status].tag}</span>
              </span>
              <span className="recent__meta">
                Started {ago(r.created_at)} · deleted in {left(r.expires_at)} · {fmt(r.tokens.total)} tokens
              </span>
              <span className="recent__action">{STATUS[r.status].action} &rarr;</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
