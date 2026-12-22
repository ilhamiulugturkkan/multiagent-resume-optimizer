// The run's token spend as an arcade coin counter, with a bar for the per-run budget.
import { useEffect, useRef, useState } from "react";
import { Sprite } from "../pixel/Sprite";
import type { RunTokens } from "../run/types";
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

export const fmt = (n: number) => Math.round(n).toLocaleString("en-US");
const usd = (n: number) => (n > 0 && n < 0.01 ? "<$0.01" : `$${n.toFixed(2)}`);

export function TokenMeter({ tokens, working }: { tokens: RunTokens; working: boolean }) {
  const shown = useCountUp(tokens.total, useReducedMotion());
  const share = Math.min(1, tokens.total / tokens.budget);
  const filled = tokens.total > 0 ? Math.max(1, Math.ceil(share * SEGMENTS)) : 0;
  const level = share > 0.85 ? "high" : share > 0.6 ? "mid" : "low";

  return (
    <section className="meter px-box" aria-label="Tokens spent on this run">
      <svg viewBox="0 0 8 8" className={`meter__coin${working ? " meter__coin--spin" : ""}`}
           shapeRendering="crispEdges" aria-hidden="true">
        <Sprite grid={COIN} />
      </svg>
      <div className="meter__count">
        <span className="meter__label">TOKENS SPENT</span>
        <span className="meter__value" aria-hidden="true">{fmt(shown)}</span>
        <span className="visually-hidden">{fmt(tokens.total)} tokens</span>
      </div>
      <div className="meter__gauge">
        <div className={`meter__bar meter__bar--${level}`} role="meter" aria-label="Share of the run's token budget"
             aria-valuemin={0} aria-valuemax={tokens.budget} aria-valuenow={tokens.total}>
          {Array.from({ length: SEGMENTS }, (_, i) => (
            <span key={i} className={`meter__seg${i < filled ? " meter__seg--on" : ""}` +
              (working && i === filled - 1 ? " meter__seg--tip" : "")} />
          ))}
        </div>
        <div className="meter__detail">
          <span>in {fmt(tokens.input)}</span>
          <span>out {fmt(tokens.output)}</span>
          <span>{usd(tokens.cost_usd)}</span>
          <span className="meter__budget">budget {fmt(tokens.budget)}</span>
        </div>
      </div>
    </section>
  );
}

function useCountUp(target: number, instant: boolean): number {
  const [value, setValue] = useState(target);
  const from = useRef(target);
  useEffect(() => {
    if (instant) { setValue(target); from.current = target; return; }
    const begin = from.current;
    let raf = 0, start: number | null = null;
    const tick = (now: number) => {
      start ??= now;  // frame time, not performance.now(): the two clocks can disagree
      const t = Math.min(1, Math.max(0, (now - start) / 700));
      const v = begin + (target - begin) * (1 - (1 - t) ** 3);
      from.current = v;
      setValue(v);
      if (t < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, instant]);
  return value;
}
