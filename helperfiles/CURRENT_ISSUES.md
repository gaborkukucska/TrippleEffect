<!-- # START OF FILE helperfiles/CURRENT_ISSUES.md -->
# TrippleEffect - Current Issues

**Last Updated:** 2026-12-24 (v2.53, after Round 6j; Rounds 3u-4o: see their commit messages and tests)
**Based on runs:** Temp_Converter_CLI, Browser_Snake_Game and several WiFi snake games, 2026-10-18 to 2026-10-26, `qwen3.5:4b` / `qwen3.5:9b` on local and remote Ollama
**Previous audit:** `app_20260430_161149_974450.log` (long-duration stability audit)

---

## Active Issues (October 2026)

### +69. Task data ignores PROJECTS_BASE_DIR
- **Severity:** Low (P3)
- **Description:** found 2026-12-24 while isolating the tests. `project_management.py` keeps a session's `task_data` in `<framework>/projects/...` whatever `PROJECTS_BASE_DIR` says, while every other part of the framework uses that setting. With the default nothing is wrong; with an own folder the tasks and the workspace of one session are in two places.
- **Still open:** using the setting there would leave the tasks of existing sessions behind for whoever has set it; the change needs a fallback to the old place.
- **Files:** `src/tools/project_management.py` (`_get_taskwarrior_instance`, the task aliases)

### +68. A new installation had no agents, and its OpenAI / vLLM providers did not start
- **Severity:** High (P1) for new installations; an existing one was not affected
- **Description:** found by the code review of 2026-12-21 and on a clean checkout. `config.yaml` was removed from the repository on 2026-12-01 and nothing created it. A new `pip install` resolved `openai` to 3.x, which refused the provider's `httpx.Timeout`.
- **Status (Round 6i):** `setup.sh` / `run.sh` copy `config.yaml.example` when the file is missing; the provider uses `openai.Timeout`; the suite runs on a clean checkout in CI.
- **Files:** `setup.sh`, `run.sh`, `src/llm_providers/openai_provider.py`, `tests/conftest.py`, `.github/workflows/tests.yml`, `tests/unit/test_round6i.py`

### +67. The Admin AI asked about a stuck task in plain text; nothing paused
- **Severity:** Medium (P2)
- **Description:** 2026-12-03 ~21:45 (WiFi_Snake_Game, the run of #66 going on). W2's task reached the ladder's second rung; the Admin AI was told "Decide what happens to this task: tell PM1 what to change ..., or ask the user" and asked in its chat reply ("How would you like me to handle this stuck task? ... Please let me know your decision") - no card, no pause. Round 6f's card comes at the third rung only (6 strikes, 10 minutes after the Admin AI).
- **Status (Round 6h):** `system_help` `ask_user_about_stuck_task` shows the card and pauses at once; the escalation message names the call and forbids the text question; the ladder counts it as the user's rung.
- **Still open:** a model that asks in text anyway is not caught (the card still comes at the third rung).
- **Files:** `src/agents/task_escalation.py`, `src/tools/system_help.py`, `tests/unit/test_round6h.py`, `tests/unit/test_round5x.py`, `tests/unit/test_round6b.py`

### +66. A wrong test kept a worker busy for 45 minutes; the "the TEST may be wrong" note never came
- **Severity:** Medium (P2)
- **Description:** 2026-12-03 18:56-21:27 (WiFi_Snake_Game, Python 3.14). `tests/test_game.py::TestGameServer::test_check_collisions_wall` sets `player.position = (100, 100)`, adds the player and asserts a wall collision under the comment "At x=0" (the position was never set back; with `player.position = (0, 10)` all 18 tests pass). W2 ("Fix the failing tests") changed `server/server.py` `check_collisions()` instead and re-sent the same edit 14 times (20:45-21:27). Round 3g's `stuck_note` stayed silent: the duplicate edits changed no file, the set of failing tests shrank as W2 fixed others, and runs of unchanged files got the cached diagnosis. The stuck-task ladder worked (W2 forced to report 3 times, PM1 told at 20:46) but had not reached the Admin AI.
- **Status (Round 6g):** `long_failing_note` follows each failing test on its own (4 runs, 20 minutes, files changed), outside the cache; replayed on this run it speaks at 20:46:22.
- **Files:** `src/utils/test_diagnosis.py`, `tests/unit/test_round6g.py`

### +65. The stuck-task notice was plain text and nothing paused; three workers stuck on a Flask 404 nobody explained
- **Severity:** High (P1)
- **Description:** 2026-12-02 18:17-19:12 (WiFi_Snake_Game, Flask + Socket.IO). W1, W2 and W3 each had a task that touched `server/server.py`; their "finished" was refused 24 times with "http://localhost:5000/ answers 404 instead of the page". The route existed: `send_from_directory('public', 'index.html')` in `server/server.py` - Flask looked in `server/public/`. At 19:08:49 and 19:12:11 the user got "[Needs your decision] W1/W2 is STUCK ..." as plain red text, and every agent went on (the user: it should look like the Guardian's cards and pause the system).
- **Status (Round 6f):** the user's rung is a decision card (Tell the Admin AI / Keep going / Stop the worker) and pauses the system until answered (a typed chat message answers it too); the 404 names Flask's relative folder and how to build it from `__file__`.
- **Next step:** in the next run, check that the card appears and the agent cycles stop ("not started now: the system is paused while the user decides what happens to ...") and that each answer resumes them.
- **Files:** `src/agents/cg_escalation.py`, `src/agents/task_escalation.py`, `src/agents/manager.py`, `src/api/websocket_manager.py`, `static/js/handlers.js`, `src/utils/program_run_check.py`, `tests/unit/test_round6f.py`

### +64. The game page loaded but "Start Game" did nothing; the plan card counted as no answer
- **Severity:** High (P1)
- **Description:** 2026-12-02 14:13-16:14 (Laptop_Snake_Multiplayer). `public/client.js` (a module) imported `/src/snake.js`; `server.js` sent only `public/`, so the browser got 404, the module never ran and no button had a handler. Round 5w checked only the page's `<script src>` / stylesheet files, and the checks of 14:59-15:18 all found the server already running, where only GET / was judged. Separately, the plan shown as the approval card at 14:15:26 counted as no answer: the Admin AI got a silent-turn note, switched itself to `work`, tried to write `src/snake.js` of PM1's project (refused twice), and the user was told at 14:17:15 that it had not answered.
- **Status (Round 6e):** imports of page scripts are followed (`script_imports`, `page_asset_paths`); the running-copy path checks the page's files; a workflow card of the Admin AI answers the user (`answered_by_framework`).
- **Still open (seen in the same run, not yet handled by the framework):** the server hand-rolled a WebSocket upgrade with no frame decoding (it can never read a browser's message; the `ws` package it lists was unused); `const playerId` / `const leaderboard` are reassigned (TypeError at run time); the game loop has no food or collision; the Admin AI's answer to "what is the URL" gave the steps to find the laptop's address instead of the address itself.
- **Files:** `src/utils/program_run_check.py`, `src/agents/user_answer.py`, `src/agents/cycle_handler.py`, `tests/unit/test_round6e.py`

### +63. The user's messages were acknowledged instead of answered; no welcome after a restart
- **Severity:** High (P1) - a regression of Round 6b
- **Description:** Round 6b gave each typed message a `message_id`, so `message_delivery.new_messages_block` listed it under "[NEW MESSAGE(S) FOR YOU]" with "answer with send_message ... then acknowledge it with mark_message_read". 2026-12-02 11:49:02 and 12:46:19 admin_ai answered the startup instruction with mark_message_read; 11:55:43 it marked the user's "There is nothing at http://0.0.0.0:9090/" read (it left the history - the cause behind #62's second part). 12:46:19 (Round 6c) its welcome came in the same reply as that call: text next to a tool call reaches only the internal comms panel, the turn ended in `startup` without another turn, and the user saw nothing for 12 minutes. Round 6c had removed the Guardian's reset to admin_standby (caused by the rate limits) that had hidden the `startup` gap in the run before.
- **Status (Round 6d):** a typed message's id is `user_message_id` (also old `message_id` entries are skipped by the unread lists); only a text reply without tool calls or a delivered send_message counts as the answer; the startup instruction is not a typed message; `startup` gets the conversation's tool reactivation, silent-turn and watchdog checks.
- **Next step:** after a restart, check that the welcome is in the main chat and that no `mark_message_read` for a `user_...` id appears in the log; ask the Admin AI something that needs a tool as the first message.
- **Files:** `src/agents/user_answer.py`, `src/agents/message_delivery.py`, `src/agents/tool_activity.py`, `src/agents/manager.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/agents/cycle_handler.py`, `tests/unit/test_round6d.py`, `tests/unit/test_round6b.py`, `tests/unit/test_round6c.py`

### +62. The Admin AI told the user a stopped server was running; a message marked read was "answered"
- **Severity:** High (P1)
- **Description:** 2026-12-02 11:50-11:56 (Round 6b worked: admin_ai opened the finished Laptop_Snake_Multiplayer). It ran the server without ' &', the framework stopped it after 30 s, and admin_ai told the user "is running! ... http://localhost:9090" from the output it had printed before. The user's "There is nothing at http://0.0.0.0:9090/" was marked read (it left the history); admin_ai restarted the server in the background (it ran) and ended its turn without a word - Round 6b's check found no pending message. Also: 3 rate-limited cycles at start counted as empty replies (the Guardian cleared admin_ai's context), and opening the session started a new 17-minute audit by PM1.
- **Status (Round 6c):** addresses of this computer in messages for the user are checked (`address_check.py`); the timeout message says nothing runs any more; the user's last message is kept on the Admin AI (`pending_for`); key / rate-limit errors are not health-recorded; sessions save the PMs' last audit times.
- **Next step:** after a restart, ask the Admin AI to start a finished project: look for "address_check:" lines and the answer with a working address; check that no "Moved it to 'pm_audit'" follows the session's opening.
- **Files:** `src/agents/address_check.py`, `src/agents/user_answer.py`, `src/agents/manager.py`, `src/agents/interaction_handler.py`, `src/agents/cycle_handler.py`, `src/agents/session_manager.py`, `src/tools/command_executor.py`, `tests/unit/test_round6c.py`

### +61. After a restart the Admin AI could not run a finished project and never answered
- **Severity:** High (P1)
- **Description:** 2026-12-02 10:19-10:25 (after a restart; the open session was the new, empty DefaultProject one) the user asked the Admin AI to start the game finished in the run before. It found the files with file_system scope 'projects' but command_executor runs only in its sandbox or the open session's workspace; `projects_base/...` paths from tool results are no real paths. 54 tool calls later the watchdog told it to request 'admin_standby' and it did, silently - also after the user's "?".
- **Status (Round 6b):** `system_help` `list_sessions` / `open_session` (the UI's Load Session for the Admin AI; it keeps its conversation, the chat stays); the Admin AI's prompt names the current project; `projects_base/` paths are refused with the way to open a session; a silent end of turn gets one more turn, then a notice for the user in the main chat; the watchdog reminds instead of sending it to standby. Round 6a's bug fixed: `/workspace` stripping no longer applies to scope 'projects'.
- **Next step:** after a restart, ask the Admin AI to start a finished project: check "session_open: opened", the server start in the shared scope and the answer with the address.
- **Files:** `src/agents/session_open.py`, `src/agents/user_answer.py`, `src/agents/session_manager.py`, `src/agents/manager.py`, `src/tools/system_help.py`, `src/tools/command_executor.py`, `src/tools/file_system.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/agents/cycle_handler.py`, `src/agents/task_escalation.py`, `prompts.yaml`, `static/js/handlers.js`, `tests/unit/test_round6b.py`

### +60. The Admin AI ended its turn after a failed tool call; agents invented /workspace paths
- **Severity:** High (P1)
- **Description:** 2026-12-02 09:51 the user asked the Admin AI to start the finished game; its command (`cd /shared_workspace && ...`) failed and its turn ended without reading the result - no answer. 41 tool calls with '/workspace/...' paths failed (W2 35, PM1 5).
- **Status (Round 6a):** the Admin AI gets another turn after any tool call; `/workspace` / `/shared_workspace` path prefixes are taken relative to the project folder (with a note), `cd /shared_workspace && ` is dropped.
- **Next step:** ask the Admin AI to start a finished project and check that it answers with the address.
- **Files:** `src/agents/cycle_components/next_step_scheduler.py`, `src/tools/file_system.py`, `src/tools/command_executor.py`, `tests/unit/test_round6a.py`

### +59. A task that could not succeed as written was only ever escalated to the PM
- **Severity:** High (P1)
- **Description:** 2026-12-01 17:08-18:55 W2's "Write pytest tests for client game mechanics in tests/test_client/test_client.py" (the client is public/client.js) was refused 10 times and W2 was forced to report 6 times; PM1 was told twice and kept advising; nobody else heard of it until the user stopped the run.
- **Status (Round 5x):** a stuck task (forced reports + refusals for a problem already refused) goes to its PM at 2, the Admin AI at 4 and the user at 6 (a UI notice, nothing paused; Round 6b: shown in the main chat, it was in the internal comms panel). No language-specific advice was added (the user's direction: TrippleEffect must work with any codebase).
- **Open (direction from the user):** the agents' context must always carry the critical facts, so that they decide well without hand holding - e.g. consistent names, URLs and ports across files, kept with good development hygiene (git: a commit per finished task, the diff of a task in its review). To be planned.
- **Round 5y:** the 2026-12-01 19:42 run told the PM, the Admin AI and the user within 4 minutes while the PM's fix was under way; a rung after the first now waits 10 minutes after the one before.
- **Next step:** check the next run for "told its PM" / "told the Admin AI" / "told the USER" lines, their times, and what the Admin AI decided.
- **Files:** `src/agents/task_escalation.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/tools/project_management.py`, `tests/unit/test_round5x.py`

### +58. A page in src/ui/ counted as not sent; a script the browser could not load passed every check
- **Severity:** High (P1)
- **Description:** 2026-12-01 15:00-15:21 W1's Kick-off Task 1 was refused 8 times with "`src/ui/index.html` ... NO server file of the project sends this page" although src/server/server.js sent src/ui/ (`express.static(path.join(__dirname, '..', 'ui'))`): only the page's first folder was looked for. The page's `<script src="../client/client.js">` resolves to /client/client.js in a browser, which the server did not send (404): no check noticed.
- **Status (Round 5w):** the page's own folder and folder path count (`page_folder_names`); the run check fetches the page's script / style files as a browser does and names those the server does not send. In this run no reply was cut (the longest took 34 s; the Ollama server's own keep-alive relay, outside this repository, was not yet tested by a long silence).
- **Next step:** check that the next refusals name the 404 script instead of the page; watch for a reply over 125 s (no "carried nothing").
- **Files:** `src/utils/product_check.py`, `src/utils/program_run_check.py`, `tests/unit/test_round5w.py`

### +57. Text tool calls lost every tool call after a proxy cut (two-device run)
- **Severity:** Critical (P0) - a regression of Round 5t
- **Description:** 2026-11-30 17:54-20:51 (qwen3.5:4b on BigBOY through Cloudflare, tev1:0.8b on the laptop): five tasks done by 18:09; after one silent cut at 18:16:40 the server was switched to text tool calls and no later reply delivered a tool call (1,261 thinking-only, 622 empty). Ollama's qwen3.5 parser reads text calls too (ollama/ollama#19854) and, in a streamed reply, sends them as `message.tool_calls`, which the streamed path ignored.
- **Status (Round 5v):** the streamed path collects tool calls; `OLLAMA_TEXT_TOOL_CALLS` defaults to `off`; a native tool reply cut silently after 60 s or more goes back to the agent with the advice to write in smaller parts; Round 5u's text retry of "XML syntax error" replies is removed. Decision models worked on two devices (first request timed out while loading; 7 Guardian reviews and 1 PM wake answered, none cleared at 0.9).
- **Next step:** a run with the chat server reached over the LAN (no proxy) if possible; check `collect.py` for "too slow for the connection" and that tool calls keep arriving; collect more decision answers before tuning 0.9 / 0.15.
- **Files:** `src/llm_providers/ollama_provider.py`, `src/llm_providers/text_tool_calls.py`, `src/agents/core.py`, `src/agents/cycle_handler.py`, `src/config/settings.py`, `collect.py`, `.env.example`, `tests/unit/test_round5v.py`

### +56. A refused `kill -9`, a sudo advice and an 8-hour wait for the user
- **Severity:** Critical (P0)
- **Description:** 2026-11-29 22:09 - 2026-11-30 06:32 (qwen3.5:4b on one laptop, tev1:0.8b on the same Ollama): kick-off tasks 1, 2, 3 and 5 were done by 00:09 and Task 4 at 03:39, then nearly 3 hours of port trouble around the verify task (8080 held by a user program, then old copies of the project's server on 8081). The framework named the old copy (pid 140584) and said `kill 140584`; `kill -9 140584` was refused as "every process of the group" (the guard read -9 as a target). PM1 then advised `sudo`; the Guardian's GP008 concern (critical) went to the user at 06:31:58 and the whole system waited 8 h 14 min. All 49 decision-model requests timed out (the decision model shared the chat model's GPU) and most of the chat model's reloads followed one; Ollama itself failed to read six tool calls ("XML syntax error ... unexpected EOF").
- **Status (Round 5u):** `kill`'s signal is read as a signal; a background start blocked by an older copy that runs old code stops it (a copy with the current code is named as running); decision models are off for the run after `DECISION_MAX_FAILURES` (3) failures in a row and a shared server is named (README: a CPU-only second Ollama on one computer); a tool call Ollama could not read is asked again as text (removed in Round 5v, #57); notices about an earlier unusable reply leave the history once a reply works; `collect.py` v2.14 names every wait for the user. Details: PROJECT_PLAN.md Round 5u.
- **Open (user's decision):** a critical concern on an AGENT-TO-AGENT message still pauses everything until the user answers, also overnight (the same pattern on 2026-10-24: a sudo / apt-get message). A possible option: after N minutes without an answer, such a message is NOT delivered (the safe outcome), its author is told, and the system resumes - off unless the user wants it.
- **Next step:** a laptop run with the laptop block of `.env` (`OLLAMA_MAX_CTX_CAP=24576`, `OLLAMA_CONCURRENCY_LIMIT=1`) and either decision models off or on a CPU-only second Ollama; check the collect summary for "waited for the USER", "decision models switched OFF" and "asked again as text".
- **Files:** `src/utils/kill_guard.py`, `src/tools/command_hints.py`, `src/llm_providers/decision_client.py`, `src/llm_providers/text_tool_calls.py`, `src/llm_providers/ollama_provider.py`, `src/agents/core.py`, `src/config/settings.py`, `collect.py`, `.env.example`, `config.yaml(.example)`, `tests/unit/test_round5u.py`

### +55. A slow model's file write never arrived through the proxy; decision models
- **Severity:** High (P1) / feature
- **Description:** 2026-11-29 10:13-10:35 (qwen3.5:9b-q4_K_M, remote Ollama behind Cloudflare, 8-17 output tokens/s): W1's request to write src/server.py got its headers and then nothing - Ollama sends a native tool call only when it is complete - and the proxy closed the connection after ~128 s, four times in a row ("carried nothing"); failover was exhausted and the run stood still. The user also asked for decision models (yes / no answers without a chat reply) for the Guardian and the PM, usable on a second small device.
- **Status (Round 5t):** such a request is asked again at once with the tools written into the prompt as text (the reply streams) and the server + model are remembered (`OLLAMA_TEXT_TOOL_CALLS`); decision models pre-check the Guardian's reviews and gate the PM's timer wakes (off by default: `DECISION_MODELS_ENABLED` / `decision_models:` in config.yaml); a config.yaml save keeps every section. Details: PROJECT_PLAN.md Round 5t.
- **Next step:** a run with the 9B: does "switched to TEXT tool calls" appear in the collect summary, and do the writes arrive? A run with a decision model on a second device: how many reviews are cleared, how many PM wakes skipped, and does any skipped wake delay a worker (watch for "woken anyway")? The thresholds may need tuning from that data.
- **Files:** `src/llm_providers/text_tool_calls.py`, `src/llm_providers/decision_client.py`, `src/agents/decision_gates.py`, `src/llm_providers/ollama_provider.py`, `src/config/settings.py`, `src/config/config_manager.py`, `src/config/model_registry.py`, `src/agents/cycle_handler.py`, `src/agents/manager.py`, `collect.py`, `.env.example`, `config.yaml(.example)`, `tests/unit/test_round5t.py`

### +54. Yesterday's server held today's port all night
- **Severity:** Critical (P0)
- **Description:** 2026-11-28 23:20 - 2026-11-29 07:31 (qwen3.5:4b, WiFi_Snake_Multiplayer): kick-off tasks 1-7 in 30 minutes, then 7.5 hours on the verify task. A server an agent of the previous run had started with ` &` survived that run's clean shutdown and held port 3000 from 23:25 on: EADDRINUSE on every start, refused kills (rightly), and a PM task to copy the server to the leftover's path (`public/server/server.js`). Fix tasks moved by the PM to other workers bred nested fix tasks for the author (no `MAX_RUN_FIX_ROUNDS` limit). The kick-off note's `node --test tests/*.test.js` matched none of the planned tests in sub-folders, so `npm test` ran no tests.
- **Status (Round 5s):** agent shells carry the framework's identity; the framework stops its agents' programs at shutdown, stops leftovers of earlier runs at startup and frees a port one holds (run check, background start); a fix task keeps its chain's root and its own file; the notes name the command for the planned test files. Details: PROJECT_PLAN.md Round 5s.
- **Next step:** in the next run check the startup log for "Orphan stopped" (a leftover of the Round 5r run may still run until then) and that no port is busy at the first start. Watch whether the verify task finishes once its port is free and `npm test` finds the tests.
- **Files:** `src/utils/orphans.py`, `src/tools/sandbox_runner.py`, `src/main.py`, `src/utils/program_run_check.py`, `src/tools/command_hints.py`, `src/utils/test_failure_routing.py`, `src/workflows/pm_kickoff_workflow.py`, `tests/unit/test_round5s.py`, `tests/unit/test_round3s.py`

### +53. Three hours on a finding nothing could clear, and a server that never answers
- **Severity:** Critical (P0) / High (security)
- **Description:** 2026-11-28 15:36-22:01 (qwen3.5:4b, WiFi_Multiplayer_Snake_Game, remote Ollama behind Cloudflare Access): 5 of 10 tasks finished by 16:33, none after. The kick-off planned the server as `public/server/server.js`, and the page check left every file in `public/` out of the server code: Kick-off Task 5 was refused 70 times (16:29-20:15) and a PM task 9 times with "the project has no file that starts a server" while `npm start` ran that server. Behind it, the start block listened on an `http.createServer()` without a request handler, which the run check would have passed (silence counted as "nothing answered"). The provider logged every request's headers - the Cloudflare Access client id and secret of Round 5q, and the answers' `CF_Authorization` cookie - in full, and the export carried them. The laptop slept twice (2 h 6 min).
- **Status (Round 5r):** a file in a page folder is server code when the project starts it, or when no page loads it and it is server-side code; a server that accepts and never answers is named with the handler-less `createServer()` and the uncalled function that has the handler; the kick-off plans a server file a task names bare at the root, not in `public/`; credential headers are masked in the log and `collect.py` v2.12 redacts them (and the `.env` credential values) in every exported log file; `run.sh` keeps the computer awake where `systemd-inhibit` is allowed, and a sleep is logged and told in the main chat. Details: PROJECT_PLAN.md Round 5r.
- **Next step:** the user rotates the Cloudflare Access service token and deletes the logs written before Round 5r (they hold it in full). Watch the next run: does Task 5's kind of work finish once its server answers? A refusal repeated unchanged for hours (70 times here) is still answered only by the loop guards - consider giving the PM a summary of such a refusal after N repeats.
- **Files:** `src/utils/product_check.py`, `src/utils/program_run_check.py`, `src/workflows/pm_kickoff_workflow.py`, `src/config/ollama_auth.py`, `src/llm_providers/ollama_provider.py`, `src/utils/host_sleep.py`, `src/main.py`, `run.sh`, `collect.py`, `static/js/handlers.js`, `tests/unit/test_round5r.py`

### +52. The remote Ollama server was open to anyone
- **Severity:** High (security)
- **Description:** 2026-11-28: the Ollama server used for the runs is published through a Cloudflare tunnel with no protection, and its host name was in the code, tests and docs (and so in the public mirror). Ollama has no authentication; anyone with the address could use the GPU.
- **Status (Round 5q):** the host name is replaced by `ollama.example.com` everywhere in the tree; the framework can send a bearer token (`OLLAMA_API_KEY`) or a Cloudflare Access service token (`OLLAMA_CF_ACCESS_CLIENT_ID` / `_SECRET`) to the listed servers (`src/config/ollama_auth.py`). Protecting the server itself (Cloudflare Access or a proxy) is done outside the framework - README "Protecting a remote Ollama server".
- **Next step:** the user protects the server and sets the credentials; the host name is still in the git history of the development repository (from Round 2l) and in the public mirror's snapshot v2.52.
- **Files:** `src/config/ollama_auth.py`, `src/llm_providers/ollama_provider.py`, `src/config/model_registry.py`, `src/agents/failover_handler.py`, `.env.example`, `tests/unit/test_round5q.py`

### +51. Ten hours on the wrong file: a browser script that keeps every Node test running
- **Severity:** Critical (P0)
- **Description:** 2026-11-16 21:02 - 2026-11-17 07:39 (qwen3.5:4b, WiFi_Snake_Multiplayer_Game, 3,263 model calls): Task 6 (tests) and Task 8 (verification) never finished. `tests/snake/snake.test.js` (W2) loads `public/client.js`, the page's script, which runs `initClient()` when loaded - a WebSocket that reconnects with a setTimeout whose id is never kept - so every `npm test` (64 timeouts) and every finish of Task 6 (17 refusals) hung. The hint blamed "a server that starts listening when its file is loaded", the test's `afterEach(() => stopGame())` counted as a stop for every timer, and W1 rewrote its own `src/server.js` for five hours. Before that, Task 3 was refused 44 times (5 h 10 min) for that test file, which W2 had written for its other task (Task 6, then moved to W1). `replace_function` nested the whole suite into itself four times (`function="describe('...'"`, 99 KB file) and refused `function='module.exports'` 16 times; `src/server.js` ended up with five export blocks; `public/client.js` set `module.exports` unguarded (a browser error).
- **Status (Round 5g):** what a module starts when it is loaded is found through the functions it calls and inside top-level if / else (`code_map.load_time_problems`); a stop function counts only for the handles it really clears; the hint reads the files its command names; the completion check runs the files of a hanging run alone and names the one that hangs; a hanging test file or module of another worker gets a fix task for that worker and the test task waits. `replace_function` reads a block's title from its call head, replaces the block the code is, adds a new group beside the outer suites, and takes the exports by name (merged into one object, guarded in a page's script). An unguarded `module.exports` in a page's script is named (run / audit checks and a note on save). A worker writes the tests of its own other task when it works on that task.
- **Status (Round 5h):** a qwen tool call written as text (`<function=...>`) runs; a state request inside any tool is one; a page no server sends is named when the page, its script or a server file is saved; reads longer than `FILE_READ_MAX_CHARS` come in parts with the file's outline; a cut-off that only thought keeps its budget; a worker in its OWN report that works on its open task goes back to work (at most 5 times per task). Queueing a waiting task for a busy worker stays allowed (Round 3c) - its files are refused before the task starts (Round 5g).
- **Status (Round 5i, run 2026-11-17 18:58-20:06, WiFi_Snake_Multiplayer):** all tasks finished and 30 tests passed, but `server/server.py` crashed on every start (an HTTP server and a raw socket server on port 8080) and was no "server code" for the run check, so the audit never started it; the page's WebSocket had no WebSocket server; four background starts crashed unseen; the Admin AI's four `send_message` to `user` failed and its last turn (admin_standby) ended after a file read. All fixed - see PROJECT_PLAN.md Round 5i.
- **Status (Round 5j, run 2026-11-18 20:07-20:24, cut short when the laptop switched off):** W1 looped six times on an unchanged `replace_function` for `index` trying to add `import random`; W2 wrote the page twice because the kick-off kept `public/html/index.html` beside the task's `public/index.html`. Both fixed. The run ended before the audit, so the Round 5i checks (run check, background peek, Admin AI messages to the user) are still to be seen in a full run.
- **Status (Round 5k, run 2026-11-19 13:22-16:00, WiFi_Snake_Game):** 9 of 10 tasks finished; the Round 5i checks worked (the run check refused the verify task while the server crashed, the background check showed each crash, PM1 used the `kill <pid>` it named). Slow part: 13:47-14:24 the server failed on Werkzeug's production guard, a 404 for the page, then Flask's debug reloader after `os.chdir` - each round trip went W2 -> PM -> W1 -> watchdog -> W2. The laptop slept 14:31-15:51 and then had no DNS (the outage notice worked). Fixed: reloader cause, pytest rootdir, framework paths in results, `cd shared_workspace` mid-chain. Open: a verify task cannot fix another worker's file, so every finding costs a PM round trip.
- **Status (Round 5l, no new run):** the open point of Round 5k is addressed: the task that makes the program's start file is run-checked at its finish (W1's `server.py` crashed for 12 minutes before anyone ran it), and a verify task's run failure in another worker's file becomes a fix task for that file's author (no PM relay; the verify task waits and is restarted when the fix is finished). Next: the collaboration roadmap in PROJECT_PLAN.md (Round 6a: git as the framework's memory).
- **Status (Round 5m, run 2026-11-19 17:23-17:46, WiFi_Snake_Game, collected while stuck):** 3 of 6 tasks finished. W1's test task hung on `startGameLoop();` that `src/server/server.js` ran when loaded: `replace_function` with the guarded start block added the block and kept the bare call, so W1 sent the same edit for six minutes (not a framework hang). And the Round 5l run check passed W1's server although it never called `.listen(...)` (its timers kept it running). Both fixed; the test-hang hint now names the line to remove. Round 5l's routing was not reached (no verify task ran).
- **Status (Round 5n, run 2026-11-19 18:17-19:51, WiFi_Snake_Game, Rounds 5l + 5m):** all 11 tasks finished in 1 h 34 min and the audit passed, but the game did not work: `server.py` sent an empty page (TypeError after the headers) and never started its WebSocket server. Round 5l's routing worked (README task's run failure -> fix task for W1, no PM relay). Both checks that let the server through are fixed.
- **Status (Round 5o, run 2026-11-20 11:14-11:45, WiFi_Snake_Game, Rounds 5l-5n):** the run did not crash - an agent stopped it: PM1's `pkill -f "python.*main"` (to restart the game, `src/main.py`) matched TrippleEffect's own `python -m src.main`, and the framework shut down at 11:45:08 with 6 of 9 tasks finished. Before that, the run check refused W2's `src/main.py` six times with "No module named 'src'" because it started `python src/main.py` for a file that imports `from src.` (W2's own `python -m src.main` worked). Both fixed.
- **Status (Round 5p, run 2026-11-20 15:40-22:36, WiFi_Snake_Game, Rounds 5l-5o):** 7 of 9 kick-off tasks and 14 PM-made tasks finished; W1's test task failed with ImportError from 17:29 to the end because src/server/ (a package, from a PM task "make server a proper Python package") and src/leaderboard/ sat beside src/server.py and src/leaderboard.py. 20:22-21:41 the system was paused by a false GP008 concern (`cat src/game_logic.py`) waiting for the user. The run ended with the Ollama tunnel answering HTTP 530 (22:31). Both framework issues fixed; idle workers got documentation and Redis tasks from the PM while W1 was stuck (observed, not changed).
- **Next step:** Ollama's "XML syntax error" replies (64, retried) - measure a retry without native tools; watch the next run's summaries per agent and refused calls in worker_report.
- **Files:** `src/utils/code_map.py`, `src/utils/symbols.py`, `src/tools/code_editor.py`, `src/utils/product_check.py`, `src/tools/project_links_check.py`, `src/utils/test_task_check.py`, `src/utils/test_failure_routing.py`, `src/tools/project_management.py`

### +50. A run on a framework with two broken files, and no server to play on
- **Severity:** Critical (P0)
- **Description:** 2026-11-15 19:40-23:04 (qwen3.5:4b, WiFi_Snake_Multiplayer_Game, 1,373 model calls): uncommitted edits left `src/tools/project_links_check.py` and `src/utils/test_diagnosis.py` not compiling. Both are imported lazily and their callers catch errors, so the task completion check (24 times "check failed ... not blocking"), the kick-off test-language check and the diagnosis of failed test runs were off for the whole run. The plan had no server for a game played across phones on WiFi (`npm start` ran a `src/server.js` no task made); all six test files failed at the end. 30 of 50 `replace_function` calls failed; workers were moved to worker_report 78 times and made 62 refused calls there.
- **Status (Round 5f):** the start is refused while a framework file does not compile (`src/utils/source_health.py`, `ALLOW_BROKEN_SOURCES`), and `collect.py` v2.11 names such files and failed checks in its summary; the two files are fixed. `replace_function` handles code with several definitions, imports and exports; a call statement is no method; a 'function' name the file lacks goes to the one name the code defines. A loop of a worker at work is answered in place twice per task (`src/agents/loop_answer.py`). find_replace without a filename is applied to the one file that holds the text. An answer with send_message marks the sender's messages read. A browser project used across devices gets a server item in its plan (`src/utils/plan_checks.py`).
- **Next step:** a test worker whose test fails because of another worker's FINISHED file has no direct way to get it fixed (PM in between); Ollama "XML syntax error" replies; thinking that fills the whole output budget (19 replies cut off at 4,096 tokens).
- **Files:** `src/utils/source_health.py`, `src/utils/symbols.py`, `src/tools/code_editor.py`, `src/tools/executor.py`, `src/tools/file_system.py`, `src/agents/loop_answer.py`, `src/agents/message_delivery.py`, `src/utils/plan_checks.py`, `collect.py`

### +49. Seventy minutes for three lines of a server file
- **Severity:** High (P1)
- **Description:** 2026-11-11 16:26-17:35 (qwen3.5:4b, Flask project): after the audit named the failing start, the workers guessed the import names of flask / flask_socketio three times, failed 17 of 28 line edits on imports and the start block, and W1 was moved between two ready tasks every three minutes.
- **Status (Round 5e):** import and attribute errors of installed libraries come with the library's real names; `replace_function` merges import lines and replaces / adds the start block; line edits given as `lines` / `line` and find_replace without a filename are understood or answered with the file; the watchdog keeps a worker on the task it has started.
- **Next step:** answer a detected loop inside worker_work instead of moving the worker to worker_report; Ollama's "XML syntax error" replies.
- **Files:** `src/utils/program_run_check.py`, `src/utils/symbols.py`, `src/tools/code_editor.py`, `src/tools/file_system.py`, `src/agents/manager.py`

### +48. A complete project that does not start
- **Severity:** High (P1)
- **Description:** 2026-11-11 10:54-14:59 (qwen3.5:4b, local): all tasks finished, tests passed, audit passed. `npm start` ran a file that only exports a class and ended; no file sent `public/index.html` or answered its `fetch('/api/...')`; the page's script began with `require(...)`. The Admin AI, asked about it, wrote its own servers into the project and then stayed 'processing'.
- **Status (Round 5d):** the start command of a project with a page is started by the run check; a page nobody sends, a route nobody answers and a browser script with `require` / unmarked `import` are named in the audit note, the completion-report gate and the run task's finish gate; the Admin AI cannot change the files of a PM's project through scope 'projects' either and returns to the conversation (idle) after its answer.
- **Next step:** request the page and its scripts from the running program; make a user's bug report a task directly.
- **Files:** `src/utils/product_check.py`, `src/utils/program_run_check.py`, `src/tools/executor.py`, `src/agents/cycle_components/next_step_scheduler.py`

### +47. Workers that fight over one function
- **Severity:** High (P1)
- **Description:** 2026-11-11 09:05-09:39: W1 (fix task) and W2 (final verification) rewrote `Snake.move()` in `public/snake.js` against each other, and W3 rewrote the tests, for half an hour; three tests kept failing because of a bug in the constructor nobody looked at. Repeated reads returned the agent's own earlier copy although the other worker had changed the file.
- **Status (Round 5c):** one worker changes a file at a time (the other's task waits for it); a repeated read or edit runs when the file was changed by someone else.
- **Next step:** the reasoning loop itself - when the same test fails after its target was changed several times, show the test and the code it runs through before the assertion and hand it to one worker with a fresh context.
- **Files:** `src/tools/project_management.py`, `src/agents/tool_activity.py`, `src/agents/cycle_handler.py`

### +46. A finished project that is not the product
- **Severity:** High (P1)
- **Description:** 2026-11-10 (Local_Snake_Multiplayer): every task finished, tests "passed", the audit reported completion after 20 minutes - and there was no game, only a name form and a leaderboard. The logic file was loaded by nothing but its test, the test file registered no test, the plan had no task for what a player sees, and the Admin AI lost the completion report (it marked it read and then told the user the project was being planned).
- **Status (Round 5b):** the audit gets the framework's findings (code no part of the program loads, tests that test nothing), the objective and Question 4; its completion report waits while findings are open; a test task is not finished with a file that tests nothing; a read message stays until it is answered; the planning prompt asks for a task for every part a user sees (`src/utils/product_check.py`).
- **Next step:** watch the first run - does the PM turn the findings into tasks, and do small local models answer Question 4 (a part of the objective that NO file does, where no unused file points at it)?
- **Files:** `src/utils/product_check.py`, `src/utils/program_run_check.py`, `src/agents/tool_activity.py`, `prompts.yaml`

### +45. Fixed context cost of every call
- **Severity:** Medium (P2)
- **Description:** measured on the code of Round 4o: 22,800-26,500 characters of tool schemas (6,000-7,500 tokens) in every call, plus 5-9k characters of system prompt - about a quarter of a 24k-32k window before the task and the history, and out of reach for 8k windows.
- **Status (Round 5a):** the tool schemas are about half (`src/agents/tool_surface.py`, `TOOL_SURFACE=focused`): worker_work 12,266 characters, pm_manage 10,945. `collect.py` v2.9 measures the real numbers of a run (`zz_context_budget.txt`). First run (2026-11-10, OpenRouter): 26% of all request characters were system prompts, 29% tool schemas, 45% conversation; worker_work about 15k prompt tokens per call.
- **Next step:** with the first measured run, trim the state prompts (worker_work 6.5k, pm_manage 8.7k characters) - much of their text repeats rules the framework now enforces and explains at the moment they are broken.
- **Files:** `src/agents/tool_surface.py`, `prompts.yaml`, `collect.py`

### +44. Tests that contradict the code they test
- **Severity:** Medium (P2)
- **Description:** 2026-10-26: after every framework check had passed (no copies, no shared state, one module per file), 8 of 52 tests of a 4B worker still disagreed with the code: a snake that grows without eating, a duplicate player name that should be refused, players expected on a leaderboard that registration never fills, `get_player()` returning a dict where the test reads `.name`. The worker changed tests and the code owner changed code for over an hour (Round 3r stopped the owner of a blocked task from joining in).
- **Next step:** after the same tests fail N times, give the PM a framework summary of each disagreement (test expectation vs. code behaviour) and let the PM decide which side changes, as a task for that side's owner.
- **Status (Round 3t):** a PM can no longer rewrite a planned test task into other work, and a PM that tries to fix code itself is told which worker owns the file and to give that worker a new task.
- **Files:** `src/utils/test_diagnosis.py`, `src/agents/task_escalation.py`

### +43. Whole-file rewrites by 4B models
- **Severity:** Low (P3)
- **Description:** a 4B worker that fails an edit two or three times rewrites the whole file (15-18 KB, minutes per write) and usually introduces new defects. Edits are refused clearly (no-op chunks, cut-short line ranges, syntax errors), but the model returns to complete rewrites.
- **Next step:** after a failed edit, offer the exact lines around the target (a small read) instead of the whole file; count repeated complete rewrites of one file as a stuck sign.
- **Measured (Round 5d run, local 4B model):** replace_function 126 calls, 7% failed; line / text edits 37 calls, 49% failed; whole-file writes 23 calls, 35% failed.
- **Measured (Round 5c run):** replace_function 59 calls, 29% failed; line / text edits 19 calls, 53% failed; whole-file writes 37 calls, 49% failed. Its common failures (test blocks by title, non-definitions, creeping indentation) are fixed in Round 5c.
- **Status (Round 5a):** `code_editor` action `replace_function` (filename, function, code) replaces or adds one function, class or method by its NAME - no line numbers, no search text, no chunk array - and `file_system` `read` with `function` reads only that definition; a failed `replace_chunks` ends with this way out and the file's definitions. To be measured in the next run (`zz_context_budget.txt`, "How code was changed").
- **Files:** `src/tools/code_editor.py`, `src/tools/file_system.py`, `src/utils/symbols.py`

### +42. Task requirements are not checked when a task is marked finished
- **Status (v2.52):** partly resolved - a task that says to run, verify or fix the tests needs a passing full test run of the current files (Rounds 3e, 3m), and the completion check covers the files the worker changed, link problems (tests of copies, missing exports, Python imports of JavaScript) and JS/JSON/shell syntax. Free-text requirements ("has a `main()`") are still not checked.
- **Severity:** Medium (P2)
- **Description:** 2026-10-20: a CLI task was marked finished although the file had no working `main()`. The framework blocks 'finished' for hollow files, stubs and undefined names (Rounds 2a/2e), but it does not compare the task's stated requirements with what was written.
- **Next step:** derive checkable requirements from the task description (entry points, files, functions, "tests pass") and check them on `task_progress=finished`, like the existing hollow-file check.
- **Files:** `src/tools/project_management.py`, `src/utils/task_files.py`

### +41. Throughput with a single Ollama slot
- **Severity:** Low (by design)
- **Description:** With Ollama started with `-np 1`, Admin, PM, workers and the Guardian queue for one slot; long waits look like a hang. Round 2e limited PM polling during such waits.
- **Workaround:** more Ollama slots or servers (`OLLAMA_API_URLS`, `OLLAMA_INCLUDE_LOCALHOST=true` to add the local one).

### +40. Host sleep freezes long runs
- **Severity:** Low (environment)
- **Description:** 2026-10-19: a run "stuck for hours" was a laptop that went to sleep (about 77 watchdog ticks at once after wake-up, Ollama timeouts never fired).
- **Workaround:** `systemd-inhibit --what=sleep:idle --why="TrippleEffect run" ./run.sh` (README, Quick Start).
- **Status (Round 5r):** 2026-11-28 two sleeps (15:47-16:09, 20:19-22:00) froze a run for 2 h 6 min. `run.sh` now takes the lock itself where the system allows it (`TE_INHIBIT_SLEEP=0` = off); the framework logs "Host sleep detected: ..." and tells the main chat (`src/utils/host_sleep.py`); `collect.py` v2.12 lists every 10+ minute silence of the log. Closing the lid can still suspend a laptop.

---

## Resolved in Rounds 2n–3t (October 2026)

Full detail: `helperfiles/PROJECT_PLAN.md`, Phase Z. Each item has regression tests in `tests/unit/test_roundXX.py`.

- **Summaries triggered by the model's native window instead of the window sent** (2n); **history full of old file payloads, summarized every 3 cycles** - compacted first (3n).
- **Imitated tool calls ("[Action Taken: ...]")** (2o); **assistant prefill that stopped the model after one token** (2p); **sampling penalties that dropped tool calls** (2z); **lost and cut-off replies counted as empty** (2x, 2y); **a reply cut off while writing switched thinking off** (3p).
- **Agents stuck in `error` for good** (2r); **JavaScript/JSON/shell files never checked** (2r, 2x).
- **Typed continue/new choice ignored, stale cached page scripts** (2s); **"continue" carried an empty session** (2t); **feedback on a running project created a copy project** - project updates (3b).
- **Tasks given to PMs, part files, rejected new files resent whole** (2t, 2v); **assignment calls in unusual shapes** (2w); **waiting tasks shown as 'doing'** (2x).
- **OpenRouter without native tool calls; calls written as JSON text** (3a).
- **Several ready tasks per worker, finished work repeated, tests written before the code** (3c); **finished tasks reassigned or rewritten** (3d).
- **Tests of copies, modules that export nothing, missing npm packages** (3d); **test tasks finished with failing or endless test runs** (3e, 3m); **tests that fail only after other tests, the same tests failing again and again** (3g, 3h, 3k); **calls that do not match the code** (3o); **objects shared by all tests, a file loaded as two modules** (3r).
- **Stalled streams and non-streamed requests that never time out** (3f, 3k).
- **Messages lost while an agent was busy** (3i); **the Admin AI assigning a PM's tasks or writing a PM's project files** (3j, 3s); **the same request planned twice** (3l).
- **Workers creating or changing other workers' files** (3f, 3o); **a worker changing files while its tasks wait** (3r).
- **Python tests and Python copies for JavaScript code** (3c, 3q, 3s); **browser scripts no page loads** (3q).
- **`.env` keys set twice without notice; a configured local model replaced** (3p).
- **Tool calls the agent's state forbids answered from the duplicate cache; a `search` object crashing `code_editor`** (3s).
- **A planned test task rewritten into "No test runs required"; PMs giving fixes to workers who may not change the file; tests sharing a data file the cleanup never reached; summaries cut off before the next steps** (3t).

---

## Resolved in Rounds 2d–2m (October 2026)

Full detail: `helperfiles/PROJECT_PLAN.md`, Phase Z. Each item has regression tests in `tests/unit/test_round2X.py`.

- **Started tasks restarted in `worker_decompose`** (1024-token budget) - resumed in `worker_work` (2d).
- **Cut-off replies reported as "empty"** - named as cut off, next call gets a larger budget (2d).
- **Edits refused for shapes small models send** (top-level search/replace, broken JSON escapes, off-by-one lines, `'1, 60'` ranges, `lines`/`line_content`/`text` as content) - accepted or repaired (2d, 2e, 2k).
- **Stale "File not found" replayed after a successful write** (2e); **finished tasks with undefined names and stubs** (2e); **finished project never audited** (2f); **`run_command>` stray characters** (2f).
- **Project request answered with `request_state('work')`** - switched to planning (2g); **empty tool calls** get the full usage (2g).
- **Think-only replies** - retried with thinking off (2h, 2i); **PM in standby with unassigned tasks and idle workers** - woken with the exact assignment call (2h).
- **Placeholder team ids and a falsely reported `create_team`** (2i); **whole kick-off plan rejected for one broken section** (2j).
- **Tools used outside their state, PM editing workers' files** - per-state allowlist enforced in the executor (2k).
- **`OLLAMA_API_URLS` ignored in favour of localhost, `ollama-local-unknown-host` names, port parsing** (2l); **workers parking on their own open task** (2l); **`node_modules` in the activation listing** (2l).
- **Unit tests: 32 failures, one module not importable, 7 tests never ran** - 1057 passed, 0 warnings (2m). Defects found by the repaired tests: localhost Ollama (`ollama-local`) treated as remote in failover/selection; one malformed governance principle broke every system prompt; SyntaxWarnings from agents' code on the server's stderr (2m).

---

## Earlier Active Issues

### ~~+20. Missing `get_task` / `start_task` / `task_list` / `list_sub_tasks` Action Aliases~~ (RESOLVED)

- **Severity:** Low (P3)
- **Description:** Workers hallucinate action names like `get_task`, `start_task`, `task_list`, and `list_sub_tasks` for the `project_management` tool. These fail with `Invalid action` errors. Additionally, `list_sub_tasks` and `task_list` are sent as **tool names** (not action parameters), bypassing the alias system entirely.
- **Root Cause:** The `action_suggestions` map in `project_management.py` doesn't cover these variants. The tool-name-level hallucination (`list_sub_tasks` as a tool) needs to be intercepted at the `ToolExecutor` level.
- **Fix:** (RESOLVED) Added `get_task`, `get`, `task_list`, `list_sub_tasks`, `list_subtask`, `view_tasks`, `start_task`, and `begin_task` to the `action_suggestions` alias map in `project_management.py`. Tool-name-level hallucinations remain a separate, lower-priority concern.
- **Files:** `src/tools/project_management.py`

### +19. Workers Omitting `task_id` in State Transitions

- **Severity:** Medium (P2)
- **Description:** Workers repeatedly attempt `<request_state state='worker_work'/>` without the mandatory `task_id` parameter, causing 5+ rejection cycles before the LLM finally includes it. The framework error messages are correct and list available task UUIDs, but smaller models take multiple cycles to parse them.
- **Root Cause:** LLM autoregressive momentum on the 9b model.
- **Suggested Fix:** After 2 consecutive `task_id` omission rejections, auto-infer the task_id (oldest `in_progress` or `todo` task assigned to the worker) and apply it, logging a warning.
- **Files:** `src/agents/cycle_handler.py` or `src/agents/workflow_manager.py`

### +18. `command_executor` Return Code Opacity

- **Severity:** Low (P3)
- **Description:** 12 `command_executor` calls failed with return codes 1 or 2. The error message says `Command execution completed with return code 1.` but omits `stdout`/`stderr` output, making it impossible for agents to diagnose failures.
- **Root Cause:** The tool returns only the return code without the actual error output on failure.
- **Suggested Fix:** Ensure `command_executor` always includes at least the last 500 characters of `stderr` in the error response.
- **Files:** `src/tools/command_executor.py`

---

## Recently Resolved Issues

### +39. JSON Tool Brace Escaping Error (KeyError) (RESOLVED)
- **Severity:** High (P1)
- **Description:** The framework crashed with a `KeyError` (e.g., `Invalid format specifier`) during prompt assembly. This occurred because `get_detailed_usage` tool documentation contained literal JSON blocks wrapped in Python f-strings without proper brace escaping. Python's `str.format()` engine incorrectly interpreted the raw JSON braces as variable placeholders.
- **Fix:** (RESOLVED) Conducted a comprehensive audit of all tool classes and escaped all literal JSON braces (`{` -> `{{`, `}` -> `}}`) within f-string templates.
- **Files:** `src/tools/manage_team.py`, `src/tools/project_management.py`

### +38. Concentrated File Overwrite Blocks on Template Files (RESOLVED v2.48)
- **Severity:** Medium (P2)
- **Description:** Workers repeatedly hit overwrite blocks (128x per run) on `src/index.html` (68x) and `src/ui/ui_components.js` (60x) — files they genuinely needed to replace entirely rather than surgically edit. The blanket overwrite protection had no escape hatch after the `delete+write` workaround was removed in v2.47.
- **Fix:** (RESOLVED) Added `force_overwrite` boolean parameter to `file_system` tool's `write` action. Workers can now set `force_overwrite: true` to explicitly replace entire files. Default behavior (block overwrites) preserved. Updated `worker_work_prompt` with guidance on when to use it.
- **Files:** `src/tools/file_system.py`, `prompts.yaml`

### +37. Workers Blocked from project_management in Report/Wait States (RESOLVED v2.48)
- **Severity:** Low (P3)
- **Description:** Workers trying to call `project_management` (3x) and `code_editor` (1x) while in `worker_report` state to verify task status before reporting. The whitelist only allowed `send_message`, `request_state`, and `mark_message_read`.
- **Fix:** (RESOLVED) Added `project_management` to the `worker_report` and `worker_wait` whitelists across all three enforcement points.
- **Files:** `src/tools/executor.py`, `src/agents/core.py`

### +36. Aggressive Loop Detection Interrupting Genuine Multi-File Work (RESOLVED v2.48)
- **Severity:** Medium (P2)
- **Description:** Workers (W1: 3x, W2: 2x) hit "stuck in loop" interventions during legitimate multi-file editing sessions. The loop detector used a flat `_duplicate_tool_call_count >= 2` threshold and the `_detect_tool_execution_loops` function couldn't distinguish "read file A → edit → read file A again to verify" from genuine stalls.
- **Fix:** (RESOLVED) Two changes: (1) `_detect_tool_execution_loops()` rewritten to be progress-aware — agents with 3+ unique tool signatures in recent history are explicitly cleared as "productive". (2) `_duplicate_tool_call_count` threshold raised from 2 to 4 for workers in `worker_work`/`worker_test` states while keeping 2 for all other states.
- **Files:** `src/agents/cycle_components/next_step_scheduler.py`

### +35. Tool Authorization Misalignment Across Three Enforcement Points (RESOLVED v2.47)
- **Severity:** Critical (P0)
- **Description:** State-based tool whitelists were only updated in `executor.py` (both `get_available_tools_list_str` and `execute_tool`), but a third enforcement point in `core.py:process_message()` — which controls which native JSON tool schemas are sent to the LLM API — still used the old restrictive lists. Workers in `worker_decompose` could only see `project_management` as a native tool, and `worker_report` could only see `send_message`. This meant even with executor fixes, the LLM never received schemas for newly-allowed tools and wouldn't attempt to call them.
- **Fix:** (RESOLVED) Synchronized all three enforcement points: `executor.py:get_available_tools_list_str()`, `executor.py:execute_tool()`, and `core.py:process_message()`. Workers in decompose state now have `project_management`, `file_system`, `codebase_search`, `mark_message_read`, `send_message`. Report/wait states now have `send_message`, `mark_message_read`. PM build_team_tasks now has `manage_team`, `tool_information`, `mark_message_read`, `send_message`.
- **Files:** `src/tools/executor.py`, `src/agents/core.py`

### +34. Admin AI PM Routing Failure — Unpopulated Placeholder (RESOLVED v2.47)
- **Severity:** High (P1)
- **Description:** The `admin_ai_delegated_prompt` in `prompts.yaml` contained a literal `{pm_agent_id}` placeholder that was never populated at runtime (the `format()` call didn't include it). This caused Admin AI to attempt `send_message` to the string `{pm_agent_id}` instead of the actual PM agent, resulting in message delivery failures.
- **Fix:** (RESOLVED) Replaced the broken placeholder with explicit instruction to check the Address Book for the PM agent ID dynamically.
- **Files:** `prompts.yaml`

### +33. Worker File-Not-Found Loop — No Fuzzy Suggestions (RESOLVED v2.47)
- **Severity:** High (P1)
- **Description:** Workers repeatedly tried to read non-existent filenames (e.g., `src/core/Game.js`) even though the framework auto-listed the parent directory showing the correct names (`gameLoop.js`, `inputHandler.js`). W1 hit `*** STUCK IN LOOP ***` 7 times with 251 mentions of `Game.js`. The directory listing alone was insufficient for agents to self-correct.
- **Fix:** (RESOLVED) Added `difflib.get_close_matches()` to `file_system.py:_read_file()`. After 2+ consecutive failed reads of the same filename, the error now explicitly suggests the closest matching filenames: *"Did you mean one of these? gameLoop.js, inputHandler.js"*.
- **Files:** `src/tools/file_system.py`

### +32. Workers Default to `file_system write` Instead of `code_editor` (RESOLVED v2.47)
- **Severity:** Medium (P2)
- **Description:** Workers consistently tried `file_system write` on existing files (341 overwrite-blocked errors per test run) because the `worker_work_prompt` mentioned `file_system write` first and `code_editor` only as a secondary fallback. Workers also exploited a suggested `delete` + `write` workaround in the overwrite error message instead of learning `code_editor`.
- **Fix:** (RESOLVED) Two changes: (1) Rewrote `worker_work_prompt` in `prompts.yaml` to lead with `code_editor` as the primary tool for modifying existing files. (2) Removed the `delete` + `write` escape hatch from the overwrite error message — workers are now exclusively directed to `code_editor`.
- **Files:** `prompts.yaml`, `src/tools/file_system.py`

### +30. Worker Loses Assigned Task During Decompose→Work Transition
- **Severity:** Critical (P0)
- **Description:** When a worker agent (e.g., W1) entered `worker_decompose` and skipped decomposition (for simple tasks), the framework falsely concluded the worker had decomposed and stripped its task. The `tw.tasks.filter(depends=main_task)` query matched *unrelated kick-off tasks* that simply depended on the parent, not sub-tasks the worker created. The parent was then marked `decomposed` (hidden from `list_tasks`) and reassigned to PM — leaving the worker with 0 tasks and causing a stall loop.
- **Fix:** (RESOLVED) Added an assignee filter in `WorkflowManager.change_state` to only count subtasks assigned to **this specific worker** (`st.get('assignee') == agent.agent_id`) as evidence of decomposition. If no worker-owned subtasks exist, the transition is allowed without marking the parent as decomposed — the worker retains its original task. Workers who genuinely decompose still trigger the old behaviour (parent marked `decomposed`, reassigned to PM).
- **Files:** `src/agents/workflow_manager.py` (lines ~297–388)

### +29. XML Tool-Call Instructions Persisting in prompts.yaml
- **Severity:** Medium (P2)
- **Description:** Several worker and PM state prompts in `prompts.yaml` contained hardcoded XML tool-call tag examples (e.g. `<send_message>`, `<project_management>`, `<manage_team>`). When the framework operates in native JSON mode (`NATIVE_TOOL_CALLING_ENABLED=true`), agents would occasionally output XML-wrapped tool calls because the prompt examples reinforced that pattern, triggering XML parse failures.
- **Fix:** (RESOLVED) Removed all embedded XML tag examples from `prompts.yaml`. Tool references were replaced with backtick-quoted tool names (e.g. `` `send_message` ``, `` `project_management` ``), allowing the `WorkflowManager` to dynamically inject the correct format (JSON vs XML) at runtime via the standard native tool call preamble.
- **Files:** `prompts.yaml`

### +28. FileSystem Tool Errors Provide Insufficient Recovery Context
- **Severity:** Medium (P2)
- **Description:** When an agent attempted to read a non-existent file, the generic `FileNotFoundError` gave no indication of what files actually existed nearby, causing agents to retry the same path 3+ times before recovering. Similarly, when agents attempted to overwrite an existing file via `file_system` write, the error message included XML-formatted instructions for `code_editor` which clashed with native JSON mode.
- **Fix:** (RESOLVED) `src/tools/file_system.py` updated in two areas: (1) `_read_file` now immediately runs `list_directory` on the parent path and appends the directory listing to any `FileNotFoundError`, giving agents instant filesystem context. (2) `_write_file` now emits plain-text (non-XML) `code_editor` instructions with a native JSON tool call example so the agent can self-correct without format confusion.
- **Files:** `src/tools/file_system.py`

### +27. Background Process Port Locking
- **Severity:** Medium (P2)
- **Description:** Background processes (like dev servers) spawned child processes that were not being killed when the background process was terminated via `command_executor`. This caused ports to remain locked and prevented subsequent restarts of the dev server.
- **Fix:** (RESOLVED) Updated `src/tools/command_executor.py` to use `os.setsid` during subprocess creation and `os.killpg` during termination to cleanly kill the entire process tree.

### +26. Missing Tool Arguments Result in Raw Exceptions
- **Severity:** Medium (P2)
- **Description:** Agents omitting required arguments like `action` in `github_tool` or `role` in `manage_team` resulted in raw Python exceptions or generic errors, causing agent confusion.
- **Fix:** (RESOLVED) Enhanced error handling in `github_tool.py` and `manage_team.py` to explicitly specify which parameter is missing and provide actionable XML examples to correct it.

### +25. Overly Strict Code Editor Matching
- **Severity:** High (P1)
- **Description:** The `code_editor` tool's exact string matching was failing frequently because local LLMs sometimes output different indentation or add/remove empty lines, causing Tier 2 fallback to fail and breaking code edits.
- **Fix:** (RESOLVED) Updated `src/tools/code_editor.py` to use fuzzy whitespace matching by stripping lines before comparison during the Tier 2 fallback search.

### +24. PM Context Loops (Stuttering)
- **Severity:** Critical (P0)
- **Description:** PM agents occasionally became trapped in autoregressive memory loops, repeatedly calling the exact same tool and parameters even after receiving a `DUPLICATE BLOCKED` feedback message, polluting their context window.
- **Fix:** (RESOLVED) Lowered the `is_stuck_in_loop` threshold from 4 to 2 in `next_step_scheduler.py` and introduced a critical fix to truncate the agent's recent message history (removing the last 4 messages) when a loop is detected. This effectively breaks the context loop.

### +23. Missing Context in Worker Report/Wait States
- **Severity:** High (P1)
- **Description:** Workers lost task context when in `worker_report` and `worker_wait` states due to prompt injection logic omitting task descriptions, leading to amnesia loops.
- **Fix:** (RESOLVED) Relaxed context injection controls in `workflow_manager.py` to ensure `worker_report` and `worker_wait` states consistently receive `_injected_task_description`.
- **Files:** `src/agents/workflow_manager.py`

### +22. PM send_message Constraint Blocking (Reverted Design)
- **Severity:** Critical (P0)
- **Description:** Previously, we tried exempting Project Managers (`pm`) from the multi-tool isolation constraint. However, log analysis confirmed it is safer to NOT allow the PM (or any agent) to send messages concurrently with other tools. The agent must receive and read the tool call outcomes before deciding what to communicate.
- **Fix:** (RESOLVED) Reinstated the strict `send_message` multi-tool constraint for ALL agents, including PMs. Enhanced the error message injected by `cycle_handler.py` to explicitly explain the reasoning ("Why? You must wait to read the results of your actions before reporting on them"), and updated the `send_message` tool documentation to warn against multi-tooling upfront.
- **Files:** `src/agents/cycle_handler.py`

### +21. Task Tag Auto-Assignment Disconnect
- **Severity:** Medium (P2)
- **Description:** When agents assigned a task, they often failed to explicitly set mapping tags (e.g. `assigned` or `+agent_id`), rendering the tasks invisible to specific worker queues.
- **Fix:** (RESOLVED) Updated `project_management.py` mapping logic. When `assignee_agent_id` parameter is specified, the tool now unilaterally adds the `assigned` tag and worker's ID to the TaskWarrior record behind-the-scenes.
- **Files:** `src/tools/project_management.py`

### +20b. Cross-Agent Situational Blindness
- **Severity:** High (P1)
- **Description:** Agents execute strictly partitioned actions without a shared awareness of other current worker statuses, causing task duplication or timeline confusion.
- **Fix:** (RESOLVED) Integrated dynamic Team Work In Progress (WIP) updates. `_build_team_wip_updates()` constructs real-time worker state/activity context, automatically injected directly into all active interaction prompts via `prompts.yaml` and `settings.py`.
- **Files:** `prompts.yaml`, `src/config/settings.py`, `src/agents/workflow_manager.py`

### +20a. Tool Execution MISSING_PARAMETER Raw Errors
- **Severity:** Medium (P2)
- **Description:** Missing tool parameters caused raw python exceptions, making it hard for agents to self-correct.
- **Fix:** (RESOLVED) Integrated the `ErrorType.MISSING_PARAMETER` into the global `tool_error_handler` inside `executor.py` to automatically supply an LLM-friendly context recovery message for parameter corrections.
- **Files:** `src/tools/executor.py`

### +16. Whiteboard Context Bloating (Deprecation)

- **Severity:** High (P1)
- **Description:** Global `whiteboard.md` system scaled improperly, causing extreme context bloat as simple progress entries accumulated into thousands of lines.
- **Root Cause:** Flat-file global context scaling.
- **Fix:** (RESOLVED) Deprecated `whiteboard.md` entirely in favor of vectorizing project context into the scalable SQLite `knowledge_base` tool using the `search_knowledge` tool alias routing. Prompt structures mapped over dynamically.
- **Files:** `prompts.yaml`, `src/config/settings.py`, `src/tools/knowledge_base.py`, `src/agents/workflow_manager.py`, `src/agents/manager.py`

### +15. Empty Response / Watchdog Context Accumulation Loop 

- **Severity:** Critical (P0)
- **Description:** Small local LLMs regularly generate empty responses when confused or overwhelmed. Every empty response triggered a `[Framework Watchdog]` intervention injected into history.
- **Root Cause:** No hard-clearing or summarization bounds existed for watchdog warnings.
- **Fix:** (RESOLVED) Implemented strict pruning in `AgentHealthMonitor._execute_recovery_action`. The system now completely strips old `[Framework Watchdog]` blocks and trims other warnings when thresholds are hit to prevent the "wall of warnings" loop.
- **Files:** `src/agents/cycle_components/agent_health_monitor.py`

### +14. PM Audit State (pm_audit) Stalling

- **Severity:** Critical (P0)
- **Description:** The PM transitioned to `pm_audit` three times, spending 4.5 hours in total spinning in Watchdog-reschedule loops.
- **Root Cause:** The `pm_audit` system prompt lacked a concrete, actionable loop mechanism (no step-by-step checklist).
- **Fix:** (RESOLVED) Restructured the `pm_audit` prompt into a strict 3-step concrete flow. Added a hard cycle limit (5 cycles) to `next_step_scheduler.py` before forcing a transition to `pm_standby`.
- **Files:** `src/config/settings.py`, `src/agents/cycle_components/next_step_scheduler.py`

### +13. PM Standby ↔ Manage Micro-Oscillation

- **Severity:** High (P1)
- **Description:** The PM wasted massive compute toggling between `pm_standby` and `pm_manage` continuously when workers were active.
- **Root Cause:** Naive timer-based waking rules lacking exponential backoff.
- **Fix:** (RESOLVED) Re-written PM sleep/standby logic in `manager.py`. The PM now uses an exponentially decaying backoff curve based on state triggers and remains asleep unless hard events occur.
- **Files:** `src/agents/manager.py`

### +12. `send_message` Blocked in WORK State

- **Severity:** High (P1)
- **Description:** Workers attempted to use `send_message` while in `worker_work` state. The framework blocked this causing errors and confusion loops.
- **Fix:** (RESOLVED) Removed the strict worker_work tool blocking rule from `cycle_handler.py`, enabling native communication via `send_message` at all worker stages.
- **Files:** `src/agents/cycle_handler.py`

### +11. Cross-Cycle Tool Duplicate Loop Recovery Failure

- **Severity:** High (P1)
- **Description:** Agents attempting duplicate read tool calls were given generic blocks, causing them to "forget" context and repeatedly stall trying to fetch it.
- **Fix:** (RESOLVED) Implemented dynamic string preservation in `cycle_handler.py`. By extending the maximum string truncation limit to 4,000 characters for read-only tools, agents get their missing context re-injected gracefully without stalling out.
- **Files:** `src/agents/cycle_handler.py`

### +10. PM Initial Task Assignment Loop & Filter Parsing

- **Severity:** High (PM mistakenly tried to re-assign or work on the root system task)
- **Description:** After a project was kicked off and successfully decomposed by the PM, the PM's task list still showed the initial root system task (`PROJECT KICK-OFF: ...`). This caused the PM to get confused and hallucinate work loops.
- **Root Cause:**
  1. `PMKickoffWorkflow` used `tags` instead of `tags_filter` during the `list_tasks` phase of its cleanup routine, causing the query to return all tasks instead of specifically the root task. This caused the cleanup routine to quietly fail, leaving the task in the `pending` state permanently.
  2. The PM's subsequent `list_tasks` attempt failed to automatically exclude the pending initial task due to formatting anomalies.
- **Fix:** (RESOLVED)
  1. Refactored the kickoff script to rigorously target `"tags_filter": "project_kickoff,auto_created_by_framework"` so the initial task is correctly retrieved and marked `.done()`.
  2. Enhanced `project_management.py` with a tolerant fallback that automatically maps python list `tags: [...]` arguments provided by the LLM into well-formatted `tags_filter` strings upon query execution.
- **Files:** `src/workflows/pm_kickoff_workflow.py`, `src/tools/project_management.py`

### +9. UI Task Visibility Synchronization

- **Severity:** Moderate (UI data stale without hard refresh)
- **Description:** While workers correctly transitioned their assigned Taskwarrior backend tasks to `doing` through state logic when entering `worker_work`, the frontend UI's "Active Tasks" column was not notified of this progress change, remaining empty.
- **Root Cause:** The `CycleHandler`'s gatekeeping verification routine for task transitions correctly performed database writes but lacked an event-hook to push an update back to the React UI context.
- **Fix:** (RESOLVED) `_handle_worker_task_tracking` specifically fires `await broadcast(json.dumps({"type": "project_tasks_updated"...}))` natively whenever a worker task's progress shifts into the `doing` phase in real-time. Native tools and Cycle handlers now strictly strip and respect the `task_id` argument to enforce tracking. Additionally, generalized `.get()` attribute fetches across `tasklib` querysets were mapped over to safer array/dictionary index calls.
- **Files:** `src/agents/cycle_handler.py`, `src/agents/core.py`, `src/agents/cycle_components/prompt_assembler.py`, `src/agents/workflow_manager.py`

### +8. Message Read/Acknowledgement System (BUG-2)

- **Severity:** High (stale context accumulation, missed instructions)
- **Description:** Agents had no way to acknowledge received messages, leading to stale messages persisting in the context window across cycles. Workers could also miss critical PM instructions buried in old history.
- **Root Cause:** No message lifecycle tracking — once delivered, messages stayed in history indefinitely.
- **Fix:** (RESOLVED) Implemented a complete message read/ack pipeline:
  1. `mark_message_read` tool created for explicit agent acknowledgement.
  2. Unique `message_id` injected into every routed message via `interaction_handler.py`.
  3. `Agent.read_message_ids` set tracks acknowledged messages in `core.py`.
  4. `cycle_handler.py` updates the set when `mark_message_read` tool succeeds.
  5. `prompt_assembler.py` filters read messages from history before LLM call.
  6. `prompt_assembler.py` injects ack instructions for agents with unread messages.
  7. Report-state safety check warns workers of unread messages before they report to PM.
- **Files:** `src/tools/mark_message_read.py` (NEW), `src/agents/core.py`, `src/agents/interaction_handler.py`, `src/agents/cycle_handler.py`, `src/agents/cycle_components/prompt_assembler.py`

### +7. CG Intervention Upper Limit & PM Escalation (BUG-4)

- **Severity:** High (workers looping indefinitely under CG corrections)
- **Description:** Constitutional Guardian interventions lacked actionable feedback for workers and didn't notify supervisors. Workers could loop forever under CG corrections without the PM being aware.
- **Root Cause:** CG guidance was generic, and no escalation path existed for repeated interventions.
- **Fix:** (RESOLVED)
  1. Upper limit: After 3 CG interventions in 10 minutes, workers are forced to `worker_wait`.
  2. PM escalation: PM receives a `🚨 CRITICAL ESCALATION` message via `interaction_handler`.
  3. Worker-specific empty response guidance now includes concrete tool examples and XML state transitions.
  4. UI notification broadcast for `forced_wait_state` events.
- **Files:** `src/agents/cycle_components/agent_health_monitor.py`

### +6. Stuck Worker State Progression Guidance (BUG-5)

- **Severity:** Moderate (workers stuck in `worker_work` received vague guidance)
- **Description:** Workers stuck in `worker_work` received generic guidance without concrete state transition instructions, causing them to remain stuck.
- **Fix:** (RESOLVED) Added explicit `<request_state state='worker_report'/>` and `<request_state state='worker_wait'/>` XML examples to CG state progression guidance, giving workers three clear options: report to PM, wait, or take concrete action with a tool.
- **Files:** `src/agents/cycle_components/agent_health_monitor.py`

### +5. PM send_message Multi-Tool Loop (BUG-1)

- **Severity:** High (infinite retry loop)
- **Description:** When the PM used `send_message` alongside other tools, the framework blocked the message entirely, causing infinite retry loops. The PM would re-attempt the same multi-tool combination indefinitely.
- **Root Cause:** The multi-tool constraint treated all `send_message` combos equally without considering that `send_message` + state change is a valid and common pattern (e.g., reporting then transitioning).
- **Fix:** (RESOLVED)
  1. `send_message` + `request_state` combos are now permitted (both execute).
  2. Other multi-tool combos: non-message tools execute, `send_message` returns an instructive error.
  3. Circuit breaker: After 3 consecutive multi-tool errors, the framework auto-executes `send_message`.
- **Files:** `src/agents/cycle_handler.py`

### +4. Failover Model Pre-Filtering for Tool Support (BUG-3)

- **Severity:** Moderate (failover selected models that couldn't handle tools)
- **Description:** Failover selected models with RAW templates (`{{ .Prompt }}`) that lack tool-calling support, causing cascading failures when agents needed tools.
- **Fix:** (RESOLVED) Added blacklist check for models whose Ollama templates contain `{{ .Prompt }}` (RAW indicator). These are excluded from failover candidate lists before selection.
- **Files:** `src/agents/failover_handler.py`

### +3. Invalid Action Alias `update_project_status` (BUG-6)

- **Severity:** Low (tool execution failure, agent self-corrects)
- **Description:** LLMs generated `update_project_status` instead of the valid `modify_task` action, causing tool execution failure.
- **Fix:** (RESOLVED) Added `"update_project_status": "modify_task"` to the alias mapping dictionary in `project_management.py`.
- **Files:** `src/tools/project_management.py`

### +2. Shared Workspace Tree Context Explosion

- **Severity:** Critical (75MB logs, 15-second cycles)
- **Description:** When an agent initialized a Node.js project, the `[SHARED WORKSPACE TREE]` recursively mapped every sub-folder in `node_modules`. This bloated the LLM system prompt string with 30,000+ files, destroying context limits and grinding local models to a halt.
- **Root Cause:** `PromptAssembler` used `os.walk` without pruning deep dependency paths or limiting total files.
- **Fix:** (RESOLVED) Hard-capped the tree generation to `MAX_DEPTH = 4` and `MAX_FILES = 200`. Added an `EXCLUDE_DIRS` blacklist (`node_modules`, `.git`, `.venv`) to instantly prune traversal.
- **Files:** `src/agents/cycle_components/prompt_assembler.py`

### +4. PM Audit State Stalling

- **Severity:** High (PM completely stalled out of work loops)
- **Description:** When the PM agent transitioned into the `pm_audit` state, the `NextStepScheduler` failed to recognize it as a continuous persistent state. After executing a tool, it dropped the PM into `IDLE` status on `Path E - Default End`, waiting indefinitely.
- **Root Cause:** `PM_STATE_AUDIT` was missing from `persistent_states` in `NextStepScheduler`.
- **Fix:** (RESOLVED) Appended `PM_STATE_AUDIT` to persistent handling rules so the PM is constantly reactivated during its audit phase.
- **Files:** `src/agents/cycle_components/next_step_scheduler.py`

### +3. PM Hallucinating Aliases resolving to Duplicate Agent Bypasses

- **Severity:** High (wasted LLM generation, duplicate worker bloat)
- **Description:** Because the PM occasionally omitted the `team_id` when calling `manage_team(action="create_agent")`, the previous fix using `state_manager.get_agents_in_team(creator_team_id)` returned `None`, entirely bypassing the validation filter and permitting identical redundant worker agent roles to be created.
- **Fix:** (RESOLVED) Patched `_handle_create_agent` to default its redundancy verification array to `list(self._manager.agents.values())` globally if local `creator_team_id` is unattainable.
- **Files:** `src/agents/interaction_handler.py`, `src/agents/cycle_handler.py`

### +1. PM Token Bloat on Unfiltered `list_tasks`

- **Severity:** High (wasted context on delegated tasks)
- **Description:** The PM often requested `list_tasks` without any filters, forcing the framework to dump the entire project's task matrix into the prompt, eating up thousands of tokens for tasks already being worked on.
- **Fix:** (RESOLVED) Injected an overriding `assignee_filter="unassigned"` directly into `ProjectManagementTool.execute`. If the PM attempts a global search, it receives a targeted list of only unassigned tasks, forcing better efficiency.
- **Files:** `src/tools/project_management.py`

### -16. Admin AI Passive Oversight Limitation

- **Severity:** High (Admin AI functioned merely as a message relay)
- **Description:** When users asked for project updates, the Admin AI passively messaged the Project Manager. Furthermore, it was explicitly banned from using management tools while a project was delegated, preventing it from detecting stalled projects or verifying success.
- **Root Cause:** System prompts restricted native tool usage and assumed the PM was the sole source of truth.
- **Fix:** (RESOLVED) Upgraded the Admin AI to the "Ultimate Orchestrator." Fully rewrote the `admin_work` state into an autonomous auditing hub where it uses `list_tasks` and `list_agents` to verify progress. Given proactive sweeping capabilities in the delegated state.
- **Files:** `prompts.yaml`, `src/config/settings.py`

### -15. Coarse Task Status & Watchdog Isolation

- **Severity:** High (PMs lacked visibility into granular task blockers)
- **Description:** Taskwarrior's native `status` (pending/completed) was insufficient for LLMs to understand *why* a task was pending (e.g., `stuck`, `failed`, `in_progress`). Additionally, the framework's periodic check was isolated to just PMs.
- **Root Cause:** Strict adherence to Taskwarrior defaults and localized watchdogs.
- **Fix:** (RESOLVED) Integrated a custom `task_progress` tracking system (`todo`, `in_progress`, `waiting`, `stuck`, `failed`, `finished`). Agents now only interface with `task_progress`. Promoted the PM check to a `_universal_framework_watchdog` checking all agents.
- **Files:** `src/tools/project_management.py`, `src/agents/manager.py`, `prompts.yaml`

### -14. Project Manager Pre-mature Completion & Audit Phase

- **Severity:** High (PM declared completion without formal review)
- **Description:** Upon task exhaustion, PMs immediately messaged the Admin AI that the project was complete without verifying the generated output against instructions, leading to unverified deliverables and communication disconnects at the end of runs.
- **Root Cause:** The `pm_manage` state abruptly transitioned to reporting completion.
- **Fix:** (RESOLVED) Implemented a new `pm_audit` workflow state. PMs now automatically transition to audit phase upon believing the project is complete. They are instructed to review structural requirements, scan the codebase, and optionally run tests before compiling a final Audit Report and sending it to the Admin AI.
- **Files:** `prompts.yaml`, `src/agents/constants.py`, `src/agents/workflow_manager.py`, `src/agents/core.py`

### -13. Autoregressive Stalling & Empty Loops

- **Severity:** High
- **Description:** Worker agents and PMs would occasionally get stuck in loops generating empty responses or invalid commands. The Constitutional Guardian (CG) would passively block them, but the agents' managers were unaware of the freeze.
- **Root Cause:** Disconnected escalation path. Managers had no framework visibility into a worker's systemic internal stall.
- **Fix:** (RESOLVED) Built a proactive escalation mechanism into the CG (`AgentHealthMonitor`). When an agent crosses the stall threshold, the CG dynamically constructs a diagnostic report with history and errors, injecting it directly into the supervising agent's `message_inbox` via `interaction_handler`, prompting the supervisor to deploy Human-in-the-Loop style recovery via `send_message`.
- **Files:** `src/agents/cycle_components/agent_health_monitor.py`, `prompts.yaml`

### -12. Symmetrical Cross-Agent Message Queuing

- **Severity:** High (caused cognitive interrupts and logic stalls)
- **Description:** Agents were violently interrupted mid-thought by forced state transitions upon sending or receiving messages (e.g., workers forced into `worker_wait` upon sending, PM forced into `pm_report_check` upon receiving). This corrupted their context and resulted in loops.
- **Root Cause:** Hardcoded state switches in `route_and_activate_agent_message` and `execute_single_tool`.
- **Fix:** (RESOLVED) Implemented a strict, fully non-interruptive async queuing architecture. All messages go to the recipient's `message_inbox` unless they are already asleep. Sender's inboxes are automatically flushed into their active history concurrently with outbound dispatches.
- **Files:** `src/agents/interaction_handler.py`

### -11. Workspace Project & Session Path Nesting Bug

- **Severity:** High (sandbox fragmentation)
- **Description:** Agents were erroneously instructed to (and succeeded in) prepending `{session_name}` or `{project_name}` to folder paths, creating nested folder architectures instead of using the flat `shared_workspace` root.
- **Root Cause:** `file_system.py` didn't scrub session prefixes, and the PM's system prompt lacked constraints preventing it from passing bad pathing rules to workers.
- **Fix:** (RESOLVED) Hardened `FileSystemTool._resolve_and_validate_path()` to auto-strip `{session_name}` strings. Added an explicit `[WORKSPACE & FILE SYSTEM]` directive to `pm_standard_framework_instructions` forbidding nested paths.
- **Files:** `src/tools/file_system.py`, `src/config/settings.py`

### -10. Project Manager State Reversion Cutoff

- **Severity:** High (PM ignored worker replies)
- **Description:** If PM1 responded to a worker and executed the `send_message` tool successfully without manually appending a `<request_state>` tag, the `NextStepScheduler` forcefully reverted its state to `pm_manage`, causing it to drop its `pm_report_check` context.
- **Root Cause:** Aggressive auto-reversion logic for PMs.
- **Fix:** (RESOLVED) Updated `NextStepScheduler` to allow PMs to remain in their active interaction states (`pm_manage` or `pm_report_check`) on a successful tool call, properly scheduling a continuation cycle.
- **Files:** `src/agents/cycle_components/next_step_scheduler.py`

### -9. Task Object AttributeError on Modify

- **Severity:** Moderate
- **Description:** The PM triggered an `'Task' object has no attribute 'get'` error when calling `modify_task` to set a task status.
- **Root Cause:** `tasklib.Task` uses dictionary element access `task['status']` rather than `.get()`.
- **Fix:** (RESOLVED) Switched to `task['status']` to safely look up task data.
- **Files:** `src/tools/project_management.py`

### -7. Failover Cascade Death from Models Lacking Tool Support

- **Severity:** Critical (killed worker agent W1 entirely)
- **Description:** When W1 failed on `ollama-local-192-168-0-22` (500 error), the failover handler switched to `ollama-local-192-168-0-24` with the same model (`qwen3.5:9b-q4_K_M`). That host returned 400: "does not support tools". Failover then tried `qwen3-coder:30b` on .22 — also "does not support tools". W1 produced 4 consecutive empty responses and was CG-BLOCKED.
- **Root Cause:** The failover handler checked provider health and model availability but did NOT validate whether the target model supported native tool calling on the new host.
- **Fix:** (RESOLVED) Added a module-level `_models_without_tool_support` runtime blacklist in `failover_handler.py`. On "does not support tools" errors, the `(provider, model)` pair is added to the blacklist. Both Pass 1 (preferred model on alternate APIs) and Pass 2 (alternative models) check the blacklist before attempting a switch.
- **Files:** `src/agents/failover_handler.py`

### -6.5. Duplicate Tool Call Cached Result Context Bloat

- **Severity:** Moderate (wastes context tokens across 910+ duplicate detections)
- **Description:** When the framework detected a cross-cycle duplicate tool call, it returned the full cached result to the agent's history each time, even though the agent had already received and processed this result previously. Over a 2h47m run, this contributed to unnecessary context window consumption.
- **Root Cause:** The cached `prev_result` was injected into `all_tool_results_for_history` at full length on every duplicate detection.
- **Fix:** (RESOLVED) Truncated cached duplicate results to 200 characters max, with a `[TRUNCATED - duplicate call]` suffix. Full results are still logged to DB for debugging.
- **Files:** `src/agents/cycle_handler.py`

### -6. `mark_completed` Action Hallucination

- **Severity:** Moderate (causes tool execution failure)
- **Description:** Worker W1 used `<action>mark_completed</action>` instead of the correct `<action>complete_task</action>` to finish tasks. The existing alias map had `mark_complete` → `complete_task` but not `mark_completed` (with trailing 'd').
- **Root Cause:** LLM-generated action name variation not covered by the auto-correction map.
- **Fix:** (RESOLVED) Added `mark_completed`, `complete`, and `task_complete` to the `action_suggestions` alias map in `project_management.py`.
- **Files:** `src/tools/project_management.py`

### -5.5. File Append Missing Filename Parameter

- **Severity:** Low (clear error message, agent self-corrects)
- **Description:** Worker W1 called `file_system` with `action=append` but omitted the required `filename` parameter twice (~20:16-20:18 UTC).
- **Root Cause:** Native JSON tool calling model generated the call without the `filename` field.
- **Status:** Already handled by existing validation at line 348 of `file_system.py`. The error message clearly states `'filename' parameter is required for 'append'`.
- **Files:** `src/tools/file_system.py` (no change needed)

### -5. Constitutional Guardian Returns Empty Verdict

- **Severity:** High (previously classified Low — actual impact was severe)
- **Description:** The CG frequently returned empty verdicts, causing it to fail open and bypass governance checks entirely. In the latest log, this occurred on nearly every CG call.
- **Root Cause:** The `max_tokens_for_verdict` was hardcoded to `250` in `cycle_handler.py`. Models using `<think>` blocks (e.g., Qwen3 reasoning variants) exhausted the 250-token limit on internal reasoning before outputting the final `<OK/>` or `<CONCERN>` verdict, resulting in empty `content` fields.
- **Fix:** (RESOLVED) Replaced the hardcoded limit with a configurable `CG_MAX_TOKENS` setting (default `4000`), sourced from `settings.py` via `getattr(settings, 'CG_MAX_TOKENS', 4000)`.
- **Files:** `src/agents/cycle_handler.py`, `src/config/settings.py`

### -4.5. False-Positive Stuck-State CG Interventions

- **Severity:** High (caused repeated unnecessary CG interventions for productive agents)
- **Description:** The Constitutional Guardian's `AgentHealthMonitor` falsely flagged workers (W1, W2, W3) in `worker_work` and the PM (PM1) in `pm_manage` as "stuck" even while they were actively executing tools (web searches, file writes, task management). W1/W3 hit 17 cycles, W2 hit 12 cycles, PM1 hit 19→22+ cycles, all triggering repeated CG interventions that polluted agent history with system messages.
- **Root Cause:** `cycle_count_in_current_state` in `AgentHealthRecord.record_response()` only reset when the agent's state *changed*. It did not reset when the agent took meaningful action (successful tool calls). This meant agents legitimately staying in their working state (doing real productive work) accumulated cycles and hit the `stuck_state_threshold` (default: 6).
- **Fix:** (RESOLVED) Added an `elif has_action` branch in `record_response()` that resets `cycle_count_in_current_state = 1` whenever the agent successfully executes tools, so productive agents are not falsely flagged. Truly stuck agents (no tool calls, no meaningful output) are still caught.
- **Files:** `src/agents/cycle_components/agent_health_monitor.py`

### -4. Ollama Tool Response XML Hallucinations (Stall)

- **Severity:** High
- **Description:** Workers (specifically Qwen 3.5 via Ollama) got stuck in an infinite loop outputting `<tool_response name='web_search'>` text instead of invoking tools.
- **Root Cause:** The `OllamaProvider` was wrapping tool execution results in `<tool_response>` XML tags. Seeing these XML formatting tags in its message history tricked the autoregressive Qwen model into continuously generating the exact same tags itself.
- **Fix:** (RESOLVED) Updated `src/llm_providers/ollama_provider.py` to strip the XML `<tool_response>` wrapper and replace it with a plain-text Markdown equivalent (`--- Tool Response (name) ---`).
- **Files:** `src/llm_providers/ollama_provider.py`

### -3. Workspace Path Project Nesting Bug

- **Severity:** High
- **Description:** Worker agents incorrectly resolved the `ProjectName` internally as a sub-directory component of the `WorkspacePath`, nesting their projects incorrectly.
- **Root Cause:** The `file_system` tool was exclusively stripping the internal project name from the *beginning* of tool paths rather than safely mapping paths to the global workspace root boundary constraint.
- **Fix:** (RESOLVED) Hardened `FileSystemTool._resolve_path()` to treat the `WorkspacePath` as the absolute isolated root regardless of whether the LLM path includes the project name prefix alias. Added validation to prevent sandbox escape.
- **Files:** `src/tools/file_system.py`

### -2.5. PM/Worker Context Bloat on `list_tasks`

- **Severity:** Moderate
- **Description:** `list_tasks` output was enormous, returning full schema objects and threatening token limits. Workers lacked a way to easily filter out tasks unassigned to them.
- **Root Cause:** Raw Taskwarrior models being JSON dumped into the agent history.
- **Fix:** (RESOLVED) Severely trimmed returned fields to `uuid`, `description`, `status`, `assignee`, and `depends`. Added an `assignee_filter` parameter. If a Worker calls `list_tasks` without a filter, the system automatically forces it to filter by their agent ID. Additionally, `list_tasks` now defaults to `.pending()` when no `status_filter` is provided, automatically excluding completed/deleted tasks to further reduce token consumption.
- **Files:** `src/tools/project_management.py`

### -2. Worker Inactivity (Empty `worker_work` responses)

- **Severity:** High
- **Description:** Workers were transitioning to `worker_work` but producing empty responses (0 tokens) leading to endless idle states.
- **Root Cause:** Two interconnected bugs: 1) Initializing a brand new worker agent missed appending the `[Framework Directive]` task assignment prompt if the worker had no prior history. 2) When utilizing `<request_state>`, the framework updated the state but failed to inject a `user` message confirming the transition, meaning the LLM received a context ending with an `assistant` tag.
- **Fix:** (RESOLVED) Aligned indentation in `activate_worker_with_task_details` to reliably append the activation message. Added a `[System State Change]` user injection in `cycle_handler.py` to prompt the LLM to resume activity within its newly generated system prompt context.
- **Files:** `src/agents/manager.py`, `src/agents/cycle_handler.py`

### -1. PM Interrupting Worker Decomposition (Decompose Loop)

- **Severity:** High
- **Description:** Workers would get stuck in the `worker_decompose` state, constantly having their context wiped and replaced with new task assignments from the PM before they could finish breaking down their first task.
- **Root Cause:** The `WORKER_STATE_DECOMPOSE` state was missing from the "busy states" check in `manager.py`. The PM eagerly assigned multiple tasks sequentially, forcibly reactivating the worker and destroying its short-term memory each time.
- **Fix:** (RESOLVED) Added `WORKER_STATE_DECOMPOSE` to the list of busy states in `activate_worker_with_task_details`. Incoming tasks are now properly routed to the worker's `message_inbox` until decomposition is complete.
- **Files:** `src/agents/manager.py`

### 0. `insert_lines` Crashes with `'str' - 'int'` TypeError

- **Severity:** High (causes tool execution failure and blocks worker progress)
- **Description:** The `insert_lines` action in `FileSystemTool` crashed with `unsupported operand type(s) for -: 'str' and 'int'` inside `_insert_lines_in_file`. This occurred 3 times in `startup_1774068944`, blocking Worker W1 from editing `package.json`.
- **Root Cause:** Three compounding issues:
  1. The `position` kwarg (e.g., `<position>after</position>`) was included in the `_fo()` alias chain for `insert_line`, causing non-numeric strings like `"after"` to leak through as the line number value.
  2. The internal `_insert_lines_in_file` method trusted its caller to pass an `int` and had no defensive conversion.
  3. LLMs sometimes used `<action>insert_line</action>` (singular) which was not recognized as an alias.
- **Fix:** (RESOLVED)
  1. Removed `kwargs.get("position")` from the `insert_line` alias chain — `position` is now treated as a semantic hint ("before"/"after") only.
  2. Added defensive `int()` conversion inside `_insert_lines_in_file` with a graceful error return.
  3. Added `insert_line` → `insert_lines` and `replace_line` → `replace_lines` to the action alias map.
  4. Properly routed the `position` kwarg as `position_hint` for search-based insertion.
- **Files:** `src/tools/file_system.py`

### 0.5. `search_replace_block` Skips Exact Matches

- **Severity:** High
- **Description:** The `search_replace_block` tool was consistently failing to find matches even when the provided block was exactly present in the file.
- **Root Cause:** A critical indentation error in `src/tools/file_system.py`. The "Tier 1: Exact substring match" logic was indented 4 spaces too far, placing it inside an `if search_block is None:` block that immediately returned `False`. Thus, exact matches were completely unreachable dead code, forcing the tool to fall back to fuzzy/first-last matching which often failed or corrupted blocks.
- **Fix:** (RESOLVED) Dedented the Tier 1 exact match block by 4 spaces so it correctly executes when `search_block` is provided, restoring reliable exact replace functionality.
- **Files:** `src/tools/file_system.py`

### 1. `send_message` Tool Isolation Violations

- **Severity:** High
- **Description:** Workers and PM frequently misused the `send_message` tool by including it in the same response as file system or task management tools, causing parser errors and xml validation failures.
- **Root Cause:** Prompt instructions were insufficient to force single-tool use for messages when agents felt they needed to report progress immediately after saving a file.
- **Fix:** (RESOLVED) Implemented structural state isolation. Added a new `WORKER_STATE_REPORT` state for workers to explicitly report progress, removing `send_message` from the `work` state completely. Added `PM_STATE_REPORT_CHECK` to give the PM a focused context for responding to worker messages without getting distracted by overarching management tasks. Integrated an auto-switch mechanism in `interaction_handler.py`.
- **Files:** `src/agents/constants.py`, `src/agents/workflow_manager.py`, `src/agents/cycle_handler.py`, `src/agents/interaction_handler.py`, `prompts.json`

### 2. PM Context Disrupted in High-Focus States

- **Severity:** High
- **Description:** Workers occasionally send progress reports or questions while the PM is actively building the project plan, assembling the team, or assigning kick-off tasks. This sudden context shift confuses the PM and disrupts the core setup workflow.
- **Root Cause:** The `interaction_handler` delivered messages directly into the PM's immediate history regardless of the PM's current phase of work, injecting irrelevant information.
- **Fix:** (RESOLVED) Implemented message queuing. `src/agents/core.py`'s `Agent` class has been given a `message_inbox`. `interaction_handler.py` intercepts messages arriving while the PM is in `pm_startup`, `pm_build_team_tasks`, `pm_activate_workers`, or `pm_work` and delays them. `workflow_manager.py` checks the inbox when the PM transitions back into a safe state (`pm_manage`, `pm_standby`) and injects the queued messages.
- **Files:** `src/agents/core.py`, `src/agents/interaction_handler.py`, `src/agents/workflow_manager.py`

### 2.5. Worker Agent Preemptive Activation During Report Phase

- **Severity:** High
- **Description:** When a worker is in the `WORKER_STATE_REPORT` state (e.g. creating a progress report to send to the PM), if the PM happens to assign them a new task, the framework automatically forces their state to `WORKER_STATE_WORK`. This causes the worker to suddenly change behavior mid-cycle and produce a normal work response (e.g. attempting to do work instead of finishing the report).
- **Root Cause:** `activate_worker_with_task_details` in `manager.py` unconditionally changed the worker's state and injected the new task directive into its active history, disrupting the internal report context.
- **Fix:** (RESOLVED) Implemented an activation block in `activate_worker_with_task_details` if the worker is in `WORKER_STATE_REPORT`. The activation framework directive is instead pushed to the `message_inbox`. `workflow_manager.py` was then updated to flush worker's inbox when transitioning into `WORKER_STATE_WAIT` or `WORKER_STATE_WORK`. Lastly, the wait/startup prompts in `prompts.json` were modified to explicitly tell workers to request `worker_work` state when reading these directives.
- **Files:** `src/agents/manager.py`, `src/agents/workflow_manager.py`, `prompts.json`

### 3. Worker Drops Out of Reporting State Early

- **Severity:** High
- **Description:** When a worker outputs `<request_state state='worker_report'/>` alongside other tool calls (like task modification or file writing) and the tools resolve or fail, the cycle terminates instead of restarting the worker in the new `worker_report` state.
- **Root Cause:** In `cycle_handler.py`, an embedded state change correctly triggered the transition but forgot to set the `needs_reactivation_after_cycle` flag. Furthermore, `worker_report` was not added to the `persistent_states` list in `next_step_scheduler.py`.
- **Fix:** (RESOLVED) Assigned `context.needs_reactivation_after_cycle = True` when parsing embedded state changes, and added `WORKER_STATE_REPORT` to the `persistent_states` tuple in the scheduler.
- **Files:** `src/agents/cycle_components/next_step_scheduler.py`, `src/agents/cycle_handler.py`

### 4. PM Repeats Task Assignments in `activate_workers`

- **Severity:** High
- **Description:** The PM loops and re-assigns the first task continuously after all tasks have technically been assigned to workers.
- **Root Cause:** When the PM used `modify_task` to assign a task, it sometimes used the task's text description or short integer ID instead of the full UUID. While TaskWarrior accepts this, the `unassigned_tasks_summary` logic in `cycle_handler.py` performed a strict string comparison against the framework's stored UUIDs. When the match failed, the assigned task was never removed from the "remaining tasks" summary. The PM saw the first task persisting in its list of unassigned tasks and attempted to reassign it recursively.
- **Fix:** (RESOLVED) Updated `cycle_handler.py` to parse the definitive `task_uuid` returned within the `modify_task` tool execution result. This guarantees that the correct UUID is used to drop the task from the internal tracker, regardless of whether the LLM queried it via ID, description, or UUID.
- **Files:** `src/agents/cycle_handler.py`

### 5. PM Stalls in `list_tasks` Loop

- **Severity:** High
- **Description:** The PM repeatedly calls `list_tasks` without taking further action.
- **Root Cause:** The `pm_manage_prompt` continuously instructed the PM to return to step 1 (`list_tasks`) after every action, causing small models to loop helplessly.
- **Fix:** (RESOLVED) Updated `pm_manage_prompt` to skip `list_tasks` if a recent list is already in history, forcing the PM to transition to Step 2 (Analyze and Decide) automatically and unblocking the loop. Added explicit `DO NOT REPEAT` instructions for `DUPLICATE BLOCKED` feedback.
- **File:** `prompts.json`

### 3. Taskwarrior Placeholder Dependency Crash

- **Severity:** Moderate
- **Description:** `project_management` tool fails with an error when the LLM attempts to use placeholder IDs like `T1_1` for dependencies instead of valid Taskwarrior integers/UUIDs. This errors out and blocks task creation entirely.
- **Fix:** (RESOLVED) Updated the `add_task` action in `project_management.py` to filter out invalid dependency formats with a warning instead of returning an error, allowing task creation to proceed.
- **File:** `src/tools/project_management.py`

### 7.5. Comma-Separated Dependencies Silently Dropped

- **Severity:** High
- **Description:** When the LLM sent `depends: "task_1,task_2,task_3"` (comma-separated alias IDs), `project_management.py` treated the entire string as a single value, failed validation, and silently dropped all dependencies.
- **Fix:** (RESOLVED) Refactored dependency parsing to split comma-separated values and resolve each item independently through the alias/UUID/ID system.
- **File:** `src/tools/project_management.py`

### 7.6. Worker Self-Activation Directive Flooding

- **Severity:** High
- **Description:** When a worker created sub-tasks assigned to itself via `add_task`, `interaction_handler.py` triggered `activate_worker_with_task_details()` for each one. Since the worker was busy, 5+ directives were deferred and injected at once, confusing the model.
- **Fix:** (RESOLVED) Added a self-activation guard: if `assignee_id == agent.agent_id`, skip activation. Cross-agent activation (PM → worker) is unaffected.
- **File:** `src/agents/interaction_handler.py`

### 7.7. Infinite "Already In State" Reactivation Loop

- **Severity:** Critical
- **Description:** When a worker requested a state it was already in (e.g., `worker_work` → `worker_work`), `cycle_handler.py` forced reactivation for non-idle states, feeding back the same state-change message and creating an infinite loop.
- **Fix:** (RESOLVED) Same-state requests are now always treated as no-op (no reactivation), preventing the loop.
- **File:** `src/agents/cycle_handler.py`

---

## Critical Issues

### 1. DUPLICATE BLOCKED Messages Accumulate in PM History

- **Severity:** Critical (causes context window bloat and eventual stall)
- **Description:** The cross-cycle duplicate detection correctly intercepts repeated identical tool calls and injects `[Framework System Message - DUPLICATE BLOCKED]` directives. However, because it `continue`s past tool execution, the state-specific block (where `_deduplicate_pm_framework_messages` is normally called) is skipped. As a result, duplicate warnings accumulated infinitely within the PM's context.
- **Result:** 124 DUPLICATE BLOCKED messages accumulated in the PM's history during the run, bloating the context window.
- **Fix:** (RESOLVED) Updated `_deduplicate_pm_framework_messages()` timing. Called it explicitly before appending escalation messages in the `_detect_cross_cycle_duplicate_tool_call` handler within `run_cycle`.
- **File:** `src/agents/cycle_handler.py`

### 2. PM Repeats `list_tasks` Despite DUPLICATE BLOCKED Directive

- **Severity:** High
- **Description:** Even after receiving a `[Framework System Message - DUPLICATE BLOCKED]` directive telling it to proceed to the next workflow step, the local LLM (qwen3:14b) ignores it and calls `list_tasks` again. The framework correctly detects the duplicate (2 detections logged), but the LLM does not follow the escalated directive.
- **Root Cause:** The `PromptAssembler` was regenerating the full state prompt (including the `Step 1A: <project_management><action>list_tasks</action>` template) and overwriting the start of the history on *every* cycle. The LLM latched onto this template rather than following the new directive.
- **Fix:** (RESOLVED) Implemented "Option C". Modified `PromptAssembler.prepare_llm_call_data()` to only inject the full state prompt once when entering a state. If the history already begins with the state's prompt, it is preserved, preventing the Step 1A template from re-appearing after it has successfully completed.
- **File:** `src/agents/cycle_components/prompt_assembler.py`

---

## Moderate Issues

### 3. PM Creates Near-Duplicate Worker Agents

- **Severity:** Moderate (mitigated by framework's duplicate prevention)
- **Description:** During the "Build Team" phase, PM1 (qwen3:14b) successfully created "W1" (Coder). On the next turn, despite being prompted to review the kickoff plan and not create duplicates, the LLM hallucinates a similar `create_agent` call. Since local LLMs sometimes vary their JSON output arguments (e.g., `system_prompt` wording differs), exact string matching failed to detect the cross-cycle duplicate.
- **Result:** The LLM bypasses duplicate interception, the tool executes and throws a native domain error: "An agent with the role/persona 'Technical Writer' already exists in your team."
- **Fix:** (RESOLVED) Augmented `_detect_cross_cycle_duplicate_tool_call` to perform a semantic equivalence check for `manage_team` -> `create_agent`, triggering a block if the target persona/role exactly matches an immediately preceding cycle call.
- **File:** `src/agents/cycle_handler.py`

### 3.5. System Messages Parsed as Tool Results Leading to "Tool Error"

- **Severity:** High (causes model confusion and incorrect state transitions)
- **Description:** In the `PM_STATE_ACTIVATE_WORKERS` state interventions, the framework fetches the last tool result from `all_tool_results_for_history[-1]`. If the preceding logic intercepted a duplicate tool call, it appends a `[Framework System Message - DUPLICATE BLOCKED]` to the end. The state intervention sees this system message, fails `json.loads` because it's not a JSON dict, and fallbacks to setting the tool status to "error", returning a false `[Framework Feedback: Tool Error]`.
- **Fix:** (RESOLVED) Updated the parser to iterate backwards through `all_tool_results_for_history` and only fetch the first item where `role == "tool"`.
- **File:** `src/agents/cycle_handler.py`

### 4. PM Produces Malformed XML (`<tool_call>` JSON format)

- **Severity:** Moderate (single occurrence, recovered by framework)
- **Description:** PM1 produced a `<tool_call>` block with JSON inside instead of the expected XML format. The framework detected it as malformed and provided feedback.
- **Log entry:** Line 9360: `Agent PM1: <tool_call> JSON missing 'name' field.`
- **Root Cause:** LLM confusion between XML tool format and JSON tool_call format (common with qwen3:14b model).
- **Mitigation:** The framework already handles this via error feedback. Consider adding a recovery parser that can extract tool name/args from JSON-formatted tool_call blocks.
- **File:** `src/agents/agent_tool_parser.py`

### 5. `tags` Parameter Type Mismatch (str vs list)

- **Severity:** Moderate (tool handles gracefully but logs warning)
- **Description:** The PM sends `tags` as a string `"+W2,assigned"` but the tool expects a list. 3 occurrences in the log.
- **Log entry:** `Tool 'project_management' parameter 'tags' expects a list, but received str.`
- **Root Cause:** XML parsing produces strings, not lists. The PM follows the workflow prompt which uses `<tags>+W2,assigned</tags>` (a string).
- **Fix:** Either update the tool schema to accept strings, or add automatic string-to-list parsing in the executor for list-type parameters.
- **File:** `src/tools/executor.py` and `src/tools/project_management.py`

---

## Low / Informational Issues

### 7. Duplicate `create_team` Calls

- **Severity:** Low (harmlessly rejected by framework)
- **Description:** 5 occurrences of "Team already exists" warning. The PM attempts to create the team multiple times because the framework message history includes the `create_team` instruction even after the team is created.
- **Fix:** The framework already handles this gracefully. Could improve by removing the `create_team` instruction from the prompt after the team is created.
- **File:** `src/agents/workflow_manager.py` (build_team_tasks state prompt)

### 8. Ollama Model RAW Template Warnings

- **Severity:** Info
- **Description:** Multiple Ollama models (embedding models, qwen3.5 variants, etc.) have RAW templates which may not work correctly for multi-turn conversations.
- **Fix:** Only relevant if these models are selected for agent use. The framework correctly avoids them for agents.
- **File:** `src/config/model_registry.py`

---

## Summary of Latest Run (2026-03-26)

| Metric | Value |
| -------- | ------- |
| Log file | `app_20260326_174455_1570101.log` (656,818 lines) |
| ERRORs | 35 (mostly Ollama provider 500s and tool param errors) |
| Tool Exec Failures | 8 |
| CG Stuck-State Interventions | **0** (Phase M fix validated) |
| CG Empty-Response Blocks | 1 (W1, legitimate after failover cascade) |
| DUPLICATE BLOCKED messages | 910 (272 file_system, 236 project_management, 52 send_message) |
| AUTO-ADVANCE messages | 295 |
| Workers created | 3 (W1-Game_Developer, W2-Technical_Writer, W3-Game_Developer) |
| Workspace files produced | 25 (14 source, 7 docs, 4 leaderboard system) |
| PM state reached | Full lifecycle: startup → build_team → activate_workers → manage ↔ report_check (9 round-trips) |
| Duration | ~2h 47min |

## What Worked Well

- **Zero** false-positive stuck-state CG interventions (Phase M fix validated)
- No empty CG verdicts (configurable token limit fix working)
- PM completed full lifecycle with 9 manage↔report_check round-trips
- All 3 workers followed healthy decompose→work→report cycles
- Substantial output: 25 files including game scenes, managers, docs, and architecture files
- Failover mechanism partially working: W1 successfully switched hosts on first attempt
- Cross-cycle duplicate detection prevented redundant tool executions

### +26. Worker Deadlock in `worker_wait` State
- **Severity:** High (P1)
- **Description:** Workers forced into `worker_wait` by the Constitutional Guardian while holding active tasks were ignored by the PM (who assigns tasks to task-less workers), creating a permanent deadlock.
- **Root Cause:** PM logic relies on task-assignment rather than active pinging.
- **Fix:** (RESOLVED) Implemented an Auto-Recovery Watchdog in `manager.py`. It actively scans `worker_wait` agents. If they hold a `pending` TaskWarrior task, it automatically invokes `activate_worker_with_task_details()` to revive them.
- **Files:** `src/agents/manager.py`

### +27. Local LLM Stream Timeout Deadlock
- **Severity:** Critical (P0)
- **Description:** Small local LLMs occasionally stall without emitting stream chunks or closing the connection. Because `DEFAULT_READ_TIMEOUT` was 20 minutes (1200s), stalled requests held the exact `limit=1` semaphore open, stalling all agents for 20 minutes before timing out.
- **Root Cause:** `DEFAULT_READ_TIMEOUT` inside `ollama_provider.py` was too high for a fast-paced agent loop.
- **Fix:** (RESOLVED) Reduced `DEFAULT_READ_TIMEOUT` to 120s and `DEFAULT_TOTAL_TIMEOUT` to 600s, enabling the system to rapidly raise stream errors, drop bad cycles, and autorecover.
- **Files:** `src/llm_providers/ollama_provider.py`

### +28. Report Messages Blocked via UI
- **Severity:** Medium (P2)
- **Description:** Workers continually failed to mark report messages as read during the "Report Safety Check," causing endless looping.
- **Root Cause:** `mark_messages_read` occasionally fails due to payload quirks.
- **Fix:** (RESOLVED) Implemented a 3-strike loop breaker inside `prompt_assembler.py`. After 3 consecutive fails, the safety check automatically forces `unread_system_count = 0` to let the worker proceed.
- **Files:** `src/agents/cycle_components/prompt_assembler.py`

### +29. Task UUID Strictness in Re-Assignment
- **Severity:** Low (P3)
- **Description:** The PM occasionally failed to modify/complete tasks because it forgot the exact UUID and hallucinated a short name.
- **Root Cause:** Strict filter checking in `project_management.py`.
- **Fix:** (RESOLVED) Added a fuzzy-matching fallback array lookup. If UUIDs fail, the tool tries to resolve via a case-insensitive substring match of the task description/title.
- **Files:** `src/tools/project_management.py`

### +30. Redundant Framework Command Cycles
- **Severity:** Low (P3)
- **Description:** Agents were repeatedly issuing `npm install` and `git init` during decomposition phases, wasting extremely expensive LLM cycles.
- **Root Cause:** Command tools executed blindly without checking target conditions.
- **Fix:** (RESOLVED) Added idempotency caching. `command_executor` instantly mimics success if `node_modules` exists on an `npm install`, and `file_system` skips git init if `.git` is detected.
- **Files:** `src/tools/command_executor.py`, `src/tools/file_system.py`
