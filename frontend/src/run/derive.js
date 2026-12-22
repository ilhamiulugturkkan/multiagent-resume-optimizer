export const MAX_PASSES = 3;
const num = (e, key) => Number(e?.data[key] ?? 0);
const str = (e, key) => String(e?.data[key] ?? "");
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
function lastOf(events, nodes) {
    for (let i = events.length - 1; i >= 0; i--)
        if (nodes.includes(events[i].node))
            return events[i];
    return undefined;
}
export function deriveScene(events, status) {
    const seen = (n) => events.some((e) => e.node === n);
    const a = {
        parser: "waiting", job: "waiting", gap: "waiting", rewriter: "waiting",
        critic: "waiting", you: "waiting", assembler: "waiting",
    };
    const pass = events.filter((e) => e.node === "critic").length;
    a.parser = seen("parser") ? "done" : "working";
    a.job = seen("job_analyst") ? "done" : "working";
    if (a.parser === "done" && a.job === "done")
        a.gap = seen("gap_analyzer") ? "done" : "working";
    if (seen("gap_analyzer"))
        a.rewriter = "working";
    const loop = lastOf(events, ["rewriter", "critic", "revise", "finalize"]);
    if (loop?.node === "rewriter" || loop?.node === "revise") {
        a.rewriter = "done";
        a.critic = "working";
    }
    else if (loop?.node === "critic") {
        const sendsBack = num(loop, "flagged") > 0 && pass < MAX_PASSES;
        a.rewriter = sendsBack ? "working" : "done";
        a.critic = sendsBack ? "done" : "working";
    }
    else if (loop?.node === "finalize") {
        a.rewriter = "done";
        a.critic = "done";
        const waitsForYou = num(loop, "pending") > 0 && !seen("confirm");
        a.you = waitsForYou ? "working" : "done";
        if (!waitsForYou)
            a.assembler = seen("assemble") ? "done" : "working";
    }
    if (seen("assemble") && !seen("rescore"))
        a.gap = "working"; // scores the finished resume
    if (status === "done")
        for (const k of Object.keys(a))
            a[k] = "done";
    if (status === "failed")
        for (const k of Object.keys(a))
            if (a[k] === "working")
                a[k] = "failed";
    const flow = (from, to) => a[from] !== "done" ? "idle" : a[to] === "working" ? "active" : a[to] === "done" ? "done" : "idle";
    const links = {
        "parser-gap": flow("parser", "gap"),
        "job-gap": flow("job", "gap"),
        "gap-rewriter": a.gap === "done" ? (pass === 0 && a.rewriter === "working" ? "active" : "done") : "idle",
        "rewriter-critic": a.critic === "working" ? "active" : pass > 0 ? "done" : "idle",
        "critic-rewriter": pass > 0 && a.rewriter === "working" ? "active" : pass > 1 ? "done" : "idle",
        "critic-you": seen("finalize") ? (a.you === "working" ? "active" : "done") : "idle",
        "you-assembler": flow("you", "assembler"),
        "assembler-output": seen("assemble") || status === "done" ? "done" : "idle",
    };
    return { agents: a, links, pass, output: seen("assemble") || status === "done" };
}
/** The pipes a document travels along when this event arrives. */
export function transfersFor(e, events) {
    const pass = events.filter((x) => x.node === "critic" && x.seq <= e.seq).length;
    switch (e.node) {
        case "parser": return ["parser-gap"];
        case "job_analyst": return ["job-gap"];
        case "gap_analyzer": return ["gap-rewriter"];
        case "rewriter":
        case "revise": return ["rewriter-critic"];
        case "critic": return num(e, "flagged") > 0 && pass < MAX_PASSES ? ["critic-rewriter"] : [];
        case "finalize": return num(e, "pending") > 0 ? ["critic-you"] : ["critic-you", "you-assembler"];
        case "confirm": return ["you-assembler"];
        case "assemble": return ["assembler-output"];
        case "rescore": return [];
    }
}
export function spentOn(e) {
    return e.data.tokens;
}
function lineFor(e, events) {
    const seenBefore = (n) => events.some((x) => x.node === n && x.seq < e.seq);
    switch (e.node) {
        case "parser":
            return { speaker: "parser", text: `I've read your resume: ${plural(num(e, "bullets"), "bullet")} and lines. ` +
                    (seenBefore("job_analyst") ? "Gap Analyzer can start comparing." : "Job Analyst is still on the job post.") };
        case "job_analyst":
            return { speaker: "job", text: `The job post asks for ${plural(num(e, "requirements"), "skill")} (${str(e, "title")}). ` +
                    (seenBefore("parser") ? "Handing both to Gap Analyzer." : "Waiting for Parser to finish.") };
        case "gap_analyzer":
            return { speaker: "gap", text: `Match score: ${num(e, "score")}/100. ${plural(num(e, "matched"), "bullet")} already fit, ` +
                    `${num(e, "weak")} could fit better, and ${plural(num(e, "missing"), "requirement")} ${num(e, "missing") === 1 ? "isn't" : "aren't"} covered. Rewriter, your turn.` };
        case "rewriter":
            return { speaker: "rewriter", text: `I drafted ${plural(num(e, "drafted"), "rewrite")}, using only facts already in your resume. Critic, check them.` };
        case "critic": {
            const p = num(e, "pass"), f = num(e, "flagged");
            if (f === 0)
                return { speaker: "critic", text: `Pass ${p}: every rewrite holds up. Nothing was invented.` };
            if (p >= MAX_PASSES)
                return { speaker: "critic", text: `Pass ${p}, the last one: I still doubt ${plural(f, "rewrite")}. The human decides those.` };
            return { speaker: "critic", text: `Pass ${p}: I flagged ${plural(f, "rewrite")}. Sending ${f === 1 ? "it" : "them"} back to Rewriter.` };
        }
        case "revise":
            return { speaker: "rewriter", text: `Revised ${plural(num(e, "revised"), "rewrite")}. Back to Critic for another look.` };
        case "finalize": {
            const ok = num(e, "accepted"), wait = num(e, "pending");
            return { speaker: "critic", text: `${plural(ok, "rewrite")} accepted. ` +
                    (wait ? `${plural(wait, "rewrite")} ${wait === 1 ? "needs" : "need"} your decision.` : "Nothing needs your decision.") };
        }
        case "confirm":
            return { speaker: "assembler", text: `Thanks. ${num(e, "approved")} approved, ${num(e, "rejected")} kept as you wrote ${num(e, "rejected") === 1 ? "it" : "them"}. Building your resume now.` };
        case "assemble":
            return { speaker: "assembler", text: "Built. Bullets and sections are reordered for this job. Gap Analyzer, score the final version." };
        case "rescore": {
            const before = num(events.find((x) => x.node === "gap_analyzer"), "score"), after = num(e, "score");
            return { speaker: "gap", text: after === before
                    ? `Final score: ${after}/100, the same as before. The rewrites read better but didn't change which requirements you meet. Full report below.`
                    : `Final score: ${before} → ${after}/100. The full report is below: what changed, and what's still missing.` };
        }
    }
}
export function narrate(events, status, error, pendingCount) {
    const lines = [{ speaker: "parser", text: "Got your files. I'm reading your resume while Job Analyst studies the job post." }];
    for (const e of events) {
        const line = lineFor(e, events);
        const spent = spentOn(e);
        if (line)
            lines.push(spent ? { ...line, tokens: spent.input + spent.output } : line);
    }
    if (status === "awaiting_confirmation") {
        lines.push({ speaker: "you", text: `Your turn: ${plural(pendingCount, "rewrite")} ${pendingCount === 1 ? "is" : "are"} highlighted in your resume below. Keep what you wrote, or take the rewrite.` });
    }
    if (status === "failed") {
        const scene = deriveScene(events, status);
        const who = Object.keys(scene.agents).find((k) => scene.agents[k] === "failed") ?? "parser";
        lines.push({ speaker: who, text: error ?? "Something went wrong. Please try again." });
    }
    return lines;
}
