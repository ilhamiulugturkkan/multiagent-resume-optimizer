// The architecture as a pixel workshop: agents at their stations, documents moving between them.
import { useEffect, useRef, useState } from "react";
import { Sprite } from "../pixel/Sprite";
import {
  CHECK_BADGE, CROSS_BADGE, DOC, HUMAN, HUMAN_FACE, QUESTION_BUBBLE, ROBOT, ROBOT_FACE,
  thinkingBubble, type Pixel,
} from "../pixel/sprites";
import { MAX_PASSES, transfersFor, type AgentId, type AgentState, type LinkId, type LinkState, type Scene } from "../run/derive";
import type { ProgressEvent } from "../run/types";
import { AGENTS, LINKS, OUTPUT, PASS_LABEL, SCENE_H, SCENE_W, type Agent } from "./agents";
import { useReducedMotion, useTicker } from "./motion";

type Props = {
  scene: Scene;
  events: ProgressEvent[];
  selected?: AgentId | null;
  onSelect?: (id: AgentId) => void;
  label?: string;
};

export function Workshop({ scene, events, selected, onSelect, label }: Props) {
  const reduced = useReducedMotion();
  const tick = useTicker(160, !reduced);
  const transfers = useTransfers(events, reduced);

  return (
    <div className="workshop">
      <svg
        viewBox={`0 0 ${SCENE_W} ${SCENE_H}`}
        className="workshop__svg"
        shapeRendering="crispEdges"
        role="img"
        aria-label={label ?? describeScene(scene)}
      >
        <defs>
          <filter id="faded">
            <feColorMatrix type="saturate" values="0.15" />
          </filter>
        </defs>
        <Floor />
        {(Object.keys(LINKS) as LinkId[]).map((id) => (
          <Pipe key={id} points={LINKS[id]} state={scene.links[id]} />
        ))}
        {scene.pass > 0 && (
          <text x={PASS_LABEL.x} y={PASS_LABEL.y} className="scene-text scene-text--pass" textAnchor="middle">
            PASS {scene.pass}/{MAX_PASSES}
          </text>
        )}
        {AGENTS.map((agent) => (
          <Station
            key={agent.id}
            agent={agent}
            state={scene.agents[agent.id]}
            tick={tick}
            selected={selected === agent.id}
            onSelect={onSelect}
          />
        ))}
        <Output ready={scene.output} />
        {transfers.map((t) => (
          <Transfer key={t.key} points={t.points} />
        ))}
      </svg>
    </div>
  );
}

function describeScene(scene: Scene): string {
  const working = AGENTS.filter((a) => scene.agents[a.id] === "working").map((a) => a.name.toLowerCase());
  return `Agent workshop: parser and job analyst feed the gap analyzer, then rewriter and critic loop, ` +
    `then you, then the assembler, and the gap analyzer scores the result. ${working.length ? `Working now: ${working.join(", ")}.` : ""}`;
}

function Floor() {
  // a faint row of floor tiles under each row of stations
  const tiles = (y: number, from: number, to: number) =>
    Array.from({ length: Math.floor((to - from) / 6) }, (_, i) => (
      <rect key={`${y}-${i}`} x={from + i * 6} y={y} width={4} height={1} className="floor" />
    ));
  return <g>{tiles(35, 2, 42)}{tiles(111, 2, 42)}{tiles(73, 54, 336)}</g>;
}

function Pipe({ points, state }: { points: readonly (readonly [number, number])[]; state: LinkState }) {
  const [ex, ey] = points[points.length - 1];
  const [px, py] = points[points.length - 2];
  const vertical = ex === px;
  const dir = vertical ? (ey >= py ? 1 : -1) : ex >= px ? 1 : -1;
  return (
    <g className={`pipe pipe--${state}`}>
      <polyline points={points.map(([x, y]) => `${x + 0.5},${y + 0.5}`).join(" ")} />
      {vertical ? <>
        <rect x={ex - 1} y={ey - dir * 2} width={3} height={1} className="pipe__head" />
        <rect x={ex} y={ey - dir} width={1} height={1} className="pipe__head" />
      </> : <>
        <rect x={ex - dir * 2} y={ey - 1} width={1} height={3} className="pipe__head" />
        <rect x={ex - dir} y={ey} width={1} height={1} className="pipe__head" />
      </>}
    </g>
  );
}

function faceFor(agent: Agent, state: AgentState, tick: number): Pixel[] {
  const faces = agent.human ? HUMAN_FACE : ROBOT_FACE;
  const seed = agent.x + agent.y; // agents blink at different moments
  switch (state) {
    case "working": return faces.work(Math.floor(tick / 2) % 2 === 0);
    case "done": return faces.happy;
    case "failed": return faces.failed;
    default: return (tick + seed) % 28 === 0 ? faces.blink : faces.open;
  }
}

function Station({ agent, state, tick, selected, onSelect }: {
  agent: Agent; state: AgentState; tick: number; selected: boolean; onSelect?: (id: AgentId) => void;
}) {
  const working = state === "working";
  const bob = working && Math.floor(tick / 2) % 2 === 1 ? -1 : 0;
  const prop = working ? agent.prop[Math.floor(tick / 2) % agent.prop.length] : agent.prop[0];
  const interactive = Boolean(onSelect);
  const activate = () => onSelect?.(agent.id);

  return (
    <g
      transform={`translate(${agent.x} ${agent.y})`}
      className={`station station--${state}${selected ? " station--selected" : ""}${interactive ? " station--interactive" : ""}`}
      role={interactive ? "button" : undefined}
      tabIndex={interactive ? 0 : undefined}
      aria-label={interactive ? `${agent.name}: ${agent.role}` : undefined}
      onClick={interactive ? activate : undefined}
      onKeyDown={interactive ? (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); activate(); } } : undefined}
    >
      <rect x={-4} y={-6} width={38} height={44} className="station__hit" />
      {selected && <rect x={-3.5} y={-5.5} width={37} height={43} className="station__frame" />}
      <g filter={state === "waiting" ? "url(#faded)" : undefined} opacity={state === "waiting" ? 0.55 : 1}>
        <Sprite
          grid={agent.human ? HUMAN : ROBOT}
          y={bob}
          recolor={agent.body}
          overlay={faceFor(agent, state, tick)}
        />
        <Sprite grid={prop} x={17} y={8} />
      </g>
      {working && !agent.human && <Sprite grid={thinkingBubble((Math.floor(tick / 3) % 3) + 1)} x={15} y={-3} />}
      {working && agent.human && <Sprite grid={QUESTION_BUBBLE} x={17} y={-5 + (Math.floor(tick / 3) % 2)} />}
      {state === "done" && <Sprite grid={CHECK_BADGE} x={19} y={-1} className="pop" />}
      {state === "failed" && <Sprite grid={CROSS_BADGE} x={19} y={-1} className="pop" />}
      <text x={15} y={31} textAnchor="middle" className="scene-text station__name">{agent.name}</text>
    </g>
  );
}

function Output({ ready }: { ready: boolean }) {
  return (
    <g transform={`translate(${OUTPUT.x} ${OUTPUT.y})`}>
      {ready ? (
        <g className="pop">
          <g transform="scale(2)"><Sprite grid={DOC} /></g>
        </g>
      ) : (
        <rect x={0.5} y={0.5} width={11} height={15} className="output__slot" />
      )}
      <text x={6} y={27} textAnchor="middle" className={`scene-text station__name${ready ? "" : " scene-text--dim"}`}>DOCX</text>
    </g>
  );
}

// ---- documents travelling along the pipes ----

type Pts = readonly (readonly [number, number])[];
type Moving = { key: number; points: Pts };

function useTransfers(events: ProgressEvent[], reduced: boolean): Moving[] {
  const [moving, setMoving] = useState<Moving[]>([]);
  const seen = useRef(events.length);
  const nextKey = useRef(0);
  const timers = useRef<number[]>([]);
  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  useEffect(() => {
    if (events.length < seen.current) { seen.current = 0; setMoving([]); } // a new run started
    const fresh = events.slice(seen.current);
    seen.current = events.length;
    if (reduced || fresh.length === 0) return;
    const added = fresh
      .map((e) => transfersFor(e, events).flatMap((id) => LINKS[id]))
      .filter((pts) => pts.length > 1)
      .map((points) => ({ key: nextKey.current++, points }));
    if (added.length === 0) return;
    setMoving((m) => [...m, ...added]);
    const keys = new Set(added.map((a) => a.key));
    timers.current.push(window.setTimeout(() => setMoving((m) => m.filter((x) => !keys.has(x.key))), 1400));
  }, [events, reduced]);

  return moving;
}

function pointAt(points: Pts, t: number): [number, number] {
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

function Transfer({ points }: { points: Pts }) {
  const [t, setT] = useState(0);
  useEffect(() => {
    let frame = 0;
    const start = performance.now();
    const step = (now: number) => {
      const p = Math.min(1, (now - start) / 1200);
      setT(p);
      if (p < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, []);
  const [x, y] = pointAt(points, t);
  return <Sprite grid={DOC} x={x - 3} y={y - 4} className="moving-doc" />;
}
