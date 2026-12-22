// Follows one real run: its current view, then its progress stream until the run stops.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, useApi } from "../api/client";
import { readEvents } from "../api/sse";
import { spentOn } from "./derive";
import type { Node, ProgressEvent, RunTokens, RunView } from "./types";

const RETRY_MS = [1000, 2000, 4000, 8000];

export type LiveRun = {
  view: RunView | null;
  events: ProgressEvent[];
  tokens: RunTokens | null;
  missing: boolean; // not found, or not this user's
  problem: string | null; // can't load or stay connected; still retrying
  decide: (decisions: Record<string, boolean>) => Promise<void>;
};

export function useLiveRun(id: string): LiveRun {
  const { request, getJson } = useApi();
  const [view, setView] = useState<RunView | null>(null);
  const [events, setEvents] = useState<ProgressEvent[]>([]);
  const [missing, setMissing] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [round, setRound] = useState(0);  // +1 after the decisions: follow the stream again
  const lastSeen = useRef<string | null>(null);

  useEffect(() => {
    lastSeen.current = null;
    setView(null); setEvents([]); setMissing(false); setProblem(null);
  }, [id]);

  useEffect(() => {
    const abort = new AbortController();
    let haveView = round > 0;  // after decisions, their response is the view

    const follow = async () => {
      for (let attempt = 0; !abort.signal.aborted; attempt++) {
        try {
          if (!haveView) { setView(await getJson<RunView>(`/runs/${id}`)); haveView = true; }
          const res = await request(`/runs/${id}/events`, {
            signal: abort.signal,
            headers: lastSeen.current ? { "Last-Event-ID": lastSeen.current } : {},  // only what we missed
          });
          setProblem(null);
          for await (const e of readEvents(res.body!)) {
            if (e.event === "progress") {
              const { node, message, data } = JSON.parse(e.data) as { node: Node; message: string; data: Record<string, unknown> };
              const seq = Number(e.id);
              lastSeen.current = e.id;
              setEvents((prev) => (prev.some((p) => p.seq === seq) ? prev : [...prev, { seq, node, message, data }]));
            } else if (e.event === "status") {
              setView(JSON.parse(e.data) as RunView);
              return;  // the run stopped: finished, failed, or waiting for decisions
            }
          }
          attempt = -1;  // the stream ended without a status (server restart): reconnect at once
        } catch (err) {
          if (abort.signal.aborted) return;
          if (err instanceof ApiError && err.status === 404) { setMissing(true); return; }
          setProblem(err instanceof ApiError ? err.message : "Lost the connection. Reconnecting...");
        }
        await new Promise((r) => setTimeout(r, RETRY_MS[Math.min(Math.max(attempt, 0), RETRY_MS.length - 1)]));
      }
    };
    follow();
    return () => abort.abort();
  }, [id, round, request, getJson]);

  const decide = useCallback(async (decisions: Record<string, boolean>) => {
    try {
      const res = await request(`/runs/${id}/decisions`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decisions }),
      });
      setView(await res.json() as RunView);
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 409)) throw e;  // answered already, e.g. in another tab
    }
    setRound((r) => r + 1);
  }, [id, request]);

  // while running, the steps' own counts are the freshest; the server's total wins once it stops
  const tokens = useMemo<RunTokens | null>(() => {
    if (!view) return null;
    if (view.status !== "running") return view.tokens;
    const t = { ...view.tokens, input: 0, output: 0, cost_usd: 0 };
    for (const e of events) {
      const s = spentOn(e);
      if (s) { t.input += s.input; t.output += s.output; t.cost_usd += s.cost_usd; }
    }
    const fromEvents = { ...t, total: t.input + t.output };
    return fromEvents.total >= view.tokens.total ? fromEvents : view.tokens;
  }, [view, events]);

  return { view, events, tokens, missing, problem, decide };
}
