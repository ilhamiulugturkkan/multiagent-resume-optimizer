// A scripted run for the landing page and the design preview: no sign-in, no API calls.
import { useCallback, useEffect, useRef, useState } from "react";
import type { DraftResume, Node, PendingRewrite, ProgressEvent, RunSnapshot, RunStatus } from "./types";

type Step = { wait: number; node: Node; data: Record<string, unknown> };

const UNTIL_REVIEW: Step[] = [
  { wait: 2600, node: "parser", data: { bullets: 14 } },
  { wait: 1400, node: "job_analyst", data: { requirements: 9, title: "Data Analyst" } },
  { wait: 3200, node: "gap_analyzer", data: { score: 58, matched: 5, weak: 4, missing: 2 } },
  { wait: 3400, node: "rewriter", data: { drafted: 5 } },
  { wait: 2800, node: "critic", data: { pass: 1, flagged: 3 } },
  { wait: 2600, node: "revise", data: { revised: 3 } },
  { wait: 2600, node: "critic", data: { pass: 2, flagged: 2 } },
  { wait: 2400, node: "revise", data: { revised: 2 } },
  { wait: 2600, node: "critic", data: { pass: 3, flagged: 2 } },
  { wait: 900, node: "finalize", data: { accepted: 3, pending: 2 } },
];

export const DEMO_PENDING: PendingRewrite[] = [
  {
    rewrite_id: "rw1",
    new_text: "Cut weekly reporting cost 10% by automating SQL reports",
    sources: ["Cut reporting cost 10%"],
    why: ['"automating SQL reports" isn\'t in the original bullet'],
  },
  {
    rewrite_id: "rw4",
    new_text: "Built a Tableau dashboard used by 12 lab members",
    sources: ["Helped with a dashboard for the 12 lab members"],
    why: ['"Built" claims more than "Helped with"', '"Tableau" isn\'t anywhere in your resume'],
  },
];

export const DEMO_DRAFT: DraftResume = {
  name: "Alex Morgan",
  sections: [
    { title: "Summary", lines: ["Data science student with internship experience in analytics and machine learning."] },
    {
      title: "Experience",
      entries: [
        {
          heading: "Data Analyst Intern", detail: "Northwind Logistics", dates: "Jun 2025 – Aug 2025",
          bullets: [
            { id: "exp0-b0", text: "Built a Python churn model that flagged at-risk accounts every week",
              was: ["Made a churn model in Python, it flagged at-risk accounts weekly"] },
            { id: "exp0-b1", text: "Cut reporting cost 10%", pending: "rw1" },
            { id: "exp0-b2", text: "Presented findings to the operations team every sprint" },
          ],
        },
        {
          heading: "Research Assistant", detail: "University Social Science Lab", dates: "Sep 2024 – May 2025",
          bullets: [
            { id: "exp1-b0", text: "Analyzed survey data from 2,000 respondents in R",
              was: ["Used R to analyze survey data from 2,000 respondents"] },
            { id: "exp1-b1", text: "Helped with a dashboard for the 12 lab members", pending: "rw4" },
          ],
        },
      ],
    },
    {
      title: "Projects",
      entries: [
        {
          heading: "Course Recommender", detail: "Personal project", dates: "2025",
          bullets: [
            { id: "proj0-b0", text: "Recommended courses with collaborative filtering in Python and pandas",
              was: ["Course recommender using collaborative filtering (Python, pandas)"] },
          ],
        },
      ],
    },
    { title: "Skills", lines: ["Python, SQL, R, pandas, scikit-learn, Git"] },
    { title: "Education", lines: ["B.S. Computer Science, State University, expected May 2027"] },
  ],
};

type Options = { loop?: boolean; autoDecide?: boolean };

export function useDemoRun({ loop = false, autoDecide = false }: Options = {}) {
  const [events, setEvents] = useState<ProgressEvent[]>([]);
  const [status, setStatus] = useState<RunStatus>("running");
  const [round, setRound] = useState(0);
  const timers = useRef<number[]>([]);

  const later = (ms: number, fn: () => void) => { timers.current.push(window.setTimeout(fn, ms)); };
  const clear = () => { timers.current.forEach(clearTimeout); timers.current = []; };
  const push = (node: Node, data: Record<string, unknown>) =>
    setEvents((ev) => [...ev, { seq: ev.length, node, message: "", data }]);

  const restart = useCallback(() => {
    clear();
    setEvents([]);
    setStatus("running");
    setRound((r) => r + 1);
  }, []);

  const decide = useCallback((decisions: Record<string, boolean>) => {
    const approved = Object.values(decisions).filter(Boolean).length;
    setStatus("running");
    later(900, () => push("confirm", { approved, rejected: Object.keys(decisions).length - approved }));
    later(3600, () => push("assemble", {}));
    later(4100, () => setStatus("done"));
    if (loop) later(10000, restart);
  }, [loop, restart]);

  useEffect(() => {
    let t = 0;
    for (const step of UNTIL_REVIEW) {
      t += step.wait;
      later(t, () => push(step.node, step.data));
    }
    later(t + 700, () => setStatus("awaiting_confirmation"));
    if (autoDecide) later(t + 6000, () => decide({ rw1: true, rw4: false }));
    return clear;
  }, [round, autoDecide, decide]);

  const snapshot: RunSnapshot = {
    status, events,
    pending: status === "awaiting_confirmation" ? DEMO_PENDING : null,
    draft: status === "awaiting_confirmation" ? DEMO_DRAFT : null,
    error: null,
  };
  return { snapshot, decide, restart };
}
