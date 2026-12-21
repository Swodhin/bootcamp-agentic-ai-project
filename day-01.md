# Day 1: Connect Claude to the Chat

## Goal

Replace the placeholder in `agent/answer.py` so the chat talks to Claude using the Agent SDK.
By the end of this session the chat at http://localhost:8501 should answer questions in plain
English, and you should see tool-call steps appearing in the UI as Claude works.

---

## Setup (do this first)

1. Clone the repo and `cd` into it.
2. Copy the env file and add your auth token:
   ```bash
   cp .env.example .env
   # open .env and fill in your credentials
   ```
3. Start everything:
   ```bash
   just start
   ```
   The first start builds the Docker image and seeds the warehouse — it takes a few minutes.
   Later starts take seconds.
4. Open http://localhost:8501 in your browser.
5. Try asking a question — you'll see: _"No model is connected yet..."_

That placeholder is what you're replacing today.

---

## The one file you edit

`agent/answer.py` — this is the only file you touch on day 1. Everything else (the UI, the
server, the contracts) is already wired up and working.

Open it now. It looks like this:

```python
async def answer(question: str, chat_id: str, user: str) -> AsyncIterator[Answer]:
    yield Answer(text="No model is connected yet, so I can't answer. ...")
```

Your job: replace the body of this function with a call to Claude.

---

## What you need to know

### The Agent SDK

The `claude-agent-sdk` package is already installed. The key pieces:

- `query(prompt=..., options=...)` — sends a prompt to Claude and streams back messages as an
  async generator. Each message is either a tool call, a tool result, or the final answer.
- `ClaudeAgentOptions` — configures what tools Claude can use and how permissions work.
- `ResultMessage` — the final message in the stream, containing Claude's text answer and cost.

### The streaming pattern

`answer()` is an **async generator**. The server calls it and sends every `yield`ed `Answer` to
the browser as a server-sent event. The UI redraws each time. This means:

- Create one `Answer` object at the start.
- Update it as messages arrive.
- `yield` it after every message so the UI shows progress live.

### Helpers already available

- `record_steps(turn, message)` from `app.steps` — call this on every SDK message. It
  translates Claude's tool calls into the step cards the UI draws in the sidebar. You don't
  need to understand how it works, just call it.
- `Usage(cost_usd=...)` from `app.contract` — attach it to the answer so the UI shows the
  cost.

---

## Your task

Rewrite the `answer()` function to:

1. Create a `ClaudeAgentOptions` with these allowed tools: `Read`, `Edit`, `Glob`, `Bash`.
   Set `permission_mode` to `"acceptEdits"`.
2. Create an empty `Answer` object.
3. Loop over `query(prompt=question, options=options)` with `async for`.
4. On every message:
   - Call `record_steps(turn, message)` to populate the UI steps.
   - If the message is a `ResultMessage`, set `turn.text` to the result and attach a `Usage`
     with the cost.
   - `yield turn` so the UI updates.

Don't forget to update your imports at the top of the file.

---

## Test it

Save `agent/answer.py`. The app hot-reloads automatically — no restart needed.

Go to http://localhost:8501 and try these:

- _"What files are in this project?"_ — Claude should use `Glob`/`Bash` and list them.
- _"Read the README and summarise it."_ — Claude should use `Read` and give a summary.
- _"What Python packages are installed?"_ — Claude should run a shell command.

You should see tool-call steps appearing in the sidebar as Claude works, and the final answer
in the chat.

---

## If you get stuck

The finished version is on the `day-01` branch. You can see what the final file looks like:

```bash
git diff main..origin/day-01 -- agent/answer.py
```

Or replace your file with the finished version:

```bash
git checkout origin/day-01 -- agent/answer.py
```

Try to write it yourself first — you'll learn more that way.

---

## Key concepts from today

- **Claude Agent SDK**: `query()` streams messages; you loop and react to each one.
- **Async generators**: `yield` sends snapshots to the UI in real time.
- **Tools**: giving Claude `Read`, `Edit`, `Glob`, `Bash` lets it explore and modify the
  codebase on its own.
- **`permission_mode`**: controls what Claude can do without asking. `"acceptEdits"` auto-
  approves everything, which is safe inside the Docker container.
