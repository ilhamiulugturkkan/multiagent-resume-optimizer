import { Show, SignInButton } from "@clerk/react";
import { useState } from "react";
import { About } from "../components/About";
import { Link } from "../router";
import { useDemoRun } from "../run/demo";
import { deriveScene, narrate, type AgentId } from "../run/derive";
import { agentById } from "../scene/agents";
import { DialogBox } from "../scene/DialogBox";
import { TokenMeter } from "../scene/TokenMeter";
import { Workshop } from "../scene/Workshop";

export function Landing() {
  // the workshop plays a sample run on repeat; clicking an agent explains it instead
  const { snapshot } = useDemoRun({ loop: true, autoDecide: true });
  const [selected, setSelected] = useState<AgentId | null>(null);
  const scene = deriveScene(snapshot.events, snapshot.status);
  const lines = selected
    ? [{ speaker: selected, text: agentById[selected].role }]
    : narrate(snapshot.events, snapshot.status, null, 2);

  return (
    <>
      <section className="hero">
        <h1 className="hero__title">
          Tailor your resume to any job.
          <br />
          <span className="hero__accent">It never adds a fact you didn't write.</span>
        </h1>
        <p className="hero__lead">
          A team of AI agents reads your resume and the job post, finds the gaps, rewrites weak
          bullets, and checks every claim against what you wrote. You decide anything they're unsure about.
        </p>
        <div className="hero__actions">
          <Show when="signed-out" fallback={<Link to="/new" className="btn">Start a run</Link>}>
            <SignInButton mode="modal" forceRedirectUrl="/new">
              <button className="btn">Start: sign in</button>
            </SignInButton>
          </Show>
          <Link to="/runs/demo" className="btn btn--ghost">Watch a sample run</Link>
        </div>
      </section>

      <section id="how" className="stage">
        <div className="stage__caption">
          <span className="tag">SAMPLE RUN</span>
          <span>Click any agent to see what it does.</span>
          {selected && (
            <button className="link-button" onClick={() => setSelected(null)}>Back to the run</button>
          )}
        </div>
        <TokenMeter tokens={snapshot.tokens} working={snapshot.status === "running"} />
        <Workshop scene={scene} events={snapshot.events} selected={selected} onSelect={setSelected} />
        <DialogBox lines={lines} showLog={false} />
      </section>

      <section className="rules">
        <article className="card">
          <h2 className="card__title">Never invents facts</h2>
          <p>Agents point at your bullets by id instead of copying text. Code checks every id,
            so a rewrite can't quietly bring in a skill, number or title you never wrote.</p>
        </article>
        <article className="card">
          <h2 className="card__title">You make the hard calls</h2>
          <p>If Critic still doubts a rewrite after three passes, it isn't applied. It waits,
            highlighted in your resume, until you keep yours or take the new one.</p>
        </article>
        <article className="card">
          <h2 className="card__title">Gone in 12 hours</h2>
          <p>Your resume, the job post and every result are deleted automatically after
            12 hours. You can delete a run sooner yourself.</p>
        </article>
      </section>

      <About />
    </>
  );
}
