# Appendix C: Modes and Plan Mode

*Harness Engineering 101, Appendix: Advanced Topics.
[Series index](./)*

---

Chapter 13 mentioned **permission modes** as the answer to approval
fatigue: a session-level dial the user sets, from "ask me about
everything" to "run free." This appendix looks closer at modes as a
mechanism, and at the one mode interesting enough to deserve its own
essay: plan mode. It sits in the appendix because the details are specific
to coding agents. The underlying idea (the body has operating states)
transfers anywhere, but the worked example is code.

## A mode is a body state, not a brain state

The defining property is that **a mode changes what the harness will do,
not what the model is.** The brain and the array mechanics stay the same;
only the rules at the gate change. (A routing setting can still tie a model
to a mode: Claude Code's `opusplan` plans with Opus and switches to Sonnet to
carry the plan out.) Here is a typical set of modes for a
coding agent:

| Mode | Reads | Edits in project | Shell / risky | Meaning |
|---|---|---|---|---|
| default / ask | auto | prompt | prompt | trust nothing yet |
| accept-edits | auto | auto | prompt | trust its editing, not its shell |
| auto | auto | auto | classifier + reflexes (ch. 13) | flow state |
| plan | auto | refused | read-only commands only | think, don't touch |

The implementation is where you would put it: the gate from chapter 13
takes the mode as an input. Three engineering notes make modes work in
practice:

- **The brain must be told, on the body's channel.** A mode switch
  mid-session becomes a steering reminder (chapter 8): "the user switched
  to plan mode; do not modify anything until further notice." The harness
  does not edit the system prompt, for the caching reason in chapter 5. But
  remember chapter 13's hierarchy: the reminder is *advice* so the model
  behaves sensibly; the gate is the *enforcement*. You always need both. A
  mode that exists only in the prompt is a suggestion; a mode that exists
  only in the gate causes confusing refusals.
- **Switching must be one keystroke.** Modes fight approval fatigue only
  if changing them is cheaper than clicking "yes" repeatedly
  (Claude Code cycles modes on a single hotkey). A buried setting becomes
  a permanent setting, and users end up in the wrong trust setting for
  the task at hand.
- **Mode is policy, so it lives in visible config** with sane defaults
  per project (chapter 13's rule). A repository can ship "this project
  defaults to ask" the same way it ships a linter config. But watch the
  trust question: config that *grants* autonomy is config an attacker can
  commit. So production harnesses refuse to read permission grants from
  repo files, or require the user to confirm them.

## Plan mode: approve the intention, not the keystrokes

The dial above trades safety against interruptions action by action. Plan
mode moves the trade to a better place: it separates deciding from
doing.

In plan mode, the user poses a substantial task with the body in a
read-only state. The agent explores freely (reads, searches and subagents
are all safe), then produces a *plan*: the files it will change, the
approach, the risks. The plan is presented as a document. The human
reviews and approves *it*, once. Then the body switches to an execution
mode, and the loop carries the plan out. Usually the gate lets edits
through without asking, because the human already reviewed the intention.

Plan mode is useful for four reasons:

- **Humans are better at judging plans than diffs at 40 actions per
  turn.** One review of "rename the module and update 12 call sites"
  beats twelve interruptions asking about call site #7 with attention
  already spent. Approval moves up to a higher level, where human
  judgment is actually good (chapter 13's scoped autonomy, realized).
- **Exploration is free when writing is impossible.** In plan mode the
  gate refuses writes *by design*, so the agent can be given full
  autonomy to read: no fatigue at all during the phase that generates
  most tool calls on a hard task. The Explore subagent, which has no
  file-editing tools (chapter 7), was this same trick at the agent level; plan mode applies
  it to a session phase.
- **The plan is a steering document.** Once approved, the plan text
  enters the array and works like the todo list (chapter 8): a standing
  reminder that execution keeps coming back to. Drift from an approved plan
  is also *detectable*: a hook or reflex can flag "editing a file the plan
  never mentioned."
- **Interruption becomes cheap.** Approve-then-execute has a natural
  checkpoint: if the gate kept the body read-only while the agent planned,
  rejecting the plan costs nothing compared to undoing a
  half-applied change. In the transaction terms of Appendix B, plan mode
  makes the intention itself the first transaction.

The failure mode to design against is **plan-and-forget**. The world can
invalidate a plan approved against the codebase ten minutes ago (a
teammate's push, a failing dependency install). Execution still needs
chapter 13's reflexes live: the plan authorizes intent, not stale
assumptions. Production plan modes re-verify as they go, and treat "the
plan no longer matches reality" as a stop-and-replan event, not something
to push past.

One Code's
[plan-mode
extension](https://github.com/IsuruMaduranga/one-code/tree/v0.10.0/extensions/safety/plan-mode)
works this way: writes are blocked while planning, the plan is reviewed
once, and execution runs against it.

## What to remember

A mode is a setting on the permission gate: switching it is fast, the
model hears about the change as a steering reminder, and the harness
enforces the rules. Plan mode is the standout: make writing impossible,
let the agent think at full autonomy, review the intention once, then
execute against the approved plan. It converts the human from a
click-through checkpoint into a reviewer of intentions, which is the job
they were always better at.

*[Series index](./)*
