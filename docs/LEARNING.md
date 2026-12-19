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

## Why LangGraph instead of plain Python

Short answer: the control flow itself is easy in plain Python: a few function calls and a
`while` loop. The hard part is everything around it. A human has to confirm in the middle
of a run. The run has to survive a crash and resume where it stopped. The UI needs to see
each step live. A tool-using agent has to run in its own loop. LangGraph gives you those,
and the agent logic stays plain Python inside the nodes.

**1. Pause and resume. This is the main reason.**
- Plain Python: a function can't pause for hours while a user reviews pending rewrites.
  You would save the state yourself, end the request, and later rebuild it.
- LangGraph: `interrupt()` saves the state and pauses. `Command(resume=answer)` continues
  from the same spot. Needed for confirming pending rewrites, `ask_user`, and the advisor's
  follow-up questions.

**2. Durable state.**
- Plain Python: a crash at the critic loses the earlier agents' results, and you pay for
  them again. The `--from-cache` flag in the demo is a hand-made, partial checkpointer.
- LangGraph: state is saved after every node, keyed by `thread_id`. You can resume, replay,
  or inspect any step.

**3. Agents that use tools.**
- Plain Python: an advisor agent picks its own tools and decides when it's done. You would
  write the loop, the tool dispatch and the message history, then make it pausable too.
- LangGraph: a tool loop is a small graph (model → tools → model). It runs as a subgraph and
  gets the same checkpoints and interrupts.

**4. Seeing what's happening.**
- Plain Python: custom logging for each agent.
- LangGraph: the UI receives each node's output as it finishes, the diagram is generated
  from the code, and tracing is built in.

**What LangGraph does not do:** it doesn't make agents smarter or replace your logic.
Prompts, Pydantic checks and verdict rules stay plain Python. LangGraph is the runtime
around that code: what runs next, saving state, pausing, streaming.

**When not to use it:** a fixed pipeline with no pauses, no persistence and a single request
and response. There it adds a dependency and abstraction for nothing.

| Need | Plain Python | LangGraph |
|---|---|---|
| Fixed chain of calls | Easy | Yes |
| Bounded critic loop | Easy | Yes |
| Pause for a human, resume later | Build it yourself | `interrupt()` |
| Resume after a crash | Build it yourself | Checkpointer |
| Agent with a tool loop | Doable, gets messy | Subgraph |
| Live progress per step | Custom logging | Streaming |

The confirmation step, the advisor agent and the interactive features all fall in the last
four rows, so this project needs LangGraph.

## LangGraph, learned while building the pipeline

The graph in `backend/graph/pipeline.py`:

```
START ─┬─► parser ──────┐
       └─► job_analyst ─┴─► gap_analyzer ─► rewriter ─► review ─► confirm ─► END
                                                          │          ⏸ interrupt
                                       critic ⇄ revise ─► finalize   (subgraph)
```

### State and reducers
State is one dict shared by all nodes. A node returns only the keys it changed; LangGraph
merges them in. A key's reducer decides how a new write combines with the old value.

| A key is written... | Reducer | Example |
|---|---|---|
| Once per run | None (overwrite) | `resume`, `gap` |
| Many times, only the latest matters | None | `passes`, `rewrites` |
| Many times, every value matters | Append (`Annotated[list, operator.add]`) | `reports`, `withdrawn` |
| By parallel nodes in the same step | Required, or `InvalidUpdateError` | |

With an append reducer the node returns a list: `{"reports": [report]}`, since the reducer
computes `old + new`.

### Nodes, context, edges
- A node is a thin wrapper: read state, call an agent, return its key. Agents don't know a graph exists.
- State holds data; runtime context (`context=PipelineContext(llm=...)`) holds tools like the LLM client. Context is never checkpointed.
- The graph runs in supersteps. Two edges from START run in parallel; `add_edge(["a", "b"], "c")` waits for both.
- A conditional edge calls a plain routing function that returns the next node's name. The critic loop is `revise → critic` plus a router that exits on pass or `MAX_PASSES`. `recursion_limit` (25) is the safety net.

### Errors, retry, resume
- A node's exception comes out of `invoke()` like any Python error. Catch it there.
- Retry = run the node again now (`retry_policy` on the node). Only for transient errors.
- Resume = continue a stopped run later from its last checkpoint: `invoke(None, config)`. Passing the inputs again starts the run over.

### Checkpoints
- `compile(checkpointer=...)` saves state after every superstep, under `config={"configurable": {"thread_id": ...}}`.
- `get_state(config).next` shows where a run stopped; `get_state_history(config)` lists every snapshot.
- Loading a checkpoint rebuilds objects from stored bytes, so only listed types may be rebuilt (`STATE_TYPES`, the serializer allowlist). A new type in state must be added there.
- In production: a durable saver (Postgres/SQLite), the `thread_id` in your own table with the owner's `user_id`, and an ownership check on every request. LangGraph has no auth of its own.

### interrupt
`answer = interrupt(question)`: if the caller already answered, return the answer; otherwise throw.

| Call | What happens |
|---|---|
| `invoke(inputs, config)` | The node runs up to `interrupt`, which throws. LangGraph saves a checkpoint and returns the question in `out["__interrupt__"]`. |
| (any time later) | Nothing runs. The checkpoint waits under the `thread_id`. |
| `invoke(Command(resume=answer), config)` | The node starts over from its first line; `interrupt` returns `answer`. |

- Code before `interrupt` runs twice: keep it cheap and free of side effects.
- Finish real work in an earlier node (`finalize`) so the saved state is correct during the pause. A node's writes enter the state only when it returns.
- Answers are matched to `interrupt` calls by position, so call them in the same order every time.
- Wrap the answer: `{"decisions": {...}}`. LangGraph reads an empty dict as a map of interrupt ids, and `resume=None` is not a resume.
- Silence means no: only an explicit `True` applies a rewrite. Validate the answer in the API too.

### Streaming and subgraphs
- `stream(..., stream_mode="updates")` yields each node's return value as it finishes; the pause comes as an `__interrupt__` chunk.
- A compiled graph can be a node in another graph: `add_node("review", build_review_graph())`. The loop's wiring lives in one place, and evals can run the review graph alone.
- The parent sees a subgraph as one step (`next == ("review",)`). `stream(..., subgraphs=True)` also streams the nodes inside it.
