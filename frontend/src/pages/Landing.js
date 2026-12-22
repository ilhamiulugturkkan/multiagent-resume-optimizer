import { Fragment as _Fragment, jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { Show, SignInButton } from "@clerk/react";
import { useState } from "react";
import { About } from "../components/About";
import { Link } from "../router";
import { useDemoRun } from "../run/demo";
import { deriveScene, narrate } from "../run/derive";
import { agentById } from "../scene/agents";
import { DialogBox } from "../scene/DialogBox";
import { TokenMeter } from "../scene/TokenMeter";
import { Workshop } from "../scene/Workshop";
export function Landing() {
    // the workshop plays a sample run on repeat; clicking an agent explains it instead
    const { snapshot } = useDemoRun({ loop: true, autoDecide: true });
    const [selected, setSelected] = useState(null);
    const scene = deriveScene(snapshot.events, snapshot.status);
    const lines = selected
        ? [{ speaker: selected, text: agentById[selected].role }]
        : narrate(snapshot.events, snapshot.status, null, 2);
    return (_jsxs(_Fragment, { children: [_jsxs("section", { className: "hero", children: [_jsxs("h1", { className: "hero__title", children: ["Tailor your resume to any job.", _jsx("br", {}), _jsx("span", { className: "hero__accent", children: "It never adds a fact you didn't write." })] }), _jsx("p", { className: "hero__lead", children: "A team of AI agents reads your resume and the job post, finds the gaps, rewrites weak bullets, and checks every claim against what you wrote. You decide anything they're unsure about." }), _jsxs("div", { className: "hero__actions", children: [_jsx(Show, { when: "signed-out", fallback: _jsx(Link, { to: "/new", className: "btn", children: "Start a run" }), children: _jsx(SignInButton, { mode: "modal", forceRedirectUrl: "/new", children: _jsx("button", { className: "btn", children: "Start: sign in" }) }) }), _jsx(Link, { to: "/runs/demo", className: "btn btn--ghost", children: "Watch a sample run" })] })] }), _jsxs("section", { id: "how", className: "stage", children: [_jsxs("div", { className: "stage__caption", children: [_jsx("span", { className: "tag", children: "SAMPLE RUN" }), _jsx("span", { children: "Click any agent to see what it does." }), selected && (_jsx("button", { className: "link-button", onClick: () => setSelected(null), children: "Back to the run" }))] }), _jsx(TokenMeter, { tokens: snapshot.tokens, working: snapshot.status === "running" }), _jsx(Workshop, { scene: scene, events: snapshot.events, selected: selected, onSelect: setSelected }), _jsx(DialogBox, { lines: lines, showLog: false })] }), _jsxs("section", { className: "rules", children: [_jsxs("article", { className: "card", children: [_jsx("h2", { className: "card__title", children: "Never invents facts" }), _jsx("p", { children: "Agents point at your bullets by id instead of copying text. Code checks every id, so a rewrite can't quietly bring in a skill, number or title you never wrote." })] }), _jsxs("article", { className: "card", children: [_jsx("h2", { className: "card__title", children: "You make the hard calls" }), _jsx("p", { children: "If Critic still doubts a rewrite after three passes, it isn't applied. It waits, highlighted in your resume, until you keep yours or take the new one." })] }), _jsxs("article", { className: "card", children: [_jsx("h2", { className: "card__title", children: "Gone in 12 hours" }), _jsx("p", { children: "Your resume, the job post and every result are deleted automatically after 12 hours. You can delete a run sooner yourself." })] })] }), _jsx(About, {})] }));
}
