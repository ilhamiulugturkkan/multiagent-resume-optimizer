// What a finished run did: the score and why, every change, what was refused, the user's calls.
import type { MatchStatus, RunReport } from "../run/types";

const LABEL: Record<MatchStatus, string> = { matched: "MET", weak: "PARTLY", missing: "MISSING" };
const GROUPS: { status: MatchStatus; title: string; empty: string; note?: string }[] = [
  { status: "matched", title: "Met", empty: "None yet." },
  { status: "weak", title: "Partly met", empty: "None.",
    note: "Your resume touches these, but no bullet clearly shows them. Adding a real example would help." },
  { status: "missing", title: "Missing", empty: "Nothing missing.",
    note: "Nothing in your resume shows these. If you have the experience, add it yourself: the optimizer won't invent it." },
];

type Requirement = RunReport["requirements"][number];

function ScoreBar({ label, value, tone }: { label: string; value: number; tone: "before" | "after" }) {
  return (
    <div className={`score score--${tone}`}>
      <span className="score__label">{label}</span>
      <span className="score__track" aria-hidden="true"><span className="score__fill" style={{ width: `${value}%` }} /></span>
      <span className="score__value">{value}</span>
    </div>
  );
}

function RequirementRow({ r }: { r: Requirement }) {
  const moved = r.before !== r.after;
  return (
    <li className="req">
      <div className="req__head">
        <span className="req__text">{r.text}</span>
        <span className="req__tags">
          <span className={`tag ${r.must ? "tag--must" : ""}`}>{r.must ? "MUST" : "NICE"}</span>
          {r.kind === "soft" && <span className="tag tag--soft">NOT SCORED</span>}
          {moved && <span className="tag tag--up">WAS {LABEL[r.before]}</span>}
        </span>
      </div>
      {r.why.length > 0 && (
        <ul className="req__why">{r.why.map((w, i) => <li key={i}>{w}</li>)}</ul>
      )}
    </li>
  );
}

function Was({ lines }: { lines: string[] }) {
  return <>{lines.map((t, i) => <p key={i} className="change__was"><span className="change__k">WAS</span><s>{t}</s></p>)}</>;
}

export function Report({ report }: { report: RunReport }) {
  const after = report.score_after ?? report.score_before;
  const delta = after - report.score_before;
  const hard = report.requirements.filter((r) => r.kind === "hard");
  const missingMust = hard.filter((r) => r.must && r.after === "missing").length;

  return (
    <section className="card report" aria-labelledby="report-title">
      <h2 id="report-title" className="card__title">Run report</h2>

      <h3 className="report__h">Match score</h3>
      <div className="report__scores">
        <ScoreBar label="BEFORE" value={report.score_before} tone="before" />
        {report.score_after !== null && <ScoreBar label="AFTER" value={after} tone="after" />}
      </div>
      <p className="report__verdict">
        {report.score_after === null ? "This run finished before final scoring was added, so only the first score is shown."
          : delta > 0 ? `Up ${delta} points: the rewrites made more of your real experience visible to this job.`
          : delta < 0 ? `Down ${-delta} points: on the final wording, Gap Analyzer judged some requirements a weaker match. Check the list below.`
          : "Same score: the rewrites read better, but every requirement kept the match it had."}
        {missingMust > 0 && ` ${missingMust} must-have ${missingMust === 1 ? "skill is" : "skills are"} still missing. No rewrite can add ${missingMust === 1 ? "it" : "them"}, because the optimizer never invents experience.`}
      </p>
      <p className="report__how">
        How it's scored: only hard skills count. A must-have weighs twice a nice-to-have.
        Met counts in full, partly met counts half, missing counts nothing. Soft skills are listed but not scored.
      </p>

      <h3 className="report__h">Requirements</h3>
      <div className="report__groups">
        {GROUPS.map((g) => {
          const rows = report.requirements.filter((r) => r.after === g.status);
          return (
            <div key={g.status} className={`req-group req-group--${g.status}`}>
              <h4 className="req-group__title">{g.title} <span className="req-group__n">{rows.length}</span></h4>
              {rows.length ? <ul className="req-list">{rows.map((r, i) => <RequirementRow key={i} r={r} />)}</ul>
                : <p className="hint">{g.empty}</p>}
              {rows.length > 0 && g.note && <p className="hint req-group__note">{g.note}</p>}
            </div>
          );
        })}
      </div>

      <h3 className="report__h">What changed <span className="req-group__n">{report.changes.length}</span></h3>
      {report.changes.length === 0 ? <p className="hint">Nothing: your resume went out as you wrote it, reordered for the job.</p> : (
        <ul className="changes">
          {report.changes.map((c, i) => (
            <li key={i} className="change">
              <span className={`tag ${c.how === "approved" ? "tag--you" : ""}`}>{c.how === "approved" ? "YOU APPROVED" : "PASSED CRITIC"}</span>
              <Was lines={c.before} />
              <p className="change__now"><span className="change__k">NOW</span>{c.after}</p>
              {c.for.length > 0 && <p className="change__for">For: {c.for.join(", ")}</p>}
            </li>
          ))}
        </ul>
      )}

      {report.declined.length > 0 && <>
        <h3 className="report__h">You kept the original <span className="req-group__n">{report.declined.length}</span></h3>
        <ul className="changes">
          {report.declined.map((d, i) => (
            <li key={i} className="change">
              <span className="tag tag--you">YOU DECLINED</span>
              {d.before.map((t, j) => <p key={j} className="change__now"><span className="change__k">KEPT</span>{t}</p>)}
              <p className="change__was"><span className="change__k">OFFER</span><s>{d.rewrite}</s></p>
              {d.why.length > 0 && <p className="change__for">Critic's doubts: {d.why.join("; ")}</p>}
            </li>
          ))}
        </ul>
      </>}

      {report.withdrawn.length > 0 && <>
        <h3 className="report__h">Refused by Critic <span className="req-group__n">{report.withdrawn.length}</span></h3>
        <ul className="changes">
          {report.withdrawn.map((w, i) => (
            <li key={i} className="change">
              <span className="tag tag--no">WITHDRAWN</span>
              {w.before.map((t, j) => <p key={j} className="change__now"><span className="change__k">KEPT</span>{t}</p>)}
              <p className="change__was"><span className="change__k">DRAFT</span><s>{w.rewrite}</s></p>
              {w.why.length > 0 && <p className="change__for">Why: {w.why.join("; ")}</p>}
            </li>
          ))}
        </ul>
      </>}

      {report.dropped > 0 && (
        <p className="hint report__dropped">
          {report.dropped} more {report.dropped === 1 ? "draft was" : "drafts were"} thrown out by automatic text checks before Critic saw {report.dropped === 1 ? "it" : "them"}.
        </p>
      )}
    </section>
  );
}
