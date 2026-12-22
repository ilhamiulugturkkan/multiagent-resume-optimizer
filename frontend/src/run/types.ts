// The shapes the API sends. `data` on progress events is what the narration reads.

export type Node =
  | "parser" | "job_analyst" | "gap_analyzer" | "rewriter" | "critic"
  | "revise" | "finalize" | "confirm" | "assemble";

export type RunStatus = "running" | "awaiting_confirmation" | "done" | "failed";

export type ProgressEvent = {
  seq: number;
  node: Node;
  message: string;
  data: Record<string, unknown>;
};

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

export type DraftEntry = { heading: string; detail?: string; dates?: string; bullets: DraftBullet[] };
export type DraftSection = { title: string; entries?: DraftEntry[]; lines?: string[] };
export type DraftResume = { name: string; sections: DraftSection[] };

export type RunSnapshot = {
  status: RunStatus;
  events: ProgressEvent[];
  pending: PendingRewrite[] | null;
  draft: DraftResume | null;
  error: string | null;
};
