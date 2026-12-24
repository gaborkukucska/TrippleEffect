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
    Edit the created `.env` file with your API keys (OpenAI, OpenRouter, GitHub PAT, local Ollama/vLLM endpoints, etc.). Set `MODEL_TIER` to `LOCAL`, `FREE`, or `ALL`. The models of the bootstrap agents (Admin AI, Guardian, Project Manager) are set in `config.yaml`, which the setup copies from `config.yaml.example`.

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
    The whole suite (about 2300 tests) runs offline in about 5 minutes and must pass with no failures. It uses neither your `config.yaml` nor your projects, and writes nothing into the repository. Without Taskwarrior and Node.js the tests that need them are skipped:

    ```bash
    .venv/bin/pip install -r requirements-dev.txt
    .venv/bin/python -m pytest -q tests          # -n 4 runs four at a time (run a failed timing test again without it)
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

### Decision models (yes / no without a chat reply)
A decision model reads a text and answers a typed question with a probability, in one request (`POST /v1/systemone`, Ollama 0.35 or later). Since Round 5t the framework can ask one two things:
* **The Constitutional Guardian's review:** a reply the decision model judges to keep every principle with probability `DECISION_GUARDIAN_CLEAR_THRESHOLD` (0.9) or more is `<OK/>` at once. Anything less goes to the chat Guardian as before - a concern always comes from the chat Guardian, which has to explain it.
* **The PM wake gate:** when the watchdog would wake a PM in `pm_manage` or `pm_standby` ONLY because a worker sits in `worker_wait`, and the decision model gives "the PM must act now" `DECISION_PM_SKIP_THRESHOLD` (0.15) or less, the wake is skipped. A message to the PM, unassigned ready work and the project audit always wake it; after `DECISION_PM_MAX_SKIP_SECONDS` (600) of skipped wakes the PM is woken anyway.

Unsure, unavailable, too slow (`DECISION_TIMEOUT_SECONDS`) or a text longer than `DECISION_MAX_STATE_CHARS`: the chat model decides. To use it:
1. On the device that serves it (any machine with Ollama 0.35+, e.g. an old laptop; `tev1:0.8b` runs on a CPU): `ollama pull tev1:0.8b`. Its input must fit the model's context window and is never cut, so give it a window that holds `DECISION_MAX_STATE_CHARS` (about 4 characters per token: `OLLAMA_CONTEXT_LENGTH=8192` on that server for 12,000 characters).
2. Switch it on in the `decision_models:` section of `config.yaml` (`enabled: true`, `url: "http://<device>:11434"`), or with `DECISION_MODELS_ENABLED=true` and `DECISION_MODEL_URL=...` in `.env` (a value in `.env` wins). Without a URL the first `OLLAMA_API_URLS` server is used.
3. `collect.py` lists what it did (reviews cleared / sent on, wakes skipped / allowed, failures) in `zz_session_summary.txt`.

**Only one computer?** Do not put the decision model on the chat model's own Ollama when the chat model fills the GPU: Ollama loads a second model only beside an idle first one, so every decision request waits until the agents pause (longer than `DECISION_TIMEOUT_SECONDS`), and loading it can push the chat model out of the GPU (2026-11-30, a laptop with 6 GB of VRAM: 49 of 49 requests timed out, and most of the chat model's 35 reloads followed one). Run a second Ollama for it on the CPU instead (`tev1:0.8b` needs about 1 GB of RAM):
```bash
OLLAMA_HOST=127.0.0.1:11435 CUDA_VISIBLE_DEVICES=-1 OLLAMA_CONTEXT_LENGTH=8192 OLLAMA_MODELS=$HOME/.ollama-decision ollama serve
OLLAMA_HOST=127.0.0.1:11435 ollama pull tev1:0.8b     # in a second terminal
```
and set `DECISION_MODEL_URL=http://localhost:11435` (`CUDA_VISIBLE_DEVICES=-1` hides NVIDIA GPUs; on AMD use `ROCR_VISIBLE_DEVICES=-1`). Since Round 5u the framework warns when the decision server is also the chat model's server, and after `DECISION_MAX_FAILURES` (3) failures in a row it stops asking for the rest of the run (the log says "decision models are OFF for the rest of this run"; `0` = keep trying).

On two devices (2026-11-30: the chat model on one server, `tev1:0.8b` on the laptop) it answered every question in time except the first (most likely while the model was still loading). Keep it loaded on its server (`OLLAMA_KEEP_ALIVE=-1` for that Ollama) so the first request does not time out.

Decision models are never given to agents as chat models. `DECISION_MODELS_ENABLED=false` (the default) turns the whole feature off.

### "Connection ended early ... carried nothing" with a slow model behind a proxy
With native tool calling Ollama sends a tool call only when it is complete: a long file write on a slow model sends nothing for minutes, and a proxy in front of the server (Cloudflare closes a silent connection after about 100 s) cuts it. **Best fix:** on the same network, point `OLLAMA_API_URLS` at the server's LAN address (`http://192.168.x.x:11434`) - no proxy, no cut.

Since Round 5v such a cut after a minute or more goes back to the agent as a reply that was too slow for the connection: nothing was saved, and its notice says to write the file in smaller parts (the first part with `write`, the rest with `append`). Round 5t's answer - writing the tools into the prompt as text (`OLLAMA_TEXT_TOOL_CALLS=auto` / `on`) - does not work with models Ollama has its own tool parser for (qwen3.5, qwen3-coder, ...): that parser reads a call written as text too ([ollama/ollama#19854](https://github.com/ollama/ollama/issues/19854)) and still sends it only when complete. On 2026-11-30 it made every tool call of a 2 h 35 min run disappear, so `OLLAMA_TEXT_TOOL_CALLS` is now `off` by default; leave it off for qwen models. (Round 5u's retry of "XML syntax error" replies as text was removed too; such a reply gets the agent's own unreadable-reply notice, as before Round 5u.)

### The whole system waited hours for a Guardian decision
A concern about a CRITICAL principle (e.g. GP008, a `sudo` command in a message) that the agents cannot settle with a revision goes to you, and all agents pause until you answer the card in the UI - also overnight. `collect.py` (v2.14) lists every such wait and how long it lasted ("the whole system waited for the USER"). The framework itself refuses `sudo`, and stop commands that reach processes outside the project, whatever a message suggests.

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
* **Latest (Round 6j, December 2026):** a clean-up without a change in what the agents do: about 1000 lines of code nothing called are gone (old XML / JSON tool lists, an unused LLM caller, a periodic health check that was never started and would have disturbed waiting agents). `ruff check` runs on GitHub so they do not come back. One thing that looked dead was a missing call: the Guardian's heartbeat timer now stops at shutdown, before the database closes.
* **Round 6i:** a fresh installation works again. A new install got version 3 of the `openai` package, which refused the timeout object the framework passed: the OpenAI and vLLM providers failed at their start. And `config.yaml` (the bootstrap agents) had left the repository without anything creating it, so a new installation had no agents at all: `setup.sh` and `run.sh` now copy `config.yaml.example` when the file is missing (yours is never touched). The test suite no longer needs your `config.yaml`, writes nothing into the repository, and runs on GitHub for every push (Python 3.11, 3.13 and 3.14, with Taskwarrior and Node.js).
* **Round 6h:** when the Admin AI wants you to decide about a stuck task, you get the decision card and the system pauses - at once. Before, the Admin AI (told "... or ask the user" at the ladder's second step) asked in a chat reply: plain text, nothing paused, and the card came only at the third step (6 strikes, 10 minutes later). It now hands the task to you with `system_help` `ask_user_about_stuck_task`, and is told not to ask in a text reply; the ladder then counts it as your step, so you are not asked twice.
* **Round 6g:** a test that keeps failing is now named even while other tests get fixed around it. In the WiFi_Snake_Game run, `test_check_collisions_wall` was itself wrong (it asserts a wall collision "at x=0" without moving the player back to x=0); W2 rewrote `check_collisions()` in the server for 45 minutes and re-sent the same edit 14 times. The framework's "the TEST may be what is wrong" note never came, because it only counted runs whose whole set of failing tests stayed the same and in which a file changed. Now each failing test is followed on its own: after 4 runs over 20 minutes with files changed in between, it is named with that advice - in that run at 20:46, 40 minutes before the run ended.
* **Round 6f:** when a worker's task stays stuck after its PM and the Admin AI were told, you now get a decision card like the Constitutional Guardian's - **Tell the Admin AI** (with what should happen to the task), **Keep going**, or **Stop the worker** - and the whole system pauses until you answer; typing a message in the chat also answers it (it goes to the Admin AI with the stuck task's facts). Before, the "[Needs your decision]" notice was plain text and every agent went on. The run check also explains a Flask 404 that cost three workers half an hour: `send_from_directory('public', ...)` in `server/server.py` looks in `server/public/`, because Flask takes a relative folder from the app module's folder, not from where the program is started.
* **Round 6e:** a page whose script imports a file the server does not send is no longer passed as working. In the Laptop_Snake_Multiplayer run, `public/client.js` imported `/src/snake.js`, which the server (sending only `public/`) answered with 404 - the module never ran and "Start Game" did nothing, while every run check passed. The run check now follows a page script's `import`s (resolved against the script's address) and checks the page's files also when the project's server is already running. The project plan card you are shown now counts as the Admin AI's answer, so it no longer gets an extra turn to "answer" (it had started writing the game itself) and you no longer get a false "did not answer" notice.
* **Round 6d:** your message is answered, not acknowledged. Round 6b had given each message you type an id like the messages between agents, so the Admin AI was told to "acknowledge it with mark_message_read" - it marked your messages read instead of answering them, and after the restart of 12:44 its welcome came in the same reply as that call and only reached the internal comms panel: the main chat stayed empty. Your messages are no longer listed as messages between agents; only what you actually see (a text reply, or a message sent to you) counts as an answer - text written next to a tool call does not reach the main chat; and the Admin AI's `startup` state, where your first message is answered, gets the same follow-up turns and "the user is waiting" checks as the conversation.
* **Round 6c:** an address of this computer the Admin AI gives you (`http://localhost:9090`) is checked first - when nothing answers on that port the message is held back and the Admin AI is told (it had said "the game is running!" about a server the framework had stopped 30 s after its start); a command stopped at its timeout now says plainly that nothing of it runs any more; your message counts as unanswered also after the Admin AI marked it read (it then left the history, and Round 6b's check missed the silent end of turn); a provider's rate limit no longer counts as the agent's empty reply; and an opened session remembers when its PM last audited the project (opening the finished game started a new 17-minute audit).
* **Round 6b:** the Admin AI can open a saved project session itself (`system_help` actions `list_sessions` / `open_session`, like the UI's Load Session - its own conversation and your chat stay): after a restart it could find the finished game's files but not run them, because commands only run in the open session's workspace (the new, empty one). And your message never ends in silence: the Admin AI may use as many tools as it needs, but when its turn ends without an answer it gets one more turn to tell you what it found, and if that ends silent too you get a notice in the main chat; the watchdog no longer sends an Admin AI that is still answering you to standby. A `projects_base/...` path from a tool result is not run (it is no real path), and a stuck task's notice for you is now shown in the main chat.
* **Round 6a:** the Admin AI reads the result of a tool call that failed instead of ending its turn there (asked to start the finished game, its start command failed and the user got no answer); a path that starts with an invented workspace root (`/workspace/PROJECT_PLAN.md`, `cd /shared_workspace && ...`) is taken relative to the project folder, with a note.
* **Round 5y:** a rung of the stuck-task ladder waits for the one before it: the Admin AI and you are told only when the task is still stuck 10 minutes (`ESCALATION_MIN_GAP_SECONDS`) or more after the rung before (on 2026-12-01 the PM was told, created the right task 27 s later - and the Admin AI and you were told anyway within 4 minutes).
* **Round 5x:** a stuck task climbs a ladder: each time a worker is forced to report on a task, or its "finished" is refused for a problem it was already refused for, the task is stuck once more - at 2 the Guardian tells its PM, at 4 the Admin AI, at 6 you (a notice in the UI, nothing is paused; again every 6 more). The framework states the facts; what to do with the task is the PM's, the Admin AI's or your decision (2026-12-01 a worker was refused 10 times on a task that could not succeed as written, its PM was told twice, and nobody else heard of it).
* **Round 5w:** a page in its own folder (src/ui/index.html, sent with `express.static(path.join(__dirname, '..', 'ui'))`) counts as sent by the server (a task was refused 8 times with "NO server file of the project sends this page"); the run check asks for the page's script and style files the way a browser does - from the page's address, not its folder - and names a file the server does not send (`../client/client.js` from a page served at / is /client/client.js: 404, so the game could not run while every file existed).
* **Round 5v:** the Round 5t TEXT tool calls lost every tool call after a proxy cut (Ollama's qwen3.5 parser reads a call written as text too and sent it as `tool_calls` in the stream, which the streamed path ignored; no task was finished in the last 2 h 35 min of the two-device run): the streamed path now takes `tool_calls`, `OLLAMA_TEXT_TOOL_CALLS` is `off` by default, and a tool reply a proxy cut after a minute or more goes back to the agent with the advice to write in smaller parts instead of being retried unchanged; the Round 5u text retry of "XML syntax error" replies was removed.
* **Round 5u:** `kill -9 PID` is no longer refused as "every process of the group" (its signal `-9` was read as the target - the start of a chain that ended with a `sudo` advice and the whole system paused 8 hours for the user); a background start blocked by an older copy of the project's program that runs OLD code stops that copy (as the run check does), and a copy that runs the current code is named as the running program; decision models stop being asked after `DECISION_MAX_FAILURES` (3) failures in a row, and a decision server that is also the chat model's server is named (on one laptop all 49 requests timed out and most of the chat model's reloads followed one) - README "Decision models" shows a CPU-only second Ollama for one computer; a tool call Ollama could not read itself ("XML syntax error ... unexpected EOF") is asked again with the tools as text; notices about an earlier unusable reply leave the history once a reply works; `collect.py` v2.14 names every time the system waited for the user, and for how long.
* **Round 5t:** decision models - small models that answer a yes / no question in one short request instead of a whole chat reply (Ollama 0.35+, `tev1:0.8b`, `tev1`, `nimble`) - can take two narrow decisions off the chat models: the Constitutional Guardian's review of a message, and whether a PM woken by the timer only because a worker waits must act now. Off by default (`DECISION_MODELS_ENABLED`), with their own server (`DECISION_MODEL_URL` - a second, small device is enough); see "Decision models" below. A tool reply that a proxy cut while it was silent (Ollama sends a native tool call only when it is complete, so a long file write on a slow model sends nothing for minutes) is asked again at once with the tools written into the prompt as text, so the reply streams (`OLLAMA_TEXT_TOOL_CALLS`); a config.yaml save from the UI keeps every section.
* **Round 5s:** a program an agent started with ` &` no longer outlives the framework: every agent shell carries the framework's identity, the framework stops its agents' programs when it shuts down, stops programs left over from an earlier run when it starts, and frees a port such a leftover holds (yesterday's game server held port 3000 through a whole 8-hour run: every new start crashed with EADDRINUSE, and the PM made a copy of the server from the leftover's command line); a fix task the PM gives to another worker no longer spawns nested fix tasks for the file's author; the kick-off notes name the test command that runs the PLANNED test files (`node --test tests/*.test.js` matched none of `tests/test_x/x.test.js`, so `npm test` ran no tests).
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
