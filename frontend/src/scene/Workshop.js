import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
// The architecture as a pixel workshop: agents at their stations, documents moving between them.
import { useEffect, useRef, useState } from "react";
import { Sprite } from "../pixel/Sprite";
import { CHECK_BADGE, CROSS_BADGE, DOC, HUMAN, HUMAN_FACE, QUESTION_BUBBLE, ROBOT, ROBOT_FACE, thinkingBubble, } from "../pixel/sprites";
import { MAX_PASSES, transfersFor } from "../run/derive";
import { AGENTS, LINKS, OUTPUT, PASS_LABEL, SCENE_H, SCENE_W } from "./agents";
import { useReducedMotion, useTicker } from "./motion";
export function Workshop({ scene, events, selected, onSelect, label }) {
    const reduced = useReducedMotion();
    const tick = useTicker(160, !reduced);
    const transfers = useTransfers(events, reduced);
    return (_jsx("div", { className: "workshop", children: _jsxs("svg", { viewBox: `0 0 ${SCENE_W} ${SCENE_H}`, className: "workshop__svg", shapeRendering: "crispEdges", role: "img", "aria-label": label ?? describeScene(scene), children: [_jsx("defs", { children: _jsx("filter", { id: "faded", children: _jsx("feColorMatrix", { type: "saturate", values: "0.15" }) }) }), _jsx(Floor, {}), Object.keys(LINKS).map((id) => (_jsx(Pipe, { points: LINKS[id], state: scene.links[id] }, id))), scene.pass > 0 && (_jsxs("text", { x: PASS_LABEL.x, y: PASS_LABEL.y, className: "scene-text scene-text--pass", textAnchor: "middle", children: ["PASS ", scene.pass, "/", MAX_PASSES] })), AGENTS.map((agent) => (_jsx(Station, { agent: agent, state: scene.agents[agent.id], tick: tick, selected: selected === agent.id, onSelect: onSelect }, agent.id))), _jsx(Output, { ready: scene.output }), transfers.map((t) => (_jsx(Transfer, { points: t.points }, t.key)))] }) }));
}
function describeScene(scene) {
    const working = AGENTS.filter((a) => scene.agents[a.id] === "working").map((a) => a.name.toLowerCase());
    return `Agent workshop: parser and job analyst feed the gap analyzer, then rewriter and critic loop, ` +
        `then you, then the assembler. ${working.length ? `Working now: ${working.join(", ")}.` : ""}`;
}
function Floor() {
    // a faint row of floor tiles under each row of stations
    const tiles = (y, from, to) => Array.from({ length: Math.floor((to - from) / 6) }, (_, i) => (_jsx("rect", { x: from + i * 6, y: y, width: 4, height: 1, className: "floor" }, `${y}-${i}`)));
    return _jsxs("g", { children: [tiles(35, 2, 42), tiles(111, 2, 42), tiles(73, 54, 336)] });
}
function Pipe({ points, state }) {
    const [ex, ey] = points[points.length - 1];
    const [px] = points[points.length - 2];
    const dir = ex >= px ? 1 : -1;
    return (_jsxs("g", { className: `pipe pipe--${state}`, children: [_jsx("polyline", { points: points.map(([x, y]) => `${x + 0.5},${y + 0.5}`).join(" ") }), _jsx("rect", { x: ex - dir * 2, y: ey - 1, width: 1, height: 3, className: "pipe__head" }), _jsx("rect", { x: ex - dir, y: ey, width: 1, height: 1, className: "pipe__head" })] }));
}
function faceFor(agent, state, tick) {
    const faces = agent.human ? HUMAN_FACE : ROBOT_FACE;
    const seed = agent.x + agent.y; // agents blink at different moments
    switch (state) {
        case "working": return faces.work(Math.floor(tick / 2) % 2 === 0);
        case "done": return faces.happy;
        case "failed": return faces.failed;
        default: return (tick + seed) % 28 === 0 ? faces.blink : faces.open;
    }
}
function Station({ agent, state, tick, selected, onSelect }) {
    const working = state === "working";
    const bob = working && Math.floor(tick / 2) % 2 === 1 ? -1 : 0;
    const prop = working ? agent.prop[Math.floor(tick / 2) % agent.prop.length] : agent.prop[0];
    const interactive = Boolean(onSelect);
    const activate = () => onSelect?.(agent.id);
    return (_jsxs("g", { transform: `translate(${agent.x} ${agent.y})`, className: `station station--${state}${selected ? " station--selected" : ""}${interactive ? " station--interactive" : ""}`, role: interactive ? "button" : undefined, tabIndex: interactive ? 0 : undefined, "aria-label": interactive ? `${agent.name}: ${agent.role}` : undefined, onClick: interactive ? activate : undefined, onKeyDown: interactive ? (e) => { if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            activate();
        } } : undefined, children: [_jsx("rect", { x: -4, y: -6, width: 38, height: 44, className: "station__hit" }), selected && _jsx("rect", { x: -3.5, y: -5.5, width: 37, height: 43, className: "station__frame" }), _jsxs("g", { filter: state === "waiting" ? "url(#faded)" : undefined, opacity: state === "waiting" ? 0.55 : 1, children: [_jsx(Sprite, { grid: agent.human ? HUMAN : ROBOT, y: bob, recolor: agent.body, overlay: faceFor(agent, state, tick) }), _jsx(Sprite, { grid: prop, x: 17, y: 8 })] }), working && !agent.human && _jsx(Sprite, { grid: thinkingBubble((Math.floor(tick / 3) % 3) + 1), x: 15, y: -3 }), working && agent.human && _jsx(Sprite, { grid: QUESTION_BUBBLE, x: 17, y: -5 + (Math.floor(tick / 3) % 2) }), state === "done" && _jsx(Sprite, { grid: CHECK_BADGE, x: 19, y: -1, className: "pop" }), state === "failed" && _jsx(Sprite, { grid: CROSS_BADGE, x: 19, y: -1, className: "pop" }), _jsx("text", { x: 15, y: 31, textAnchor: "middle", className: "scene-text station__name", children: agent.name })] }));
}
function Output({ ready }) {
    return (_jsxs("g", { transform: `translate(${OUTPUT.x} ${OUTPUT.y})`, children: [ready ? (_jsx("g", { className: "pop", children: _jsx("g", { transform: "scale(2)", children: _jsx(Sprite, { grid: DOC }) }) })) : (_jsx("rect", { x: 0.5, y: 0.5, width: 11, height: 15, className: "output__slot" })), _jsx("text", { x: 6, y: 27, textAnchor: "middle", className: `scene-text station__name${ready ? "" : " scene-text--dim"}`, children: "DOCX" })] }));
}
function useTransfers(events, reduced) {
    const [moving, setMoving] = useState([]);
    const seen = useRef(events.length);
    const nextKey = useRef(0);
    const timers = useRef([]);
    useEffect(() => () => timers.current.forEach(clearTimeout), []);
    useEffect(() => {
        if (events.length < seen.current) {
            seen.current = 0;
            setMoving([]);
        } // a new run started
        const fresh = events.slice(seen.current);
        seen.current = events.length;
        if (reduced || fresh.length === 0)
            return;
        const added = fresh
            .map((e) => transfersFor(e, events).flatMap((id) => LINKS[id]))
            .filter((pts) => pts.length > 1)
            .map((points) => ({ key: nextKey.current++, points }));
        if (added.length === 0)
            return;
        setMoving((m) => [...m, ...added]);
        const keys = new Set(added.map((a) => a.key));
        timers.current.push(window.setTimeout(() => setMoving((m) => m.filter((x) => !keys.has(x.key))), 1400));
    }, [events, reduced]);
    return moving;
}
function pointAt(points, t) {
    const segs = points.slice(1).map((p, i) => {
        const [ax, ay] = points[i];
        return { ax, ay, bx: p[0], by: p[1], len: Math.abs(p[0] - ax) + Math.abs(p[1] - ay) };
    });
    let left = t * segs.reduce((s, x) => s + x.len, 0);
    for (const s of segs) {
        if (left <= s.len) {
            const f = s.len ? left / s.len : 0;
            return [Math.round(s.ax + (s.bx - s.ax) * f), Math.round(s.ay + (s.by - s.ay) * f)];
        }
        left -= s.len;
    }
    const [x, y] = points[points.length - 1];
    return [x, y];
}
function Transfer({ points }) {
    const [t, setT] = useState(0);
    useEffect(() => {
        let frame = 0;
        const start = performance.now();
        const step = (now) => {
            const p = Math.min(1, (now - start) / 1200);
            setT(p);
            if (p < 1)
                frame = requestAnimationFrame(step);
        };
        frame = requestAnimationFrame(step);
        return () => cancelAnimationFrame(frame);
    }, []);
    const [x, y] = pointAt(points, t);
    return _jsx(Sprite, { grid: DOC, x: x - 3, y: y - 4, className: "moving-doc" });
}
