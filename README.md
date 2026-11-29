<!-- # IT IS CRITICAL THAT ALL AIs and LLMs FOLLOW THE DEVELOPMENT INSTRUCTIONS IN THE `helperfiles/DEVELOPMENT_RULES.md` FILE WHEN FURTHER DEVELOPING THIS FRAMEWORK!!! -->
# 🚀 TrippleEffect Multi-Agent Framework

**Version:** 2.53

> **⚠️ EXPERIMENTAL SOFTWARE — R&D USE ONLY**
>
> TrippleEffect is an **experimental research framework** under active development.
> It grants AI agents access to tools that while sandboxed, can read, write, and execute on your system!
>
> 🔒 **Recommended to install and run TrippleEffect inside an isolated virtual machine or container.**
> Do not run it on a machine with sensitive data or production workloads.
> You have been warned! 🧪

---

<p align="center">
  <img src="docs/Screenshot_000.png" alt="TrippleEffect Framework Hero" width="100%">
</p>

<p align="center">
  <img src="docs/Screenshot_001.png" width="32%">
  <img src="docs/Screenshot_002.png" width="32%">
  <img src="docs/Screenshot_003.png" width="32%">
</p>

---

Welcome to **TrippleEffect** — an asynchronous, multi-agent framework designed to bring the liberating potential of AI to **everyone**, even on modest hardware! 📱✨

My original aim was ambitious yet simple: **create an agentic framework that enables small to medium-sized local LLMs to run efficiently** — even when their context windows are tiny and your GPU memory is tight. I believe the true revolution of LLMs happens when anyone, even someone with just an old Android phone, can run a functioning agentic system **24/7** to help them with any digital task! 🌍💪

---

## 🧩 How It Works — The Secret Sauce

### 🏗️ Four Layers of Intelligence

TrippleEffect orchestrates AI agents through a layered hierarchy — each layer has a clear purpose, and the framework manages all communication between them:

```text
  ┌─────────────────────────────────────────────────┐
  │                  🧑 YOU (Human)                  │
  │          Chat naturally, approve plans           │
  └──────────────────────┬──────────────────────────┘
                         │
                         ▼
  ┌─────────────────────────────────────────────────┐
  │            👑 ADMIN AI (Orchestrator)            │
  │   Understands your goals · Creates projects     │
  │   Audits progress · Reports back to you         │
  └──────────────────────┬──────────────────────────┘
                         │ delegates
                         ▼
  ┌─────────────────────────────────────────────────┐
  │          👔 PROJECT MANAGER (PM Agent)           │
  │   Decomposes plans · Builds teams · Assigns     │
  │   tasks · Monitors workers · Runs audits        │
  └───────┬──────────┬──────────┬───────────────────┘
          │          │          │ activates
          ▼          ▼          ▼
  ┌──────────┐ ┌──────────┐ ┌──────────┐
  │ 👷 W1    │ │ 👷 W2    │ │ 👷 W3    │  ...
  │ Coder    │ │ Designer │ │ Researcher│
  │ writes   │ │ builds   │ │ explores │
  │ code     │ │ UI       │ │ the web  │
  └──────────┘ └──────────┘ └──────────┘
                         +
  ┌─────────────────────────────────────────────────┐
  │      🛡️ CONSTITUTIONAL GUARDIAN (Oversight)      │
  │   Reviews every output · Enforces governance    │
  │   Flags violations · Escalates to you           │
  └─────────────────────────────────────────────────┘
```

### 🧠 Context Management — Doing More with Less

The **#1 challenge** with local LLMs is limited context. TrippleEffect tackles this head-on:

| Strategy | What It Does |
| --- | --- |
| 🔄 **State Machine Workflows** | Each agent follows a strict state graph (`startup` → `work` → `report` → `wait`). The framework injects *only* the prompts relevant to the current state, keeping context lean. |
| 🌳 **Bounded Workspace Trees** | Agents see a pruned file tree of the shared workspace (max depth 4, max 200 files, `node_modules` excluded) — just enough awareness without the bloat. |
| 📋 **Filtered Task Views** | When the PM lists tasks, the framework auto-filters to show only *unassigned* work — no dumping hundreds of already-delegated items into the prompt. |
| 🗜️ **Auto Context Summarization** | When an agent's history grows too long, an LLM summarizes older messages while preserving critical anchors (tool results, state transitions). |
| 📬 **Message Inboxing** | Messages between agents are queued and delivered only when the recipient enters a safe state — no context pollution mid-thought. |
| 🎯 **Focused Tool Surface** | Each call shows a tool's actions and parameters for the caller's role and state only, and tools unrelated to the agent's task are offered on request - about half the tool-schema tokens of every call. |
| ✂️ **Edits by Name** | `replace_function` swaps one function, class or method by its name: the framework finds the lines, the model writes only the new definition. Reading works the same way. |
| 📂 **Contextual Error Recovery** | When agents hit file-not-found errors, the framework immediately appends the real directory listing to the error so agents self-correct without retry loops. |

### 🔁 Assisted Workflows — The Framework Does the Heavy Lifting

Agents don't just chat — the framework actively manages their lifecycle:

* 🔄 **Auto-Reactivation** — Agents in persistent states (`pm_manage`, `pm_audit`, `worker_work`) are automatically re-scheduled after each cycle. No waiting, no stalling.
* 🔁 **Duplicate Detection** — If an agent repeats the same tool call, the framework serves cached results and injects corrective guidance. After 3+ repeats, it force-advances the workflow.
* 🛡️ **Loop Interception** — The `NextStepScheduler` monitors for autoregressive loops and can inject emergency overrides or force state transitions.
* 🏥 **Health Monitoring** — The `AgentHealthMonitor` tracks cycle patterns. If an agent stalls, the Constitutional Guardian writes a diagnostic report and delivers it to the agent's supervisor.
* 🔀 **Automatic Failover** — If a model or provider fails, the framework tries alternate local APIs, then alternate models, then external providers — all transparently.
* 🧰 **Smart Error Recovery** — When a tool call fails, the error message includes the tool's own documentation so the agent can self-correct.
* 🧩 **Smart Decompose Detection** — Workers can skip decomposition for simple tasks. The framework validates transitions by checking worker-owned sub-tasks (not unrelated dependent tasks), so workers never lose their assigned task.

### 🔑 Key Design Principles

> 💡 **"Run anywhere, run always"** — Optimized for 4-bit quantized models on consumer GPUs
>
> 💡 **"Framework handles orchestration, LLMs handle thinking"** — Agents yield events; the framework decides what happens next
>
> 💡 **"No wasted tokens"** — Every system message, every tool result, every context injection is bounded and filtered

---

## ⚡ Quick Start (Setup and Running)

Ready to dive in? Here's how to get your agents up and running quickly:

### Prerequisites

* **Termux app** if used on Android mobile devices! 📱
* Python 3.10+
* Node.js and npm (only if using the optional Ollama proxy)
* Access to LLM APIs (OpenAI, OpenRouter) and/or a running local **Ollama** or **vLLM** instance.
* Nmap to enable automatic local API provider discovery (optional).
* **[SearXNG](https://github.com/searxng/searxng)** running locally for superior open-source intelligence gathering via the web search tool (highly recommended).

> **📱 Termux/Android Note:** The setup script automatically detects Termux and uses `pkg` instead of `apt-get`/`sudo`. Some optional features (local network API scanning via `netifaces`/`nmap`) may require additional packages: `pkg install libffi openssl clang`. The framework runs fully without these optional packages — network scanning simply falls back gracefully.

### Setup Steps

1. **Clone the repository:**

    ```bash
    git clone https://github.com/DeveLooped-INC/TrippleEffect.git
    cd TrippleEffect
    ```

2. **Run Setup Script:**
    *(This creates the environment, installs dependencies, and copies `.env.example`)*

    ```bash
    chmod +x setup.sh run.sh
    ./setup.sh
    ```

3. **Configure Environment:**
    Edit the created `.env` file with your API keys (OpenAI, OpenRouter, GitHub PAT, local Ollama/vLLM endpoints, etc.). Set `MODEL_TIER` to `LOCAL`, `FREE`, or `ALL`.

4. **Run:**
    *(This activates the environment and starts the application using FastAPI)*

    ```bash
    ./run.sh
    ```

    Since Round 5r `run.sh` keeps the computer awake while the framework runs (`systemd-inhibit --what=sleep:idle`, where the system allows it without a password; it says which at the start). `TE_INHIBIT_SLEEP=0 ./run.sh` allows sleep. Closing a laptop's lid can still suspend it (logind ignores this lock for the lid switch by default) - keep the lid open for long runs. Where `run.sh` cannot take the lock, start it yourself:

    ```bash
    systemd-inhibit --what=sleep:idle --why="TrippleEffect run" ./run.sh
    ```

5. **Access UI:**
    Open your browser to `http://localhost:8000` 🎉

6. **Run the tests (optional):**
    The whole suite runs offline in a few seconds and must pass with no failures and no warnings:

    ```bash
    .venv/bin/python -m pytest -q tests          # add -W error to turn any new warning into a failure
    ```

---

## 🛠️ Troubleshooting

### Protecting a remote Ollama server
Ollama has no authentication of its own: anyone who can reach a published Ollama server can run models on it. Never publish one without a front end that checks credentials, and give the framework those credentials in `.env`:
* **Cloudflare tunnel:** add a Cloudflare Access application for the host name with a *Service Auth* policy and create a service token (Zero Trust → Access → Service credentials). Set `OLLAMA_CF_ACCESS_CLIENT_ID` and `OLLAMA_CF_ACCESS_CLIENT_SECRET`.
* **Reverse proxy (Caddy, nginx):** have it require `Authorization: Bearer <token>` and set `OLLAMA_API_KEY=<token>`.

The credentials go only to the servers in `OLLAMA_API_URLS` (`OLLAMA_AUTH_HOSTS` can narrow them further), never to an Ollama found by the network scan or to the localhost one. A server that answers 401/403 is reported in the log with what to set.

**Logs written before Round 5r hold these credentials in full** (every "Request Headers Sent" line, and the `CF_Authorization` cookie of the answers). Since Round 5r the log shows them as `[REDACTED: N chars]`, and `collect.py` v2.12 redacts them in its export of older logs as well - but the raw files under `logs/` stay as they were: delete them, and rotate the service token (Zero Trust → Access → Service credentials) if such a log was shared.

### Agents still use the local Ollama although `OLLAMA_API_URLS` points to another server
Since v2.51, Ollama URLs given in `OLLAMA_API_URLS` **replace** the default `http://localhost:11434`. If you want the agents spread over your local Ollama **and** the listed servers, set `OLLAMA_INCLUDE_LOCALHOST=true` (or list the localhost URL explicitly). A server given by host name (`https://ollama.example.com`) appears as provider `ollama-local-ollama-example-com`; the local one is `ollama-local`.

### "Port 3000 is already in use" from the first minute of a run
Before Round 5s, a server an agent started with ` &` kept running after the framework stopped, and held its port in the next run. Since Round 5s the framework stops its agents' programs at shutdown and stops leftovers of earlier runs at startup (the log says "Orphan stopped ..."). A port held by a program that TrippleEffect did not start is never touched: stop that program yourself, or give the project another port.

### A run seems stuck for hours
Check whether the host went to sleep (the log stops, then watchdog ticks resume all at once). Since Round 5r the framework says so itself: a "Host sleep detected: ..." warning in the log and a 😴 message in the main chat, and `collect.py` lists every stretch of 10 minutes or more without a log entry in `zz_session_summary.txt`. `run.sh` keeps the computer awake where it can (see the Quick Start). With Ollama started with `-np 1` (one request at a time), agents wait for each other by design - a long wait for the single slot is not a hang.

### The startup log says ".env sets X 2 times with different values"
python-dotenv uses the LAST value of a key, so a second block (for example the "Ollama Specific Overrides" copied from `.env.example`) silently overrides your own settings. The warning names both lines and the one that applies; remove or comment out the others. `collect.py` lists such keys at the end of `zz_env_redacted.txt`.

### "RAW template" Warnings in Logs (Ollama)
A model whose template is `{{ .Prompt }}` is usually formatted by a renderer built into Ollama (qwen3.5, gemma4); the framework reads `/api/show` and warns only when Ollama reports neither a renderer nor capabilities for the model. In that case multi-turn conversations may not be formatted correctly. (Until Round 2n the framework sent a ChatML `template` field, but Ollama's `/api/chat` has no such field and ignored it, so it was removed in Round 2o.)

**Fix via Ollama CLI:**
Give the model a chat template in your local registry:
1. Export the current Modelfile: `ollama show --modelfile <model_name> > Modelfile`
2. Replace the `TEMPLATE """{{ .Prompt }}"""` line with the appropriate chat template.
3. Overwrite the model: `ollama create <model_name> -f Modelfile`
4. Clean up: `rm Modelfile`
---

## 📚 Documentation

To keep this README clean and exciting, we've moved all the heavy lifting and detailed technical documentation into the `docs/` and `helperfiles/` folders. Check them out here:

* 📖 **[Framework & Architecture](docs/FRAMEWORK.md)** - Deep dive into how the AgentManager and Lifecycle works. Includes recent optimizations like safe workspace context bounded mappings.
* 💡 **[Core Concepts](docs/CORE_CONCEPTS.md)** - Learn about our state machines, intelligent model handling, and more.
* ✨ **[Features Breakdown](docs/FEATURES.md)** - Explore our robust error handling, sandboxing, and Agent Health Monitoring.
* 🛠️ **[Technology Stack](docs/TECH_STACK.md)** - The nuts and bolts (Python, FastAPI, WebSockets, Taskwarrior, SQLite).
* 🧠 **[Tool Making Guide](docs/TOOL_MAKING.md)** - How to build custom tools for your agents.
* 📋 **[Project Plan & Roadmap](helperfiles/PROJECT_PLAN.md)** - See our development phases and future goals.
* 📜 **[Development Rules](helperfiles/DEVELOPMENT_RULES.md)** - Essential guidelines for contributing.

---

## 🚀 Development Status

* **Current Version:** 2.53
* **Latest (Round 5s, November 2026):** a program an agent started with ` &` no longer outlives the framework: every agent shell carries the framework's identity, the framework stops its agents' programs when it shuts down, stops programs left over from an earlier run when it starts, and frees a port such a leftover holds (yesterday's game server held port 3000 through a whole 8-hour run: every new start crashed with EADDRINUSE, and the PM made a copy of the server from the leftover's command line); a fix task the PM gives to another worker no longer spawns nested fix tasks for the file's author; the kick-off notes name the test command that runs the PLANNED test files (`node --test tests/*.test.js` matched none of `tests/test_x/x.test.js`, so `npm test` ran no tests).
* **Round 5r:** a server file in `public/`, `static/` or `client/` counts as the project's server when the project starts it (or no page loads it and it is server-side code) - such a file was invisible to the page check, and a task was refused 70 times in 3 h 45 min with a finding nothing could clear; the run check names a server that accepts the connection and never answers GET / (an `http.createServer()` without a request handler, and the function that has one but is never called); the kick-off no longer plans a server file a task names bare (`server.js`) inside `public/`; credential headers (the Cloudflare Access token of Round 5q, a bearer key, `Set-Cookie`) are masked in the log, and `collect.py` v2.12 redacts them in old logs too; `run.sh` keeps the computer awake with `systemd-inhibit` where it can, and a sleep is named in the log and the main chat (two sleeps froze a run for 2 h 6 min).
* **Round 5q:** a remote Ollama can be protected: the framework sends `OLLAMA_API_KEY` (as a bearer token) and/or a Cloudflare Access service token (`OLLAMA_CF_ACCESS_CLIENT_ID` / `OLLAMA_CF_ACCESS_CLIENT_SECRET`) to the servers listed in `OLLAMA_API_URLS` - and only to them - and says in the log when a server asks for credentials. See "Protecting a remote Ollama server" below.
* **Round 5p:** a Constitutional Guardian concern about GP008 (Safe Command Execution) on a message whose commands only work on the project's own files (`cat src/...`, `pytest tests/...`) is cleared by the framework, and the Guardian's prompt says that relative paths are project files (a false GP008 concern paused the whole system for 78 minutes); a new Python file that would put a folder `x/` beside `x.py` (or `x.py` beside a package `x/`) is not written, with how to do it instead (src/server/ beside src/server.py cost a run 4 hours of ImportError).
* **Round 5o:** a command stops only the project's own processes: `pkill` / `killall` / `pgrep | xargs kill` / `kill PID` / `fuser -k` / `lsof | xargs kill` that would reach TrippleEffect itself (or any process not started in the workspace) is NOT run, and the refusal names the project's matching processes by pid (an agent's `pkill -f "python.*main"` stopped the framework); a Python file that imports its own folder as a package is started as `python -m src.main` by the run check, and a README that says `python src/main.py` for it is named.
* **Round 5n:** the run check opens the page the way a browser does: a `200 text/html` answer with an EMPTY body (a handler that failed after the headers, e.g. Python's `wfile.write()` given a str) is named with the server's own error for that request; a `websockets` import counts as a WebSocket server only when its `serve()` is called.
* **Round 5m:** a `replace_function` that brings a start block (`if (require.main === module)` / `if __name__ == '__main__':`) removes the bare top-level call of the same function the file still made when it was loaded (W1's tests hung for six minutes behind it); the test-hang hint names the line that has to go; the run check names a JavaScript server that never calls `.listen(...)` and only keeps running because of its timers.
* **Round 5l:** workers work together with fewer round trips: the task that makes the program's start file is finished only when the program starts (a module another open task has not written yet does not hold it up), and a verify task whose program check fails because of another worker's file gives the finding straight to that file's author as a fix task (the verify task waits, the PM is told and relays nothing). The collaboration roadmap (git as the framework's memory, patch proposals, per-function locks, a contract file, per-worker ports) is in [the project plan](helperfiles/PROJECT_PLAN.md#collaboration-roadmap-planned-after-round-5l).
* **Round 5k:** Flask's debug reloader breaking a server that changes its working folder is named as the cause (run check and background check); pytest in a workspace without its own configuration uses the workspace as its rootdir (`.te_background/pytest.ini`), not the framework's `pyproject.toml`; tool results show the framework's Python environment and folder as `python`, `site-packages/...` and `<framework>`; a `cd shared_workspace` inside a command chain is dropped.
* **Round 5j:** a `replace_function` whose code is exactly what the file already has says "Nothing changed" with the file's open findings instead of "Successfully applied"; a missing-import note says how to add the line (`replace_function` with only the import line as `code`); the kick-off drops a planned `public/html/index.html` or `public/css/styles.css` beside the task's `public/index.html` / `public/styles.css`.
* **Round 5i:** the run check recognises Python socket / socketserver / asyncio / websockets servers (the audit had never started `server/server.py`); a program that binds its port twice, a copy of the server the framework started that runs old code (stopped and the current code checked) and a server that does not answer HTTP are named; a command started with ` &` is looked at 2.5 s later (still running, or the error it ended with and who holds its port); the Admin AI's `send_message` to `user` reaches the main chat, and in `admin_standby` it processes a tool result; a page that opens a WebSocket no server accepts, and `ws://${location.host}:8080`, are named; a pytest run that printed its summary and did not end names the non-daemon thread a test started; `file_system` read with `function` and no `filename` finds the file.
* **Round 5h:** the known issues of the 2026-11-16 run: a tool call that a qwen model writes as text in its own `<function=...><parameter=...>` format is run (and a state request inside any tool is one); a page that no server sends is named as soon as the page, its script or a server file is saved; a `file_system` read longer than `FILE_READ_MAX_CHARS` (24,000) comes in parts with the file's outline instead of filling the context window (W1 needed 136 summaries in one task); a reply that only thought until its output limit gets no larger budget, it thinks less; a worker that asked for worker_report itself and goes on working on its open task is moved back to worker_work instead of being refused (147 refused calls).
* **Round 5g:** a test run that does not end names the file and the module behind it - what a module starts when it is LOADED (a timer or a WebSocket, through the functions it calls, also inside top-level `if`/`else`), a stop function counts only for the timer it really clears, a hint reads the test files its command names, and a completion check runs the files of a hanging run one by one; a hanging test file or module another worker made gets a fix task for that worker (the test task waits); `replace_function` replaces a test block named by its call head (`describe('...'`) instead of nesting the suite into itself, and takes the exports by name (`function='module.exports'`: every copy merged into ONE object, inside `typeof module` for a page's script); a page's script with unguarded `module.exports` is named; a worker writes the tests of its own other task when it works on that task.
* **Round 5f:** the framework does not start while one of its own files does not compile; `replace_function` takes code that holds several definitions (each replaces the one of that name, a copy that is in the file twice goes too, import lines and exports are merged); a looping worker is answered in its work state with what is different about its call (twice per task) before it is moved to worker_report; `find_replace` without a filename is applied to the one file that holds the text; an answer acknowledges the sender's messages; a browser project used across devices gets a server in its plan.
* **Round 5e:** an import or attribute error of an installed library comes with the names the library really has; `replace_function` also merges import lines and replaces or adds the start block (`if __name__ == '__main__':`); a Flask app that nothing starts is named with the lines to add; a worker stays on the task it has started.
* **Round 5d:** a project is not complete while its start command ends at once, while no server sends its page or answers the page's requests, or while a script the page loads calls `require(...)`; the Admin AI reports a broken project to its PM instead of patching it, and is idle again after its answer.
* **Round 5c:** one worker changes a file at a time (another worker's task waits for it); a repeated read or edit really runs when someone else changed the file; `replace_function` also replaces and adds JavaScript test blocks by their title and keeps a definition at the column of its siblings.
* **Round 5b (November 2026):** a finished project must be the product. The audit now gets what the framework reads from the workspace - code that no part of the program loads, test files in which nothing runs - together with the objective, and its completion report waits while such findings are open; a completion report that an agent only marked as read is no longer lost before it reaches the user (`src/utils/product_check.py`).
* **Round 5a (November 2026):** the model-facing surface. Every call now shows each tool as the caller uses it and offers topic tools (assets, GitHub, offline libraries) on request - about half the tool-schema tokens of every call (`TOOL_SURFACE`, `src/agents/tool_surface.py`); `code_editor` action `replace_function` changes or adds one function, class or method by its name (no line numbers, no search text) and `file_system` `read` with `function` reads just that one; `collect.py` v2.9 measures what each call spends on system prompt, tool schemas and conversation (`zz_context_budget.txt`).
* **Recent Highlights (v2.52, October 2026):** Rounds 2n–3t, driven by whole projects built with `qwen3.5:4b` / `qwen3.5:9b`: the framework now guards a project as a whole - one task per worker, workers never change other workers' files (or any files while their tasks wait), the Admin AI leaves a PM's project to the PM; test tasks finish only after a passing test run, and failed runs come back with a diagnosis (tests that pass alone, the same tests failing again and again, calls that do not match the code, state shared by all tests, Python imports of JavaScript); Python tests of JavaScript code become JavaScript tests and Python copies of JavaScript are refused; project updates for a running project; native tool calls for OpenRouter; history compaction and message delivery to busy agents; `.env` keys set twice are reported. 1663 tests, 0 failures, 0 warnings. Details: `helperfiles/PROJECT_PLAN.md`, Phase Z.
* **Earlier Highlights (v2.51, October 2026):** Small-model reliability rounds (Review Round 1, Rounds 1c–2m) driven by real runs with `qwen3.5:4b` and `qwen3.5:9b`: a deterministic policy gate and a single sandboxed shell runner; a self-healing Taskwarrior store; tool calls accepted in the shapes small models really send (aliases, mixed JSON/Python, off-by-one line ranges, cut-off JSON); per-state tool allowlists enforced in the executor; replies that only "think" are retried with thinking switched off; idle PMs are woken for unassigned work and workers cannot park on their own open task; broken kick-off plans keep their valid parts; explicit `OLLAMA_API_URLS` replace localhost; and a clean, fully running test suite (1057 tests, 0 failures, 0 warnings on Python 3.13/3.14). Details: `helperfiles/PROJECT_PLAN.md`, Phase Z.
* **Earlier Highlights (v2.50):** Long-Run Stability & JSON Resilience (May 2026) — Finalized the implementation of a 3-tier resource exhaustion limit system (Teams, PMs, Workers). Migrated the entire authentication flow to native bcrypt with robust session heartbeat controls. Implemented an advisory LoopCoordinator layer with an asyncio.Lock based cycle execution queue to entirely eliminate watchdog thrashing. Added robust `scope` resolution logic to `test_runner` and `codebase_search` tools to unlock collaborative codebase interaction. Completely refactored the Admin AI's `ProjectCreationWorkflow` JSON parser to natively intercept and capture Markdown-formatted plans, permanently resolving `JSONDecodeError` workflow stalls.
* **Current Phase:** Target Phase 28 features Advanced Memory & Learning systems, proactive behaviors, and federated communication foundations.

## 🤝 Contributing & License

Contributions are absolutely welcome! Please follow standard fork-and-pull-request procedures and adhere strictly to our `helperfiles/DEVELOPMENT_RULES.md`.
This project is licensed under the **MIT License**.

## 🎉 Acknowledgements

* Inspired by AutoGen, CrewAI, and other brilliant multi-agent frameworks.
* Built with various amazing LLMs like Google Gemini, Meta Llama, DeepSeek, and more!
* Special THANKS to OpenRouter, HuggingFace, Google AI Studio, and the incredible open-source local AI hardware running community!

---
*Built with ❤️ and various LLMs guided by Gabby.*
<!-- # IT IS CRITICAL THAT ALL AIs and LLMs FOLLOW THE DEVELOPMENT INSTRUCTIONS IN THE DEVELOPMENT_RULES.md FILE WHEN FURTER DEVELOPING THIS FRAMEWORK!!! -->
