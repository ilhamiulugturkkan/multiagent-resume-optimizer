import { Show, SignInButton } from "@clerk/react";
import { useState } from "react";
import { ApiError, useApi } from "../api/client";
import { Link, navigate } from "../router";
import { useDemoRun } from "../run/demo";
import { useLiveRun } from "../run/useLiveRun";
import { deriveScene, narrate } from "../run/derive";
import type { ProgressEvent, RunStatus, RunTokens } from "../run/types";
import { DialogBox } from "../scene/DialogBox";
import { TokenMeter, fmt } from "../scene/TokenMeter";
import { Workshop } from "../scene/Workshop";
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

  const { status, pending, draft, error } = view;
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

      {status === "done" && <Result id={id} events={events} tokens={tokens} title={typeof title === "string" ? title : null} />}
      {status === "failed" && (
        <section className="card result">
          <h2 className="card__title">This run failed</h2>
          <p>The reason is in the dialog box above. It still counts as one of today's runs. <Link to="/new">Start a new run</Link>.</p>
          <DeleteRun id={id} />
        </section>
      )}
    </>
  );
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

function Result({ id, events, tokens, title }: { id: string; events: ProgressEvent[]; tokens: RunTokens; title: string | null }) {
  const { request } = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const count = (node: string, key: string) => Number(events.find((e) => e.node === node)?.data[key] ?? 0);
  const passed = count("finalize", "accepted"), approved = count("confirm", "approved"), kept = count("confirm", "rejected");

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
    <section className="card result">
      <h2 className="card__title">Your resume is ready</h2>
      <ul className="result__list">
        <li>{passed ? `${plural(passed, "rewrite")} passed Critic and ${passed === 1 ? "was" : "were"} applied.` : "No rewrite passed Critic on its own."}</li>
        {approved + kept > 0 && <li>You approved {approved}; {plural(kept, "bullet")} kept as you wrote {kept === 1 ? "it" : "them"}.</li>}
        <li>Bullets and sections were reordered{title ? ` for the ${title} job` : ""}.</li>
        <li>Spent {fmt(tokens.total)} tokens, about ${tokens.cost_usd.toFixed(2)}.</li>
      </ul>
      <div className="hero__actions">
        <button className="btn" onClick={download} disabled={busy}>{busy ? "Preparing..." : "Download DOCX"}</button>
        <Link to="/new" className="btn btn--ghost">Start another run</Link>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <p className="hint">The run and your resume are deleted automatically 12 hours after you started it.</p>
      <DeleteRun id={id} />
    </section>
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
    return <button className="link-button result__delete" onClick={() => setAsking(true)}>Delete this run now</button>;
  }
  return (
    <div className="result__confirm" role="group" aria-label="Confirm delete">
      <span>Delete the run, your resume and the result? This can't be undone.</span>
      <button className="btn btn--small" onClick={remove} disabled={busy}>{busy ? "Deleting..." : "Yes, delete"}</button>
      <button className="btn btn--small btn--ghost" onClick={() => setAsking(false)} disabled={busy}>Cancel</button>
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}

function DemoRun() {
  const { snapshot, decide, restart } = useDemoRun();
  const [notice, setNotice] = useState(false);
  const { status, events, pending, draft, tokens, error } = snapshot;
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
        <section className="card result">
          <h2 className="card__title">Your resume is ready</h2>
          <ul className="result__list">
            <li>3 rewrites passed Critic and were applied.</li>
            <li>1 rewrite you approved; 1 bullet kept as you wrote it.</li>
            <li>Bullets and sections were reordered for the Data Analyst job.</li>
            <li>Spent {fmt(tokens.total)} tokens, about ${tokens.cost_usd.toFixed(2)}.</li>
          </ul>
          <div className="hero__actions">
            <button className="btn" onClick={() => setNotice(true)}>Download DOCX</button>
            <button className="btn btn--ghost" onClick={restart}>Replay the sample</button>
          </div>
          {notice && <p className="hint">This is the sample run, so there's no file to download.
            Sign in to optimize your own resume.</p>}
        </section>
      )}
    </>
  );
}
