import { Show, SignInButton } from "@clerk/react";
import { useState, type ReactNode } from "react";
import { ApiError, useApi } from "../api/client";
import { Link, navigate } from "../router";
import { useDemoRun } from "../run/demo";
import { useLiveRun } from "../run/useLiveRun";
import { deriveScene, narrate } from "../run/derive";
import type { ProgressEvent, RunReport, RunStatus, RunTokens } from "../run/types";
import { DialogBox } from "../scene/DialogBox";
import { TokenMeter, fmt } from "../scene/TokenMeter";
import { Workshop } from "../scene/Workshop";
import { Report } from "./Report";
import { Review } from "./Review";

const STATUS: Record<RunStatus, string> = {
  running: "WORKING",
  awaiting_confirmation: "YOUR TURN",
  done: "DONE",
  failed: "FAILED",
};

export function RunPage({ id }: { id: string }) {
  if (id === "demo") return <DemoRun />;
  return (
    <Show when="signed-in" fallback={<SignInToSee />}>
      <LiveRun id={id} />
    </Show>
  );
}

function SignInToSee() {
  return (
    <section className="card gate">
      <h1 className="card__title">Sign in to see this run</h1>
      <p>Runs are private: only the account that started one can open it.</p>
      <SignInButton mode="modal"><button className="btn">Sign in</button></SignInButton>
    </section>
  );
}

function LiveRun({ id }: { id: string }) {
  const { view, events, tokens, missing, problem, decide } = useLiveRun(id);

  if (missing) {
    return (
      <section className="card gate">
        <h1 className="card__title">Run not found</h1>
        <p>It may have been deleted: runs are removed after 12 hours. <Link to="/new">Start a new one</Link>.</p>
      </section>
    );
  }
  if (!view || !tokens) {
    return problem
      ? <p className="error" role="alert">{problem}</p>
      : <p className="hint">Loading your run...</p>;
  }

  const { status, pending, draft, report, error } = view;
  const scene = deriveScene(events, status);
  const lines = narrate(events, status, error, pending?.length ?? 0);
  const title = events.find((e) => e.node === "job_analyst")?.data.title;

  return (
    <>
      <div className="run-head">
        <h1 className="page-title">{typeof title === "string" ? title : "Your run"}</h1>
        <span className={`status status--${status}`}>{STATUS[status]}</span>
      </div>
      {problem && <p className="error" role="alert">{problem}</p>}
      <TokenMeter tokens={tokens} working={status === "running"} />
      <Workshop scene={scene} events={events} />
      <DialogBox lines={lines} />

      {status === "awaiting_confirmation" && pending && draft && (
        <Review key={view.run_id} draft={draft} pending={pending} onSubmit={decide} />
      )}

      {status === "done" && <Result id={id} events={events} tokens={tokens} report={report} title={typeof title === "string" ? title : null} />}
      {status === "done" && report && <Report report={report} />}
      {status === "failed" && (
        <section className="card result">
          <h2 className="card__title">This run failed</h2>
          <p>The reason is in the dialog box above. It still counts as one of today's runs.</p>
          <div className="result__actions"><Link to="/new" className="btn">Start a new run</Link></div>
          <div className="result__foot"><span>Deleted automatically 12 hours after the run started.</span><DeleteRun id={id} /></div>
        </section>
      )}
    </>
  );
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

type CardProps = {
  events: ProgressEvent[]; tokens: RunTokens; report: RunReport | null; title: string | null;
  actions: ReactNode; footer: ReactNode;
};

function ResultCard({ events, tokens, report, title, actions, footer }: CardProps) {
  const count = (node: string, key: string) => Number(events.find((e) => e.node === node)?.data[key] ?? 0);
  const passed = count("finalize", "accepted"), approved = count("confirm", "approved"), kept = count("confirm", "rejected");
  const applied = passed + approved;
  const how = passed && approved ? ` (${passed} passed Critic, ${approved} you approved)`
    : approved ? " (you approved them)" : passed ? " (all passed Critic)" : "";
  const score = report && (report.score_after === null || report.score_after === report.score_before
    ? `${report.score_after ?? report.score_before}/100`
    : `${report.score_before} → ${report.score_after}/100`);
  const stats: [string, string][] = [
    ...(score ? [["SCORE", `${score} (details in the report below)`] as [string, string]] : []),
    ["APPLIED", applied ? `${plural(applied, "rewrite")}${how}` : "None: your bullets already fit"],
    ...(approved + kept > 0 ? [["KEPT", `${plural(kept, "bullet")} as you wrote ${kept === 1 ? "it" : "them"}`] as [string, string]] : []),
    ["TUNED", `Bullets and sections reordered${title ? ` for ${title}` : ""}`],
    ["SPENT", `${fmt(tokens.total)} tokens, about $${tokens.cost_usd.toFixed(2)}`],
  ];
  return (
    <section className="card result">
      <h2 className="card__title">Your resume is ready</h2>
      <dl className="result__stats">
        {stats.map(([k, v]) => <div key={k} className="result__stat"><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
      <div className="result__actions">{actions}</div>
      <div className="result__foot">{footer}</div>
    </section>
  );
}

type ResultProps = { id: string; events: ProgressEvent[]; tokens: RunTokens; report: RunReport | null; title: string | null };

function Result({ id, events, tokens, report, title }: ResultProps) {
  const { request } = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // a plain link can't send the token, so fetch the file and hand it to the browser as a download
  const download = async () => {
    setBusy(true);
    setError(null);
    try {
      const blob = await (await request(`/runs/${id}/resume.docx`)).blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = title ? `resume-${title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}.docx` : "resume.docx";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't download the file. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <ResultCard events={events} tokens={tokens} report={report} title={title}
      actions={<>
        <button className="btn" onClick={download} disabled={busy}>{busy ? "Preparing..." : "Download DOCX"}</button>
        <Link to="/new" className="btn btn--ghost">Start another run</Link>
        {error && <p className="error result__error" role="alert">{error}</p>}
      </>}
      footer={<>
        <span>Deleted automatically 12 hours after the run started.</span>
        <DeleteRun id={id} />
      </>} />
  );
}

function DeleteRun({ id }: { id: string }) {
  const { request } = useApi();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const remove = async () => {
    setBusy(true);
    setError(null);
    try {
      await request(`/runs/${id}`, { method: "DELETE" });
      navigate("/new");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Couldn't delete the run. Please try again.");
      setBusy(false);
    }
  };

  if (!asking) {
    return <button className="link-button" onClick={() => setAsking(true)}>Delete this run now</button>;
  }
  return (
    <span className="result__confirm" role="group" aria-label="Confirm delete">
      <span>Delete it for good?</span>
      <button className="link-button result__yes" onClick={remove} disabled={busy}>{busy ? "Deleting..." : "Yes, delete"}</button>
      <button className="link-button" onClick={() => setAsking(false)} disabled={busy}>Cancel</button>
      {error && <span className="error" role="alert">{error}</span>}
    </span>
  );
}

function DemoRun() {
  // ?auto: the sample makes its own decisions (previews, screenshots)
  const { snapshot, decide, restart } = useDemoRun({ autoDecide: new URLSearchParams(location.search).has("auto") });
  const [notice, setNotice] = useState(false);
  const { status, events, pending, draft, tokens, report, error } = snapshot;
  const scene = deriveScene(events, status);
  const lines = narrate(events, status, error, pending?.length ?? 0);

  return (
    <>
      <div className="run-head">
        <h1 className="page-title">Sample run</h1>
        <span className={`status status--${status}`}>{STATUS[status]}</span>
      </div>
      <TokenMeter tokens={tokens} working={status === "running"} />
      <Workshop scene={scene} events={events} />
      <DialogBox lines={lines} />

      {status === "awaiting_confirmation" && draft && pending && (
        <Review draft={draft} pending={pending} onSubmit={decide} />
      )}

      {status === "done" && (
        <ResultCard events={events} tokens={tokens} report={report} title="Data Analyst"
          actions={<>
            <button className="btn" onClick={() => setNotice(true)}>Download DOCX</button>
            <button className="btn btn--ghost" onClick={restart}>Replay the sample</button>
          </>}
          footer={<span>{notice ? "This is the sample run, so there's no file. Sign in to optimize your own resume."
            : "A sample run: no sign-in, no API calls."}</span>} />
      )}
      {status === "done" && report && <Report report={report} />}
    </>
  );
}
