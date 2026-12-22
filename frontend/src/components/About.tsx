import { useEffect, useRef, useState } from "react";
import portrait from "../assets/me-pixel.png";
import { useReducedMotion } from "../scene/motion";

const LINKS: [string, string][] = [
  ["Website", "https://ilhamiulugturkkan.com/"],
  ["LinkedIn", "https://www.linkedin.com/in/ilhami-ulugturkkan-27779720b/"],
  ["GitHub", "https://github.com/ilhamiulugturkkan"],
];

const STATS: [string, string][] = [
  ["CLASS", "Student"],
  ["GUILD", "University of Maryland"],
  ["BUILT", "A lot of stuff"],
  ["STACK", "LangGraph, FastAPI, React"],
];

export function About() {
  const ref = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  const [seen, setSeen] = useState(false);

  // the portrait "loads" the first time the section scrolls into view
  useEffect(() => {
    if (reduced) return setSeen(true);
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { setSeen(true); io.disconnect(); }
    }, { threshold: 0.35 });
    io.observe(el);
    return () => io.disconnect();
  }, [reduced]);

  return (
    <section id="about" ref={ref} className={`about${seen ? " about--seen" : ""}`}>
      <div className="stage__caption"><span className="tag">WHO MADE THIS</span></div>
      <div className="about__card px-box">
        <figure className="about__frame">
          <img src={portrait} width={104} height={82} className="about__img"
               alt="Pixel-art portrait of the author in sunglasses on the National Mall, the Capitol behind" />
          <figcaption className="about__plate">PLAYER 1</figcaption>
        </figure>
        <div className="about__body">
          <h2 className="about__name">Ilhami Ulugturkkan</h2>
          <dl className="about__stats">
            {STATS.map(([k, v], i) => (
              <div key={k} className="about__stat" style={{ animationDelay: `${0.9 + i * 0.18}s` }}>
                <dt>{k}</dt><dd>{v}</dd>
              </div>
            ))}
          </dl>
          <p className="about__bio">
            I built this because I was sick of other optimizers and their limits. Now I have
            an unlimited one.
          </p>
          <p className="about__bio about__bio--joke">
            You get 3 runs a day, though. Player 1 has infinite lives; Player 1's credit card does not.
          </p>
          <div className="about__links">
            {LINKS.map(([label, href]) => (
              <a key={label} className="btn btn--small btn--ghost" href={href} target="_blank" rel="noopener noreferrer">
                {label}
              </a>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
