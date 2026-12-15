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
