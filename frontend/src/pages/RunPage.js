import { Fragment as _Fragment, jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { Show, SignInButton } from "@clerk/react";
import { useState } from "react";
import { ApiError, useApi } from "../api/client";
import { Link, navigate } from "../router";
import { useDemoRun } from "../run/demo";
import { useLiveRun } from "../run/useLiveRun";
import { deriveScene, narrate } from "../run/derive";
import { DialogBox } from "../scene/DialogBox";
import { TokenMeter, fmt } from "../scene/TokenMeter";
import { Workshop } from "../scene/Workshop";
import { Report } from "./Report";
import { Review } from "./Review";
const STATUS = {
    running: "WORKING",
    awaiting_confirmation: "YOUR TURN",
    done: "DONE",
    failed: "FAILED",
};
export function RunPage({ id }) {
    if (id === "demo")
        return _jsx(DemoRun, {});
    return (_jsx(Show, { when: "signed-in", fallback: _jsx(SignInToSee, {}), children: _jsx(LiveRun, { id: id }) }));
}
function SignInToSee() {
    return (_jsxs("section", { className: "card gate", children: [_jsx("h1", { className: "card__title", children: "Sign in to see this run" }), _jsx("p", { children: "Runs are private: only the account that started one can open it." }), _jsx(SignInButton, { mode: "modal", children: _jsx("button", { className: "btn", children: "Sign in" }) })] }));
}
function LiveRun({ id }) {
    const { view, events, tokens, missing, problem, decide } = useLiveRun(id);
    if (missing) {
        return (_jsxs("section", { className: "card gate", children: [_jsx("h1", { className: "card__title", children: "Run not found" }), _jsxs("p", { children: ["It may have been deleted: runs are removed after 12 hours. ", _jsx(Link, { to: "/new", children: "Start a new one" }), "."] })] }));
    }
    if (!view || !tokens) {
        return problem
            ? _jsx("p", { className: "error", role: "alert", children: problem })
            : _jsx("p", { className: "hint", children: "Loading your run..." });
    }
    const { status, pending, draft, report, error } = view;
    const scene = deriveScene(events, status);
    const lines = narrate(events, status, error, pending?.length ?? 0);
    const title = events.find((e) => e.node === "job_analyst")?.data.title;
    return (_jsxs(_Fragment, { children: [_jsxs("div", { className: "run-head", children: [_jsx("h1", { className: "page-title", children: typeof title === "string" ? title : "Your run" }), _jsx("span", { className: `status status--${status}`, children: STATUS[status] })] }), problem && _jsx("p", { className: "error", role: "alert", children: problem }), _jsx(TokenMeter, { tokens: tokens, working: status === "running" }), _jsx(Workshop, { scene: scene, events: events }), _jsx(DialogBox, { lines: lines }), status === "awaiting_confirmation" && pending && draft && (_jsx(Review, { draft: draft, pending: pending, onSubmit: decide }, view.run_id)), status === "done" && _jsx(Result, { id: id, events: events, tokens: tokens, report: report, title: typeof title === "string" ? title : null }), status === "done" && report && _jsx(Report, { report: report }), status === "failed" && (_jsxs("section", { className: "card result", children: [_jsx("h2", { className: "card__title", children: "This run failed" }), _jsx("p", { children: "The reason is in the dialog box above. It still counts as one of today's runs." }), _jsx("div", { className: "result__actions", children: _jsx(Link, { to: "/new", className: "btn", children: "Start a new run" }) }), _jsxs("div", { className: "result__foot", children: [_jsx("span", { children: "Deleted automatically 12 hours after the run started." }), _jsx(DeleteRun, { id: id })] })] }))] }));
}
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
function ResultCard({ events, tokens, report, title, actions, footer }) {
    const count = (node, key) => Number(events.find((e) => e.node === node)?.data[key] ?? 0);
    const passed = count("finalize", "accepted"), approved = count("confirm", "approved"), kept = count("confirm", "rejected");
    const applied = passed + approved;
    const how = passed && approved ? ` (${passed} passed Critic, ${approved} you approved)`
        : approved ? " (you approved them)" : passed ? " (all passed Critic)" : "";
    const score = report && (report.score_after === null || report.score_after === report.score_before
        ? `${report.score_after ?? report.score_before}/100`
        : `${report.score_before} → ${report.score_after}/100`);
    const stats = [
        ...(score ? [["SCORE", `${score} (details in the report below)`]] : []),
        ["APPLIED", applied ? `${plural(applied, "rewrite")}${how}` : "None: your bullets already fit"],
        ...(approved + kept > 0 ? [["KEPT", `${plural(kept, "bullet")} as you wrote ${kept === 1 ? "it" : "them"}`]] : []),
        ["TUNED", `Bullets and sections reordered${title ? ` for ${title}` : ""}`],
        ["SPENT", `${fmt(tokens.total)} tokens, about $${tokens.cost_usd.toFixed(2)}`],
    ];
    return (_jsxs("section", { className: "card result", children: [_jsx("h2", { className: "card__title", children: "Your resume is ready" }), _jsx("dl", { className: "result__stats", children: stats.map(([k, v]) => _jsxs("div", { className: "result__stat", children: [_jsx("dt", { children: k }), _jsx("dd", { children: v })] }, k)) }), _jsx("div", { className: "result__actions", children: actions }), _jsx("div", { className: "result__foot", children: footer })] }));
}
function Result({ id, events, tokens, report, title }) {
    const { request } = useApi();
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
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
        }
        catch (e) {
            setError(e instanceof ApiError ? e.message : "Couldn't download the file. Please try again.");
        }
        finally {
            setBusy(false);
        }
    };
    return (_jsx(ResultCard, { events: events, tokens: tokens, report: report, title: title, actions: _jsxs(_Fragment, { children: [_jsx("button", { className: "btn", onClick: download, disabled: busy, children: busy ? "Preparing..." : "Download DOCX" }), _jsx(Link, { to: "/new", className: "btn btn--ghost", children: "Start another run" }), error && _jsx("p", { className: "error result__error", role: "alert", children: error })] }), footer: _jsxs(_Fragment, { children: [_jsx("span", { children: "Deleted automatically 12 hours after the run started." }), _jsx(DeleteRun, { id: id })] }) }));
}
function DeleteRun({ id }) {
    const { request } = useApi();
    const [asking, setAsking] = useState(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(null);
    const remove = async () => {
        setBusy(true);
        setError(null);
        try {
            await request(`/runs/${id}`, { method: "DELETE" });
            navigate("/new");
        }
        catch (e) {
            setError(e instanceof ApiError ? e.message : "Couldn't delete the run. Please try again.");
            setBusy(false);
        }
    };
    if (!asking) {
        return _jsx("button", { className: "link-button", onClick: () => setAsking(true), children: "Delete this run now" });
    }
    return (_jsxs("span", { className: "result__confirm", role: "group", "aria-label": "Confirm delete", children: [_jsx("span", { children: "Delete it for good?" }), _jsx("button", { className: "link-button result__yes", onClick: remove, disabled: busy, children: busy ? "Deleting..." : "Yes, delete" }), _jsx("button", { className: "link-button", onClick: () => setAsking(false), disabled: busy, children: "Cancel" }), error && _jsx("span", { className: "error", role: "alert", children: error })] }));
}
function DemoRun() {
    // ?auto: the sample makes its own decisions (previews, screenshots)
    const { snapshot, decide, restart } = useDemoRun({ autoDecide: new URLSearchParams(location.search).has("auto") });
    const [notice, setNotice] = useState(false);
    const { status, events, pending, draft, tokens, report, error } = snapshot;
    const scene = deriveScene(events, status);
    const lines = narrate(events, status, error, pending?.length ?? 0);
    return (_jsxs(_Fragment, { children: [_jsxs("div", { className: "run-head", children: [_jsx("h1", { className: "page-title", children: "Sample run" }), _jsx("span", { className: `status status--${status}`, children: STATUS[status] })] }), _jsx(TokenMeter, { tokens: tokens, working: status === "running" }), _jsx(Workshop, { scene: scene, events: events }), _jsx(DialogBox, { lines: lines }), status === "awaiting_confirmation" && draft && pending && (_jsx(Review, { draft: draft, pending: pending, onSubmit: decide })), status === "done" && (_jsx(ResultCard, { events: events, tokens: tokens, report: report, title: "Data Analyst", actions: _jsxs(_Fragment, { children: [_jsx("button", { className: "btn", onClick: () => setNotice(true), children: "Download DOCX" }), _jsx("button", { className: "btn btn--ghost", onClick: restart, children: "Replay the sample" })] }), footer: _jsx("span", { children: notice ? "This is the sample run, so there's no file. Sign in to optimize your own resume."
                        : "A sample run: no sign-in, no API calls." }) })), status === "done" && report && _jsx(Report, { report: report })] }));
}
