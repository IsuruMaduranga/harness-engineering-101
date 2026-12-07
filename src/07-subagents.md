# Chapter 7: Subagents: Fork the Context

*Harness Engineering 101, Part II: Running Long.
[Series index](./) · [Prev](06-context-is-a-budget.md) ·
[Next: Steering](08-steering.md)*

---

**The failure:** some work is worth doing but not worth remembering. Ask an
agent "where is the retry logic implemented in this codebase?" and answering
honestly might take fifteen file reads and twenty searches: 50,000 tokens of
exploration. The *answer* is one sentence. If the main loop does this work
itself, those 50,000 tokens of dead ends sit in its array for the rest of
the session. They spend budget (chapter 6) and feed context rot, just to
carry one sentence of value.

**The patch:** do the messy work in a different array, and keep only the
conclusion. That is a **subagent**, and I want to define it precisely,
because the industry makes it sound like distributed systems:

> A subagent is a second agent loop that runs on a fresh, empty array with
> one task and returns its final answer to the main loop as a tool result.
> Then its array is thrown away.

So a subagent is chapter 4's loop, called as a function.

## Subagents are a context tool, not an org chart

The framing you will often see treats them like people: a "team" of
specialist agents, a "researcher" talking to a "planner" talking to a
"coder." That framing hides the actual engineering reason subagents exist.

**Subagents exist to protect the main agent's context.**

The main loop's array is the project's working memory: the task, the plan,
the decisions so far. It is precious and finite. A subagent is a way to buy
50,000 tokens of exploration for the price of a 200-token summary in that
precious array. The child spends its own budget, in its own window, and
then it's thrown away. The parent pays real money for the child's tokens
(every subagent call is ordinary API calls underneath) but keeps its
*attention* clean. The cost doesn't go down. What you save is working
memory, which by chapter 6's argument is the scarcer resource.

```mermaid
flowchart TD
    subgraph parent [parent array: clean]
        P1[task, plan, decisions] --> P2["tool_use: agent('find the retry logic')"]
        P2 --> P3["tool_result: 'Retries live in src/net/backoff.ts,<br/>exponential, used by fetchWithRetry...'"]
        P3 --> P4[work continues, 200 tokens heavier]
    end
    P2 -.spawns.-> C
    subgraph C [child array: disposable]
        C1[fresh array: instructions + the one task]
        C1 --> C2[30 rounds of grep/read/grep...]
        C2 --> C3[final text answer]
    end
    C3 -.only this returns.-> P3
```

Three structural facts follow from the definition, and they answer most
practical questions about subagents:

**The child knows nothing.** Its array starts empty except for its
instructions and the task string the parent wrote. It has not seen the
conversation, the user, or the plan. So the parent's task description must
be self-contained: what to find, where to look, what shape of answer to
return. Vague delegation produces vague results, and that isn't because the
model is weak. It's like sending a colleague into a room with no briefing.

**The parent sees nothing but the report.** The child's thirty rounds of
searching never enter the parent's array. This is the entire point, but it
also means that if the child's answer is wrong, the parent has no
transcript to check. Because of that, good harnesses let you inspect child
transcripts separately (chapter 12), and good parents ask for evidence in
the report ("cite file paths and line numbers").

**Results return on the tool channel.** To the parent, `agent` is just
another tool that sends a request out and gets a result back. Everything
from chapter 3 applies,
including error handling. A subagent that fails should fail loudly in its
tool result.

## What to delegate

From a context-budget view, the rule is simple: delegate work that uses a
lot of tokens along the way and returns a short summary.

Good delegation targets:

- **Search and exploration.** "Find where X happens" means huge
  intermediate reads for a one-line answer. This is the classic case, and
  it is why Claude Code ships an Explore agent with no file-editing tools.
- **Verification.** "Run the test suite and summarize failures" produces
  thousands of lines of output, and the part worth keeping is one table.
- **Research.** "Read these three docs pages and tell me the migration
  steps." (Web pages are the worst context polluters of all.)
- **Parallel independent chunks.** To review five files for the same issue,
  you run five subagents and get five clean summaries. They can run
  concurrently, because each has its own array. Once subagents exist,
  fan-out (running several tasks in parallel) needs only a harness that
  starts them together. The toy runs them one after another.

Poor delegation targets:

- **Work needing the session's accumulated judgment.** The child lacks the
  parent's context by design. "Continue implementing the feature" delegates
  the one thing that cannot be summarized into a task string.
- **Tiny lookups.** Spawning a loop costs several API round trips. If one
  grep answers the question, run one grep in the main loop.
- **Long chains of dependent edits.** Each handoff loses context.
  Multi-agent systems fail when they go deep, and real-world experience
  keeps landing on one coordinator with shallow, disposable workers instead
  of deep hierarchies.

## The toy harness, v4

When you go to implement subagents, there is almost nothing new to write.
[`harness/v4_subagents.py`](https://github.com/IsuruMaduranga/harness-engineering-101/blob/main/src/harness/v4_subagents.py)
adds one tool whose executor calls the loop we already have:

```python
AGENT_TOOL = {
    "name": "agent",
    "description": ("Delegate a self-contained task to a subagent with its "
                    "own fresh context. It can read files and run commands, "
                    "and returns only its final answer. Use it for searches "
                    "and research whose details you don't need to keep. "
                    "The subagent knows NOTHING about this conversation, so "
                    "include all necessary background in the task."),
    "input_schema": {"type": "object",
                     "properties": {"task": {"type": "string"}},
                     "required": ["task"]},
}

def run_subagent(task):
    """A subagent IS the agent loop, run over a fresh array."""
    sub_messages = [{"role": "user", "content": task}]     # fresh world
    final_text = run_loop(sub_messages, tools=SUB_TOOLS,   # chapter 4's loop
                          system=SUB_SYSTEM, quiet=True)
    return final_text or "(subagent returned no answer)"   # only this survives
```

The parent's `execute_tool` gains one branch: `if name == "agent": return
run_subagent(args["task"])`. The child gets the read-and-run tools and a
system prompt telling it to end with a report. It does *not* get the `agent`
tool itself (no grandchildren, because recursion is where toy budgets run
out). With about twenty new lines, the program can now delegate work to keep
its main context clean.

Try it: give v4 a question that requires reading many files, and watch the
parent's array stay small while the child grinds. Then print
`len(json.dumps(messages))` for both arrays and see the trade directly.

## Production notes

The toy and Claude Code's Agent tool share the same concept. What separates
them is quality-of-life features, and each item below previews a later
chapter:

- **Named agent types.** Production harnesses define profiles (an explorer
  that cannot write files, a planner, a reviewer): different system prompts
  and different *tool subsets* per type. The read-only explorer is a
  permission decision (chapter 13) as much as a role.
- **Different brains per role.** Routine search does not need the frontier
  model; a cheaper model does it fine. Model routing is Appendix A.
- **Background execution.** The parent should not block for minutes on a
  slow child. Making children asynchronous is chapter 9's machinery.
- **Messaging a running child.** Some harnesses let the parent send
  follow-ups to a child that stays running, which begins to blur into
  chapter 9's background tasks.
- **A fork variant.** One special child type starts with a *copy* of the
  parent's array instead of an empty one, so it has the full context but is
  still thrown away when it finishes. It's useful when the task needs
  everything the parent knows, but the child has to read the parent's whole
  context. Build the fork's request from the parent's last request, byte for
  byte, and that read comes from the cache. Build the request any other way
  and you pay full price for the whole context. Both exist because each
  solves a different problem: fresh children save context budget, while
  forked children keep the parent's context.

One habit from this chapter carries over to any harness. When you (a human)
write a subagent task, or a tool description for the `agent` tool, write it
like a ticket for a contractor with no Slack access. Say what to do, where
to look, what done looks like, and what to return. Every failure I
have seen in multi-agent systems that was blamed on "coordination" was a
bad ticket.

Here is one that happened to me. I asked a subagent to explore a codebase
and report back, and it started editing files. My task never said "read
only," and the subagent had an edit tool, so it used it. Now an exploration
subagent gets a task that says what it must not touch, and a toolset with
no write tools in it.

One Code's [subagents
extension](https://github.com/IsuruMaduranga/one-code/tree/v0.10.0/extensions/agents/subagents)
is this chapter at production size: the same recursive loop, with a live
panel for the running children, a model you can pick per task, and an
optional worktree (a separate copy of the codebase) per child.

## What you now know

- A subagent runs the agent loop on a fresh array, and only its final report
  comes back to the parent.
- It spends tokens to keep the main context clean: lots of reading goes in,
  a short summary comes out.
- The child knows nothing and the parent sees only the report, so write the
  task like a ticket for a contractor.

Subagents keep bulk output out of the main array, but another problem shows
up in long sessions: the model drifts off course, forgets standing rules, or
misses changes in the world. The harness needs a way to nudge a running loop
without breaking chapter 5's caching rules.

*[Next: Chapter 8: Steering the Running Loop](08-steering.md)*
