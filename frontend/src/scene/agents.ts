// Who sits where in the workshop, and what each agent does.
import type { AgentId, LinkId } from "../run/derive";
import {
  ASSEMBLER_PROP, CRITIC_PROP, GAP_PROP, JOB_PROP, PARSER_PROP, REWRITER_PROP, YOU_PROP,
  type Grid,
} from "../pixel/sprites";

export type Agent = {
  id: AgentId;
  name: string;
  x: number;
  y: number;
  body: Record<string, string>; // robot recolor; ignored for the human
  human?: boolean;
  prop: Grid[];
  role: string;
};

// The scene is 340×128 art pixels, drawn about 3.5× on a wide screen.
export const SCENE_W = 340;
export const SCENE_H = 128;
const ROW = 52;

export const AGENTS: Agent[] = [
  { id: "parser", name: "PARSER", x: 6, y: 14, body: { B: "g", D: "G" }, prop: PARSER_PROP,
    role: "Reads your PDF, scanned pages included, and splits it into sections and bullets." },
  { id: "job", name: "JOB ANALYST", x: 6, y: 90, body: { B: "y", D: "Y" }, prop: JOB_PROP,
    role: "Pulls the must-have and nice-to-have skills, keywords and seniority out of the job post." },
  { id: "gap", name: "GAP ANALYZER", x: 60, y: ROW, body: { B: "t", D: "T" }, prop: GAP_PROP,
    role: "Weighs the two: which bullets already fit, which are weak, which requirements are missing. At the end, scores the finished resume again." },
  { id: "rewriter", name: "REWRITER", x: 112, y: ROW, body: { B: "s", D: "S" }, prop: REWRITER_PROP,
    role: "Rephrases weak bullets for the job, using only facts that are already in your resume." },
  { id: "critic", name: "CRITIC", x: 164, y: ROW, body: { B: "r", D: "R" }, prop: CRITIC_PROP,
    role: "Checks every rewrite for invented facts and keyword stuffing. Failures go back to Rewriter, up to 3 times." },
  { id: "you", name: "YOU", x: 216, y: ROW, body: {}, human: true, prop: YOU_PROP,
    role: "Anything Critic still doubts waits for you: keep what you wrote, or take the rewrite." },
  { id: "assembler", name: "ASSEMBLER", x: 268, y: ROW, body: { B: "w", D: "W" }, prop: ASSEMBLER_PROP,
    role: "Applies the rewrites, reorders bullets and sections for the job, and prints a DOCX." },
];

export const agentById = Object.fromEntries(AGENTS.map((a) => [a.id, a])) as Record<AgentId, Agent>;

export const PASS_LABEL = { x: 153, y: ROW - 7 };
export const OUTPUT = { x: 320, y: ROW + 4 };

type Pt = readonly [number, number];
const MID = ROW + 12;

/** Pipes between stations: right angles only, so it stays pixel-crisp. */
export const LINKS: Record<LinkId, Pt[]> = {
  "parser-gap": [[37, 26], [50, 26], [50, MID], [58, MID]],
  "job-gap": [[37, 102], [50, 102], [50, MID], [58, MID]],
  "gap-rewriter": [[91, MID], [110, MID]],
  "rewriter-critic": [[143, MID - 4], [162, MID - 4]],
  "critic-rewriter": [[162, MID + 5], [143, MID + 5]],
  "critic-you": [[195, MID], [214, MID]],
  "you-assembler": [[247, MID], [266, MID]],
  "assembler-output": [[299, MID], [318, MID]],
  // back under the row: the finished resume is scored again
  "assembler-gap": [[283, 87], [283, 93], [75, 93], [75, 87]],
};
