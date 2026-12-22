import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// The run's token spend as an arcade coin counter, with a bar for the per-run budget.
import { useEffect, useRef, useState } from "react";
import { Sprite } from "../pixel/Sprite";
import { useReducedMotion } from "./motion";
const SEGMENTS = 24;
const COIN = [
    "..kkkk..",
    ".klyyyk.",
    "klyyyyYk",
    "klyYYyYk",
    "klyYYyYk",
    "kyyyyyYk",
    ".kyyyYk.",
    "..kkkk..",
];
export const fmt = (n) => Math.round(n).toLocaleString("en-US");
const usd = (n) => (n > 0 && n < 0.01 ? "<$0.01" : `$${n.toFixed(2)}`);
export function TokenMeter({ tokens, working }) {
    const shown = useCountUp(tokens.total, useReducedMotion());
    const share = Math.min(1, tokens.total / tokens.budget);
    const filled = tokens.total > 0 ? Math.max(1, Math.ceil(share * SEGMENTS)) : 0;
    const level = share > 0.85 ? "high" : share > 0.6 ? "mid" : "low";
    return (_jsxs("section", { className: "meter px-box", "aria-label": "Tokens spent on this run", children: [_jsx("svg", { viewBox: "0 0 8 8", className: `meter__coin${working ? " meter__coin--spin" : ""}`, shapeRendering: "crispEdges", "aria-hidden": "true", children: _jsx(Sprite, { grid: COIN }) }), _jsxs("div", { className: "meter__count", children: [_jsx("span", { className: "meter__label", children: "TOKENS SPENT" }), _jsx("span", { className: "meter__value", "aria-hidden": "true", children: fmt(shown) }), _jsxs("span", { className: "visually-hidden", children: [fmt(tokens.total), " tokens"] })] }), _jsxs("div", { className: "meter__gauge", children: [_jsx("div", { className: `meter__bar meter__bar--${level}`, role: "meter", "aria-label": "Share of the run's token budget", "aria-valuemin": 0, "aria-valuemax": tokens.budget, "aria-valuenow": tokens.total, children: Array.from({ length: SEGMENTS }, (_, i) => (_jsx("span", { className: `meter__seg${i < filled ? " meter__seg--on" : ""}` +
                                (working && i === filled - 1 ? " meter__seg--tip" : "") }, i))) }), _jsxs("div", { className: "meter__detail", children: [_jsxs("span", { children: ["in ", fmt(tokens.input)] }), _jsxs("span", { children: ["out ", fmt(tokens.output)] }), _jsx("span", { children: usd(tokens.cost_usd) }), _jsxs("span", { className: "meter__budget", children: ["budget ", fmt(tokens.budget)] })] })] })] }));
}
function useCountUp(target, instant) {
    const [value, setValue] = useState(target);
    const from = useRef(target);
    useEffect(() => {
        if (instant) {
            setValue(target);
            from.current = target;
            return;
        }
        const begin = from.current;
        let raf = 0, start = null;
        const tick = (now) => {
            start ??= now; // frame time, not performance.now(): the two clocks can disagree
            const t = Math.min(1, Math.max(0, (now - start) / 700));
            const v = begin + (target - begin) * (1 - (1 - t) ** 3);
            from.current = v;
            setValue(v);
            if (t < 1)
                raf = requestAnimationFrame(tick);
        };
        raf = requestAnimationFrame(tick);
        return () => cancelAnimationFrame(raf);
    }, [target, instant]);
    return value;
}
