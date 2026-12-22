import { Fragment as _Fragment, jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// Your turn: the draft resume, with the rewrites Critic still doubts highlighted in place.
import { useState } from "react";
const INLINE = new Set(["skills", "languages"]); // short items: one comma-separated line, like the DOCX
const norm = (w) => w.toLowerCase().replace(/[^\p{L}\p{N}%+#]/gu, "");
// small words aren't facts; marking them would only add noise
const FILLER = new Set(["a", "an", "the", "by", "for", "with", "to", "of", "in", "on", "at", "and", "from", "as", "via"]);
/** The rewrite, with words that aren't in the original marked: what Critic is worried about. */
function MarkedRewrite({ text, sources }) {
    const known = new Set(sources.join(" ").split(/\s+/).map(norm));
    return (_jsx(_Fragment, { children: text.split(/(\s+)/).map((part, i) => part.trim() && !known.has(norm(part)) && !FILLER.has(norm(part)) ? _jsx("mark", { className: "new-word", children: part }, i) : part) }));
}
export function Review({ draft, pending, onSubmit }) {
    const byId = Object.fromEntries(pending.map((p) => [p.rewrite_id, p]));
    const [decisions, setDecisions] = useState({});
    const [open, setOpen] = useState(pending[0]?.rewrite_id ?? null);
    const decided = pending.filter((p) => p.rewrite_id in decisions).length;
    const [sending, setSending] = useState(false);
    const [error, setError] = useState(null);
    const submit = async () => {
        setSending(true);
        setError(null);
        try {
            await onSubmit(decisions);
        }
        catch (e) {
            setError(e instanceof Error ? e.message : "Couldn't send your decisions. Please try again.");
            setSending(false);
        }
    };
    const choose = (id, useRewrite) => {
        setDecisions((d) => ({ ...d, [id]: useRewrite }));
        const next = pending.find((p) => p.rewrite_id !== id && !(p.rewrite_id in decisions));
        setOpen(next?.rewrite_id ?? null);
    };
    const renderBullet = (b) => {
        const p = b.pending ? byId[b.pending] : undefined;
        if (!p) {
            return (_jsxs("li", { className: `bullet${b.was ? " bullet--rewritten" : ""}`, title: b.was ? `You wrote: ${b.was.join(" / ")}` : undefined, children: [b.text, b.was && _jsx("span", { className: "bullet__tag bullet__tag--ok", children: "REWRITTEN" })] }, b.id));
        }
        const choice = decisions[p.rewrite_id];
        const state = choice === undefined ? "open" : choice ? "rewrite" : "original";
        const isOpen = open === p.rewrite_id;
        return (_jsxs("li", { className: `bullet bullet--pending bullet--${state}`, children: [_jsxs("button", { className: "bullet__toggle", onClick: () => setOpen(isOpen ? null : p.rewrite_id), "aria-expanded": isOpen, children: [state === "original" ? b.text : _jsx(MarkedRewrite, { text: p.new_text, sources: p.sources }), _jsx("span", { className: "bullet__tag", children: state === "open" ? "YOUR CALL" : state === "rewrite" ? "USING REWRITE" : "KEPT YOURS" })] }), isOpen && (_jsxs("div", { className: "decision", children: [_jsxs("div", { className: "decision__row", children: [_jsx("span", { className: "decision__label", children: "REWRITE" }), _jsx("p", { children: _jsx(MarkedRewrite, { text: p.new_text, sources: p.sources }) })] }), _jsxs("div", { className: "decision__row", children: [_jsx("span", { className: "decision__label", children: "YOU WROTE" }), _jsx("p", { children: b.text })] }), _jsxs("div", { className: "decision__row", children: [_jsx("span", { className: "decision__label", children: "CRITIC'S DOUBT" }), p.why.length ? _jsx("ul", { className: "decision__why", children: p.why.map((w) => _jsx("li", { children: w }, w)) })
                                    : _jsx("p", { children: "It adds words your resume doesn't have." })] }), _jsxs("div", { className: "decision__actions", children: [_jsx("button", { className: `btn btn--small btn--ghost${choice === false ? " btn--chosen" : ""}`, onClick: () => choose(p.rewrite_id, false), children: "Keep what I wrote" }), _jsx("button", { className: `btn btn--small${choice === true ? " btn--chosen" : ""}`, onClick: () => choose(p.rewrite_id, true), children: "Use the rewrite" })] })] }))] }, b.id));
    };
    return (_jsxs("section", { className: "review", "aria-label": "Your decisions", children: [_jsxs("article", { className: "paper", children: [_jsx("h2", { className: "paper__name", children: draft.name }), draft.contact && _jsx("p", { className: "paper__contact", children: draft.contact }), draft.sections.map((s) => (_jsxs("section", { className: "paper__section", children: [_jsx("h3", { className: "paper__title", children: s.title }), s.items && (INLINE.has(s.key) && !s.items.some((b) => b.pending)
                                ? _jsx("p", { className: "paper__line", children: s.items.map((b) => b.text).join(", ") })
                                : _jsx("ul", { className: `bullets${s.key === "summary" ? " bullets--plain" : ""}`, children: s.items.map(renderBullet) })), s.entries?.map((e, i) => (_jsxs("div", { className: "entry", children: [_jsxs("div", { className: "entry__head", children: [_jsxs("span", { children: [_jsx("strong", { children: e.heading }), e.detail && `, ${e.detail}`] }), e.dates && _jsx("span", { className: "entry__dates", children: e.dates })] }), _jsx("ul", { className: "bullets", children: e.bullets.map(renderBullet) })] }, i)))] }, s.key)))] }), _jsxs("div", { className: "decide-bar", children: [_jsxs("span", { children: [decided, " of ", pending.length, " decided"] }), error && _jsx("span", { className: "decide-bar__error", role: "alert", children: error }), _jsx("button", { className: "btn", disabled: decided < pending.length || sending, onClick: submit, children: sending ? "Sending..." : "Send my decisions" })] })] }));
}
