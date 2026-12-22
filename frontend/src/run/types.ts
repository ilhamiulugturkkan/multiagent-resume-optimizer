// The shapes the API sends. `data` on progress events is what the narration reads.

export type Node =
  | "parser" | "job_analyst" | "gap_analyzer" | "rewriter" | "critic"
  | "revise" | "finalize" | "confirm" | "assemble" | "rescore";

export type RunStatus = "running" | "awaiting_confirmation" | "done" | "failed";

export type ProgressEvent = {
  seq: number;
  node: Node;
  message: string;
  data: Record<string, unknown>;
};

// What one step used; on progress events from nodes that call an LLM.
export type TokenSpend = { input: number; output: number; cost_usd: number };
// The run's total so far, and the ceiling one run may use.
export type RunTokens = { input: number; output: number; total: number; cost_usd: number; budget: number };

export type PendingRewrite = {
  rewrite_id: string;
  new_text: string;
  sources: string[]; // the original bullet(s) it replaces
  why: string[]; // the critic's remaining doubts
};

export type DraftBullet = {
  id: string;
  text: string;
  was?: string[]; // set when an accepted rewrite replaced the original
  pending?: string; // rewrite id waiting for the user's decision
};

export type DraftEntry = { heading: string; detail?: string | null; dates?: string | null; bullets: DraftBullet[] };
// entries for experience, education, projects; items for the rest (summary, skills, ...)
export type DraftSection = { key: string; title: string; entries?: DraftEntry[]; items?: DraftBullet[] };
export type DraftResume = { name: string; contact?: string; sections: DraftSection[] };

export type MatchStatus = "matched" | "weak" | "missing";
// What a finished run did: GET /runs/{id} once it's done.
export type RunReport = {
  score_before: number;
  score_after: number | null; // null for runs finished before the final rescore existed
  requirements: { text: string; kind: "hard" | "soft"; must: boolean; before: MatchStatus; after: MatchStatus; why: string[] }[];
  changes: { before: string[]; after: string; how: "approved" | "auto"; for: string[] }[];
  declined: { before: string[]; rewrite: string; why: string[] }[]; // the user kept the original
  withdrawn: { before: string[]; rewrite: string; why: string[] }[]; // Critic refused, Rewriter gave up
  dropped: number; // drafts the text checks threw out before Critic saw them
};

export type RunSnapshot = {
  status: RunStatus;
  events: ProgressEvent[];
  pending: PendingRewrite[] | null;
  draft: DraftResume | null;
  tokens: RunTokens;
  report: RunReport | null;
  error: string | null;
};

// GET /runs/{id}, and the stream's final "status" event.
export type RunView = {
  run_id: string;
  status: RunStatus;
  tokens: RunTokens;
  pending: PendingRewrite[] | null;
  draft: DraftResume | null;
  report: RunReport | null;
  error: string | null;
};
