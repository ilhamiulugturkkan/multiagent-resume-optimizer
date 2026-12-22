import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// The user's runs from the last 12 hours: back to any of them, whatever state it was left in.
import { useEffect, useState } from "react";
import { ApiError, useApi } from "../api/client";
import { Link } from "../router";
import { fmt } from "../scene/TokenMeter";
const STATUS = {
    running: { tag: "WORKING", action: "Watch it" },
    awaiting_confirmation: { tag: "YOUR TURN", action: "Make your decisions" },
    done: { tag: "DONE", action: "Download the DOCX" },
    failed: { tag: "FAILED", action: "See what happened" },
};
function ago(iso) {
    const min = Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60_000));
    return min < 1 ? "just now" : min < 60 ? `${min} min ago` : `${Math.floor(min / 60)} h ${min % 60} min ago`;
}
function left(iso) {
    const min = Math.max(0, Math.round((Date.parse(iso) - Date.now()) / 60_000));
    return min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${min % 60} min`;
}
export function RecentRuns() {
    const { getJson } = useApi();
    const [runs, setRuns] = useState(null);
    const [error, setError] = useState(null);
    useEffect(() => {
        let live = true;
        getJson("/runs")
            .then((r) => live && setRuns(r))
            .catch((e) => live && setError(e instanceof ApiError ? e.message : "Couldn't load your runs."));
        return () => { live = false; };
    }, [getJson]);
    if (error)
        return _jsx("p", { className: "hint hint--bad", role: "alert", children: error });
    if (!runs?.length)
        return null; // nothing yet: the form is all there is
    return (_jsxs("section", { className: "recent", "aria-label": "Your runs", children: [_jsxs("div", { className: "stage__caption", children: [_jsx("span", { className: "tag", children: "YOUR RUNS" }), _jsx("span", { children: "Pick up where you left off. Each run is deleted 12 hours after it started." })] }), _jsx("ul", { className: "recent__list", children: runs.map((r) => (_jsx("li", { children: _jsxs(Link, { to: `/runs/${r.run_id}`, className: "recent__card px-box", children: [_jsxs("span", { className: "recent__top", children: [_jsx("span", { className: "recent__title", children: r.title ?? "Reading the job post..." }), _jsx("span", { className: `status status--${r.status}`, children: STATUS[r.status].tag })] }), _jsxs("span", { className: "recent__meta", children: ["Started ", ago(r.created_at), " \u00B7 deleted in ", left(r.expires_at), " \u00B7 ", fmt(r.tokens.total), " tokens"] }), _jsxs("span", { className: "recent__action", children: [STATUS[r.status].action, " \u2192"] })] }) }, r.run_id))) })] }));
}
