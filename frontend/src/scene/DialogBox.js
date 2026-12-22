import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// The narrator: an RPG-style text box, voiced by whichever agent is speaking.
import { useEffect, useState } from "react";
import { Sprite } from "../pixel/Sprite";
import { HUMAN, HUMAN_FACE, ROBOT, ROBOT_FACE } from "../pixel/sprites";
import { agentById } from "./agents";
import { useReducedMotion } from "./motion";
import { fmt } from "./TokenMeter";
export function DialogBox({ lines, showLog = true }) {
    const reduced = useReducedMotion();
    const line = lines[lines.length - 1];
    const shown = useTypewriter(line?.text ?? "", reduced);
    const [open, setOpen] = useState(false);
    if (!line)
        return null;
    const agent = agentById[line.speaker];
    const typing = shown.length < line.text.length;
    return (_jsxs("section", { className: "dialog", "aria-label": "What the agents are doing", children: [_jsxs("div", { className: "dialog__box", children: [_jsx(Portrait, { id: line.speaker }), _jsxs("div", { className: "dialog__body", children: [_jsxs("div", { className: "dialog__name", children: [agent.name, line.tokens !== undefined && _jsxs("span", { className: "dialog__tokens", children: [fmt(line.tokens), " tokens"] })] }), _jsxs("p", { className: "dialog__text", children: [shown, _jsx("span", { className: `dialog__cursor${typing ? "" : " dialog__cursor--blink"}`, "aria-hidden": "true" })] }), _jsx("p", { className: "visually-hidden", "aria-live": "polite", children: line.text })] })] }), showLog && lines.length > 1 && (_jsxs("div", { className: "dialog__log", children: [_jsxs("button", { className: "link-button", onClick: () => setOpen((o) => !o), "aria-expanded": open, children: [open ? "Hide" : "Show", " everything so far (", lines.length, ")"] }), open && (_jsx("ol", { className: "log", children: lines.map((l, i) => (_jsxs("li", { children: [_jsx("span", { className: "log__who", children: agentById[l.speaker].name }), " ", l.text, l.tokens !== undefined && _jsxs("span", { className: "log__tokens", children: [" (", fmt(l.tokens), " tokens)"] })] }, i))) }))] }))] }));
}
function Portrait({ id }) {
    const agent = agentById[id];
    const head = agent.human ? HUMAN.slice(0, 10) : ROBOT.slice(0, 10);
    const face = (agent.human ? HUMAN_FACE : ROBOT_FACE).open;
    return (_jsx("svg", { viewBox: "0 0 16 10", className: "dialog__portrait", shapeRendering: "crispEdges", "aria-hidden": "true", children: _jsx(Sprite, { grid: head, recolor: agent.body, overlay: face }) }));
}
function useTypewriter(text, instant) {
    const [count, setCount] = useState(instant ? text.length : 0);
    useEffect(() => {
        if (instant) {
            setCount(text.length);
            return;
        }
        setCount(0);
        const id = window.setInterval(() => {
            setCount((c) => {
                if (c >= text.length) {
                    clearInterval(id);
                    return c;
                }
                return c + 1;
            });
        }, 22);
        return () => clearInterval(id);
    }, [text, instant]);
    return text.slice(0, count);
}
