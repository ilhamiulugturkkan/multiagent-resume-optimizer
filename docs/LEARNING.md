## A good distinction between workflows and agents

-> Workflows are systems where LLMs and tools are orchestrated through predefined code paths.

-> Agents, on the other hand, are systems where LLMs dynamically direct their own processes and tool usage, maintaining control over how they accomplish tasks.

When to use agents: Agents can be used for open-ended problems where it’s difficult or impossible to predict the required number of steps, and where you can’t hardcode a fixed path. The LLM will potentially operate for many turns, and you must have some level of trust in its decision-making. Agents' autonomy makes them ideal for scaling tasks in trusted environments.

## Structured outputs and prompt design

Written in https://ilhamiulugturkkan.com/blog/claude-structured-outputs

## Rewriter Agent. Small, but an important point.

A rewrite replaces its source bullets. If it merges bullets from two different jobs, the
new bullet lands under one of them, and facts from the other job move with it. Every word
comes from the resume, but the claim is false. So the rewriter only merges bullets from
the same entry. The summary is the exception: it draws on bullets without replacing them.

## Field order is thinking order

An LLM writes one token at a time, and each token gets one fixed-size forward pass over
everything already written. It can't plan ahead or go back. The only reasoning a decision
can use is what is already on the page. With structured outputs, the JSON keys come out in
schema order, so field order is thinking order: put the reason before the decision.
`{"issues": ..., "reason": ...}` decides first and justifies afterwards;
`{"reason": ..., "issues": ...}` reasons first and decides from it. Extended thinking is
the same trick, hidden before the JSON starts. With it on, a reason field mostly repeats
what the model already worked out. Without it, as with cheap or local models, the reason
field is the only place the model can reason, so the order matters a lot.

What the critic writes, token by token:

```
{"verdicts": [
  {"rewrite_id": "rw0",
   "reason": "Source lists the sandbox limits; the rewrite cuts them.",
   "issues": [
     {"words": "CPU/memory/process limits",
      "type": "dropped_fact",
      "suggested_fix": "Keep '(no network, read-only filesystem, ...)'."}
   ]},
  {"rewrite_id": "rw1",
   "reason": "Same facts, reordered.",
   "issues": []},
  {"rewrite_id": "rw2",
   "reason": "Source says 'to study' gradients; 'Diagnosed' claims more.",
   "issues": [
     {"words": "Diagnosed", "type": "embellishment", "suggested_fix": "..."}
   ]}
]}
```

- Keys are forced by the schema; the model only chooses values. The forced `"reason"` key
  still enters the context and cues the model to explain.
- Each rewrite's reason sits right before its own issues.
- Inside an issue, `words` comes before `type`: quote what is wrong, then classify it.
- Earlier verdicts are context for later ones. That helps consistency, but it can anchor:
  after two flags in a row, the model is primed to flag a third.
- `"issues": []` is a decision too, made after the reason.
