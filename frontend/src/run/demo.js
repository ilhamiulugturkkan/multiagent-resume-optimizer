// A scripted run for the landing page and the design preview: no sign-in, no API calls.
import { useCallback, useEffect, useRef, useState } from "react";
import { spentOn } from "./derive";
// USD per million tokens, as the backend prices them: fast = parser and job analyst, strong = the rest
const PRICE = { fast: [0.1, 0.5], strong: [2, 10] };
const spend = (tier, input, output) => ({ tokens: { input, output, cost_usd: (input * PRICE[tier][0] + output * PRICE[tier][1]) / 1e6 } });
export const TOKEN_BUDGET = 200_000;
function totalOf(events) {
    const t = { input: 0, output: 0, total: 0, cost_usd: 0, budget: TOKEN_BUDGET };
    for (const e of events) {
        const s = spentOn(e);
        if (s) {
            t.input += s.input;
            t.output += s.output;
            t.cost_usd += s.cost_usd;
        }
    }
    return { ...t, total: t.input + t.output };
}
const UNTIL_REVIEW = [
    { wait: 2600, node: "parser", data: { bullets: 14, ...spend("fast", 5200, 1900) } },
    { wait: 1400, node: "job_analyst", data: { requirements: 9, title: "Data Analyst", ...spend("fast", 2100, 600) } },
    { wait: 3200, node: "gap_analyzer", data: { score: 55, matched: 5, weak: 4, missing: 2, ...spend("strong", 7400, 2300) } },
    { wait: 3400, node: "rewriter", data: { drafted: 6, ...spend("strong", 8800, 2100) } },
    { wait: 2800, node: "critic", data: { pass: 1, flagged: 3, ...spend("strong", 9600, 1400) } },
    { wait: 2600, node: "revise", data: { revised: 2, withdrawn: 1, ...spend("strong", 4100, 900) } },
    { wait: 2600, node: "critic", data: { pass: 2, flagged: 2, ...spend("strong", 6200, 1000) } },
    { wait: 2400, node: "revise", data: { revised: 2, ...spend("strong", 3500, 700) } },
    { wait: 2600, node: "critic", data: { pass: 3, flagged: 2, ...spend("strong", 5800, 900) } },
    { wait: 900, node: "finalize", data: { accepted: 3, pending: 2 } },
];
export const DEMO_PENDING = [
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
export const DEMO_DRAFT = {
    name: "Alex Morgan",
    sections: [
        { key: "summary", title: "Summary", items: [{ id: "summary", text: "Data science student with internship experience in analytics and machine learning." }] },
        {
            key: "experience",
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
            key: "projects",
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
        { key: "skills", title: "Skills", items: ["Python", "SQL", "R", "pandas", "scikit-learn", "Git"].map((t, i) => ({ id: `skill${i}`, text: t })) },
        { key: "education", title: "Education", entries: [{ heading: "B.S. in Computer Science", detail: "State University", dates: "expected May 2027", bullets: [] }] },
    ],
};
// Hard skills: must-haves weigh 2, nice-to-haves 1; partly met counts half. 6/11 before.
function demoReport(decisions) {
    const sql = decisions.rw1;
    const req = (text, kind, must, before, after = before, why = []) => ({ text, kind, must, before, after, why });
    return {
        score_before: 55,
        score_after: sql ? 64 : 55,
        requirements: [
            req("Python", "hard", true, "matched", "matched", ["Built a Python churn model that flagged at-risk accounts every week"]),
            req("SQL", "hard", true, "weak", sql ? "matched" : "weak", sql
                ? ["Cut weekly reporting cost 10% by automating SQL reports"]
                : ["SQL is listed in Skills, but no bullet shows you using it"]),
            req("Tableau or another BI tool", "hard", true, "missing"),
            req("Statistics", "hard", true, "matched", "matched", ["Analyzed survey data from 2,000 respondents in R"]),
            req("R", "hard", false, "matched", "matched", ["Analyzed survey data from 2,000 respondents in R"]),
            req("A/B testing", "hard", false, "missing"),
            req("Airflow", "hard", false, "missing"),
            req("Communicate results to stakeholders", "soft", true, "matched", "matched", ["Presented findings to the operations team every sprint"]),
            req("Teamwork", "soft", false, "weak", "weak", ["Helped with a dashboard for the 12 lab members"]),
        ],
        changes: [
            { before: ["Made a churn model in Python, it flagged at-risk accounts weekly"], after: "Built a Python churn model that flagged at-risk accounts every week", how: "auto", for: ["Python"] },
            { before: ["Used R to analyze survey data from 2,000 respondents"], after: "Analyzed survey data from 2,000 respondents in R", how: "auto", for: ["Statistics", "R"] },
            { before: ["Course recommender using collaborative filtering (Python, pandas)"], after: "Recommended courses with collaborative filtering in Python and pandas", how: "auto", for: ["Python"] },
            ...DEMO_PENDING.filter((p) => decisions[p.rewrite_id]).map((p) => ({ before: p.sources, after: p.new_text, how: "approved", for: p.rewrite_id === "rw1" ? ["SQL"] : ["Tableau or another BI tool"] })),
        ],
        declined: DEMO_PENDING.filter((p) => !decisions[p.rewrite_id]).map((p) => ({ before: p.sources, rewrite: p.new_text, why: p.why })),
        withdrawn: [{ before: ["Presented findings to the operations team every sprint"],
                rewrite: "Presented findings to company executives every sprint", why: ['adds a fact: "company executives"'] }],
        dropped: 0,
    };
}
export function useDemoRun({ loop = false, autoDecide = false } = {}) {
    const [events, setEvents] = useState([]);
    const [status, setStatus] = useState("running");
    const [round, setRound] = useState(0);
    const [report, setReport] = useState(null);
    const timers = useRef([]);
    const later = (ms, fn) => { timers.current.push(window.setTimeout(fn, ms)); };
    const clear = () => { timers.current.forEach(clearTimeout); timers.current = []; };
    const push = (node, data) => setEvents((ev) => [...ev, { seq: ev.length, node, message: "", data }]);
    const restart = useCallback(() => {
        clear();
        setEvents([]);
        setReport(null);
        setStatus("running");
        setRound((r) => r + 1);
    }, []);
    const decide = useCallback((decisions) => {
        const approved = Object.values(decisions).filter(Boolean).length;
        setStatus("running");
        later(900, () => push("confirm", { approved, rejected: Object.keys(decisions).length - approved }));
        const r = demoReport(decisions);
        later(3600, () => push("assemble", {}));
        later(6200, () => push("rescore", { score: r.score_after, ...spend("strong", 6900, 2100) }));
        later(6700, () => { setReport(r); setStatus("done"); });
        if (loop)
            later(12500, restart);
    }, [loop, restart]);
    useEffect(() => {
        let t = 0;
        for (const step of UNTIL_REVIEW) {
            t += step.wait;
            later(t, () => push(step.node, step.data));
        }
        later(t + 700, () => setStatus("awaiting_confirmation"));
        if (autoDecide)
            later(t + 6000, () => decide({ rw1: true, rw4: false }));
        return clear;
    }, [round, autoDecide, decide]);
    const snapshot = {
        status, events,
        pending: status === "awaiting_confirmation" ? DEMO_PENDING : null,
        draft: status === "awaiting_confirmation" ? DEMO_DRAFT : null,
        tokens: totalOf(events),
        report: status === "done" ? report : null,
        error: null,
    };
    return { snapshot, decide, restart };
}
