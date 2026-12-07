# Chapter 14: Case Study: Coding Agents

*Harness Engineering 101, Part IV: Trust, Domains, and Data.
[Series index](./) · [Prev](13-reflexes-and-guardrails.md) ·
[Next: RAG](15-rag.md)*

---

Every pattern in this series was demonstrated on a coding body, and this
chapter finally puts the coding-specific machinery in view. Two things make
that worth doing. Coding agents are where harness engineering is most
developed, so they preview what other domains will build. And they host the
field's best design argument, about how specialized the body needs to be.
My answer is to ship the specialized organs *and* the bare terminal, and
let the model choose between them. The organs make safety easy to check,
push feedback to the model automatically, and give weaker models a floor to
stand on. The terminal is the fallback that's still there for whatever no
toolset planned for. Getting to that answer honestly takes the rest of the
chapter, because the "a terminal is all you need" counterargument is half
right, and it deserves a fair hearing before the verdict.

## Why coding won

It is not an accident that agents got good at coding first. The domain is
almost surprisingly well suited to the loop from chapter 4:

- **The world is text.** Code, configs, logs, diffs, docs: everything the
  agent needs to see goes into the array without losing any detail. There
  are no cameras or robots, and a coding agent's "perception problem" was
  solved by `cat`.
- **The world pushes back, cheaply and honestly.** Compilers, test suites,
  linters, and type checkers are free sources of truth: run them and the
  array receives an objective, detailed verdict on the agent's last action.
  Chapter 4 said errors are fuel; software is the domain where fuel is
  unlimited and free. (This same property, verifiable outcomes, is why
  chapter 2's RL training used so much coding, which made models better at
  coding, which justified better coding harnesses. That self-reinforcing
  loop was specific to this one domain.)
- **Mistakes are reversible.** Chapter 13's recoverability layer comes
  almost for free: nearly all of the world state is files in a
  version-controlled directory. Commit before the agent starts, and
  `git checkout <that commit> -- .` undoes an afternoon of its work
  on tracked files. What a command changes outside the repository has no
  such undo. Compare a robotics harness, where the
  world has no undo, and notice how much of chapter 13 the filesystem
  gave us.

When you evaluate "agents for X" in any other domain, this list is the
checklist: how much of X's world is text, does X give fast honest feedback,
can X's mistakes be undone? The distance from "yes, yes, yes" is a fair
estimate of the harness work ahead.

## The organs of a coding body

Here is what Claude Code-class harnesses actually add on top of the generic
loop. Each one is a chapter of this series, specialized:

**Edit tools shaped for how models fail.** The naive write tool (chapter
4's `write_file`) makes the model retype whole files, which is slow and
expensive and invites transcription errors in the 900 lines it did *not*
mean to change. Production harnesses use targeted edits: the model
supplies an exact existing snippet and its replacement, and the *harness*
refuses the edit if the snippet does not match the file exactly (or
matches twice). That constraint turns hallucination into a loud, harmless
error. The edit tool's design *is* a guardrail, because the shape of a tool
shapes how the model behaves.

**Search as a core sense.** Real repositories are far larger than the
context budget (chapter 6), so the body needs fast, targeted perception:
finding files by name (glob) and searching inside them (grep), with
results as compact lists of matches rather than file dumps. (Whether that
is a dedicated tool or the shell's own `grep` is a separate question, and I
come back to it below.) Cheap senses are what make "pull, don't push"
(chapters 6 and 15) actually work; a model with good grep reads 2% of the
codebase instead of loading 100%.

**LSP: the IDE's nervous system, rewired.** The Language Server Protocol
is how editors get diagnostics, go-to-definition, and references from
per-language analyzers. Your IDE is an LSP client; a serious coding
harness is one too. The headline use is the **diagnostics delta**: after
each edit, ask the language server what is *newly* broken, and inject the
answer as a chapter 8 reminder ("your last edit introduced: line 42, `foo`
possibly undefined"). The agent hears about the type error it just created
within seconds, without compiling and without being told to check. The
notice arrives at the bottom of the array as soon as the edit happens, in
the form steering needs. The diagnostics delta closes the same feedback
loop a human closes by seeing red squiggles, and the difference in agent
quality between "finds out at test time" and "finds out immediately" is
large. Go-to-definition and find-references can similarly replace expensive
grep-and-read trips with precise single answers.

**Git as an organ.** The terminal already lets the agent run git. The
harness goes further, leaning on git *itself*: it snapshots state (with git or
with its own copies) so chapter 13's recoverability holds, shows the user
diffs of what changed, allows
auto-approval only when changes can be undone, and fences parallel agents
into worktrees (Appendix B). Claude Code's own copies cover only the files
its edit tools change, so a file only the shell touched has no snapshot
there.

Beyond these come the coding-specific deployments of everything else you
have seen: read-tracking reflexes on edits (chapter 13's file tracker),
project memory files with build commands and conventions (chapter 6),
plan-then-execute modes for large changes (Appendix C). None of it is a new
mechanism, and that is the point of a case study: the domain body is the
generic patterns, filled in with domain knowledge.

## The counterargument: a terminal is all you need

A real group of practitioners makes the opposite argument and ships
products on it:

> Give the model `bash` and nothing else. Reading is `cat`, searching is
> `grep` and `find`, editing is `sed` or a heredoc, diagnostics is running
> the compiler, git is git. Fifty years of Unix already built every tool
> the job needs, the models were *pre-trained on* those tools' manuals and
> a million shell transcripts, and every organ above is redundant plumbing
> that will age badly as models improve.

This argument has real strengths, and the first is that it's general. The
terminal handles the long tail (awk one-liners, docker, obscure build
systems) that no finite tool list covers. Every curated toolset eventually
meets a task its designer didn't plan for, and the shell is always there as
the fallback. Second, it matches the training: chapter 2 says the model has
seen vastly more `grep` usage than usage of your custom `search_files`
schema. And the trend argument has history on its side: this series has
already recorded harness machinery dissolving into model capability twice
(ReAct into tool training, chapter 4; elaborate chains into long contexts,
chapter 10). Betting that edit-snippet tools and diagnostic injection also
dissolve is not crazy.

Where that argument breaks down today is in the body, not in the model's
intelligence:

- **Permissioning** (chapter 13). A structured `edit_file(path, old, new)`
  can be gated by path, tracked, and diffed. `bash -c "sed -i ..."` is a
  string the harness cannot inspect; the reflex layer falls back to parsing
  shell commands, which is a losing game. The terminal-only body has one
  giant hand that the spinal cord cannot see into.
- **The feedback loops are real wins.** Nothing in the terminal *pushes*
  diagnostics after an edit; the model must remember to check (probability
  < 1, chapter 11's hooks lesson). Read-tracking, refusing stale edits, and
  injected diagnostics catch real mistakes deterministically, so dropping them
  hurts quality today.
- **Weaker brains need more body.** On frontier models, terminal-only is
  serviceable. On cheap models it is not, and I test this often.
  [One Code](https://github.com/IsuruMaduranga/one-code) has a probe that
  runs a fixed set of tasks on cheap models (DeepSeek V4 Flash and GPT-5.6
  Luna when I first wrote this). The sample project has planted traps: a
  failing test caused by an off-by-one bug, a README that disagrees with the
  code, and a background job ID that does not exist. In the traces, cheap
  models edit files they never read, make up a cause when a search comes
  back empty, and let subagents drift off the task. Frontier models do the
  same things sometimes, only less often. That is why production harnesses
  steer the model with tool errors and reminders when it happens, and why I
  built that steering into One Code. Loud tool errors and reminders do
  steering work the weak brain cannot do alone. Not every structure earns
  its place, though. I expected dedicated search tools to help weak models
  in the same way, and when I measured it they did not. Small models
  searched as well through the shell, so One Code now searches through the
  shell on every tier. Structure pays where it gives the harness a check or
  a feedback loop. The rest you have to measure. Appendix A returns to this
  trade.

So here is my honest scorecard. The terminal-only camp is right about where
the value lives (in the model, which keeps improving) and clearly wrong about what the body
still buys today: easy-to-check safety, reliable feedback, and a higher
floor for cheaper models. Production harnesses agree in practice, since
most of the ones I know ship the shell together with structured tools for
reading and editing, and let the model choose:
**structured tools for the common paths where structure gives you safety
and feedback, the terminal for the long tail, and guardrails around both.**

## What you now know

- Coding suited agents first: the world is text, feedback is free, and
  mistakes can be undone. Use those three tests for any other domain.
- Coding harnesses add edit tools that refuse bad edits, fast search,
  diagnostics after edits, and git for undo.
- Ship structured tools and a terminal, let the model choose, and gate both.

One chapter of the main sequence remains, and it is the retrospective one:
the pattern this whole series has been circling (put the right data in the
array at the right time) had a famous name before agents were mainstream.
That pattern is RAG, which is the subject of chapter 15.

*[Next: Chapter 15: RAG Was a Harness Pattern All Along](15-rag.md)*
