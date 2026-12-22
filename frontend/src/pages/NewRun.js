import { Fragment as _Fragment, jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { Show, SignInButton } from "@clerk/react";
import { useEffect, useRef, useState } from "react";
import { ApiError, useApi } from "../api/client";
import { RecentRuns } from "../components/RecentRuns";
import { navigate } from "../router";
import { deriveScene } from "../run/derive";
import { DialogBox } from "../scene/DialogBox";
import { Workshop } from "../scene/Workshop";
const MAX_MB = 5;
const MIN_WORDS = 10;
const MAX_WORDS = 6000;
const MAX_CHARS = 60_000; // the backend's limits, checked here first so nothing is sent in vain
async function checkFile(file) {
    if (file.size > MAX_MB * 1024 * 1024)
        return `The PDF must be at most ${MAX_MB} MB.`;
    // the server checks the bytes, not the name, so do the same
    if ((await file.slice(0, 5).text()) !== "%PDF-")
        return "That isn't a PDF.";
    return null;
}
export function NewRun() {
    return (_jsx(Show, { when: "signed-in", fallback: _jsx(SignInGate, {}), children: _jsx(NewRunForm, {}) }));
}
function idleScene(parserDone = false, jobDone = false) {
    const base = deriveScene([], "running");
    return {
        ...base,
        agents: { ...base.agents, parser: parserDone ? "done" : "idle", job: jobDone ? "done" : "idle" },
        links: Object.fromEntries(Object.keys(base.links).map((k) => [k, "idle"])),
    };
}
function SignInGate() {
    return (_jsxs(_Fragment, { children: [_jsx("h1", { className: "page-title", children: "New run" }), _jsx(Workshop, { scene: idleScene(), events: [] }), _jsx(DialogBox, { showLog: false, lines: [{ speaker: "parser",
                        text: "Sign in first, so your runs and your resume stay yours. GitHub or Google, one click." }] }), _jsxs("section", { className: "gate card", children: [_jsx("h2", { className: "card__title", children: "Sign in to start" }), _jsx("p", { children: "Each account gets 3 runs a day. Nothing is shared with other users, and everything is deleted after 12 hours." }), _jsx(SignInButton, { mode: "modal", forceRedirectUrl: "/new", children: _jsx("button", { className: "btn btn--big", children: "Sign in" }) })] })] }));
}
// Runs left today, from the API. Also proves the sign-in reaches the backend.
function useUsage() {
    const { getJson } = useApi();
    const [usage, setUsage] = useState(null);
    const [round, setRound] = useState(0);
    const [error, setError] = useState(null);
    useEffect(() => {
        let live = true;
        getJson("/usage")
            .then((u) => live && setUsage(u))
            .catch((e) => live && setError(e instanceof ApiError ? e.message : "Couldn't load your runs."));
        return () => { live = false; };
    }, [getJson, round]);
    return { usage, error, refresh: () => setRound((r) => r + 1) };
}
function NewRunForm() {
    const { usage, error: usageError, refresh } = useUsage();
    const { request } = useApi();
    const [sending, setSending] = useState(false);
    const [sendError, setSendError] = useState(null);
    const sendingRef = useRef(false); // state updates late; this stops a fast double click
    const [file, setFile] = useState(null);
    const [fileError, setFileError] = useState(null);
    const [job, setJob] = useState("");
    const [dragging, setDragging] = useState(false);
    const input = useRef(null);
    const words = job.trim() ? job.trim().split(/\s+/).length : 0;
    const tooManyChars = job.trim().length > MAX_CHARS;
    const jobOk = words >= MIN_WORDS && words <= MAX_WORDS && !tooManyChars;
    const noRunsLeft = usage?.runs_left === 0;
    const ready = Boolean(file) && jobOk && !noRunsLeft && !sending;
    const start = async () => {
        if (!ready || !file || sendingRef.current)
            return;
        sendingRef.current = true;
        setSending(true);
        setSendError(null);
        try {
            const form = new FormData();
            form.append("resume", file);
            form.append("job_description", job);
            const run = await (await request("/runs", { method: "POST", body: form })).json();
            navigate(`/runs/${run.run_id}`);
        }
        catch (e) {
            setSendError(e instanceof ApiError ? e.message : "Couldn't start the run. Please try again.");
            refresh(); // a refusal may mean the limit was reached meanwhile
            sendingRef.current = false;
            setSending(false);
        }
    };
    const take = async (f) => {
        if (!f)
            return;
        const problem = await checkFile(f);
        setFileError(problem);
        setFile(problem ? null : f);
    };
    const onDrop = (e) => { e.preventDefault(); setDragging(false); take(e.dataTransfer.files[0]); };
    // the two receiving agents react to what you hand them
    const scene = idleScene(Boolean(file), jobOk);
    const line = !file
        ? { speaker: "parser", text: "Hand me your resume as a PDF, up to 5 pages. Scanned pages are fine." }
        : !jobOk
            ? { speaker: "job", text: "Got the resume. Now paste the job post and I'll pull out what they're asking for." }
            : { speaker: "parser", text: "We have everything. Press Start and watch us work." };
    return (_jsxs(_Fragment, { children: [_jsx(RecentRuns, {}), _jsx("h1", { className: "page-title", children: "New run" }), _jsx(Workshop, { scene: scene, events: [] }), _jsx(DialogBox, { lines: [line], showLog: false }), _jsxs("form", { className: "handoff", onSubmit: (e) => { e.preventDefault(); start(); }, children: [_jsxs("div", { className: "handoff__item", children: [_jsxs("h2", { className: "handoff__title", children: [_jsx("span", { className: "step", children: "1" }), " Give Parser your resume"] }), _jsx("div", { className: `drop${dragging ? " drop--active" : ""}${file ? " drop--filled" : ""}`, onDragOver: (e) => { e.preventDefault(); setDragging(true); }, onDragLeave: () => setDragging(false), onDrop: onDrop, onClick: () => input.current?.click(), role: "button", tabIndex: 0, onKeyDown: (e) => { if (e.key === "Enter" || e.key === " ")
                                    input.current?.click(); }, children: file ? (_jsxs(_Fragment, { children: [_jsx("strong", { children: file.name }), _jsxs("span", { children: [(file.size / 1024).toFixed(0), " KB. Click to choose another."] })] })) : (_jsxs(_Fragment, { children: [_jsx("strong", { children: "Drop your PDF here" }), _jsxs("span", { children: ["or click to choose one. Up to ", MAX_MB, " MB and 5 pages."] })] })) }), _jsx("input", { ref: input, type: "file", accept: "application/pdf,.pdf", hidden: true, onChange: (e) => take(e.target.files?.[0]) }), fileError && _jsx("p", { className: "error", role: "alert", children: fileError })] }), _jsxs("div", { className: "handoff__item", children: [_jsxs("label", { className: "handoff__title", htmlFor: "job", children: [_jsx("span", { className: "step", children: "2" }), " Give Job Analyst the job post"] }), _jsx("textarea", { id: "job", className: "textarea", value: job, onChange: (e) => setJob(e.target.value), placeholder: "Paste the whole job description here.", rows: 9 }), _jsxs("p", { className: `hint${words > 0 && !jobOk ? " hint--bad" : ""}`, children: [words, " words.", " ", words < MIN_WORDS ? `At least ${MIN_WORDS} needed.` : words > MAX_WORDS ? `The limit is ${MAX_WORDS}.`
                                        : tooManyChars ? `That's over ${MAX_CHARS.toLocaleString("en-US")} characters.` : "Looks good."] })] }), _jsxs("div", { className: "handoff__submit", children: [_jsx("button", { className: "btn btn--big", type: "submit", disabled: !ready, children: sending ? "Handing it over..." : "Start the agents" }), sendError && _jsx("p", { className: "error", role: "alert", children: sendError }), usageError ? (_jsx("p", { className: "hint hint--bad", role: "alert", children: usageError })) : (_jsxs("p", { className: "hint", children: [usage ? `You have ${usage.runs_left} of ${usage.runs_per_day} runs left today. ` : "Checking your runs... ", "Everything is deleted after 12 hours."] }))] })] })] }));
}
