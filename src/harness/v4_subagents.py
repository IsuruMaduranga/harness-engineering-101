#!/usr/bin/env python3
"""Harness v4: subagents. The agent loop, called as a function.

Chapter 7 of Harness Engineering 101.
"""
import json
import os
import subprocess
import urllib.request

API_KEY = os.environ["ANTHROPIC_API_KEY"]
MODEL = "claude-sonnet-5-5"
MAX_ROUNDS = 50
CUT_OFF = "ERROR: reply hit max_tokens, so this call did not run. Make it shorter."

MAIN_SYSTEM = ("You are a capable engineering agent working on the local "
               "machine. Use your tools to complete the user's task. "
               "Delegate self-contained searches and research to the agent "
               "tool to keep your own context small.")
SUB_SYSTEM = ("You are a focused subagent. Complete the task you were "
              "given using your tools, then end with a clear, "
              "self-contained report of your findings. Cite file paths.")

BASE_TOOLS = [
    {"name": "read_file",
     "description": "Read a text file and return its contents.",
     "input_schema": {"type": "object",
                      "properties": {"path": {"type": "string"}},
                      "required": ["path"]}},
    {"name": "write_file",
     "description": "Write content to a file, replacing it if it exists.",
     "input_schema": {"type": "object",
                      "properties": {"path": {"type": "string"},
                                     "content": {"type": "string"}},
                      "required": ["path", "content"]}},
    {"name": "run_command",
     "description": "Run a shell command and return stdout+stderr.",
     "input_schema": {"type": "object",
                      "properties": {"command": {"type": "string"}},
                      "required": ["command"]}},
]

AGENT_TOOL = {                                       # NEW: delegation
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

MAIN_TOOLS = BASE_TOOLS + [AGENT_TOOL]
SUB_TOOLS = [t for t in BASE_TOOLS                   # no write tool, no grandchildren
             if t["name"] != "write_file"]           # (the shell can still write: ch 13)


def call_llm(messages, tools, system):
    body = {"model": MODEL, "max_tokens": 8192, "system": system,
            "messages": messages, "tools": tools}
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json",
                 "x-api-key": API_KEY,
                 "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def execute_tool(name, args, allowed):
    if name not in allowed:                          # not on this menu
        return f"ERROR: unknown tool {name}"
    try:
        if name == "read_file":
            return open(args["path"]).read()
        if name == "write_file":
            content = args["content"]                # before "w" empties the file
            with open(args["path"], "w") as f:
                f.write(content)
            return f"wrote {len(content)} bytes to {args['path']}"
        if name == "run_command":
            out = subprocess.run(args["command"], shell=True,
                                 capture_output=True, text=True, timeout=120)
            status = f"\n[exit {out.returncode}]" if out.returncode else ""
            return ((out.stdout + out.stderr) or "(no output)") + status
        if name == "agent":                          # NEW
            return run_subagent(args["task"])
        return f"ERROR: unknown tool {name}"
    except Exception as e:
        return f"ERROR: {e}"


def run_loop(messages, tools, system, quiet=False):
    """Chapter 4's agent loop, now reusable. Returns the final text."""
    final_text = ""
    allowed = {t["name"] for t in tools}
    for _ in range(MAX_ROUNDS):
        reply = call_llm(messages, tools, system)
        messages.append({"role": "assistant", "content": reply["content"]})
        for block in reply["content"]:
            if block["type"] == "text" and block["text"].strip():
                final_text = block["text"]
                if not quiet:
                    print(f"\nassistant> {block['text']}")

        cut = reply["stop_reason"] == "max_tokens"         # ch 4: maybe mid-call
        if reply["stop_reason"] != "tool_use" and not cut:
            return final_text

        results = []
        for block in reply["content"]:
            if block["type"] == "tool_use":
                tag = "sub" if quiet else "tool"
                print(f"[{tag}] {block['name']}({json.dumps(block['input'])[:100]})")
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block["id"],
                    "content": CUT_OFF if cut else execute_tool(
                        block["name"], block["input"], allowed),
                })
        if not results:                                    # cut off in plain text
            return final_text
        messages.append({"role": "user", "content": results})
    if not quiet:                                          # ch 4: say so
        print("\n[harness] hit MAX_ROUNDS, stopping this turn")
    return final_text + "\n[harness] hit MAX_ROUNDS"


def run_subagent(task):
    """A subagent IS the agent loop, run over a fresh array."""
    sub_messages = [{"role": "user", "content": task}]     # fresh world
    final_text = run_loop(sub_messages, tools=SUB_TOOLS,
                          system=SUB_SYSTEM, quiet=True)
    return final_text or "(subagent returned no answer)"   # only this survives


def main():
    messages = []
    while True:
        user_text = input("\nyou> ").strip()
        if user_text in ("/quit", ""):
            break
        messages.append({"role": "user", "content": user_text})
        run_loop(messages, tools=MAIN_TOOLS, system=MAIN_SYSTEM)


if __name__ == "__main__":
    main()
