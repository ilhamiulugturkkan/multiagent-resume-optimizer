import { Show, SignInButton } from "@clerk/react";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { ApiError, useApi, type Usage } from "../api/client";
import { navigate } from "../router";
import { deriveScene, type Line, type Scene } from "../run/derive";
import { DialogBox } from "../scene/DialogBox";
import { Workshop } from "../scene/Workshop";

const MAX_MB = 5;
const MIN_WORDS = 10;
const MAX_WORDS = 6000;

function checkFile(file: File): string | null {
  if (!(file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf"))) return "That isn't a PDF.";
  if (file.size > MAX_MB * 1024 * 1024) return `The PDF must be at most ${MAX_MB} MB.`;
  return null;
}

export function NewRun() {
  return (
    <Show when="signed-in" fallback={<SignInGate />}>
      <NewRunForm />
    </Show>
  );
}

function idleScene(parserDone = false, jobDone = false): Scene {
  const base = deriveScene([], "running");
  return {
    ...base,
    agents: { ...base.agents, parser: parserDone ? "done" : "idle", job: jobDone ? "done" : "idle" },
    links: Object.fromEntries(Object.keys(base.links).map((k) => [k, "idle"])) as Scene["links"],
  };
}

function SignInGate() {
  return (
    <>
      <h1 className="page-title">New run</h1>
      <Workshop scene={idleScene()} events={[]} />
      <DialogBox showLog={false} lines={[{ speaker: "parser",
        text: "Sign in first, so your runs and your resume stay yours. GitHub or Google, one click." }]} />
      <section className="gate card">
        <h2 className="card__title">Sign in to start</h2>
        <p>Each account gets 3 runs a day. Nothing is shared with other users, and everything is deleted after 12 hours.</p>
        <SignInButton mode="modal" forceRedirectUrl="/new">
          <button className="btn btn--big">Sign in</button>
        </SignInButton>
      </section>
    </>
  );
}

// Runs left today, from the API. Also proves the sign-in reaches the backend.
function useUsage() {
  const { getJson } = useApi();
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    getJson<Usage>("/usage")
      .then((u) => live && setUsage(u))
      .catch((e) => live && setError(e instanceof ApiError ? e.message : "Couldn't load your runs."));
    return () => { live = false; };
  }, [getJson]);
  return { usage, error };
}

function NewRunForm() {
  const { usage, error: usageError } = useUsage();
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [job, setJob] = useState("");
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const words = job.trim() ? job.trim().split(/\s+/).length : 0;
  const jobOk = words >= MIN_WORDS && words <= MAX_WORDS;
  const noRunsLeft = usage?.runs_left === 0;
  const ready = Boolean(file) && jobOk && !noRunsLeft;

  const take = (f: File | undefined) => {
    if (!f) return;
    const problem = checkFile(f);
    setFileError(problem);
    setFile(problem ? null : f);
  };
  const onDrop = (e: DragEvent) => { e.preventDefault(); setDragging(false); take(e.dataTransfer.files[0]); };

  // the two receiving agents react to what you hand them
  const scene = idleScene(Boolean(file), jobOk);
  const line: Line = !file
    ? { speaker: "parser", text: "Hand me your resume as a PDF, up to 5 pages. Scanned pages are fine." }
    : !jobOk
      ? { speaker: "job", text: "Got the resume. Now paste the job post and I'll pull out what they're asking for." }
      : { speaker: "parser", text: "We have everything. Press Start and watch us work." };

  return (
    <>
      <h1 className="page-title">New run</h1>
      <Workshop scene={scene} events={[]} />
      <DialogBox lines={[line]} showLog={false} />

      <form className="handoff" onSubmit={(e) => { e.preventDefault(); if (ready) navigate("/runs/demo"); }}>
        <div className="handoff__item">
          <h2 className="handoff__title"><span className="step">1</span> Give Parser your resume</h2>
          <div
            className={`drop${dragging ? " drop--active" : ""}${file ? " drop--filled" : ""}`}
            onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
            onClick={() => input.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") input.current?.click(); }}
          >
            {file ? (
              <>
                <strong>{file.name}</strong>
                <span>{(file.size / 1024).toFixed(0)} KB. Click to choose another.</span>
              </>
            ) : (
              <>
                <strong>Drop your PDF here</strong>
                <span>or click to choose one. Up to {MAX_MB} MB and 5 pages.</span>
              </>
            )}
          </div>
          <input ref={input} type="file" accept="application/pdf,.pdf" hidden onChange={(e) => take(e.target.files?.[0])} />
          {fileError && <p className="error" role="alert">{fileError}</p>}
        </div>

        <div className="handoff__item">
          <label className="handoff__title" htmlFor="job"><span className="step">2</span> Give Job Analyst the job post</label>
          <textarea
            id="job"
            className="textarea"
            value={job}
            onChange={(e) => setJob(e.target.value)}
            placeholder="Paste the whole job description here."
            rows={9}
          />
          <p className={`hint${words > 0 && !jobOk ? " hint--bad" : ""}`}>
            {words} words.{" "}
            {words < MIN_WORDS ? `At least ${MIN_WORDS} needed.` : words > MAX_WORDS ? `The limit is ${MAX_WORDS}.` : "Looks good."}
          </p>
        </div>

        <div className="handoff__submit">
          <button className="btn btn--big" type="submit" disabled={!ready}>Start the agents</button>
          {usageError ? (
            <p className="hint hint--bad" role="alert">{usageError}</p>
          ) : (
            <p className="hint">
              {usage ? `You have ${usage.runs_left} of ${usage.runs_per_day} runs left today. ` : "Checking your runs... "}
              Everything is deleted after 12 hours.
            </p>
          )}
        </div>
      </form>
    </>
  );
}
