// Your turn: the draft resume, with the rewrites Critic still doubts highlighted in place.
import { useState } from "react";
import type { DraftBullet, DraftResume, PendingRewrite } from "../run/types";

type Props = { draft: DraftResume; pending: PendingRewrite[]; onSubmit: (decisions: Record<string, boolean>) => void };

const norm = (w: string) => w.toLowerCase().replace(/[^\p{L}\p{N}%+#]/gu, "");
// small words aren't facts; marking them would only add noise
const FILLER = new Set(["a", "an", "the", "by", "for", "with", "to", "of", "in", "on", "at", "and", "from", "as", "via"]);

/** The rewrite, with words that aren't in the original marked: what Critic is worried about. */
function MarkedRewrite({ text, sources }: { text: string; sources: string[] }) {
  const known = new Set(sources.join(" ").split(/\s+/).map(norm));
  return (
    <>
      {text.split(/(\s+)/).map((part, i) =>
        part.trim() && !known.has(norm(part)) && !FILLER.has(norm(part)) ? <mark key={i} className="new-word">{part}</mark> : part,
      )}
    </>
  );
}

export function Review({ draft, pending, onSubmit }: Props) {
  const byId = Object.fromEntries(pending.map((p) => [p.rewrite_id, p]));
  const [decisions, setDecisions] = useState<Record<string, boolean>>({});
  const [open, setOpen] = useState<string | null>(pending[0]?.rewrite_id ?? null);
  const decided = pending.filter((p) => p.rewrite_id in decisions).length;

  const choose = (id: string, useRewrite: boolean) => {
    setDecisions((d) => ({ ...d, [id]: useRewrite }));
    const next = pending.find((p) => p.rewrite_id !== id && !(p.rewrite_id in decisions));
    setOpen(next?.rewrite_id ?? null);
  };

  const renderBullet = (b: DraftBullet) => {
    const p = b.pending ? byId[b.pending] : undefined;
    if (!p) {
      return (
        <li key={b.id} className={`bullet${b.was ? " bullet--rewritten" : ""}`}
            title={b.was ? `You wrote: ${b.was.join(" / ")}` : undefined}>
          {b.text}
          {b.was && <span className="bullet__tag bullet__tag--ok">REWRITTEN</span>}
        </li>
      );
    }
    const choice = decisions[p.rewrite_id];
    const state = choice === undefined ? "open" : choice ? "rewrite" : "original";
    const isOpen = open === p.rewrite_id;
    return (
      <li key={b.id} className={`bullet bullet--pending bullet--${state}`}>
        <button className="bullet__toggle" onClick={() => setOpen(isOpen ? null : p.rewrite_id)} aria-expanded={isOpen}>
          {state === "original" ? p.sources.join(" ") : <MarkedRewrite text={p.new_text} sources={p.sources} />}
          <span className="bullet__tag">
            {state === "open" ? "YOUR CALL" : state === "rewrite" ? "USING REWRITE" : "KEPT YOURS"}
          </span>
        </button>
        {isOpen && (
          <div className="decision">
            <div className="decision__row">
              <span className="decision__label">REWRITE</span>
              <p><MarkedRewrite text={p.new_text} sources={p.sources} /></p>
            </div>
            <div className="decision__row">
              <span className="decision__label">YOU WROTE</span>
              <p>{p.sources.join(" / ")}</p>
            </div>
            <div className="decision__row">
              <span className="decision__label">CRITIC'S DOUBT</span>
              <ul className="decision__why">{p.why.map((w) => <li key={w}>{w}</li>)}</ul>
            </div>
            <div className="decision__actions">
              <button className={`btn btn--small btn--ghost${choice === false ? " btn--chosen" : ""}`}
                      onClick={() => choose(p.rewrite_id, false)}>Keep what I wrote</button>
              <button className={`btn btn--small${choice === true ? " btn--chosen" : ""}`}
                      onClick={() => choose(p.rewrite_id, true)}>Use the rewrite</button>
            </div>
          </div>
        )}
      </li>
    );
  };

  return (
    <section className="review" aria-label="Your decisions">
      <article className="paper">
        <h2 className="paper__name">{draft.name}</h2>
        {draft.sections.map((s) => (
          <section key={s.title} className="paper__section">
            <h3 className="paper__title">{s.title}</h3>
            {s.lines?.map((l) => <p key={l} className="paper__line">{l}</p>)}
            {s.entries?.map((e) => (
              <div key={e.heading + e.dates} className="entry">
                <div className="entry__head">
                  <span><strong>{e.heading}</strong>{e.detail && `, ${e.detail}`}</span>
                  {e.dates && <span className="entry__dates">{e.dates}</span>}
                </div>
                <ul className="bullets">{e.bullets.map(renderBullet)}</ul>
              </div>
            ))}
          </section>
        ))}
      </article>
      <div className="decide-bar">
        <span>{decided} of {pending.length} decided</span>
        <button className="btn" disabled={decided < pending.length} onClick={() => onSubmit(decisions)}>
          Send my decisions
        </button>
      </div>
    </section>
  );
}
