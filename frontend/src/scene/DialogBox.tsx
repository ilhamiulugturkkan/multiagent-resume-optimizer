// The narrator: an RPG-style text box, voiced by whichever agent is speaking.
import { useEffect, useState } from "react";
import { Sprite } from "../pixel/Sprite";
import { HUMAN, HUMAN_FACE, ROBOT, ROBOT_FACE } from "../pixel/sprites";
import type { Line } from "../run/derive";
import { agentById } from "./agents";
import { useReducedMotion } from "./motion";
import { fmt } from "./TokenMeter";

type Props = { lines: Line[]; showLog?: boolean };

export function DialogBox({ lines, showLog = true }: Props) {
  const reduced = useReducedMotion();
  const line = lines[lines.length - 1];
  const shown = useTypewriter(line?.text ?? "", reduced);
  const [open, setOpen] = useState(false);
  if (!line) return null;
  const agent = agentById[line.speaker];
  const typing = shown.length < line.text.length;

  return (
    <section className="dialog" aria-label="What the agents are doing">
      <div className="dialog__box">
        <Portrait id={line.speaker} />
        <div className="dialog__body">
          <div className="dialog__name">
            {agent.name}
            {line.tokens !== undefined && <span className="dialog__tokens">{fmt(line.tokens)} tokens</span>}
          </div>
          <p className="dialog__text">
            {shown}
            <span className={`dialog__cursor${typing ? "" : " dialog__cursor--blink"}`} aria-hidden="true" />
          </p>
          <p className="visually-hidden" aria-live="polite">{line.text}</p>
        </div>
      </div>
      {showLog && lines.length > 1 && (
        <div className="dialog__log">
          <button className="link-button" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
            {open ? "Hide" : "Show"} everything so far ({lines.length})
          </button>
          {open && (
            <ol className="log">
              {lines.map((l, i) => (
                <li key={i}>
                  <span className="log__who">{agentById[l.speaker].name}</span> {l.text}
                  {l.tokens !== undefined && <span className="log__tokens"> ({fmt(l.tokens)} tokens)</span>}
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </section>
  );
}

function Portrait({ id }: { id: Line["speaker"] }) {
  const agent = agentById[id];
  const head = agent.human ? HUMAN.slice(0, 10) : ROBOT.slice(0, 10);
  const face = (agent.human ? HUMAN_FACE : ROBOT_FACE).open;
  return (
    <svg viewBox="0 0 16 10" className="dialog__portrait" shapeRendering="crispEdges" aria-hidden="true">
      <Sprite grid={head} recolor={agent.body} overlay={face} />
    </svg>
  );
}

function useTypewriter(text: string, instant: boolean): string {
  const [count, setCount] = useState(instant ? text.length : 0);
  useEffect(() => {
    if (instant) { setCount(text.length); return; }
    setCount(0);
    const id = window.setInterval(() => {
      setCount((c) => {
        if (c >= text.length) { clearInterval(id); return c; }
        return c + 1;
      });
    }, 22);
    return () => clearInterval(id);
  }, [text, instant]);
  return text.slice(0, count);
}
