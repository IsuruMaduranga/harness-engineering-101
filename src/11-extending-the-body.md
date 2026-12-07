# Chapter 11: Extending the Body: MCP, Skills, Deferred Loading, Hooks

*Harness Engineering 101, Part III: The Ecosystem.
[Series index](./) · [Prev](10-frameworks-are-wrappers.md) ·
[Next: Debugging the Array](12-debugging-the-array.md)*

---

**The failure:** our harness's capabilities are hardcoded. Every tool is a
function in our source; every behavior is a line we wrote. Real users
immediately want more: connect the agent to Jira, teach it our deployment
procedure, make it run our linter after every edit. If each of those means
editing harness code, the harness author becomes the bottleneck for every
capability on earth.

And there is a second failure hiding behind the first: suppose you *could*
plug in everything. A hundred connected tools means a hundred schemas in
every request. Chapter 6 did that math: the tool list alone would eat the
context budget before work begins. More capability makes the array worse.

So the real question this chapter answers is how capabilities get into the
body, and into the array, without the harness author writing them and
without drowning the budget. The ecosystem has four answers, and here they
are in the order I would teach them: MCP (someone else's tools), skills
(someone else's instructions), deferred loading (tools that stay out of the
array until needed), and hooks (someone else's reflexes).

## MCP: tools from other processes

[**Model Context Protocol**](https://modelcontextprotocol.io/) (MCP, Anthropic 2024, now adopted across the
industry) standardizes one thing: how a harness discovers and calls tools
that live in *another program*.

An MCP **server** is a small external process (or remote service) that
speaks a JSON-RPC protocol. The harness, as MCP **client**, launches or
connects to it and asks `tools/list`. The server replies with tool
definitions: name, description, JSON schema. That is chapter 3's tool
format. The harness merges these into the tool list it sends the model,
prefixed to avoid collisions (`jira__create_issue`). When the model calls
one, the harness forwards the call to the server (`tools/call`) instead of
its own dispatch table, and relays the result back as an ordinary
`tool_result`.

```mermaid
flowchart LR
    B[Brain] -->|tool_use: jira__create_issue| H[Harness]
    H -->|dispatch: local?| T[built-in tools]
    H -->|dispatch: MCP| S1[Jira MCP server]
    H -->|dispatch: MCP| S2[Postgres MCP server]
    S1 -->|JSON-RPC result| H
    H -->|tool_result| B
```

So the entire trick is that the dispatch table from chapter 3 got a
network hop. Apart from the prefix on its name, an MCP tool looks to the
model like a built-in one; both are schemas in, results out. What MCP changed is the economics: anyone can
write the Jira integration once, and it works in every MCP-speaking
harness that supports its transport and protocol revision. Tools became an ecosystem instead of a feature list.

I want to add two working notes about MCP. First, MCP servers also offer
*resources* (readable data, like files) and *prompts* (reusable
templates); tools carry most of the real traffic. Second, an MCP server is
code you are wiring into your agent's body, with all the trust questions
of any dependency, plus new ones. Its tool descriptions go into your array
(a channel for injected instructions), and its results come back as "world
truth." Chapter 13 takes that seriously; here, just note that plugging in
limbs from strangers is a security decision.

## Skills: instructions on demand

MCP delivers *capabilities*, but much of what makes an agent useful in a
particular team is *knowledge of procedure*: how we write commit messages,
how to run the release, how this odd test harness works. You write that
kind of knowledge down as prose, not as code.

The naive place for prose is the system prompt or the memory file (chapter
6), and for small stable facts, that is right. But procedures are long, and
most are irrelevant to most sessions. Pasting your 3,000-token release
runbook into every array, on the chance the user says "cut a release," is a
serious waste of budget.

A **skill** avoids that waste: a folder holding a markdown file of
instructions (plus optional scripts and templates), with a name and a
one-line description. At session start, the harness injects *only the
names and descriptions*: a menu, about a hundred tokens per
skill. When a task matches a skill, the model asks for it with a `skill`
tool call (or the user types `/release`). Only *then* does the full body
of instructions enter the array for the model to follow.

The mechanism deserves a name because you will use it constantly:
**progressive disclosure**. You keep the index in context and pull the
detail on demand. It's chapter 6's "pull beats push," applied to
instructions. Memory-file indexes point at deeper docs the same way, and
the next section shows the same trick again, for tool schemas. A skill can
even bundle executable scripts, which the model runs with its ordinary
shell tool. The skill teaches *when and how*, and existing tools do the
work, so instructions compose with capabilities.

Skills are also the cheapest extension point for *users*, which is why the
convention has spread fast: a `skills/` folder in a project or home
directory, discovered by the harness. Writing one means writing a markdown
file, so users get automation without programming.

## Deferred loading: the tool list on a diet

To solve the hundred-tools problem, notice that a tool's *schema* only
needs to be in the array when the model is about to use it. The rest of
the time, the harness can represent the tool with something much smaller:
a name, or nothing at all.

**Deferred tool loading** (Anthropic's Tool Search, and equivalents) works
like the skills menu, one level down. In a harness that builds it, the array carries a compact
list of deferred tool *names* plus one real tool, say `tool_search`.
(Anthropic's native version takes every full definition in the request but
shows the model only its searcher, the tools you did not defer, and the
tools it has found.) When the model
needs, say, spreadsheet capabilities, it searches. The harness returns the
matching schemas and, on providers that support deferred loading,
activates them for later requests. A hundred connected tools ride as a
hundred short lines plus one searcher, instead of a hundred full JSON
schemas.

One Code carries this as its
[`tool-search`
extension](https://github.com/IsuruMaduranga/one-code/tree/v0.10.0/extensions/request/tool-search):
a searcher tool plus the append-only activation below, if you want to read
one wired up.

Deferred loading has one detail worth knowing, even if you never implement
it. Once a tool's schema is *activated* into the conversation, it has to
stay available and stable for the rest of the session. The model might
call that tool twenty rounds later, and chapter 5 punishes churn in the
request. So deferred loading only ever adds schemas to the array and never
swaps one out. Caching makes activation a one-way operation, because
removing a schema later would break the prefix.

You may have noticed a conflict with chapter 5, which said that changing
the tool list loses the cache. Both statements are true, and whether
loading a tool breaks the cache depends on the provider. With native
support, you declare the deferred tools up front and mark them as
deferred. They stay outside the cached prefix until a reference in the
conversation activates one, so a load costs only the reference. Without
that support, loading a tool rewrites the tool list, and the next request
pays for the whole prefix again.

MCP, skills, and deferred loading all use the same pattern at three levels
(tools, instructions, and schemas): **keep a short index in the array, keep
the detail outside it, and fetch the detail only when needed.**

## Hooks: deterministic reflexes

The fourth mechanism is different in kind from the other three. MCP,
skills, and deferral all extend what the *brain* can choose to do, while a
**hook** extends what the body does *regardless of what the brain
chooses*.

A hook is a user-supplied handler, usually a script, bound to a lifecycle event of the loop.
The harness defines the events; Claude Code's set is a good reference:
before a tool call, after a tool call, when the user submits a prompt,
when the turn ends, when the session starts, and so on. At each event, the
harness runs a script hook and writes a JSON description of the event to
stdin. The script's exit code and output can do one of three things:
*observe* (log it), *augment* (add a message, injected as chapter 8
steering), or *veto* (block the tool call and tell the model why). Some
hook protocols go one step further and let a hook rewrite the tool's
input.

Hooks matter even when you could ask the model to do the same thing,
because the model is probabilistic. "Always run the formatter after
editing" as a system-prompt instruction happens most of the time, say 97%;
as an
after-edit hook, it happens 100% of the time, because it is code bound to
an event instead of a request to a brain. A hook can still fail, so have
it report its failures.
Hooks are how users install *guarantees*: policy ("block any tool call
touching `.env`"), hygiene (auto-format, auto-lint), integration (notify a
dashboard). The harness's own guardrails in chapter 13 are the same
species, built in rather than user-supplied.

Across this whole chapter, then, the practical rule for choosing a
mechanism is this:

| You want to add... | Use |
|---|---|
| a capability (talk to a system) | an MCP server (or a built-in tool) |
| a procedure (knowledge of how) | a skill |
| scale (many capabilities, small array) | deferred loading |
| a guarantee (always / never, enforced) | a hook |

## What you now know

- MCP is chapter 3's dispatch table over the network. An MCP server runs
  with your harness's trust, so choose servers as carefully as code you
  install.
- Skills and deferred tool loading keep a short index in the array and load
  the detail only when needed.
- Hooks are scripts that run on loop events, for things that must happen
  every time.

Strangers can now extend the body with their tools, instructions and
reflexes. That sharpens a question that has been building since chapter 5.
With all these moving parts assembling every request, do you actually know
what your model is seeing? The next chapter shows how to look.

*[Next: Chapter 12: Debugging the Array](12-debugging-the-array.md)*
