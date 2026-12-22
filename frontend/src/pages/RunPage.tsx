import { Show, SignInButton } from "@clerk/react";
import { useState } from "react";
import { Link } from "../router";
import { useDemoRun } from "../run/demo";
import { useLiveRun } from "../run/useLiveRun";
import { deriveScene, narrate } from "../run/derive";
import type { RunStatus } from "../run/types";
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

      {status === "done" && (
        <section className="card result">
          <h2 className="card__title">Your resume is ready</h2>
          <p>Spent {fmt(tokens.total)} tokens, about ${tokens.cost_usd.toFixed(2)}. The download button comes in step 5.</p>
        </section>
      )}
    </>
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
