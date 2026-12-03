<!-- # START OF FILE helperfiles/PROJECT_PLAN.md -->
# Project Plan: TrippleEffect

**Version:** 2.52
**Date:** 2026-10-26

## 1. Project Goals

* Develop an asynchronous, collaborative multi-agent framework (`TrippleEffect`).
* Implement an **Admin AI** agent that acts as the central coordinator/initiator, operating via a state machine (`conversation`, `planning`). *(Completed, Refined in P24)*
* Implement a **Project Manager** agent, auto-created per session, to handle detailed task tracking and team coordination using `tasklib`, activated after **user approval**. *(Completed in P23, Activation updated in P24)*
* Enable dynamic agent/team creation and deletion *in memory*. *(Completed)*
* Implement **standardized communication layers**: *(Completed - UI Refactor Done)*
  * **Layer 1:** User <-> Admin AI Interaction. *(Completed)*
  * **Layer 2:** Admin AI <-> Local Dynamic Agents (within the same team or Admin). *(Completed)*
  * **Layer 3:** Admin AI <-> External Authorized Admin AIs / Groups (Federated Communication). *(Future Goal - Phase 29+)*
* Inject standardized context (incl. tools, time, health report for Admin) into dynamic agents' system prompts. *(Completed, Enhanced in P24/P25)*
* Empower agents to communicate and collaborate autonomously (within Layer 2). *(Completed)*
* Implement **session persistence** (filesystem), including project task data (`tasklib`). *(Completed, Enhanced in P23)*
* Utilize `config.yaml` primarily for bootstrapping the `Admin AI` and `Project Manager` agents. *(Completed, Updated in P23)*
* **Dynamically discover reachable providers** and **available models**. *(Completed)*
* **Filter discovered models** based on configuration (`MODEL_TIER` env var). *(Completed)*
* **Automatically select the Admin AI's provider/model at startup**. *(Completed)*
* Implement provider availability checks and **automatic retries** for transient errors. *(Completed)*
* **Implement automatic model/provider failover** for agents experiencing persistent errors during generation, following preference tiers (Local -> Free -> Paid). *(Completed)*
* **Implement basic performance metric tracking** (success rate, latency) per model, persisting data. *(Completed)*
* Implement a **Human User Interface** reflecting system state and communication layers, including **project approval workflow**. *(Completed - Refactored in P22, Approval in P24)*
* Utilize **Native JSON schemas** for tool execution (default) with **XML-based tool calling fallback** for legacy configurations. *(Completed, Upgraded in Phase I)*
* Allow tool use in sandboxed or **shared workspaces** with **authorization checks** based on agent type. *(Completed, Auth added P25)*
* Implement **automatic project/session context setting** (DB and filesystem). *(Completed)*
* Implement **automatic model selection** for dynamic agents if not specified. *(Refined in P26b)*
* Implement **robust agent ID/persona handling** for `send_message` (Layer 2). *(Completed)*
* Implement **structured planning phase** for Admin AI, followed by **framework-driven delegation to Project Manager** (requires user approval). *(Completed, Updated in P24)*
* Enhance `FileSystemTool` with **find/replace, mkdir, delete**. *(Completed)*
* Enhance `GitHubTool` with **recursive listing**. *(Completed)*
* Enhance `ManageTeamTool` with **agent detail retrieval**. *(Completed)*
* Make `WebSearchTool` more robust with **API fallback** and **HTML page scraping**. *(Completed)*
* Implement `AssetSearchTool` for direct access to open-source assets. *(Completed)*
* Implement `SystemHelpTool` for Admin AI **time awareness, log searching**. *(Completed)*
* Implement `ProjectManagementTool` using `tasklib` for task tracking (assigns via tags/UDA CLI workaround). *(Completed in P23, Refined in P24/P25)*
* Implement `KnowledgeBaseTool` for saving/searching distilled knowledge and agent thoughts. *(Completed in P21, Thoughts added P25)*
* Implement `ToolInformationTool` for retrieving detailed tool usage. *(Completed in P25)*
* Inject **current time context** and **system health report** into Admin AI LLM calls. *(Completed)*
* Implement **Memory Foundation** using a database (SQLite) for interaction logging and knowledge/thought storage. *(Completed in P21, Enhanced P25)*
* Refactor UI for Communication Layers and refine Admin AI memory usage prompts. *(Completed in P22)*
* Fix UI message interleaving issue during concurrent streaming. *(Completed in P22)*
* Increase internal comms message history limit. *(Completed in P22)*
* Implement Local API Round-Robin for model selection and address various stability/logic issues. *(Completed in P26b)*
* **Implement Advanced Agent Health Monitoring System** with comprehensive loop detection, recovery, and XML validation capabilities. *(Completed in P27)*
* **(Future Goals)** **Advanced Memory & Learning** (P28), **Proactive Behavior** (Scheduling - P29), **Federated Communication** (Layer 3 - P30+), Enhance Admin AI planning (few-shot examples), implement new Admin AI tools, resource management, advanced collaboration patterns, DB integration, **Full transition to on-demand tool help** (removing static descriptions from prompts - P31+).

## 2. Scope

**In Scope (Completed up to Phase 27 & Stabilization Phase VI):**

* **Core Backend & Agent Core:** Base functionality, stateful agents (Admin, PM, Worker types).
* **Admin AI Agent:** Core logic, state machine (`conversation`, `planning`), time/health context, KB search prompt, **framework-driven delegation to PM workflow**.
* **Project Manager Agent:** Definition, automatic creation per session, prompt for active management, **requires user approval to start**.
* **Agent Manager & Handlers:** Orchestration, cycle management, interaction handling, failover, DB logging integration, **PM agent auto-creation**, **framework-driven initial task creation via ToolExecutor**, **Local API Round-Robin Index Management**.
* **Advanced Agent Health Monitoring (P27):** Comprehensive Constitutional Guardian system with intelligent agent behavior monitoring, loop detection, and recovery capabilities.
* **Cycle Components Architecture (P27):** Modular system including AgentHealthMonitor, XMLValidator, ContextSummarizer, NextStepScheduler, PromptAssembler, and OutcomeDeterminer.
* **Workflow Manager (`AgentWorkflowManager`):** Manages agent states and state-specific prompt selection.
* **State & Session Management:** Team state (runtime), Save/Load (filesystem), **Tasklib data persistence**.
* **Model Registry (`ModelRegistry`):** Provider/model discovery, filtering.
* **Automatic Model Selection:** Admin AI startup, dynamic agents, **API-first Round-Robin for local providers**.
* **Performance Tracking (`ModelPerformanceTracker`):** Tracks metrics, saves to JSON.
* **Automatic Agent Failover:** Handles provider/model switching.
* **Dynamic Agent/Team Management:** In-memory CRUD via Admin AI tool calls.
* **Enhanced Tooling Architecture:** Tools natively generate strict JSON schemas via Pydantic auto-translation (`get_json_schema()`), enabling dual-compatibility (Native JSON schemas + XML Fallbacks).
  * `FileSystemTool`: Read/Write/List/FindReplace/Mkdir/Delete.
  * `GitHubTool`: List Repos/Files (Recursive), Read File.
  * `ManageTeamTool`: Agent/Team CRUD, Assign, List, Get Details.
  * `WebSearchTool`: SearXNG API w/ DDG Scraping Fallback, HTML Content/Link Extraction.
  * `AssetSearchTool`: Download sounds, 3D models, icons, textures, and images from 7 sources.
  * `SendMessageTool`: Local agent communication (Layer 2).
  * `SystemHelpTool`: Get Time, Search Logs, Get Tool Info.
  * `KnowledgeBaseTool`: Save/Search knowledge (DB).
  * `ProjectManagementTool`: Add, list, modify, complete tasks using `tasklib` (assigns via CLI tags/UDA).
  * `ToolInformationTool`: Get detailed tool usage.
* **Tool Executor (`ToolExecutor`):** Dynamic tool discovery, schema generation, execution with **authorization checks**, and **contextual error help injection** (auto-includes relevant action documentation in error messages).
* **Modular Tool Help System:** Segmented `get_detailed_usage(sub_action=...)` in `FileSystemTool`, `ProjectManagementTool`, and `ManageTeamTool`. Agents receive concise summaries by default and can request action-specific documentation.
* **Configuration:** `config.yaml`, `.env`, `prompts.json`, `governance.yaml`.
* **Session Persistence:** Save/Load state (filesystem).
* **Human UI:** Dynamic updates, Session management, **Separated Chat and Internal Comms views (UI Refactor P22)**, Config View, Fixed message interleaving (P22), Increased internal history limit (P22), **Project approval workflow**.
* **WebSocket Communication:** Real-time updates.
* **Sandboxing & Shared Workspace:** Implemented.
* **LLM Integration:** OpenRouter, Ollama, OpenAI providers with retries/failover.
* **Helper Files & Logging:** Maintained.
* **Ollama Proxy Integration:** Optional, managed proxy.
* **Database Integration (Phase 21):** SQLite backend, SQLAlchemy models, interaction/agent logging, knowledge save/search tools.
* **Communication Layers:** Layer 1 (User<->Admin) & Layer 2 (Admin<->Local Agents) logic implemented.
* **Agent Thoughts:** Capture via `<think>` tag and save to KB.
* **Constitutional Guardian (CG) Agent:** Backend infrastructure for agent output review with enhanced health monitoring.
* **PM Workflow & UI Interaction Refinements:** Reliability fixes for PM startup and CG concern handling.

**Out of Scope (Deferred to Future Phases):**

* **Phase 28: Advanced Memory & Learning.** (Feedback Loop, Learned Principles, Context Optimization).
* **Phase 29: Proactive Behavior.** (Scheduling, Goal Management, Autonomous Planning).
* **Phase 30+: Federated Communication (Layer 3).** (External Admin AI interaction - protocol, security, discovery).
* **Phase 31+:** New Admin AI Tools, LiteLLM Provider, Advanced Collaboration, Resource Limiting, Advanced DB/Vector Store, GeUI, etc.
* Global Governance Principle Injection (Removed, replaced by CG review).
* `TEAMS_CONFIG` and `allowed_sub_agent_models` (Removed from `ConfigManager`).

## 💻 Technology Stack

* **Backend:** Python 3.9+, FastAPI, Uvicorn
* **Asynchronous Operations:** `asyncio`
* **WebSockets:** `websockets` library integrated with FastAPI
* **Database:** `SQLAlchemy` (Core, Asyncio), `aiosqlite` (for SQLite driver)
* **Task Management:** `tasklib` (Python Taskwarrior library)
* **LLM Interaction:** `openai` library, `aiohttp`
* **Frontend:** HTML5, CSS3, Vanilla JavaScript
* **Configuration:** YAML (`PyYAML`), `.env` (`python-dotenv`), JSON (`prompts.json`)
* **Tooling APIs:** `tavily-python`
* **Parsing:** `BeautifulSoup4` (HTML), `re`, `html` (XML)
* **Model Discovery & Management:** Custom `ModelRegistry` class
* **Performance Tracking:** Custom `ModelPerformanceTracker` class (JSON)
* **Persistence:** JSON (session state - filesystem), SQLite (interactions, knowledge, thoughts), Taskwarrior files (project tasks via `tasklib`)
* **Optional Proxy:** Node.js, Express, node-fetch
* **Data Handling/Validation:** Pydantic (via FastAPI)
* **Local Auto Discovery** nmap
* **Logging:** Standard library `logging`

## 4. Development Phases & Milestones

**Phase 1-26b (Completed)**

* [X] Core Functionality, Dynamic Agent/Team Mgmt, Refactoring, Provider/Model Discovery & Selection, Failover, Key Management, Prompt Centralization, Ollama Proxy, XML Tooling, Auto-Selection (Dyn), Robust Agent ID Handling, Structured Planning, Context Optimization & FS Tools, GitHub Recursive List, ManageTeam Details, WebSearch API Fallback, SystemHelp Tool, Admin Time Context, **Memory Foundation (DB & KB Tool)**, **UI Layer Refactor & Workflow Refinements**, **Project Manager Agent & Tasklib Integration**, **Admin AI State Machine & Framework-Driven Project Init**, **Agent Logic, Taskwarrior Refinement & Governance Layer Foundation**, **Constitutional Guardian - Backend Implementation**, **PM Workflow & UI Interaction Refinements**, **Local API Round-Robin and Stability Fixes**.

**Phase 27: Advanced Agent Health Monitoring System (Completed)**

* **Goal:** Implement comprehensive agent health monitoring, loop detection, and recovery capabilities to enhance the Constitutional Guardian system.
* [X] **Agent Health Monitor Implementation:** Comprehensive agent behavior tracking system that monitors patterns, detects problematic loops (empty responses, minimal responses, stuck states), and implements intelligent recovery strategies.
* [X] **XML Validator Component:** Advanced XML validation and recovery system that automatically detects malformed XML tool calls and attempts intelligent repair using multiple strategies (markdown fence removal, bracket correction, content extraction).
* [X] **Context Summarizer Implementation:** Intelligent conversation context management system that optimizes context for smaller models by automatically summarizing lengthy conversations while preserving critical information and recent interactions.
* [X] **Next Step Scheduler Enhancement:** Smart agent reactivation and workflow continuation logic that enables multi-step workflows, handles both successful and failed tool executions, and prevents infinite loops through coordinated empty response detection.
* [X] **Cycle Components Architecture:** Modular, extensible system for agent cycle management including PromptAssembler for dynamic prompt construction and OutcomeDeterminer for cycle outcome analysis.
* [X] **Enhanced Loop Detection:** Multi-layered protection system against infinite loops, empty responses, and stuck patterns with coordinated detection between CycleHandler, NextStepScheduler, and AgentHealthMonitor.
* [X] **Workflow Continuation Support:** Advanced support for multi-step agent workflows that allows agents to continue working through tool execution results, process outputs, and maintain work state until natural completion.
* [X] **Constitutional Guardian Integration:** Enhanced CG system with comprehensive health monitoring integration, preventing false positive interventions while maintaining robust protection against genuine problematic patterns.
* [X] **Recovery Strategy Implementation:** Intelligent recovery mechanisms including context clearing, status resets, guidance injection, workflow reminders, and tool availability updates based on specific problem analysis.
* [X] **Performance Optimization:** Context optimization features including automatic summarization for resource-constrained environments and intelligent token management for improved performance with smaller models.

**Incremental Improvements (v2.41 - v2.42, Completed)**

* [X] **Modular Tool Help System (v2.42):** Refactored `get_detailed_usage()` across `FileSystemTool`, `ProjectManagementTool`, and `ManageTeamTool` to support `sub_action` parameter. Agents receive concise action summaries by default and can request detailed, action-specific documentation on demand.
* [X] **Contextual Error Help Injection:** `ToolExecutor` now automatically fetches action-specific help when a tool execution fails and includes it in the error message via `ToolErrorHandler`, enabling agents to self-correct with targeted documentation.
* [X] **Enhanced `ToolErrorHandler`:** Added `action_help` parameter to `generate_enhanced_error_response()` and `format_error_for_agent()` for richer error context.
* [X] **New FileSystemTool Actions:** Added `append`, `insert_lines`, and `replace_lines` actions for granular file manipulation.
* [X] **Type Safety Improvements:** Resolved all Pyright type errors across `executor.py`, `file_system.py`, `manage_team.py`, and `project_management.py`.
* [X] **Granular Task Progress & System Watchdog:** Replaced rigid Taskwarrior statuses with a custom `task_progress` tracking methodology (`in_progress`, `stuck`, `failed`, `waiting`) for enriched LLM visibility, and promoted the isolated PM monitor into a Universal Framework Watchdog.
* [X] **Admin AI Orchestration Upgrade:** Transitioned the Admin AI from a passive message relay to the active "Ultimate Orchestrator" capable of dynamically dropping into an investigatory `work` state to run system tools without interrupting active agents.
* [X] **Knowledge Base Migration (v2.44):** Deprecated `whiteboard.md` inter-agent communication in favor of the `knowledge_base` tool. Updated PM and Worker system prompts in `prompts.yaml` and `settings.py`. Extended `KnowledgeBaseTool` with segmented `get_detailed_usage(sub_action=...)` help and action aliases. Replaced dynamic prompt injection variables in `workflow_manager.py` (`whiteboard_read_example` → `kb_search_example`). Removed auto-generation of `whiteboard.md` from `manager.py`.

**Framework Stabilization Updates (v2.45, Completed)**

* [X] **Background Process Port Locking:** Updated `command_executor.py` to use `os.setsid` and `os.killpg` to cleanly kill child processes and free ports.
* [X] **XML Tooling Fallbacks & Missing Parameters:** Enhanced `github_tool.py` and `manage_team.py` to provide actionable XML examples when required parameters like `action` or `role` are missing, instead of generic errors.
* [X] **Relaxed Code Editor Strictness:** Implemented line-by-line `.strip()` fuzzy whitespace matching in `code_editor.py` Tier 2 fallback to prevent LLM tokenization spacing issues from causing edit failures.
* [X] **Loop Mitigation & Context Stuttering:** Lowered the `is_stuck_in_loop` threshold in `next_step_scheduler.py` from 4 to 2. Added context truncation logic that removes the last 4 messages from PM history during loop intervention to definitively break autoregressive LLM memory loops.

**Framework Stability Hardening (v2.46, Completed)**

* [X] **Critical Fix — Worker Task Loss During Decompose→Work Transition:** Fixed a critical bug in `src/agents/workflow_manager.py` where workers lost their assigned task when skipping decomposition. The `tw.tasks.filter(depends=main_task)` check was matching *unrelated kick-off tasks* that depended on the parent, not worker-created sub-tasks. Added an assignee filter (`st.get('assignee') == agent.agent_id`) so only genuinely worker-owned sub-tasks count as evidence of decomposition. Workers who skip decomposition now retain their original task and receive a `[Framework Note]` explaining they are working directly on it.
* [X] **Prompt Standardization — Native JSON Tool Calling:** Scrubbed `prompts.yaml` of all embedded XML tool-call tag examples (e.g. `<send_message>`, `<manage_team>`, `<project_management>`). Tool references are now backtick-quoted names, allowing the `WorkflowManager` to dynamically inject the correct JSON or XML format at runtime. Eliminates agent XML output when running in native JSON mode.
* [X] **FileSystemTool Error Recovery Enhancements:** `_read_file` now auto-appends a `list_directory` result to any `FileNotFoundError`, giving agents instant filesystem context and eliminating 3+ retry loops on missing paths. `_write_file` overwrite errors now include native-JSON `code_editor` examples (not XML) so agents self-correct cleanly in JSON tool-calling mode.
* [X] **Unit Test Suite — 76/76 Passing:** Resolved `test_failover_handler.py` failures caused by missing `agent_type` attribute on `MagicMock` instances and incorrect positional argument count for `_select_alternate_models`. Fixed `test_settings.py` overly strict `assert_called_once()` assertion. Full suite now green across all 11 test modules.

**Log Audit & Stability Hardening (v2.47, Completed)**

* [X] **Critical Fix — Tool Authorization Alignment Across Three Enforcement Points:** Identified and synchronized state-based tool whitelists across all three enforcement layers: `executor.py:get_available_tools_list_str()` (prompt visibility), `executor.py:execute_tool()` (runtime execution), and `core.py:process_message()` (native JSON schema injection). Previously, `core.py` restricted `WORKER_STATE_DECOMPOSE` to only `project_management` and `WORKER_STATE_REPORT` to only `send_message`, blocking workers from using essential tools like `file_system`, `codebase_search`, and `mark_message_read` even after executor whitelists were expanded. Added `WORKER_STATE_WAIT` filtering to `core.py` (previously unhandled).
* [X] **PM Build Team Tasks — Expanded Tool Access:** Added `tool_information`, `mark_message_read`, and `send_message` to the PM `pm_build_team_tasks` whitelist across all three enforcement points, enabling PMs to inspect agent/model schemas during team initialization.
* [X] **Admin AI Prompt Routing Fix:** Corrected `admin_ai_delegated_prompt` in `prompts.yaml` where the `{pm_agent_id}` placeholder was never populated at runtime, causing Admin AI to send messages to the literal string `{pm_agent_id}`. Replaced with dynamic Address Book lookup instruction.
* [X] **Fuzzy Filename Suggestions for File-Not-Found Loops:** Added `difflib.get_close_matches()` to `file_system.py:_read_file()` — after 2+ consecutive failed reads of the same filename, the error now suggests the closest matching filenames from the parent directory. Directly targets the W1 `Game.js` stall pattern (7 stall interventions, 251 occurrences in test run).
* [X] **Worker Prompt — Code Editor Emphasis:** Rewrote `worker_work_prompt` in `prompts.yaml` to lead with `code_editor` as the primary tool for existing file modification, with `file_system write` explicitly limited to new files only. Previously, the instruction mentioned `file_system write` first, causing 341 overwrite-block errors per test run.
* [X] **Overwrite Error — Removed Delete+Write Escape Hatch:** Tightened the `file_system.py` write-blocked error message to remove the suggestion to use `delete` then `write` as a workaround. Workers are now exclusively directed to `code_editor`.
* [X] **Unit Test Suite — 76/76 Passing:** All changes verified with full test suite, no regressions.

**Log Audit & Optimization (v2.48, Completed)**

* [X] **Force Overwrite for Full File Replacement:** Added `force_overwrite` boolean parameter to the `file_system` tool's `write` action. Workers can now explicitly replace entire existing files by setting `force_overwrite: true`, eliminating the 128 overwrite-block errors concentrated on template files (`index.html`, `ui_components.js`). Default behavior (block overwrites) preserved for safety.
* [X] **Worker Report/Wait — Project Management Access:** Added `project_management` to the `worker_report` and `worker_wait` state whitelists across all three enforcement points (`executor.py` visibility + execution, `core.py` native schema injection). Workers can now verify task status before sending reports, eliminating 4 tool-block errors.
* [X] **Smart Loop Detection — Progress-Aware:** Rewrote `_detect_tool_execution_loops()` in `next_step_scheduler.py` to distinguish genuine multi-file work from stalls. New algorithm: (1) Only flags truly identical (name+args) calls repeated 3+ times, (2) Detects A-B-A-B alternation, (3) Explicitly clears agents with 3+ unique tool signatures as "productive". Also raised the `_duplicate_tool_call_count` threshold from 2 to 4 for workers in `worker_work`/`worker_test` states, since multi-file edits naturally involve re-reading files.
* [X] **Fuzzy Filename Match — Second Handler:** Added `difflib.get_close_matches()` to the second `FileNotFoundError` handler in `_read_file()` (the `read_text` exception path), which was missed in v2.47.
* [X] **Worker Prompt — Force Overwrite Guidance:** Updated `worker_work_prompt` in `prompts.yaml` with a third instruction: "If you genuinely need to rewrite an entire existing file from scratch, use `file_system` with `force_overwrite: true`."
* [X] **Unit Test Suite — 76/76 Passing:** All changes verified with full test suite, no regressions.

**System Stabilization (v2.49, Completed)**

* [X] **JSON Tool Brace Escaping Fix:** Resolved framework-level `KeyError` crashes caused by unescaped literal JSON braces inside f-string tool documentation blocks. Standardized double-brace (`{{ }}`) escaping across all `get_detailed_usage` schemas (`manage_team.py`, `project_management.py`) to ensure flawless prompt assembly.

**Review & Small-Model Reliability Rounds (v2.51, October 2026, Completed)**

* [X] **Review Round 1 (security):** one sandboxed shell runner and a deterministic policy gate for command execution; dependency caps (`httpx`, `SQLAlchemy[asyncio]`); Starlette 1.x template call.
* [X] **Rounds 1c–2c (task store, tools, prompts):** self-healing Taskwarrior store and file system, sanitised tags/assignees, imperfect task UUIDs resolved, tool calls accepted in the shapes small models send (aliases, keyed actions, mixed JSON/Python chunks, bare-word JSON), Admin plan from Markdown without the JSON title block, tasks wait for unfinished dependencies, non-blocking Python code notes (missing imports, stubs, empty tests), edits can never empty a file, no 'finished' task with hollow files, a Guardian concern can always be resolved.
* [X] **Rounds 2d–2l (driven by `qwen3.5:4b` / `qwen3.5:9b` runs, see Phase Z below):** started tasks resume in `worker_work`; cut-off replies get a larger budget instead of "empty response"; replies that only think are retried with thinking off; idle PMs are woken for unassigned work; per-state tool allowlists enforced in the executor (PMs no longer edit workers' files); broken kick-off plans keep their valid parts; explicit `OLLAMA_API_URLS` replace localhost; workers cannot park on their own open task.
* [X] **Round 2m (tests):** all stale tests repaired, none skipped; `pytest tests` needs no `--ignore`; 7 never-run async tests run; real defects found and fixed (localhost Ollama treated as remote in failover/selection, one malformed governance principle broke every prompt, SyntaxWarnings from agents' code on stderr).
* [X] **Rounds 2n–3t (driven by `qwen3.5:4b` / `qwen3.5:9b` runs on local and remote Ollama, see Phase Z below):** real context window for summaries, history compaction before summarizing, messages delivered to busy agents; JavaScript/JSON/shell syntax checks; lost and cut-off replies retried; native tool calls for OpenRouter; project updates for a running project; one task per worker, tasks wait for their dependencies, workers do not change other workers' files and change none while their tasks wait; a passing full test run required to finish test tasks; failed test runs diagnosed (tests that pass alone, the same tests failing again and again, calls that do not match the code, state the tests share, a Python import of JavaScript); the framework conftest loads each file once; Python tests of JavaScript code become JavaScript tests and Python copies of JavaScript are refused; the Admin AI leaves a PM's project to the PM; `.env` keys set twice are reported.
* [X] **Unit Test Suite — 1663/1663 passing, 0 warnings** (`python -m pytest -q -W error tests`, Python 3.13 and 3.14).

**Future Goals:**

* **Next (small-model reliability):** tests that contradict the code they test (and code bent to fit such tests) - let the PM decide with a framework summary of the disagreements instead of the worker changing both; smaller edits instead of repeated whole-file rewrites by 4B models; an evaluation harness of fixed scenarios to measure each guard rail (see `helperfiles/REVIEW_REPORT.md` §9).

* **Phase 28: Advanced Memory & Learning.** (Feedback Loop, Learned Principles, Advanced Context Management, Long-term Memory Systems).
* **Phase 29: Proactive Behavior.** (Scheduling, Goal Management, Autonomous Planning, Predictive Actions).
* **Phase 30+: Federated Communication (Layer 3).** (External Admin AI interaction - protocol, security, discovery, Cross-system coordination).
* **Phase 31+:** New Admin AI Tools, LiteLLM Provider, Advanced Collaboration, Resource Limiting, Advanced DB/Vector Store, GeUI, Distributed Processing, etc.

## Recent Development Notes & Issue Resolutions

### Agent Health Monitoring System Development (Phase 27)

**Challenge:** Agents, particularly Admin AI, were experiencing infinite loops with empty responses, almost empty responses, or identical repeated responses. The existing Constitutional Guardian system needed enhancement to catch, analyze, and restart troubled agents while preventing false positive interventions.

**Solution Implemented:** Comprehensive agent health monitoring system with multiple coordinated components:

1. **AgentHealthMonitor**: Tracks agent behavior patterns using AgentHealthRecord objects, monitors consecutive empty/minimal responses, detects repetitive patterns, and implements intelligent recovery strategies with context analysis.

2. **XMLValidator**: Handles malformed XML tool calls through automatic validation and recovery using multiple repair strategies including markdown fence removal, bracket correction, and content extraction.

3. **ContextSummarizer**: Manages conversation context through intelligent summarization for optimal performance with smaller models while preserving critical information.

4. **NextStepScheduler**: Enhanced with sophisticated agent reactivation logic that supports multi-step workflows, handles both successful and failed tool executions, and coordinates with other components to prevent infinite loops.

5. **Coordinated Loop Detection**: Multi-layered system where CycleHandler detects 3 consecutive empty responses and forces completion, while NextStepScheduler stops continuation after 2 empty cycles to prevent conflicts.

**Key Technical Achievements:**

* **False Positive Prevention**: 30-second cooldown after meaningful actions prevents incorrect health interventions
* **Multi-step Workflow Support**: Agents can now execute complex workflows with proper continuation after tool calls
* **Intelligent Recovery**: Context-aware recovery strategies based on specific problem analysis
* **Performance Optimization**: Context summarization and token management for improved efficiency
* **Robust Error Handling**: Enhanced XML validation with automatic repair capabilities

### PM Agent Loop Resolution History

**Issue History (June 2025):**
PM agents experienced loops in `pm_build_team_tasks` state after successful team creation, failing to proceed to worker agent creation.

**Solutions Attempted:**

1. Modified `pm_build_team_tasks_prompt` to change Step 1 from "Create Project Team" to "Ensure Project Team Exists"
2. Corrected `{project_name_snake_case}` placeholder error that was causing WorkflowManager failures
3. Enhanced Step 1 instructions to explicitly direct agents to proceed to Step 2 after team verification
4. Implemented more explicit action directives for tool listing and worker creation

**Current Status:** Resolved through enhanced prompt engineering and workflow state management improvements integrated into the Phase 27 agent health monitoring system.

### Code Audit Findings & Fixes (March 2025)

**Audit Scope:** Full codebase analysis of 18+ core files (~7000+ lines).

#### Critical: PM Agent Breakdown Root Causes (Fixed)

The PM agent was breaking down before worker agents could start due to 3 compounding issues:

1. **Fragile directive injection (`cycle_handler.py`):** PM state directives only fired when `len(tool_calls) == 1`. If the LLM produced multiple tool calls, directives were silently skipped, leaving the PM with no guidance. **Fixed:** Changed to `len(tool_calls) >= 1`, using `tool_calls[-1]` for matching.

2. **Silent death on failed cycles (`next_step_scheduler.py`):** When PM cycles failed in `build_team_tasks` or `activate_workers` state, the scheduler set the PM to IDLE without rescheduling — the PM permanently stopped. **Fixed:** Added PM-specific rescheduling in the failed-cycle branch.

3. **Duplicate tool result appending (`cycle_handler.py`):** Tool results were appended both inline to the assistant message AND as separate tool role messages, inflating the LLM context and causing confusion. **Fixed:** Removed inline appending; tool results now flow only through `NextStepScheduler`.

#### High: Overlapping Intervention Systems (Mitigated)

Five separate loop detection/intervention systems operate simultaneously (`AgentCycleHandler`, `NextStepScheduler._should_admin_continue_work`, `ConstitutionalGuardianHealthMonitor`, `_periodic_pm_manage_check`, XML error cleanup) with no coordination. **Mitigated:** Added `_has_too_many_recent_system_messages()` helper to prevent context flooding when multiple systems inject messages simultaneously.

#### Medium Issues Fixed

| Issue | File | Fix |
|---|---|---|
| `bare except:` | `prompt_assembler.py:74` | Changed to `except (json.JSONDecodeError, TypeError, ValueError):` |
| `\\\\n` literal escapes | `cycle_handler.py`, `next_step_scheduler.py` | Replaced with actual `\n` newlines (6 locations) |
| Uninitialized attribute access | `cycle_handler.py:1531,1583` | Added `getattr()` guards for `intervention_applied_for_build_team_tasks` and `text_buffer` |
| Placeholder prompt | `prompts.json:24` | Removed `do_not_use_this_is_just_an_example` |
| Diagnostic logging bloat | `next_step_scheduler.py` | Simplified 3 verbose DIAGNOSTIC blocks removing expensive JSON serialization |

#### Known Remaining Issues (Not Yet Fixed)

* `PM_STATE_PLAN_DECOMPOSITION` defined in constants but never entered by any workflow
* `pm_work_prompt` defined in prompts.json but never used by workflow manager
* Hardcoded 9-tool list in emergency overrides (`next_step_scheduler.py:303,340`)

#### Phase E: PM create_team Loop Fix (March 2025)

**Problem:** After Phase A-D fixes, PM successfully enters `pm_build_team_tasks` but loops calling `create_team` indefinitely. The LLM (gemma3:4b) anchors to Step 1's literal XML template in the system prompt instead of following the sandwiched directive.

**Fix (3-part):**

1. **`pm_kickoff_workflow.py`**: Auto-executes `create_team` + `tool_information get_info manage_team create_agent` during kickoff, injecting results into the transition directive.
2. **`cycle_handler.py`**: Auto-executes `tool_information` after any `create_team` call (fallback).
3. **`prompts.json`**: Removed Steps 1-2 from `pm_build_team_tasks_prompt` (now framework-automated). LLM starts at `create_agent`.

**Log file split fix:** Added PID to log filename in `main.py` to prevent split when startup spans a second boundary.

#### Phase F: Ollama Model Compatibility & PM Worker Creation Fixes (March 2026)

**Problem 1 (Model Compatibility):** Models like `gemma3:4b-it-q4_K_M` lost context or `qwen3-14b-extended:latest` produced gibberish due to hardcoded local provider settings (`num_ctx: 8192` and stop token `<|eot_id|>`).
**Fix 1:** Extended `ModelRegistry` and `ModelInfo` to parse and store `family`, `template`, `num_ctx`, and `stop` tokens from Ollama's `/api/show` endpoint. Updated `OllamaProvider` to dynamically pull model-specific metadata via `ModelRegistry.get_model_info()` at runtime, removing hardcoded values and warning when raw templates (`{{ .Prompt }}`) are detected.

**Problem 2 (PM Agent Worker Creation Failure):** With a proper model configuration, the PM agent failed silently during the `activate_workers` phase because its `create_agent` tool call was missing the `<manage_team><action>create_agent</action>` envelope, instead directly outputting `<create_agent>`.
**Fix 2:** Corrected the `pm_standard_framework_instructions` template in `prompts.json` to explicitly demonstrate the required `manage_team` XML structure for agent creation.

#### Phase G: Framework Tool Enhancements & Agent Stability Fixes (March 2026)

**Problem 1 (Worker -> PM Messaging):** Strict team ID checks were blocking worker-to-PM communication, preventing workers from reporting task completion.
**Fix 1:** Modified `route_and_activate_agent_message` in `interaction_handler.py` to allow messaging if both agents belong to the same project, relaxing strict team ID rules.

**Problem 2 (Admin AI Memory Loss):** Admin AI lacked context of past sessions upon restart.
**Fix 2:** Added `get_recent_sessions_summary()` to `database_manager.py` and integrated it into the Admin AI startup process to dynamically inject recent project history into its system prompt.

**Problem 3 (Agent Naming Token Inefficiency):** Long agent names (e.g., `pm_{project_title}_{session_id}`) wasted tokens.
**Fix 3:** Implemented sequential short naming conventions (e.g., P1, PM1, W1, W2) in project creation and team management workflows.

**Problem 4 (Constitutional Guardian Over-strictness & False Empty Responses):** Agents were getting caught in a "consecutive empty responses" loop because `cycle_handler.py` was checking text output too late. Furthermore, the CG thresholds were rigidly hardcoded making the AI feel too restrictive.
**Fix 4:** Refactored the LLM iteration loop in `cycle_handler.py` to explicitly preserve textual output alongside tool calls, preventing the false empty response triggers. Introduced a `CG_STRICTNESS_LEVEL` setting (1=Permissive, 2=Moderate, 3=Strict) to dynamically adjust intervention thresholds allowing user configuration.

**Problem 5 (Doubled Greeting on Startup):** The primary UI printed two initial greetings in the same output when loading the `admin_ai`.
**Fix 5:** Traced event loops in `cycle_handler.py`. Found that the explicit `action_taken_this_cycle` flag was not being toggled when yielding a valid `final_response` type. This caused the fallback iteration branch later in the handler to pick up the response buffer again and process a duplicate message. Applied `context.action_taken_this_cycle = True` inside the `final_response` processing wrapper.

**Problem 6 (PM Agent Stalling During CG Review — 345+ Second Stall):** PM1 stalled indefinitely in `awaiting_user_review_cg` status during team-building. Root cause was three compounding issues:

1. `qwen3:14b` uses `<tool_call>{"name":"manage_team",...}</tool_call>` JSON format which the XML parser didn't recognize, causing create_agent calls to be treated as plain text.
2. This plain text was sent to the CG for review. The CG returned empty string `''`, which was classified as a concern (not `<OK/>`), blocking the PM indefinitely.
3. Tool-call-only responses shouldn't have been sent to CG review at all since they are framework operations, not user-facing content.

**Fix 6a:** Added `<tool_call>` JSON format parsing in `agent_tool_parser.py` — new `_parse_tool_call_json_blocks()` function as fallback after standard XML parsing.
**Fix 6b:** Changed CG empty verdict handling to fail-open (`<OK/>`) instead of generating error strings that trigger `awaiting_user_review_cg`.
**Fix 6c:** Added tool-call-only response detection in `cycle_handler.py` to skip CG review for framework operations.

**Problem 7 (Worker Agent Team Registration & file_system Failures):** Three interrelated issues prevented workers from functioning:

1. `file_system` tool failed with `XML ParseError` when agents wrote HTML content without closing the `<content>` tag (e.g., `<content><!DOCTYPE html>...</html></file_system>` — no `</content>`). The existing regex `<param>(.*?)</param>` never matched, leaving HTML angle brackets unescaped.
2. Workers were created with `Team: N/A` because PM1 created workers before it had a team (PM1 creates workers at startup, but only calls `create_team` later). `_handle_create_agent` only checked the creator's team, found `None`, and skipped team assignment.
3. Bootstrapped `project_manager_agent` remained in address books alongside dynamic `PM1`, causing confusion.

**Fix 7a:** Enhanced `_sanitize_xml_block` in `agent_tool_parser.py` with fallback content extraction. When `<param>...</param>` regex doesn't match, extracts content between `<param>` and the next sibling tag or tool closing tag, inserts proper closing tag, and escapes content.
**Fix 7b:** Modified `_handle_create_agent` in `interaction_handler.py` to fall back to `team_id` from params or auto-generate from project context when creator has no team. Auto-creates the team and adds both creator and new agent.
**Fix 7c:** Filtered bootstrapped PM agents from `_build_address_book` in `workflow_manager.py` when dynamic PMs (PM1, PM2, ...) exist.

**Problem 8 (Kickoff Plan XML Parse Error, Worker PM Misdirection, and Bootstrapped PM Looping):** Three issues found in the latest test run:

1. `kickoff_plan` XML failed to parse when `<role>` content contained `&` (e.g., `Integration & Testing`). The existing escaping only covered `<task>` tags, not `<role>` tags.
2. Workers identified the bootstrapped `project_manager_agent` as their PM instead of `PM1` because `_build_address_book` picked the first matching PM from the ordered dict, and the bootstrapped PM was inserted first.
3. Bootstrapped `project_manager_agent` kept cycling in `pm_startup` state with no plan description after `PM1` was created, wasting LLM calls and confusing workers who messaged it.

**Fix 8a:** Generalized the `escape_task_content` function in `workflow_manager.py` to `escape_tag_content` factory, escaping both `<task>` and `<role>` content in `kickoff_plan` XML.
**Fix 8b:** Modified worker PM resolution in `_build_address_book` to prefer dynamic PMs (PM1, PM2, ...) over bootstrapped `project_manager_agent`.
**Fix 8c:** Added auto-deactivation in `get_system_prompt`: when a bootstrapped PM has no plan and a dynamic PM exists for the same project, it transitions to `pm_idle` state instead of spinning uselessly.

#### Phase H: Agent State Isolation & PM Loop Fixes (March 2026)

**Problem 1 (`send_message` / Work Mix-up):** Workers frequently misused `send_message` alongside other tools like `file_system`, causing parser errors when trying to report progress mid-task.
**Fix 1:** Created new, strictly separated `worker_report` and `pm_report_check` states. `send_message` was removed from `work` states to force structural communication isolation and prevent multi-tool call failure modes.

**Problem 2 (Context Destruction via Preemptive Activation):** The PM assigned kick-off tasks to workers while they were deeply focused (e.g., in `worker_report`), forcefully altering their state and corrupting their thought buffers.
**Fix 2:** Implemented a new `message_inbox` in the `Agent` core. When the PM assigns a task to a busy worker, `manager.py` defers the context change by pushing it into the inbox. `workflow_manager.py` cleanly flushes and applies these context updates only when the worker naturally transitions to a safe state like `worker_wait`.

**Problem 3 (Worker Output Loops in Report State):** A bug in `cycle_handler.py` failed to set the `needs_reactivation_after_cycle` flag when parsing embedded state transitions. Additionally, `WORKER_STATE_REPORT` was missing from `next_step_scheduler.py`'s persistent states, causing the worker to stall indefinitely instead of completing its report.
**Fix 3:** Assigned `context.needs_reactivation_after_cycle = True` inside the embedded state request block, and added `WORKER_STATE_REPORT` to the `persistent_states` tuple to ensure the worker inherently continues looping until its report is finished.

**Problem 4 (PM Endless Loop During `activate_workers`):** The PM repeatedly reassigned the same task despite TaskWarrior success. This occurred because the PM used a text description inside `<modify_task>`, but the framework's internal `unassigned_tasks_summary` mandated a strict UUID match to remove it from the backlog.
**Fix 4:** Reworked `cycle_handler.py` to extract and match purely on the `task_uuid` explicitly returned by the `modify_task` tool result JSON, guaranteeing absolute synchronization between the framework's backlog and TaskWarrior.

#### Phase I: Native JSON Tool Calling Upgrade (March 2026)

**Problem 1 (XML Constraint & Hallucination):** The framework's absolute reliance on XML parsing severely limited model compatibility, specifically for advanced reasoning models (like `qwen3` and OpenAI models) which expect native JSON tool arrays and frequently hallucinated or produced malformed XML (`<tool_call>...`) despite prompt instructions.
**Fix 1:** Introduced the `NATIVE_TOOL_CALLING_ENABLED` configuration flag (defaulting to True). `BaseTool` received a permanent `get_json_schema()` method to auto-generate strict JSON schema objects directly from existing Pydantic `ToolParameter` classes. Provider layers (`ollama_provider.py`, `openai_provider.py`) were overhauled to optionally pass the native `tools` array into the completion payload and yield newly architected `native_tool_calls` events alongside the traditional text streams.

**Problem 2 (XML Prompt Collision):** Hardcoded XML tool examples injected via `prompts.json` collided with the new JSON mechanics, forcing native-JSON-capable models to forcibly print XML blocks out of pure instruction adherence, resulting in fatal framework `XML ParseError` loops.
**Fix 2:** Refactored `src/agents/workflow_manager.py` and `prompts.json` to employ a dynamic parameter injection system (`{tool_examples}`). When native tools are enabled, the XML instructions are silently dropped from the context window assembly and replaced naturally by JSON fallback guidance, providing seamless context synchronization without relying on unreliable regex string replacement.

#### Phase J: Worker Task Decomposition & Inactivity Fixes (March 2026)

**Problem 1 (Worker Decompose Loop):** The PM eagerly assigned multiple tasks sequentially to workers before they could complete their mandatory task decomposition. Because `WORKER_STATE_DECOMPOSE` was missing from the "busy states" check, the PM forcibly wiped the short-term memory of workers mid-decomposition, causing an endless loop where workers never reached the work state.
**Fix 1:** Added `WORKER_STATE_DECOMPOSE` to `manager.py`. The PM now correctly queues tasks in the worker's `message_inbox` while the worker breaks down its initial kick-off task.

**Problem 2 (Empty LLM Generations in Work State):** Workers successfully transitioned to `worker_work` but outputted 0 tokens. This was caused by two edge cases: 1) Initializing a brand-new worker failed to inject the system directive if history was empty. 2) Using `<request_state>` updated internal state but failed to inject a `<user>` state transition confirmation message, leaving the context window ending with an `assistant` tag.
**Fix 2:** Fixed the history indentation bug in `manager.py` and implemented dynamic `[System State Change]` user message injection in `cycle_handler.py` to prompt the LLM to resume activity within its newly generated system context.

---

#### Phase K: PM Startup Strategy & Task Dependency Enhancements (March 2026)

**Problem 1 (Premature Task Assignment):** The PM's kick-off plan included testing and documentation tasks that couldn't be started until development was complete, leading to idle workers and wasted cycles.
**Fix 1:** Updated `pm_startup_prompt` in `prompts.yaml` to restrict kick-off tasks to three categories only: research (web/document/memory search), project setup (folder structure, requirements, environment), and foundational development (well-commented, debug-logged code). Testing and documentation are explicitly excluded from the initial plan and deferred to later project phases.

**Problem 2 (No Dependencies Between Kick-off Tasks):** Tasks created during the kickoff phase had no dependency relationships, allowing the PM to assign dependent tasks (e.g., coding before research) simultaneously.
**Fix 2:** Extended the `<task>` XML schema in `pm_startup_prompt` with `id` and `depends_on` attributes. Updated `pm_kickoff_workflow.py` to parse these attributes and pass them as `task_id` (alias) and `depends` to the `project_management` tool, leveraging the existing alias resolution system to create real TaskWarrior dependencies at task creation time.

**Problem 3 (Invalid `update_task_status` Action):** LLMs frequently hallucinated the action `update_task_status` when trying to modify task status via the `project_management` tool, causing `[TOOL_EXEC_FAILED]` errors.
**Fix 3:** Added `"update_task_status"` and `"update_status"` to the `action_suggestions` dictionary in `project_management.py`, auto-correcting them to `"modify_task"`.

**Problem 4 (file_system List Retries on Non-Existent Directories):** When a worker called `file_system` with `action=list` on a subdirectory that didn't exist yet (e.g., `frontend`), the tool returned an error status. The executor's retry logic then retried the same call 3 times before finally failing, wasting time and log space.
**Fix 4:** Changed `_list_directory` in `file_system.py` to return a `status: success` response with `items: []` and a helpful message listing the workspace root contents when the requested subdirectory doesn't exist. This guides the agent to create the directory with `mkdir` instead of triggering retries.

**Problem 5 (PM Assigns All Tasks Ignoring Dependencies):** Despite the `pm_activate_workers_prompt` instructing the PM to only assign actionable tasks, the framework's own system message in `cycle_handler.py` overrode this by saying "Your mandatory next action is to assign the next task" — forcing the PM to assign ALL 6 tasks including those with unmet dependencies.
**Fix 5:** Enhanced `cycle_handler.py` to track `depends` in `unassigned_tasks_summary` and check task dependencies before generating system directives. When all remaining tasks have unmet dependencies, the framework now instructs the PM to report completion and transition to manage state instead of continuing to assign blocked tasks.
**Problem 6 (Think-Tag Prefix Blocks Kickoff Plan Parsing):** When the PM (especially qwen3.5 models) outputs `<think>...</think>` tags before the `<kickoff_plan>` XML in startup state, the `workflow_manager.py` rejects the output as having a "problematic prefix". The existing `<think>` block allowance only covered the old `task_list` trigger tag, not the newer `kickoff_plan` trigger. This caused infinite retry loops where the PM keeps producing valid plans that the framework keeps rejecting.
**Fix 6:** Extended the `<think>` block prefix allowance condition in `workflow_manager.py` (line 436) from `trigger_tag == "task_list"` to `trigger_tag in ("task_list", "kickoff_plan")`, allowing both kickoff trigger formats to accept `<think>` prefixes.

**Problem 7 (Comma-Separated Dependencies Silently Dropped):** When the LLM sent `depends: "task_1,task_2,task_3"` (multiple alias IDs as a comma-separated string), `project_management.py` treated the entire string as a single value, failed UUID/ID validation, and silently dropped all dependencies with a warning log.
**Fix 7:** Refactored the dependency parsing block in `project_management.py` to split comma-separated `depends` values into individual items, resolve each through the alias system independently, and add all found dependencies as a set. Single-value inputs continue to work unchanged.

**Problem 8 (Worker Self-Activation Directive Flooding):** When a worker created sub-tasks assigned to itself (via `add_task` with `assignee_agent_id` matching its own ID), `interaction_handler.py` called `activate_worker_with_task_details()` for each sub-task. Since the worker was already busy in `worker_decompose`, all activations were deferred — queuing 5+ `[Framework Directive]: You have been assigned a new task` messages into the worker's inbox. When the worker transitioned to `worker_work`, all directives were injected at once, confusing the model about which task to work on.
**Fix 8:** Added a self-activation guard in `interaction_handler.py` that checks if `assignee_id == agent.agent_id`. When a worker assigns a task to itself (self-decomposition), activation is skipped entirely. Cross-agent activation (PM assigning to a worker) is unaffected.

**Problem 9 (Infinite "Already In State" Reactivation Loop):** When a worker requested a state it was already in (e.g., `worker_work` while already in `worker_work`), `cycle_handler.py` set `needs_reactivation_after_cycle = True` for all non-idle states. This appended a `[System State Change]` message and re-ran the cycle, but the LLM produced the same `<request_state>` output, creating an infinite loop consuming resources without progress.
**Fix 9:** Changed the same-state handling in `cycle_handler.py` to always set `needs_reactivation_after_cycle = False` regardless of state type. If an agent requests a state it's already in, it's treated as a no-op. The agent health monitor can intervene if the pattern indicates a stuck agent.

---

#### Phase L: Worker Ecosystem Stability (March 2026)

**Problem 1 (Unassigned Sub-Tasks Created by Workers):** When workers (like W1) decomposed their assigned tasks into sub-tasks using the `project_management.py` tool (`add_task`), they often failed to provide the `assignee_agent_id` parameter. This caused the tasks to remain unassigned, confusing the worker when it transitioned to work state.
**Fix 1:** Added auto-assignment logic in `project_management.py` so that if the calling agent is a worker and no `assignee_agent_id` is explicitly passed in the tool arguments, the generated task is automatically assigned to the caller.

**Problem 2 (Worker Cross-Cycle Duplicate Tool Loop):** Workers exhibiting confusion (e.g. looking for work but finding none) would repeatedly execute the `file_system` read action on the same file infinitely. While the cross-cycle duplicate tool call mechanism intercepted these duplicate calls, it was artificially restricted to only PM agents, allowing the workers to loop forever undetected.
**Fix 2:** Expanded the duplicate tool call detection scope (`_detect_cross_cycle_duplicate_tool_call`) in `cycle_handler.py` to include `AGENT_TYPE_WORKER`. Additionally, implemented a new escalation block specifically for workers: when `_duplicate_tool_call_count >= 3`, the framework injects a strong `[Framework System Message - AUTO-ADVANCE]` forcing the worker to stop repeating the exact identical tool call and to transition to a new tool or the `worker_report` state.

**Problem 3 (Project Filter Hallucination):** The LLM occasionally made typos when providing the `project_filter` argument to `list_tasks` (e.g., spelling "Snake_Game" as "Sake_Game"). Because `project_management.py` trusted the LLM-provided string to filter the list query, it incorrectly returned `0 task(s)` to the PM.
**Fix 3:** Implemented a "Project Filter Guard" in `project_management.py`. Whenever the tool is executed, it now forces `kwargs["project_filter"]` to exactly match the authenticated `project_name` provided by the framework context. This protects the native task database queries from any LLM spelling mistakes or hallucinations.

---

#### Phase M: Constitutional Guardian & Health Monitor Stabilization (March 2026)

**Problem 1 (CG Empty Verdict — Widespread):** The Constitutional Guardian returned empty verdicts on nearly every call, causing it to fail open and bypass governance checks entirely. Models using `<think>` blocks exhausted the hardcoded `max_tokens_for_verdict = 250` on internal reasoning before outputting any verdict content.
**Fix 1:** Replaced the hardcoded 250-token limit with a configurable `CG_MAX_TOKENS` setting (default `4000`) in `settings.py`, accessed via `getattr(settings, 'CG_MAX_TOKENS', 4000)` in `cycle_handler.py`.

**Problem 2 (PM Task Listing Token Overhead):** `list_tasks` returned all tasks including completed/deleted ones when no `status_filter` was specified, bloating agent context with irrelevant information and wasting tokens.
**Fix 2:** Modified `list_tasks` in `project_management.py` to default to `.pending()` when no `status_filter` is provided, automatically excluding completed and deleted tasks from output.

**Problem 3 (False-Positive Stuck-State CG Interventions):** Workers (W1, W2, W3) in `worker_work` and PM1 in `pm_manage` were falsely flagged as "stuck" by the `AgentHealthMonitor` despite actively executing tools (web searches, file writes, task management). W1/W3 accumulated 17 cycles, W2 hit 12, and PM1 reached 22+, all triggering repeated CG "STATE PROGRESSION REQUIRED" interventions that polluted agent history.
**Root Cause:** `cycle_count_in_current_state` in `AgentHealthRecord.record_response()` only reset on state changes, not when the agent took meaningful action (successful tool calls). Agents legitimately staying in their working state hit the `stuck_state_threshold` (default: 6) while doing productive work.
**Fix 3:** Added an `elif has_action` branch in `record_response()` that resets `cycle_count_in_current_state = 1` when the agent successfully executes tools. Truly stuck agents (no tool calls, no output) are still caught.

**Files:** `src/agents/cycle_handler.py`, `src/config/settings.py`, `src/tools/project_management.py`, `src/agents/cycle_components/agent_health_monitor.py`

---

#### Phase N: Failover & Context Optimization (March 2026)

**Problem 1 (Failover Cascade Death — No Tool Support Check):** When worker W1 failed on `ollama-local-192-168-0-22` (500 error), the failover handler switched to `ollama-local-192-168-0-24` with the same model. That host's `qwen3.5:9b-q4_K_M` returned 400: "does not support tools". Failover then tried `qwen3-coder:30b` on .22 — also lacking tool support. W1 produced 4 consecutive empty responses and was CG-BLOCKED. The failover handler validated provider health and model *availability* but not tool *capability*.
**Fix 1:** Added a module-level `_models_without_tool_support` runtime blacklist in `failover_handler.py`. When a "does not support tools" error is detected, the `(provider, model)` pair is permanently blacklisted for the process lifetime. Both Pass 1 (preferred model on alternate APIs) and Pass 2 (alternative model candidates) check the blacklist before attempting any switch.

**Problem 2 (Duplicate Cached Result Context Bloat):** Over 910 cross-cycle duplicate tool detections, the framework returned the full cached result each time as a tool response in agent history. Since these results could be thousands of characters, this added significant token consumption for information the agent had already seen.
**Fix 2:** Truncated cached duplicate results to 200 characters max in `cycle_handler.py`, appending a `[TRUNCATED - duplicate call, full result already returned previously]` suffix. Full results are still logged to DB.

**Problem 3 (`mark_completed` Action Hallucination):** Worker W1 used `mark_completed` instead of the correct `complete_task` action. The existing alias map covered `mark_complete` (without trailing 'd') but not `mark_completed`.
**Fix 3:** Added `mark_completed`, `complete`, and `task_complete` to the `action_suggestions` alias map in `project_management.py`.

**Problem 4 (Append Missing Filename):** Workers called `file_system` with `action=append` without the `filename` parameter. Already handled by existing validation at line 348. No code change needed.

**Files:** `src/agents/failover_handler.py`, `src/agents/cycle_handler.py`, `src/tools/project_management.py`

---

#### Phase O: Worker Persistent State Stagnation Interventions (March 2026)

**Problem 1 (Worker Stubbornly Repeating Identical Tool Calls):** Log analysis of a 656k-line database run revealed that workers (W2, W3) would occasionally enter an autoregressive loop. When modifying a task to `completed` via `modify_task` or when repeatedly calling the exact identical `send_message`, the framework's `CycleHandler` successfully blocked the cross-cycle duplicates and injected a strong `[Framework System Message - AUTO-ADVANCE]` directive. However, because smaller models (e.g. Qwen 3.5 9b) sometimes ignore appended system directives when their prior generation momentum is high, the worker would immediately *hallucinate the exact same tool call again*, resulting in infinite stagnation (e.g. W2 generated 27 identical calls in a row).
**Fix 1:** Introduced a "Hard Framework Loop Intervention" in `NextStepScheduler.schedule_next_step`. When any agent in a persistent state (`WORKER_STATE_WORK`, `WORKER_STATE_REPORT`, `PM_STATE_MANAGE`, `PM_STATE_WORK`) completes a cycle, the scheduler now checks `is_stuck_in_loop` (triggered after 4 consecutive duplicates). If true, the scheduler bypasses the AI entirely and forces an emergency state transition mapping:
- Looping `worker_work` -> forces transition to `worker_report`.
- Looping `worker_report` -> forces transition to `worker_wait`.
- Looping PMs -> triggers a hard context refresh/intervention.
This entirely breaks the LLM's autoregressive death spiral by physically moving the agent to a different state machine node where they are forced to process new logic or wait.

**Files:** `src/agents/cycle_components/next_step_scheduler.py`

---

#### Phase P: PM Audit State & Proactive CG Escalation (March 2026)

**Problem 1 (Undocumented/Unverified Project Completion):** PMs immediately messaged the Admin AI that the project was complete when their task list was exhausted, without doing any verification against the original instructions or documentation.
**Fix 1:** Created the `pm_audit` state. The PM securely transitions into this verification phase to review structural requirements, scan the codebase, and optionally run tests before compiling and sending a final Audit Report to the Admin AI. Only afterward will the PM transition to `pm_standby`.

**Problem 2 (Silent Agent Autoregressive Stalling):** Deep worker agent stalls (such as empty response loops) were passively blocked by the Constitutional Guardian, but supervising agents (PMs) remained completely unaware that their workers were frozen.
**Fix 2:** Upgraded the `AgentHealthMonitor` to deploy proactive escalation reports. When a stall threshold is crossed, the CG constructs a diagnostic report with the stalled agent's history and dispatches it directly into the supervisor's `message_inbox`, dynamically instructing them to use `send_message` for targeted Help/Human-in-the-Loop recovery.

**Files:** `src/agents/cycle_components/agent_health_monitor.py`, `src/agents/constants.py`, `src/agents/workflow_manager.py`, `src/agents/core.py`, `prompts.yaml`

---

#### Phase Q: Orchestration Stability & Context Management (April 2026)

**Problem 1 (send_message Multi-Tool Loops):** When agents used `send_message` alongside other tools, the rigorous multi-tool constraint blocked the message and returned an error, causing PMs and workers to repeatedly re-try the same multi-tool combo and stall.
**Fix 1:** Modified `send_message` constraints to allow combinations with `request_state` (meaning an agent can send a report and transition in one turn). For invalid combos, the framework executes the other tools and returns an instructive error for the message tool. A circuit breaker was added to auto-execute `send_message` after 3 consecutive failures to break persistent loops. *Update (May 2026):* The error message was significantly enhanced to teach agents that they must let their action tools finish and return results first, before sending a message in the *next* turn. The `send_message` documentation was also updated to explicitly warn against multi-tooling.

**Problem 2 (Message Context Bloat & Inbox Stagnation):** Agents had no mechanism to acknowledge messages. Consequently, messages stayed in their history indefinitely, polluting the context window and making new instructions hard to parse.
**Fix 2:** Implemented a full Message Read/Acknowledgement System. Messages routed via `interaction_handler` are now tagged with a unique `message_id`. A new tool (`mark_message_read`) lets agents explicitly acknowledge receipt, which updates `agent.read_message_ids`. The `PromptAssembler` filters acknowledged messages from the LLM context, saving tokens while preserving the history array. Furthermore, the worker report state prompt was upgraded to verify whether the agent missed any unread messages before reporting to the PM.

**Problem 3 (Failover Model Blind Spots):** The failover mechanism did not check if candidate fallback models supported native tool execution (e.g. models using Ollama's `{{ .Prompt }}` raw template). This led to cascading failures where the framework switched to incapable models, producing empty responses and causing CG interventions.
**Fix 3:** Integrated a RAW template blacklist check into `_select_alternate_models()`.

**Problem 4 (Endless CG Worker Corrections):** The Constitutional Guardian blocked stalled or looping workers indefinitely without notifying the PM, leading to silent project stalls. PMs assumed workers were actively progressing.
**Fix 4:** Enforced an upper limit (3 interventions per 10 minutes) on CG blocks. Exceeding the limit forcefully halts the worker (moves to `worker_wait` state) and escalates a `[CRITICAL ESCALATION]` directly to the PM's message inbox.

**Files:** `src/tools/mark_message_read.py`, `src/agents/core.py`, `src/agents/interaction_handler.py`, `src/agents/cycle_handler.py`, `src/agents/cycle_components/prompt_assembler.py`, `src/agents/cycle_components/agent_health_monitor.py`, `src/agents/failover_handler.py`

---

#### Phase R: Knowledge Base Migration & Inter-Agent Communication Overhaul (April 2026)

**Problem 1 (Whiteboard Context Bloat):** The global `whiteboard.md` file used for inter-agent communication scaled linearly — every progress update, architectural note, and milestone entry expanded the file. Workers reading it consumed thousands of tokens on stale, irrelevant entries, directly blowing context windows on smaller local models.
**Fix 1:** Deprecated `whiteboard.md` entirely. System prompts in `prompts.yaml` and `settings.py` now direct agents to use `knowledge_base` tool with `search_knowledge` (keyword-based retrieval) and `save_knowledge` (tagged entries with importance scores). Workers search for relevant context on demand rather than reading a monolithic file.

**Problem 2 (Knowledge Base Tool Token Overhead):** The `KnowledgeBaseTool` returned its full 40+ line help text on every system prompt injection, wasting tokens for agents that didn't need KB instructions that cycle.
**Fix 2:** Implemented segmented `get_detailed_usage(sub_action=...)` routing in `knowledge_base.py`, matching the pattern established by `FileSystemTool` and `ProjectManagementTool`. Default calls return a concise summary; action-specific help is injected only on demand or on error.

**Problem 3 (Action Alias Gaps):** LLMs frequently used natural-language action names like `search`, `save`, `store`, `query` instead of the exact `search_knowledge` / `save_knowledge` action strings, causing tool execution failures.
**Fix 3:** Added comprehensive alias routing in `knowledge_base.py`'s `execute()` method, gracefully mapping common intent variations to correct actions.

**Problem 4 (Dynamic Prompt Variable Mismatch):** `workflow_manager.py` injected `{whiteboard_read_example}` into worker work prompts, which would fail with a `KeyError` after the whiteboard prompts were removed.
**Fix 4:** Replaced the `whiteboard_read_example` variable with `kb_search_example` throughout `workflow_manager.py`, injecting proper `<knowledge_base><action>search_knowledge</action>` XML templates for XML-mode agents and plain-text descriptions for native-tool agents.

**Files:** `prompts.yaml`, `src/config/settings.py`, `src/tools/knowledge_base.py`, `src/agents/workflow_manager.py`, `src/agents/manager.py`

---

#### Phase S: Worker Efficiency Upgrades (April 2026)

**Problem 1 (Token Waste & Complex Editing Failures):** Workers heavily relied on the `file_system` tool's `search_replace_block` action to edit existing files, which frequently failed due to indentation tokenization issues and wasted context repeatedly reading full files.
**Fix 1:** Promoted the dedicated `code_editor` tool across system prompts (`prompts.yaml`, `workflow_manager.py`). Modified `file_system.py` guardrails to actively reject full file overwrites (`write`) on existing files, explicitly redirecting agents to use the `<code_editor>` tool's `replace_chunks` action instead.

**Problem 2 (Blind File Traversal for Code Discovery):** Agents wasted numerous cycles running `file_system.list` and `read` to manually discover where functions or variables were defined across the repository.
**Fix 2:** Introduced the native `codebase_search` tool (`src/tools/codebase_search.py`), a wrapper around `grep` that allows agents to perform rapid, regex-capable codebase searches, dramatically reducing file navigation token consumption.

**Problem 3 (Unverified Code Completion):** Agents frequently marked coding tasks as "finished" without verifying if the code actually compiled or ran, pushing broken code to the next workflow stage.
**Fix 3:** Developed the `test_runner` tool (`src/tools/test_runner.py`), giving agents a sandboxed subprocess shell with a strict timeout (max 120s) to execute tests (e.g., `pytest`, `npm test`). Agents can now capture `stdout`/`stderr` to independently verify code correctness before task submission.

**Problem 4 (Opaque Task Dependencies):** PMs struggled to understand complex task relationships because `depends` were just UUID strings in the database, leading to suboptimal task assignment ordering.
**Fix 4:** Enhanced `project_management.py` with a `get_dependency_graph` action. The PM can now generate a `Mermaid.js` diagram of all pending tasks and their blocking relationships, providing instant visual clarity on the project's critical path.

**Files:** `src/agents/workflow_manager.py`, `prompts.yaml`, `src/tools/file_system.py`, `src/tools/codebase_search.py`, `src/tools/test_runner.py`, `src/tools/project_management.py`

---

#### Phase T: Framework Hardening & Native Tool Standardization (May 2026)

**Problem 1 (Watchdog False Positives for Project Completion):** The Constitutional Guardian / Cycle Handler had an overly broad heuristic that blocked the Admin AI if it used the words "project" and "complete" in the same paragraph (e.g., "The kickoff is complete... building the project"). This forced the Admin into false audit loops.
**Fix 1:** Replaced the loose substring checks with a strict regular expression (`\bproject is complete\b`, etc.) in `cycle_handler.py`. The framework now only blocks explicit assertions of final project completion when tasks are still pending.

**Problem 2 (Legacy State Whitelist Tool Blocking):** Although native tools were enabled globally, legacy state-based tool constraints were left buried in `executor.py`. This caused workers in `worker_report` or `worker_wait` states to be arbitrarily blocked from fixing bugs with `code_editor` or running tests with `command_executor`.
**Fix 2:** Completely removed all state-based tool blocking logic from `executor.py`. Agents now have unconditional access to all tools authorized for their role (Worker, PM, Admin), relying purely on dynamic LLM decision-making rather than hardcoded workflow gates.

**Problem 3 (Code Editor Malformed Chunk Infinite Loops):** Agents repeatedly failed to use `code_editor` properly, providing chunks with only a `replace` string and getting rejected by the backend validation.
**Fix 3:** Updated `prompts.yaml` with a `CRITICAL` instruction explicitly enforcing the use of `start_line`/`end_line` keys or a literal `search` string alongside `replace`. Also injected a robust, native JSON example into `native_tool_examples` within `workflow_manager.py` to provide a bulletproof reference format.

**Problem 4 (File System Tool Deficiencies):** Agents struggled with file/directory existence checks (often trying to `read` missing files and blowing context) and lacked readable directory structure insights.
**Fix 4:** Enhanced `file_system.py` with three new actions: `rename` (an intuitive alias for `move`), `exists` (a lightweight, non-reading existence and stat check that provides sibling suggestions on failure), and `tree` (a recursive depth-controlled directory listing that automatically ignores noise folders like `.git` and `__pycache__`).

**Files:** `src/agents/cycle_handler.py`, `src/tools/executor.py`, `prompts.yaml`, `src/agents/workflow_manager.py`, `src/tools/file_system.py`

---

#### Phase U: Authentication & Stabilization (May 2026)

**Problem 1 (Lack of Access Control & Session Isolation):** The application was fully open on the local network without user authentication, creating security vulnerabilities and preventing proper session/project isolation per user.
**Fix 1:** Implemented a full JWT-based authentication system using `HTTPOnly` cookies. Created `/api/auth/register`, `/login`, `/logout`, and `/me` routes with `bcrypt` password hashing (using SQLite DB models). Secured WebSocket and REST endpoints with `get_current_user` dependencies. Upgraded the `index.html` frontend to feature a clean Sign In / Register UI overlay and added a session-level logout button to the "Project & Session" panel.

**Problem 2 (Passlib & Modern Bcrypt Incompatibility):** The backend failed to authenticate users out of the box because the `passlib` library crashes when checking for `__about__` or testing `detect_wrap_bug` with `bcrypt>=4.1.0` (which strictly enforces a 72-byte limit).
**Fix 2:** Downgraded and pinned `bcrypt<4.1.0` in `requirements.txt` and introduced a compatibility monkeypatch in `src/api/auth.py` so `passlib` correctly parses version metadata without crashing on login/registration.

**Problem 3 (Systemic TypeChecker False Positives):** `pyright` flooded the CI/IDE with errors due to ambiguous `aiosqlite` ORM column type derivations (`auth_routes.py`), iterable mismatches from `os.listdir` (`file_system.py`), untyped mutable recovery dicts (`agent_health_monitor.py`), and uninitialized imports / scope shadowing (`code_editor.py`). Furthermore, `execute()` signatures in various tools misaligned with the `BaseTool` protocol.
**Fix 3:** Conducted a comprehensive TypeChecker stabilization pass. Standardized tool signature schemas to include optional `project` and `session` kwargs. Addressed all ORM `Column[int]` vs `int` Pydantic assignments using strict typing or explicit `type: ignore` suppressions. Repositioned global `json` imports and eliminated `re` shadowing in `code_editor.py`.

**Files:** `src/api/auth.py`, `src/api/auth_routes.py`, `static/js/auth.js`, `templates/index.html`, `src/core/database_manager.py`, `src/agents/cycle_components/agent_health_monitor.py`, `src/tools/*.py`

#### Phase V: Agentic Tool Modernization & Lifecycle Management (May 2026)

**Problem 1 (Admin AI Greeting Loss):** The Admin AI's startup greeting was lost during authentication flows because the session connection didn't immediately request chat history.
**Fix 1:** Modified `websocket.js` to unconditionally request chat history on `ws.onopen` and implemented `chat_history_start`/`end` markers in `websocket_manager.py` to reconcile state.

**Problem 2 (Missing Project Lifecycle Controls):** Users couldn't cleanly pause, resume, or export specific project sessions, leaving processes orphaned or difficult to share.
**Fix 2:** Implemented full Project Lifecycle controls via API (`/api/projects/active/stop`, `start`, `download`). Added UI controls and `.gitignore`-aware zip archival for clean workspace exports. Broadcasted `project_tasks_updated` events to sync task state cleanly across resumes.

**Problem 3 (Workflow Trigger Parsing Failures):** The `WorkflowManager` failed to trigger workflows (like plan execution) when the LLM generated JSON embedded within markdown blocks with unescaped newlines.
**Fix 3:** Switched to `json.loads(..., strict=False)` in `workflow_manager.py` to tolerate control characters and safely parse complex LLM-generated structures.

**Problem 4 (Tool Modernization & Web Surfing Capabilities):** `asset_search_tool` documentation used legacy XML templates, confusing native-JSON agents. `web_search` could only return search results, not actual page content, crippling agents' deep-dive research ability.
**Fix 4:** 
- Converted `asset_search_tool.py` help schemas entirely to modern JSON block examples.
- Completely upgraded `WebSearchTool` with explicit `action` routing (`search`, `get_page`). The `get_page` action now uses BeautifulSoup and `urllib.parse.urljoin` to extract readable markdown text and outgoing absolute links, enabling multi-step autonomous agent web surfing.

**Files:** `src/api/http_routes.py`, `src/agents/websocket_manager.py`, `static/js/websocket.js`, `src/tools/asset_search_tool.py`, `src/tools/web_search.py`, `src/agents/workflow_manager.py`

#### Phase VI: Framework Stabilization & Security Hardening (May 2026)

**Problem 1 (Resource Exhaustion & Lack of Limits):** A single rogue PM could spam an infinite number of workers, or an Admin could spin up infinite PMs, exhausting system RAM and context windows.
**Fix 1:** Implemented a robust 3-tier resource limit system (`MAX_PMS_PER_SESSION`, `MAX_TEAMS_PER_SESSION`, `MAX_WORKERS_PER_TEAM`) enforced directly at the `AgentStateManager` and `InteractionHandler` levels.

**Problem 2 (Security & Authentication Incompatibility):** The `passlib` monkeypatch was unstable and unmaintained, and agents could run any shell command without restriction.
**Fix 2:** Migrated the entire auth flow to native `bcrypt`. Introduced a strict `DISABLE_COMMAND_EXECUTION` global kill-switch. Hardened the `ConstitutionalGuardian` to specifically monitor `command_executor` interactions and flag suspicious shell commands for user review using the new GP008 governance principle. Added a `WebSocket` heartbeat to ensure clean session lifecycles.

**Problem 3 (Watchdog Thrashing & Loops):** Overlapping recovery mechanisms (emergency overrides, periodic checks, standby wakes) caused race conditions. Agents would also hallucinate hardcoded tool lists during loop interventions.
**Fix 3:** Developed the `LoopCoordinator` to act as an advisory layer with cooldowns, preventing thrashing across the various `NextStepScheduler` and `AgentManager` watchdogs. Implemented dynamic tool list lookups directly from the `ToolExecutor` during interventions. Added a per-agent `asyncio.Lock` mechanism to the cycle handler to serialize event processing and eliminate concurrency race conditions.

**Files:** `src/agents/loop_coordinator.py`, `src/agents/manager.py`, `src/agents/cycle_handler.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/api/auth.py`, `src/api/websocket_manager.py`

---

#### Phase W: Framework Stability Audit (May 2026)

**Problem 1 (`code_editor` Crash):** The `code_editor` tool crashed with `AttributeError` when the LLM hallucinated a list of strings instead of dicts for `chunks`.
**Fix 1:** Added strict type checking to `src/tools/code_editor.py` to prevent crashes and return clean JSON schema errors.

**Problem 2 (`send_message` Concurrency Loops):** Agents persistently violated the one-action-per-turn rule by calling `send_message` alongside other tools, getting stuck in infinite "message DROPPED" cycles.
**Fix 2:** Strengthened the multi-tool block in `src/agents/cycle_handler.py`. If an agent attempts this twice in a row, the framework drops the other tools and strictly enforces the message execution to break the thrashing loop.

**Problem 3 (PM Startup Distraction):** The PM received general tool documentation (like file_system) during `pm_startup`, distracting it from state transition.
**Fix 3:** Modified `src/agents/workflow_manager.py` to intercept prompt generation for `pm_startup`, providing a heavily restricted set of tool instructions.

**Problem 4 (Worker File Overwrites):** Workers attempted to `write` to existing files without `force_overwrite=true` because they missed the workspace tree at the top of their context.
**Fix 4:** Relocated the `_generate_workspace_tree_report()` injection point in `src/agents/cycle_components/prompt_assembler.py` to the bottom of the message history. Added an escalation circuit breaker to `src/tools/file_system.py` that injects a CRITICAL INTERVENTION message directly into the tool output after 2 failed overwrite attempts.

**Files:** `src/tools/code_editor.py`, `src/agents/cycle_handler.py`, `src/agents/workflow_manager.py`, `src/agents/cycle_components/prompt_assembler.py`, `src/tools/file_system.py`

---

#### Phase X: Ongoing Test Run Log Audit & Capability Upgrades (May 2026)

**Problem 1 (Workspace Bloat False Positives):** Agents attempting to organize their work into standard directories like `css/` were blocked by the `Workspace Bloat Protection` because the directories were not explicitly whitelisted or in `PROJECT_STRUCTURE.md`.
**Fix 1:** Expanded the hardcoded directory whitelist in `src/tools/file_system.py` to include `css`, `js`, `images`, `img`, `docs`, `config`, and `html`.

**Problem 2 (Code Editor Constraint):** The `code_editor` tool's 16KB limit on `chunks` (`MAX_CHUNK_SIZE_CHARS`) frequently blocked agents from modifying larger existing files, forcing them to fail and attempt full file replacements instead.
**Fix 2:** Doubled the `MAX_CHUNK_SIZE_CHARS` in `src/tools/code_editor.py` to 32,768 characters to give agents more leeway for substantial but safe partial updates.

**Note on Stability:** The test logs confirmed that the `ConstitutionalGuardian` successfully intervened during identical-response loops (e.g., W2) and that the Phase W loop escalation logic successfully deterred agents from overwriting core game files, proving that the multi-layered recovery systems are working in concert.

**Files:** `src/tools/file_system.py`, `src/tools/code_editor.py`

---

#### Phase Y: Final Stability Pass & JSON Resilience (May 2026)

**Problem 1 (Tool Workspace Scope Deficiencies):** Agents correctly identified they should use the `shared` workspace, but the `test_runner` and `codebase_search` tools were hardcoded to only run inside the `agent_sandbox_path`, causing `Invalid or non-existent path` errors during collaborative work.
**Fix 1:** Added the `scope` parameter to both tools' JSON schemas. Implemented the standard path resolution logic to automatically map `scope="shared"` to `settings.PROJECTS_BASE_DIR`, allowing agents to seamlessly test and search the collaborative codebase.

**Problem 2 (Admin AI Planning JSON Syntax Errors):** The Admin AI frequently stalled during the `planning` state. The LLM was failing to format its multi-line Markdown plan securely inside the `_raw_plan_body_` JSON string parameter, causing unescaped newlines and quote collisions that triggered `JSONDecodeError` exceptions in the workflow manager.
**Fix 2:** 
- Updated `prompts.yaml` (`admin_ai_planning_prompt`) to instruct the LLM to output its full plan normally in Markdown text, followed by a tiny JSON block at the very end containing only the project `title`.
- Modified `src/agents/workflow_manager.py`'s `ProjectCreationWorkflow` JSON parser to dynamically capture the Markdown text preceding the JSON block and inject it into the `_raw_plan_body_` field behind the scenes. This eliminates the need for the LLM to escape complex strings, ensuring 100% reliable JSON parsing.

**Files:** `src/tools/test_runner.py`, `src/tools/codebase_search.py`, `prompts.yaml`, `src/agents/workflow_manager.py`

---

#### Phase Z: Review Rounds & Small-Model Reliability (October 2026)

Every round was driven by a real run with a small local model (`qwen3.5:4b`, later `qwen3.5:9b`, Ollama with `-np 1`) and the logs collected from it. Each round ships a regression test file `tests/unit/test_roundXX.py` built from the run's own fixtures. Rounds 1c–2c are summarised in Section 4 and in their commit messages; the detail below covers Rounds 2d–2m.

**Round 2d (run 2026-10-18, 4b):** W1 needed 70 minutes to replace one broken `main()`.
- The watchdog restarted a worker's own started task in `worker_decompose` (1024-token replies) - it now resumes in `worker_work`.
- Replies cut off at the output limit were reported as "empty" - they are now named as cut off and the next call gets a larger budget (x2 per cut-off, max x4); the provider's `finish_info` event carries `done_reason`.
- `code_editor`/`file_system` accept a top-level search/replace pair, repair invalid JSON escapes and a missing closing bracket, tolerate line numbers one off from a uniquely matching search text, accept `'1, 60'` ranges and `line_content`; a complete rewrite that keeps every function is no longer refused.

**Round 2e (run 2026-10-19, 4b):** stale "File not found" answers to reads after a successful write are no longer replayed; undefined names, a declared return without `return`, and stub `main()` are reported (and block 'finished'); PM polling while workers wait for the single Ollama slot is limited; many more edit shapes handled (top-level `text`, `{'read': 'true'}`, stale chunks, reads past the end of the file).

**Round 2f (run 2026-10-19, 4b):** a finished project is audited and reported instead of the PM idling in standby; stray tag characters in action names (`run_command>`) are cleaned; `list_with_lines`, `modify_task_progress` and `"depends": ""` are accepted.

**Round 2g (first 9b run):** a project request that Admin answers with `request_state('work')` goes to planning; an empty tool call (`{}`) gets the tool's full usage; tools explain a workspace that has no files yet.

**Round 2h:** a reply that only thought switches thinking off for the next call (`think=False`, `Agent._think_off_next_call`); new `src/agents/assignable_work.py` finds unassigned ready tasks and idle workers, writes the exact `modify_task` call into the PM's prompt and lets the watchdog wake a PM in standby for it; "task not found" lists the open tasks.

**Round 2i:** placeholder team ids (`None`, `team_id`) become `team_<project>`; a failed `create_team` is no longer reported as done; every think-only reply (also the kick-off) is retried without thinking.

**Round 2j:** `salvage_kickoff_plan()` keeps the valid `roles`/`tasks` of a kick-off plan whose `project_structure` is broken; roles as objects and tasks with `title` are accepted.

**Round 2k:** `tool_activity.state_tool_allowlist()` is the single list of tools per state, used for the offered schemas AND enforced in the executor (`state_tool_block_message`); PMs may not change project files (workers own them); the worker's automatic code-block save is marked as a framework call; `write_with_lines` accepts `lines` as content.

**Round 2l (Browser Snake Game, completed end to end):** `OLLAMA_API_URLS` replaces the default localhost Ollama unless `OLLAMA_INCLUDE_LOCALHOST=true`; host names give readable provider names (`ollama-local-ollama-example-com`) and the duplicate check parses ports correctly; a worker asking for `worker_wait` while its own task is open and ready is told to finish it first (at most twice per task); `node_modules` and similar folders are left out of the activation file listing.

**Round 2m (tests):** the unit suite ran with 32 failures and needed `--ignore=tests/unit/test_agent_lifecycle.py`. All stale tests were rewritten against the current code (none skipped or deleted); seven `async def` tests that pytest had counted as passed without running them now run (the discovery tests against a local `aiohttp` server). The repaired tests found real defects:
- `ollama-local` (the canonical localhost name) was treated as remote: failover never tried it, a failure on it took the remote path, canonical model ids lost the `ollama/` prefix and the comprehensive selection skipped it in the LOCAL tier. New `model_registry.base_provider_type()` / `is_local_provider_name()` replace every `split('-local-')` / `'-local-' in` test.
- A governance principle without `name`/`text` raised `KeyError` in every system prompt; a non-dict entry emptied the whole list. `settings.usable_governance_principles()` drops unusable entries with a warning.
- Parsing agents' code printed Python's SyntaxWarnings (invalid escapes) to the server's stderr. `python_static_check.parse_python()` parses quietly everywhere; the warning becomes a code note for the agent.
- `this/that/these/those` are keyword stop words; Pydantic `model_dump()` and `sqlalchemy.orm.declarative_base` replace deprecated calls.

**Files (Round 2m):** `src/config/model_registry.py`, `src/config/settings.py`, `src/agents/agent_lifecycle.py`, `src/agents/failover_handler.py`, `src/agents/workflow_manager.py`, `src/agents/core.py`, `src/tools/python_static_check.py`, `src/tools/code_editor.py`, `src/tools/file_system.py`, `src/tools/base.py`, `src/core/database_manager.py`, `src/utils/task_files.py`, `src/utils/text_utils.py`, `tests/`.

**Test status:** `python -m pytest -q -W error tests` - 1057 passed, 0 failed, 0 warnings (Python 3.13 and 3.14).

**Open:** requirement checks when a task is marked finished; throughput with a single Ollama slot (`-np 1`) - agents queue for it by design.

**Round 2n (context window, own files):** the summarizer uses the `num_ctx` actually sent and Ollama's real `prompt_eval_count`; a full context window is no longer taken for an output cut-off and forces a summary. New `src/utils/file_authorship.py` records who changed each file for which task: an agent may replace its OWN file with `write`, and the completion check also covers the files the assignee changed for the task. Misnamed tools are resolved (`manage_tool` -> `manage_team`); the raised output budget after a cut-off stays for the state; failover reads Ollama `/api/show` capabilities.

**Round 2o:** the "[Action Taken: called ...]" history text of 2n was removed again (qwen3.5 imitated it: 27 of 153 replies ran nothing) and a reply that only imitates a call is not kept; the ChatML `template` field was dropped (`/api/chat` has no such field). The Constitutional Guardian reviews only text that leaves an agent; a concern climbs worker -> PM -> Admin AI -> user (new `resolve_concern` tool for the waiting decider; critical principles GP001/GP004/GP008 are not settled by an agent; at the user all agents pause). A plan for an existing project name asks whether to continue it or start a new project.

**Round 2p:** a history ending with an assistant message is no longer sent as a prefill (the model stopped after one token); summaries are made without thinking and fall back to a framework summary of the tool calls; a PM is not parked in standby while a ready task waits for an idle worker; `pm_audit` is refused while tasks are open; the Admin AI cannot create PMs through `create_agent`; kick-off dependency ranges (`task_1..6`) are expanded.

**Round 2r:** empty optional `modify_task` fields mean "not given" (PM1 stalled in `error`); new `src/agents/error_recovery.py` resumes an agent left in `error` (at most 3 times per hour, then its supervisor is told); new `src/tools/source_check.py` checks JavaScript (`node --check`), JSON and shell files on every write and edit and blocks 'finished' for invalid ones; PROJECT_STRUCTURE.md mentions pytest/conftest.py only for Python projects.

**Round 2s:** a typed "continue" / "start new project" applies the pending existing-project choice; page scripts are versioned through an import map (no stale cached modules); messages to a PM whose plan awaits approval are refused; a new plan for the same project replaces the unapproved PM.

**Round 2t:** "continue" carries the latest session that has work files; tasks can be assigned to workers only (not to a PM, the Admin AI or the Guardian); part files (`app.py.part1`) are refused; `code_editor` creates a missing file from one whole-file chunk; appends to `.py` files are syntax-checked.

**Round 2v:** the text of a rejected new Python file is kept (`src/tools/rejected_drafts.py`) and completed in place with `find_replace` / `replace_lines`; missing-comma syntax errors name the line; files a task creates in the root ("Create server.py") are planned files; task UUIDs with one or two wrong characters resolve; all tool help texts brought up to date.

**Round 2w:** every registered tool's schema and help are audited by a test (`test_round2w.py`); assignment calls in many shapes (`assigned_to`, actions containing 'assign') map to `modify_task`; `send_message` ids are `PM1` / `W1` / `admin_ai`.

**Round 2x:** replies whose output never arrived, cut-off and context-full replies are retried and not counted as empty; JavaScript/JSON/shell writes with syntax errors are rejected like Python; a task with unfinished dependencies is never set to 'doing'; accepted state changes are recorded as framework notes, not as the agent's reply.

**Round 2y:** small dropped tool calls get a resend notice (lost-output check calibrated on two runs); a rejected new file whose error moves further down counts as progress; a file named by a task and by the structure in different folders is planned once, at the task's path.

**Round 2z:** Ollama sampling defaults `OLLAMA_REPEAT_PENALTY=1.0` and `OLLAMA_PRESENCE_PENALTY=0.0` (1.15 / 1.5 had dropped a three-argument call six times in a row).

**Round 3a:** native tool calling for OpenRouter (tool schemas, OpenAI history format, streamed tool calls joined; models without tool support are retried without tools); a reply that is only a tool call written as JSON text runs as that call (`src/llm_providers/tool_call_format.py`).

**Round 3b (project updates):** a plan for a project that already runs is an UPDATE: the approval card offers "Approve update", PROJECT_PLAN.md gets "## Update N", the existing PM plans it with the project's current files and its team gets "Update N Task i" tasks (`src/workflows/project_update.py`). Failover tries the same model on the provider's other keys first after a 429.

**Round 3c:** one ready task per worker; activation counts only finished dependencies; a task repeating a finished one is refused; kick-off test/docs tasks wait for the code tasks and verification tasks for all earlier ones; no Python tests are planned for JavaScript-only code; a stable prompt start allows local prompt caching.

**Round 3d:** `code_editor` flattens chunks whose location sits inside a `replace` object and repairs a bracket too many or too few; a finished task cannot be reassigned or rewritten without reopening it; new `src/tools/project_links_check.py` notes on write - and blocks 'finished' for - a test that loads no project file, a required JS module that exports nothing and an npm package missing from package.json; rolling summaries; command and test re-runs after workspace changes; every third forced report on one task goes to the PM (`src/agents/task_escalation.py`).

**Round 3e:** new `src/utils/test_runs.py` records the latest full test run per workspace; a task that says to run, verify or fix the tests is finished only after a passing full run of the current files; a test run that never ends is explained (e.g. a module that starts a server when it is loaded); worker sub-tasks stay inside their own task.

**Round 3f:** a stalled Ollama stream ends after an adaptive timeout (`num_predict` at the slowest seen output rate x1.5 + 60 s); a timed-out command says whether the program looped (CPU busy) or waited; a worker cannot create a file named by another worker's task; root-only files (package.json, requirements.txt) planned in a sub-folder move to the root.

**Round 3g:** new `src/utils/test_diagnosis.py`: failing tests are re-run alone and those that pass alone are reported as depending on state left by earlier tests; hints for known jest traps (a setup file run as a test, `expect.any()` inside `JSON.stringify`, jsdom without canvas); PMs cannot copy a worker's open task or add unplanned "improvement" work; a command written inside `action` runs.

**Round 3h:** the same tests failing in 4+ runs while files change point at the test (`stuck_note`); the run-alone check is not repeated for unchanged tests; no test files in another worker's test folder.

**Round 3i:** new `src/agents/message_delivery.py`: messages reach busy agents at their next step, and unread messages are shown last in the prompt (and kept through summaries).

**Round 3j:** the Admin AI cannot assign a PM's tasks; a worker that loses a task is told; a busy role may get one more worker (`src/agents/team_scaling.py`, at most 4 workers).

**Round 3k:** non-streamed Ollama requests (tools attached) time out adaptively; test suites that never ran count in the stuck check; the task panel keeps its open groups across reloads.

**Round 3l:** the agents of a Guardian concern learn the user's decision; the watchdog leaves paused agents alone; `src/agents/replanning_guard.py` stops the Admin AI from planning the same request twice.

**Round 3m (a JavaScript project without package.json):** test files run directly (`node tests/game.test.js`) count in the stuck check, and a passing run of ANY test command of the current files is required to finish a test-run task when the project has no known test command; a check that throws exactly when the value is right (`if (!x) throw new Error('Expected x to be false')`) is named; `{"search": X, "replace": X}` is refused as changing nothing; unplanned documentation work is refused.

**Round 3n:** the history is compacted before summarizing - old write payloads, out-of-date reads and re-run outputs become short placeholders (`src/agents/context_compaction.py`) - and the placeholder is refused as file text; notes for `python src/x.py` with package imports and for a `pkill -f` that killed its own shell.

**Round 3o:** a worker cannot change the files of another worker's task (open or finished) unless its own task names them, is a test-run task or is follow-up work created after that task finished; failed `test_runner` / `command_executor` runs reach the agent with their output and the diagnosis; calls that do not match the project's code (missing names, wrong arguments) are named; a piped test run with failures counts as failed; Stop discards the tool calls of replies that arrive after it (`src/agents/user_stop.py`); a cut-off decomposition keeps the work budget.

**Round 3p:** `.env` keys set twice with different values are reported at startup and by `collect.py` v2.5; a configured model that another local provider offers is kept; `ADMIN_AI_LOCAL_MAX_TOKENS` applies to `ollama-local`; the watchdog tells a worker when its task's files are complete and which files belong to other tasks (`src/agents/task_focus.py`); a no-op edit names the lines where the text already is; a reply cut off while writing keeps thinking on.

**Round 3q:** a Python import of a JavaScript file is named on write, in the test diagnosis and by the completion check; PROJECT_STRUCTURE.md of a Python + JavaScript project says which tool tests which language; the task-done hint appears only when finishing would be accepted; `project_management(action='request_state')` runs as a state request; a line-range edit that only repeats the first line of its range is refused; a note for a browser script that no page loads.

**Round 3r:** a worker whose tasks all wait for unfinished tasks changes no files; the framework conftest loads each file once (`import src.x` and `import x` give the same module, `src/utils/framework_conftest.py`) and an earlier framework conftest is updated before a pytest run; failed runs name the objects a module creates at import that all tests share, and class attributes shared by all instances; a test method that lost its class indentation is named.

**Round 3s:** the Admin AI cannot change the files of a project a PM builds; a Python copy of a JavaScript module (`x.py` beside `x.js`) is refused unless a task names it; a Python test that imports only helpers inside the tests folder tests a copy; a Python test planned for JavaScript code becomes a JavaScript test in the kick-off tasks and the structure (`javascript_test_renames`); a call the agent's state forbids is not answered from the duplicate cache; a `search` object no longer crashes `code_editor`.

**Round 3t (a Python project whose tests never passed):** an open task of the approved plan (kick-off or update task) keeps its text - PM1 had rewritten "Kick-off Task 7: Write pytest tests ..." four times, last into "... No test runs required.", and it was marked finished; a new description that keeps the planned text is still accepted (`planned_task_rewrite_error`). A PM's refused change of a project file names the worker whose task made that file and what to do (`file_owner_note`: a new task for that worker, or a message while its task is open). A failed test run names the project's data files the run itself wrote, and a bare file name in the code that points at another place than the file the code writes (`written_data_note`: `reset_leaderboard()` deleted 'leaderboard.json' in the workspace root, the code wrote `src/leaderboard.json`; all 19 full runs had failed). Context summaries ask for the current progress first and give a length; a summary that reaches its token limit is marked.

**Files (Rounds 2n–3t):** mainly `src/agents/` (`core.py`, `cycle_handler.py`, `tool_activity.py`, `interaction_handler.py`, `agent_lifecycle.py` and the new `file_authorship`, `error_recovery`, `message_delivery`, `team_scaling`, `replanning_guard`, `task_escalation`, `context_compaction`, `user_stop`, `task_focus` modules), `src/tools/` (`executor.py`, `project_management.py`, `code_editor.py`, `file_system.py`, `command_executor.py`, `test_runner.py`, `python_static_check.py` and the new `source_check`, `rejected_drafts`, `project_links_check` modules), `src/utils/` (new `test_runs`, `test_diagnosis`, `framework_conftest`), `src/workflows/pm_kickoff_workflow.py`, `src/workflows/project_update.py`, `src/llm_providers/` (Ollama, OpenRouter, `tool_call_format.py`), `src/config/settings.py`, `prompts.yaml`, `collect.py`, `.env.example`, `static/`, `tests/unit/test_round2n.py` ... `test_round3s.py`.

**Test status:** `python -m pytest -q -W error tests` - 1663 passed, 0 failed, 0 warnings (Python 3.13 and 3.14).

**Open:** tests that contradict the code they test, and code changed to fit such tests (the framework names copies, shared state, calls that do not match and imports of JavaScript; real disagreements remain for the PM to decide); repeated whole-file rewrites by 4B models (15-18 KB per write, minutes each).

**Rounds 3u–4o** are described in their commit messages and in `tests/unit/test_round3u.py` ... `test_round4o.py` (the CODE MAP of Round 3y, `OLLAMA_THINK`, the run and test checks of Rounds 4d–4o).

**Round 5a (the model-facing surface; measured on the code, no run log):** until now every round answered a failure seen in a run. This one changes what the model is given in EVERY call.
- **Measured:** each call of a worker in `worker_work` carried 14 tool schemas of 22,800 characters, a PM's 15 schemas of 24,700, the Admin AI's 17 of 26,500 - 6,000 to 7,500 tokens before the system prompt, the task and the history, i.e. about a quarter of a 24k-32k window in each of the hundreds of calls of a run. `file_system` alone was 5,700 characters (26 actions, 28 parameters, ten git actions - also for a PM, which may only read); `asset_search`, `github_tool` and `zim_search` were offered to a worker writing a JavaScript module whether or not a token or a library was configured.
- **Tool surface (`src/agents/tool_surface.py`, `TOOL_SURFACE=focused|full`):** `schema_for()` shows each tool as the caller's type and state uses it (a worker's `file_system`: 10 actions, 12 parameters; a PM's: read/list/tree; a worker's `project_management`: its own tasks). A view only leaves out - every parameter it shows is a real parameter of the tool (tested), the tools accept everything they accepted, and `tool_information` documents the rest. `hidden_tools()` leaves out tools that cannot work here (no token, no library) or have nothing to do with the agent's role and task; `tool_information` lists them as available on request and `get_info` offers one from the agent's next step on. The set changes only with the task or state, so the prompt start stays cacheable. Result: worker_work 23,955 -> 12,266 characters (11 tools), pm_manage 23,923 -> 10,945 (10 tools), worker_decompose 11,147 -> 4,141.
- **`code_editor` action `replace_function` (`src/utils/symbols.py`):** a function, class or method is replaced - or added - by its NAME with three flat texts (`filename`, `function`, `code`). The framework finds its lines (Python: `ast`; JavaScript/TypeScript: declarations, arrow functions, classes, object literals and their methods), moves the code to the indentation of the old definition, keeps decorators / the comment block unless the code brings its own, keeps the comma of an object member, and applies it as one line-range chunk so every existing check holds. A name that differs only in case or underscores, code that defines another name, and a part of a function are refused with the reason; a name the file does not have is added after the last method of its class / the last function (with a note when a JavaScript module does not export it). A failed `replace_chunks` now ends with this way out and the file's definitions (CURRENT_ISSUES +43).
- **`file_system` `read` with `function`:** only the lines of that definition (a name the file does not have returns the list of its definitions) - 20 lines of context instead of 400.
- **Schema fix:** the `chunks` schema said its items are strings; it now describes the chunk objects (`ToolParameter.items`).
- **`collect.py` v2.9:** `zz_context_budget.txt` - per agent type and state the calls, the characters of system prompt / tool schemas / conversation, Ollama's real prompt tokens, the fullest window, output tokens and model time; the measured characters per token; context summaries per agent; and how code was changed (replace_function / line edits / whole-file writes, with failure rates).

**Files (Round 5a):** new `src/agents/tool_surface.py`, `src/utils/symbols.py`, `tests/unit/test_round5a.py`; `src/tools/code_editor.py`, `src/tools/file_system.py`, `src/tools/base.py`, `src/tools/tool_information.py`, `src/agents/core.py`, `src/agents/tool_guidance.py`, `src/agents/workflow_manager.py`, `src/agents/context_compaction.py`, `src/agents/cycle_components/agent_health_monitor.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/config/settings.py`, `prompts.yaml`, `collect.py`, `.env.example`.

**Test status (Round 5a):** 1963 passed.

**Open (to decide with the first Round 5a run and its `zz_context_budget.txt`):** how often 4B/9B workers choose `replace_function` and how its failure rate compares with line edits; the share of model time spent in PM states (candidate: the framework assigns ready tasks to idle workers of the planned role itself, the PM model is called for decisions only); the size of the system prompts (worker_work: 6.5k characters) now that the tool schemas are no longer the largest fixed part.

**Round 5b (the first Round 5a run, 2026-11-10 18:05-18:27, Local_Snake_Multiplayer, nvidia/nemotron-3.5-lightning:free on OpenRouter):** the run did not stall - it ended after 20 minutes with every task finished, "passing" tests and "Project Audit Complete", and the user was told "the project is now in the planning phase". What was built was a page with a name form and a leaderboard, and no game.
- **The completion report was lost:** the Admin AI answered the PM's report with one call, `mark_message_read`; the message left its history before its next step, which then repeated its last status to the user. A read message now stays until the agent has replied or acted after marking it (`tool_activity.read_messages_to_hide`), and the tool's result says to act on it now.
- **Nothing looked at the product (`src/utils/product_check.py`):** `src/snake.js` was loaded only by its test; the plan had no task for the page and script a player sees; the audit asked three questions about tasks and tests. The audit note now holds (a) code files that nothing of the program loads - only tests, or nothing - when the project has something to start, (b) test files in which nothing runs, (c) the objective of PROJECT_PLAN.md and the program's files, with **Question 4** of `pm_audit`: for every thing the objective says a user can see or do, name the file that does it; a missing part is a task. A PM's completion report from the audit is not sent while (a) or (b) is open (twice per set of findings; then it goes out with the findings added, so a wrong finding never locks a project and the user is told either way). The planning prompt says the tasks must build every part a user sees or uses (page and script for a browser app).
- **A test file that tests nothing passed:** `tests/snake.test.js` exported functions full of checks, called none and registered no test; `node --test` reports the file as "tests 1, pass 1". A test task is not finished with such a file (`test_task_check.javascript_test_problem`), and the audit names it.
- **`replace_function`:** used 3 times by the Coder (2 saved); the failure sent the whole file as `code` without `function`. One definition in `code` now gives the name; several are refused with the reason (one definition per call, or `file_system` 'write' for the whole file).
- **Tool surface:** `zim_search` was offered to the Coder in 45 of 50 calls ("Write automated tests" matched the research words); the topic words are narrower.
- **`collect.py` v2.10:** reads OpenRouter reply lines, pairs replies with requests by size when agents call at once, times a call from request to reply when the line has no timing; "PASS: ..." lines of test output are no longer redacted.
- **Measured (this run, 146 requests, 1.53M prompt tokens):** request characters were 26% system prompts, 29% tool schemas, 45% conversation. worker_work: 12.6k characters system prompt + 14.1k schemas, about 15k prompt tokens per call on average (largest 29k); admin_conversation: 23k characters of schemas for a chat turn.

**Files (Round 5b):** new `src/utils/product_check.py`, `tests/unit/test_round5b.py`; `src/agents/tool_activity.py`, `src/agents/cycle_components/prompt_assembler.py`, `src/tools/mark_message_read.py`, `src/tools/executor.py`, `src/tools/code_editor.py`, `src/utils/program_run_check.py`, `src/utils/test_task_check.py`, `src/agents/tool_surface.py`, `prompts.yaml`, `collect.py`.

**Test status (Round 5b):** 1981 passed.

**Open:** the fixed part of a call is still about half of it - next the worker_work system prompt (12.6k characters: governance principles, team updates, rules the framework enforces anyway) and the Admin AI's 17 tools in conversation; whether small local models answer Question 4 usefully (the two deterministic findings do not depend on it).

**Round 5c (the first Round 5b run, 2026-11-11 08:28-09:39, Laptop_Multiplayer_Snake, nemotron-3.5-lightning on OpenRouter, stopped while running):** the plan had the page and its script (`public/index.html`, `public/client.js`), seven of nine tasks were finished after 45 minutes - then W1 (a fix task for `public/snake.js`) and W2 (the final verification) rewrote the same `Snake.move()` against each other for half an hour.
- **One worker changes a file at a time (`project_management.file_being_changed_error`):** both changes were allowed (W1's task names the file; W2 once wrote it and its task says to fix failures). While a worker is working on an open task that names a file, another worker whose current task does not name it is refused, and its task waits for that task (dependency + `waiting`, as a verification task waits for its fix tasks) and is started again when it is finished.
- **A repeated call is no repeat when someone else changed the file (`tool_activity.remember_file_call` / `file_changed_since_seen`):** the duplicate check looked at the agent's own history only. W1's reads of `public/snake.js` (about twenty in twenty minutes) returned its earlier copy, cut to 4,000 characters, while W2 changed the file, and 17 identical `code_editor` calls were answered "Successfully applied" from the history. The executor now remembers per agent and path what a file looked like after the agent's last read or change; when it looks different, the call runs.
- **`replace_function` (59 calls, 29% failed; line edits 53%, whole-file writes 49%):** JavaScript test blocks are found, replaced and added by their title (`test('wraps around grid edges horizontally', ...)` - nine failures asked for exactly that); code that defines nothing for a name the file does not have (`function='imports'`) is sent to `replace_lines` / `find_replace`; the new code is placed by its DEFINITION line at the column of the definition's siblings (a comment at column 0 above an indented method pushed `move()` 4 columns further right with every replacement - 26 after six).
- **Measured (594 requests, 10.7M prompt tokens, 3.35 characters per token):** conversation is now 70% of all request characters, tool schemas 15%, system prompts 15%; worker_work averaged 28k prompt tokens per call (largest 54k) - far beyond a 4B model's window, so the next local run will show how the summarizer copes.

**Files (Round 5c):** new `tests/unit/test_round5c.py`; `src/tools/project_management.py`, `src/agents/tool_activity.py`, `src/agents/cycle_handler.py`, `src/tools/executor.py`, `src/tools/code_editor.py`, `src/tools/file_system.py`, `src/utils/symbols.py`.

**Test status:** `python -m pytest -q -W error tests` - 1991 passed, 0 failed, 0 warnings.

**Open:** the half hour was also a reasoning problem no rule fixes: the failing tests came from the `Snake` constructor (the body is built ahead of the head, so the first move hits it), while three agents rewrote `move()` and the tests. Candidate: when the same test fails again after its target was changed N times, the framework shows the test's lines and the code it runs through BEFORE the assertion, and gives the task to one worker with a fresh context. The conversation part of a worker call (70%) is the next thing to cut: repeated whole-file reads and test output.

**Round 5d (the first complete run on a local 4B model, 2026-11-11 10:54-14:59, WiFi_Multiplayer_Snake, qwen3.5:4b-q4_K_M, TOOL_SURFACE=full):** nine tasks finished, the tests passed, the second audit reported the project complete - and the user's `npm start` did nothing and the page answered 404. Asked about it, the Admin AI could not help and stayed 'processing' with Ollama idle.
- **The start command is the program (`program_run_check.server_entry`):** `npm start` ran `src/network_server.js`, a file that only defines and exports a class. The run check never started it, because `new WebSocket.Server({ port })` was no "server code" and a project without server code has no entry. A WebSocket server is server code now, and in a project that has a page the start script is started also when its file has no server code; a start that ends at once in a file without top-level calls says that the file "only DEFINES and exports its code" and shows the `if (require.main === module)` block.
- **A page needs a server that sends it (`product_check.page_server_problems`):** `public/index.html` asked `fetch('/api/leaderboard/top')` and opened a WebSocket; no file of the project sent the page or answered the route. Named in the audit note, the completion-report gate and the finish gate of a run task: the page nobody sends, and each route the page asks for that no server file contains.
- **A browser script is no Node module (`product_check.browser_script_problems`):** `public/client.js`, loaded by the page (added after audit 1 called it unused - which made audit 2 pass), began with `const WebSocket = require('ws')`. A script a page loads that calls `require(...)` outside a `typeof module` / `typeof require` guard, or uses import/export without `type="module"`, is named with its line.
- **The Admin AI does not repair a PM's project (`executor._admin_project_change_message`, `admin_work_prompt`):** with scope 'projects' and the path `<project>/<session>/shared_workspace/...` it wrote `src/express_server.js`, `src/http_server.js` and a new `package.json` past the Round 3s rule (which looked at scope 'shared' only), and told the user about a "port mismatch". The rule covers that path too; the work prompt tells it to find out what fails and send the PM a bug report.
- **The Admin AI's answer ends its work (`next_step_scheduler`):** after its final text in the state 'work' the scheduler logged "work appears complete" and left it in 'work' with the status 'processing' - the UI showed it busy forever. It goes back to the conversation state and to idle.
- **`replace_function` with the code as 'function':** used as the code; the name is read from it.
- **Measured (1,065 requests, 19.0M prompt tokens, 213 model minutes):** `replace_function` 126 calls, 7% failed; line / text edits 37 calls, 49% failed; whole-file writes 23 calls, 35% failed. worker_work 51% of the model time, pm_manage 13%, pm_report_check 11%; W1's context was summarized 22 times.

**Files (Round 5d):** new `tests/unit/test_round5d.py`; `src/utils/product_check.py`, `src/utils/program_run_check.py`, `src/tools/project_management.py`, `src/tools/executor.py`, `src/tools/code_editor.py`, `src/agents/cycle_components/next_step_scheduler.py`, `prompts.yaml`.

**Test status:** `python -m pytest -q -W error tests` - 1999 passed, 0 failed, 0 warnings.

**Open:** the checks read the files; they do not open the page. Candidate: after the start command keeps running, request `/` and every script the page loads from it, and (with node) load each page script in a `vm` context without `require` - that finds the 404 and the ReferenceError whatever their cause. A bug report from the user should become a task without an LLM in between (Admin AI -> PM -> task is three hops for a 4B model). The run was made with TOOL_SURFACE=full; the next one should use `focused`.

**Round 5e (the first Round 5d run, 2026-11-11 15:38-17:35, WiFi_Multiplayer_Snake_Game, qwen3.5:4b-q4_K_M, TOOL_SURFACE=focused, Python/Flask, collected while running):** ten kick-off tasks were finished after 46 minutes. The audit of 16:26 got what Round 5d looks for - `python app/server.py` stops with an ImportError, no server sends `public/index.html` - and the project was not reported complete. The following 70 minutes went into three places of `app/server.py`: its import line, the missing `socketio = SocketIO(app)` and the missing start block.
- **The names a library really has (`program_run_check.library_names_hint`):** `from flask import ..., websocket`, then `from flask import SocketIO`, then `from flask_socketio import SocketIO, WebSocket` - a 4B model guesses library names. For "cannot import name X from M", "module M has no attribute X" and "'Cls' object has no attribute X" of an INSTALLED library the framework loads it and lists its public names (closest first); for "No module named M" it says that M is not installed. In the run check (audit, finish gate) and under every failed `command_executor` command.
- **Import lines and the start block by `replace_function` (`symbols.file_block_edit`):** the model asked for `function='__main__'` and `'main'` with an `if __name__ == '__main__':` block (and for 'imports' in Round 5c) and was refused; its line edits for the same lines failed 17 times of 28. The start block is replaced, or added at the end of the file; import lines are MERGED (a line for a module the file imports replaces that line, a new one is added after the last import, all other imports stay). Python and JavaScript (`require` / `import`, `if (require.main === module)`).
- **Line edits in the shapes that were sent:** code_editor `{lines: "16,17", replace_with}` and `{line: "16", code}` are one chunk; `find_replace` without a filename (10 of 10) names the file that holds the text and the line.
- **A Flask app nothing starts:** in a project with a page, a file with `app = Flask(...)` and no `app.run` / `socketio.run` is the entry of the run check: "ended at once ... creates the Flask app, but nothing STARTS it" with the block to add. The page problem names the project's own start command (it said `npm start` to a Python project) and shows how Flask / express send a page.
- **The watchdog takes the task the worker is on (`manager.prefer_started_tasks`):** W1 had two ready tasks and was sent from one to the other through worker_decompose every three minutes (ten times).
- **Measured (1,114 requests, 13.6M prompt tokens, 159 model minutes), TOOL_SURFACE=focused:** worker_work averaged 17.3k prompt tokens per call (28k in the Round 5c run, 39% fixed part); 7 context summaries (22 for W1 alone in the run before). `replace_function` 42 calls, 24% failed (most of them the blocks above); line / text edits 28 calls, 61% failed; whole-file writes 14 calls, 36% failed. worker_report took 16% of the model time with 62 refused tool calls in it.

**Files (Round 5e):** new `tests/unit/test_round5e.py`; `src/utils/symbols.py`, `src/tools/code_editor.py`, `src/tools/file_system.py`, `src/tools/command_executor.py`, `src/utils/program_run_check.py`, `src/utils/product_check.py`, `src/agents/manager.py`, `tests/unit/test_round5c.py`.

**Test status:** `python -m pytest -q -W error tests` - 2008 passed, 0 failed, 0 warnings.

**Open:** a worker whose repeated call is detected as a loop is moved to worker_report, where it cannot edit (62 refused calls, 19 work -> report changes of W1) - the loop should be answered in worker_work with what is different about the failing call. Ollama answered 32 requests with "XML syntax error ... unexpected EOF" (its parser for the model's tool call; 13 in one minute), each a lost call. The plan said "standard libraries only" and Flask in one sentence; the Guardian review (124 calls, 9% of the model time) did not see it.

**Round 5f (the run of 2026-11-15 19:40-23:04, WiFi_Snake_Multiplayer_Game, qwen3.5:4b-q4_K_M, TOOL_SURFACE=focused, OLLAMA_MAX_CTX_CAP=49152):** the run was made with uncommitted edits in nine files, two of which did not compile. Ten kick-off tasks were finished; the product never ran (no server, all six test files failing).
- **The framework does not start broken (`src/utils/source_health.py`):** `project_links_check.py` (line 1142) and `test_diagnosis.py` (lines 382 and 422) were not valid Python. Lazy imports and catch-all callers turned that into 24 "check failed ... not blocking" warnings, one "plan kept as it is" and a test diagnosis that never came - in a 241 MB log. Startup now compiles every file under `src/` and refuses to start while one fails (`ALLOW_BROKEN_SOURCES=true` to start anyway); `tests/unit/test_round5f.py` checks the same. The two files are fixed (their intended checks - a relative import that resolves nowhere, CommonJS under `"type": "module"` - now run), and `test_round3d` follows the local change that lets a FAILED command run again.
- **`replace_function` takes several definitions (`symbols.multi_definition_edit`):** 30 of 50 calls failed. W1 sent `function='NETWORK_CONFIG'` with the header comment, NETWORK_CONFIG, eight `let` state variables and five functions ten times ("Identifier 'socket' has already been declared": the file held the state block twice). Now every top-level definition of 'code' (functions, classes, objects, variables) replaces all of that name in the file, the new code goes where the first was, import lines are merged (by module - `node:assert` is `assert` - and by declared name; a line with more names is united with the file's line, one with fewer still corrects it), `module.exports = {...}` lists are united, a header comment the file has is not added again, statements the file has are dropped. Code with other new statements is still one definition per call. A whole file sent without 'function' is applied this way instead of refused.
- **Smaller replace_function fixes:** `resetGame();` at the start of a code fragment was read as a method definition (a `{` three lines below counted as its body) - a method needs its body brace right after its parameters. A 'function' name the file does not have, with code that defines ONE name the file has, replaces that name (with a note).
- **A loop is answered at work (`src/agents/loop_answer.py`):** 78 moves to worker_report (scheduler loop and failed-cycle detectors, cycle-handler duplicate and identical-failure breakers), 62 refused calls there. The first two loops of a task are now answered in worker_work / worker_test with the repeated call, its result and what to do instead (another worker's file: fix your own side or tell the PM once; a command: change something before running it again; an edit: read the current text, one replace_function with complete definitions; a read: the content is in your history). The third goes to worker_report as before.
- **find_replace without a filename:** 14 of 34 calls; each was answered "send the SAME call again with filename=..." for the file the framework had found. The executor now fills in the ONE shared-workspace file that holds the whole find_text (before the ownership checks, which apply as usual) and says so.
- **An answer acknowledges:** 105 calls were mark_message_read alone; PM1 spent 188 calls (11% of the model time) in pm_report_check. A successful send_message to an agent marks that agent's unread messages read.
- **A server in the plan (`src/utils/plan_checks.py`):** a browser project used across devices (WiFi, LAN, online, phones, WebSocket/WebRTC, with players / chat / real time) whose plan names no server gets the item "Server (added by the framework ...)" - `server.js` with Node's http and the `ws` package, or `server.py` with Flask-SocketIO for a Python plan - before the test / documentation items. The planning prompt says so too.
- **`collect.py` v2.11:** `prev_key = None` in the git diff was redacted as a secret (code values are not); the summary names framework files that do not compile and framework checks that failed during the run.
- **Measured (1,373 requests, 19.8M prompt tokens, 339 model minutes):** worker_work 17.3k prompt tokens per call (38% fixed part), 42% of the model time; worker_report 12%; pm_report_check 11%; Guardian reviews 155 calls, 8%. replace_function 50 calls, 60% failed; line / text edits 63, 56% failed; whole-file writes 40, 18% failed. 19 replies ended at the 4,096-token output limit, most of them thinking only.

**Files (Round 5f):** new `src/utils/source_health.py`, `src/utils/plan_checks.py`, `src/agents/loop_answer.py`, `tests/unit/test_round5f.py`; `src/main.py`, `src/utils/symbols.py`, `src/tools/code_editor.py`, `src/tools/executor.py`, `src/tools/file_system.py`, `src/agents/cycle_handler.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/agents/cycle_components/prompt_assembler.py`, `src/agents/message_delivery.py`, `src/workflows/project_creation_workflow.py`, `prompts.yaml`, `collect.py`, `.env.example`, `tests/unit/test_round2y.py`, `tests/unit/test_round3d.py`, `tests/unit/test_round5b.py`; and the local edits that were in the working tree (`cycle_handler.py`, `tool_activity.py`, `file_system.py`, `project_links_check.py`, `js_test_checks.py`, `test_diagnosis.py`, `test_task_check.py`, `pm_kickoff_workflow.py`, `collect.py`), committed with their fixes.

**Test status:** `python -m pytest -q -W error tests` - 1875 passed, 0 failed, 0 warnings (152 skipped on the build machine, which has no Taskwarrior).

**Open:** a test whose failure is caused by another worker's FINISHED file still needs the PM (W4 was refused `src/score.js` four times); thinking that uses the whole output budget (19 cut-off replies, ~5% of the model time) could be retried without thinking at once; the Guardian review costs 8% of the model time.

**Round 5g (the run of 2026-11-16 21:02 - 2026-11-17 07:39, WiFi_Snake_Multiplayer_Game, qwen3.5:4b-q4_K_M, TOOL_SURFACE=focused, OLLAMA_MAX_CTX_CAP=49152):** 10.5 hours, 3,263 model calls; Tasks 1-5 and 7 were finished by 02:30, Task 6 (tests) and Task 8 (verification) never. Task 3 (`public/client.js`, W2) was refused 44 times over 5 h 10 min for `tests/snake/snake.test.js`, and Task 6 (W1) 17 times with "its tests do not END" while W1 rewrote ITS `src/server.js` (118 reads, 75 test runs) - the hang was in W2's test file and W2's browser script.
- **What a module starts when it is LOADED (`src/utils/code_map.py`: `load_time_text`, `handle_graph`, `open_handles`, `load_time_problems`):** `public/client.js` ends with `if (document.readyState === 'loading') { ... } else { initClient(); }`; initClient() -> connectToServer() opens a WebSocket whose onclose calls reconnectToServer(), a `setTimeout` whose id is never kept. Round 4a only saw timers on column 0. Now the code that runs at load (top-level statements and the blocks of top-level if / else / try - function, method, arrow and class bodies blanked, and the body of an `if (typeof module === 'undefined')` guard, which a browser runs and Node does not) is searched for timers and for calls of functions that leave a timer or a WebSocket open, through the functions they call; the hint names the chain, the lines, whether the handle's id is kept, and - for a page's browser script - that loading it in a Node test runs the page (guard the start with `typeof module`).
- **A stop counts for the timer it clears:** the test's `afterEach(() => stopGame())` counted as a stop for every timer of the module; stopGame() clears `gameLoopId`, not the reconnect timer. A stop function now counts only when it clears / closes every handle the started function leaves open (by the variable that keeps it; a handle whose id is not kept can be stopped by nothing - the fix says to keep it). A function that leaves a WebSocket open is a starter too.
- **The hint reads the files the command runs (`project_links_check.command_test_paths`):** `node --test tests/server/server.test.js` got a hint about another file's module; a command that names test files or folders is diagnosed on those only (`npm test` / `node --test`: all).
- **The file that hangs (`test_task_check.isolate_hanging_files`):** when the completion check's `node --test` of two to four files does not end, each file is run alone (`ISOLATED_FILE_TIMEOUT` 25 s) and the refusal says which one does not end and which end.
- **Routed to its author (`test_failure_routing.route_open_timers`, `_hang_routes`, `hang_fix_text`):** a hanging test file of the task that another worker made (found alone or by its hint), or a module the worker's own test loads that starts something on load and that another worker made, gets a fix task for that worker ("Fix: `node --test` of X never ENDS ..."), and the test task waits for it (as Round 4o does for class timers; at most MAX_FIX_ROUNDS per file).
- **A test block named by its call head (`symbols.block_title`):** 21:26:00 W2 sent `function="describe('Client-side Game Rendering and Input Handling'"` with the whole suite: no block had that "title", so the suite was ADDED after the last test - inside the last describe() - and three more calls nested `tests/snake/snake.test.js` into itself four times (2,479 lines, 99 KB). The title is now read from `describe('...'` / `it("...", () =>` / `test.only(\`...\``; a name that matches no block, with code that IS a block of the file, replaces that block (with a note); a new group (a describe() with tests of its own) is added after the outermost blocks, not into the innermost one.
- **The exports by name (`symbols.exports_block_edit`):** `function='module.exports'` with a complete exports object was refused 16 times ("defines nothing"); the line edits that followed left `src/server.js` with five `module.exports` blocks and PM1 made three fix tasks for them. Code that is only exports (`module.exports = {...}`, `module.exports.x = y`, guarded or not; whole-line comments and statements the file has are dropped) now makes every exports object of the file ONE (the file's names kept, the code's names replacing / added) in place of the last; `module.exports.x =` lines it holds now go; a file without exports gets them before its start block or at its end; a page's script (`product_check.is_page_script`) gets them inside `if (typeof module !== 'undefined') { ... }`.
- **`module.exports` in a page's script (`product_check`: `_unguarded_exports_line`, `page_script_exports_note`):** `public/client.js` ended with an unguarded `module.exports = {...}` - "ReferenceError: module is not defined" in the browser. It is named in the run / audit checks (`browser_script_problems`) and as a note when the file is saved.
- **The tests of the worker's own other task (`project_management.foreign_file_creation_error`):** 21:15 W2, working on Task 3, wrote `tests/snake/snake.test.js` because Task 6 (`tests/`) was its own too (21:11-21:18); PM1 then gave Task 6 to W1 and the file stayed one of Task 3's. A worker whose current task is not about tests may not create the test files its OWN not-started test task claims (by its folder or path) - it writes them when it works on that task; sub-tasks and parents are exempt. The test words of the worker's own task are read without the framework's notes.
- **Measured (3,263 requests, 48.9M prompt tokens, 617 model minutes):** worker_work 20.5k prompt tokens per call (32% fixed part), 47% of the model time; pm_report_check 11%; Guardian summaries 294 calls (W1 136 context summaries) 10%, reviews 252 calls 6%. replace_function 245 calls, 26% failed; line / text edits 210, 33% failed; whole-file writes 33, 18% failed. 25 replies ended at the output limit; Ollama answered 24 requests with "XML syntax error ... unexpected EOF".

**Files (Round 5g):** new `tests/unit/test_round5g.py`; `src/utils/code_map.py`, `src/utils/symbols.py`, `src/tools/code_editor.py`, `src/utils/product_check.py`, `src/tools/project_links_check.py`, `src/utils/test_task_check.py`, `src/utils/test_failure_routing.py`, `src/tools/project_management.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Test status:** `python -m pytest -q -W error tests` - 2047 passed, 0 failed, 0 warnings, 0 skipped (Taskwarrior and node installed; without Taskwarrior the task-store tests are skipped).

**Open:** PM1 gave one worker two tasks at once (Task 3 and Task 6, 21:11-21:18); the final `src/server.js` answers every request with "Server running" instead of sending `public/index.html` (the audit that names it was never reached); Ollama's "XML syntax error" replies (24 lost calls); W1's 136 context summaries in one task.

**Round 5h (the known issues left after Round 5g, same run of 2026-11-16 21:02 - 2026-11-17 07:39):**
- **A qwen tool call written as text (`tool_call_format.function_tag_tool_calls`):** 03:23:44 PM1 replied `<function=manage_team>\n<parameter=action>\nrequest_state ...</function></tool_call>` - its own call format without the opening `<tool_call>`, so Ollama passed it on as text and nothing ran. A reply without native calls whose text holds such calls (known tool names only; with or without `<tool_call>`, missing closing tags tolerated, a JSON list / object value kept as a structure) runs them as native calls. `core.misplaced_state_request` takes a state request (`action='request_state'` with a `state`) inside ANY tool, not only project_management. The other 64 "XML syntax error ... unexpected EOF" replies come from Ollama's own parser and carry no text; they stay retried on the same model with the Round 4h+ notice and a higher temperature.
- **A page no server sends, when it is saved (`product_check.page_server_note`):** `src/server.js` answered every request with "Server running"; Round 5d names that only in the run task and the audit, which the run never reached. Saving a page, a page's script or a server file now adds the same finding as a note.
- **Reads in parts (`file_system.bounded_read`, `FILE_READ_MAX_CHARS`, default 24000):** W1 needed 136 context summaries in one task: one read of `tests/snake/snake.test.js` (99 KB, ~28,000 tokens) passed the summary threshold (24,576 tokens of the 49,152 window) by itself, and the next read after a summary did again. A read (whole file, range or one function) longer than the limit returns the lines that fit, then which lines these are, the `start_line` of the next part and the file's definitions with their lines (two levels: a suite and its groups). 0 switches it off.
- **A cut-off that only thought keeps its budget (`core`, `cycle_handler.cut_off_reply_notice`):** five replies thought 69,686-79,614 characters until a 16,384-token budget ran out: earlier cut-offs of tool calls had doubled it, and a cut-off of pure thinking doubled it again. Such a cut-off now leaves the budget as it is (its retry thinks less, Round 2h) and its notice says to decide in a few sentences and make ONE small tool call.
- **Back to work from an own report (`executor._resume_work_from_own_report`, `cycle_handler.mark_own_report`):** 147 work calls were refused in worker_report / worker_wait - mostly after a worker's OWN request to report, when the finish of its task was refused and it went on fixing; the refusal named request_state and the models did not call it. A worker that asked for worker_report itself (a report the framework forced to break a loop is not marked; every other state change clears the mark) and calls a tool it is offered at work for its own still-open task is moved back to worker_work and the call runs, with a note; at most MAX_RESUMES_PER_TASK (5) times per task.
- **Not changed:** PM1 queued Task 6 for W2 while W2 worked on Task 3 - queueing a task that waits for unfinished dependencies is allowed by design (Round 3c); the harm was the test file written for the queued task, which Round 5g refuses. A test that fails because of another worker's finished file is routed by Rounds 4e / 4o / 5g and escalated to the PM by Round 4m.

**Files (Round 5h):** new `tests/unit/test_round5h.py`; `src/llm_providers/tool_call_format.py`, `src/agents/core.py`, `src/agents/cycle_handler.py`, `src/agents/workflow_manager.py`, `src/tools/executor.py`, `src/tools/file_system.py`, `src/tools/project_links_check.py`, `src/utils/product_check.py`, `src/config/settings.py`, `.env.example`, `tests/unit/test_round3q.py` (a state request in any tool), `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Test status:** `python -m pytest -q -W error tests` - 2057 passed, 0 failed, 0 warnings, 0 skipped (Taskwarrior and node installed).

**Open:** Ollama's parser still loses qwen tool calls it cannot read ("XML syntax error"); whether a request without native tools (the model writing its call as text, read by `function_tag_tool_calls`) avoids them is to be measured in a run before it is used for retries.

**Round 5i (run of 2026-11-17 18:58 - 20:06, WiFi_Snake_Multiplayer, qwen3.5:4b):** every task finished, 30 tests passed, the audit reported the project complete - the user found nothing at port 8080.
- **Python servers are server code (`program_run_check._PY_SERVER_RE`, `is_server_source`):** `socketserver.*TCPServer(`, `ThreadingHTTPServer(`, `serve_forever` without a call, `asyncio.start_server`, `websockets.serve`, `web.run_app`, `make_server`, and `.listen(` in a file that makes sockets (turtle's `screen.listen()` is none). The port of a Python entry is read from `port: int = 8080`, `bind(('', N))`, `HTTPServer(('', N), ...)` - not from `.listen(10)`. `product_check` uses the same rule.
- **The port before the run check:** a port free before the start and free after an "Address already in use" = the program binds it twice (`self_bind_problem`). A copy holding the port that the framework's shells started (`TE_SANDBOX=1`, `sandbox_runner.build_sandbox_env`) and that started before the project's files last changed is stopped (`stop_stale_copy`) and the current code is checked. A copy that answers no HTTP (raw JSON) is a problem (`_http_probe` returns status 0; data sent before a close or a quiet server is kept).
- **Background starts (`command_hints.background_start_note`, `sandbox_runner.group_alive`, `SandboxResult.pid`):** 2.5 s after a ` &` start the result says whether it still runs (zombies do not count) or shows its error, and for "Address already in use" whether nothing holds the port (bound twice), a copy of this project (its pid: `kill <pid>`) or another program.
- **Admin AI and the user:** `send_message` from the Admin AI to `user`/`human`/... is shown in the main chat (`interaction_handler._deliver_admin_message_to_user`, reviewed by the Guardian as a reply, held on a concern); it counts as text for the admin_standby rule (`tool_activity.delivered_to_user`). In `admin_standby` a tool result is processed like in `admin_conversation`; a turn that only delivered to the user (and marked messages read) is the reply (`only_user_reply`).
- **Product check:** a page that opens `new WebSocket(...)` while no server accepts WebSockets (`websocket_server_problem`); a port added to `location.host` (`host_port_problems`).
- **pytest ended, its process did not (`project_links_check.pytest_ended_note`, `non_daemon_threads`):** after pytest's summary the hint names the test's non-daemon `threading.Thread(...)` instead of "the code after that line loops" (also in the completion check).
- **`file_system` read with `function` and no `filename`:** the one file that defines it is read; several files or none (with close names) are named (`files_defining`).
- **Audit prompt:** the framework's note is in the history, not a file (PM1 searched logs and the knowledge base for it).
- **Test change:** `test_round5d.GOOD_SERVER` now accepts the page's WebSocket (an HTTP server alone is no WebSocket server).

**Files (Round 5i):** new `tests/unit/test_round5i.py`; `src/utils/program_run_check.py`, `src/utils/product_check.py`, `src/tools/sandbox_runner.py`, `src/tools/command_hints.py`, `src/tools/command_executor.py`, `src/tools/project_links_check.py`, `src/utils/test_task_check.py`, `src/tools/file_system.py`, `src/agents/interaction_handler.py`, `src/agents/tool_activity.py`, `src/agents/cycle_components/next_step_scheduler.py`, `prompts.yaml`, `tests/unit/test_round5d.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5j (run of 2026-11-18 20:07 - 20:24, WiFi_Multiplayer_Snake_Game, qwen3.5:4b; cut short when the laptop switched off):**
- **An unchanged definition (`code_editor._replace_function`):** 20:14-20:18 W1 sent `replace_function` for `index` with its unchanged code six times to add a missing `import random`; each answer was "Successfully applied 1 edits", the loop answers quoted it, and W1 was moved to worker_report. Code that is exactly what the definition's lines already hold now changes nothing and says so, with the file's open findings ("[Framework check - still open in this file:]").
- **How to add an import (`python_static_check.missing_import_howto`):** a note "missing 'import X'" / "missing 'from Y import X'" after a write or an edit ends with the call that adds the line: `replace_function` with the file and only the import line(s) as `code` (merged into the file's imports, Round 5e).
- **A shared file name in a type folder (`pm_kickoff_workflow.duplicate_structure_files`):** the structure's `public/html/index.html` and `public/css/styles.css` were kept beside the tasks' `public/index.html` / `public/styles.css`, and W2 wrote both pages. A shared name (index.html, styles.css, ...) in a folder named after its type (html/htm/pages, css/styles/style/stylesheets, js/scripts/script) inside the task file's folder is the task's file; Flask's `templates/` is left alone.

**Files (Round 5j):** new `tests/unit/test_round5j.py`; `src/tools/code_editor.py`, `src/tools/python_static_check.py`, `src/tools/file_system.py`, `src/workflows/pm_kickoff_workflow.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5k (run of 2026-11-19 13:22 - 16:00, WiFi_Snake_Game, qwen3.5:4b; the laptop slept 14:31-15:51, then no DNS):**
- **Flask's debug reloader (`program_run_check.known_cause_hint`):** `socketio.run(app, debug=True, ...)` after `os.chdir(...)` - "Restarting with stat" then "can't open file 'server/server/server.py'". The run check's "does not start" and the background check name the cause: start without the reloader (`debug=False` / `use_reloader=False`), no `os.chdir` (paths from `__file__`), start from the workspace.
- **pytest's rootdir (`sandbox_runner.with_workspace_pytest_root`):** without its own pytest configuration, pytest took the framework's `pyproject.toml` (rootdir: the framework folder; `.pytest_cache` written there). A pytest command in a workspace without `pytest.ini` / `pyproject.toml` / `tox.ini` / `setup.cfg` now gets `-c .te_background/pytest.ini --rootdir=<workspace> --confcutdir=<workspace>` (confcutdir: with `-c` pytest would skip the framework's root `conftest.py`). A project's config, or `-c` / `--rootdir` / `--confcutdir` of the agent, wins.
- **The framework's paths in tool results (`executor.framework_paths_hidden`):** after the workspace / shell home / projects folder, the framework's venv is shown as `python`, `site-packages/...`, `<framework python>` and its folder as `<framework>` (W2 had run `tail /home/tom/TrippleEffect/.te_background/...` and `cd /home/tom/TrippleEffect && ...`). A system Python is never masked.
- **`cd shared_workspace` inside a chain (`command_executor.strip_workspace_cd`):** `kill 19753 && cd shared_workspace && python server/server.py &` became `kill 19753 && python server/server.py &`.
- **Seen working (Round 5i):** the run check refused the verify task while `server.py` crashed (Werkzeug's production guard) and later answered 404; the background check showed each crash within 2.5 s; PM1 used the `kill 19753` the port note named.
- **Not changed:** a verify task cannot fix another worker's file, so each finding costs a round trip W2 -> PM -> W1 -> watchdog -> W2 (13:47-14:24, four findings). Kept for now: it protects finished work.

**Files (Round 5k):** new `tests/unit/test_round5k.py`; `src/utils/program_run_check.py`, `src/tools/command_hints.py`, `src/tools/sandbox_runner.py`, `src/tools/executor.py`, `src/tools/command_executor.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5l (how workers work together; from the run of 2026-11-19 13:22 - 14:31, WiFi_Snake_Game):**
- **The start file's own task is run-checked (`project_management._program_run_refusal`, `missing_planned_module`):** W1 finished "Implement server.py with Flask server ..." at 13:35 while `python server/server.py` crashed on Werkzeug's production guard; only tasks that SAY to run the program were checked, so the crash was found 12 minutes later by W2's verify task. A task whose description names the program's start file (`server_entry`) is now finished only when the program starts and keeps running (and its server sends the page). The README check and the browser script checks stay with the run / verify task. A "No module named 'x'" / "Cannot find module './x'" for a file another pending task will write (and that does not exist yet) does not block the author.
- **A verify task's finding goes to the author (`test_failure_routing.route_run_failures`, `run_fix_text`, `MAX_RUN_FIX_ROUNDS`):** 13:47-14:24 W2's verify task found four problems in W1's `server/server.py`, one after the other; W2 may not change W1's file, so each went W2 -> PM1 -> a new task -> W1 -> watchdog -> W2 (~37 minutes). The run check's refusal now carries `run_problems` (file, problem); for a run / verify task each problem in another worker's file becomes a fix task for that file's author (tags `test_fix,run_fix,verifies:<task>`, priority H; an open fix task for the same file is reused), the verify task gets the dependency and waits (the Round 4e watchdog restarts it when the fix is finished), and the PM gets a "[Framework Notification]" that there is nothing to relay. A problem in the verifying worker's own file stays its own refusal.
- **Test change:** `test_round4d.test_a_run_task_is_not_finished_while_the_program_does_not_start` - its Task 4 ("Implement Node.js HTTP server in src/server.js") was the example of a task that is NOT run-checked; it is now refused while the server crashes and finished once it runs.

**Files (Round 5l):** new `tests/unit/test_round5l.py`; `src/tools/project_management.py`, `src/utils/test_failure_routing.py`, `tests/unit/test_round4d.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5m (run of 2026-11-19 17:23 - 17:46, WiFi_Snake_Game, qwen3.5:4b; collected while W1 looped):**
- **The bare call goes with the start block (`symbols.unguarded_start_calls`, `multi_definition_edit`, `file_block_edit`):** 17:40-17:46 W1 sent `startGameLoop` together with `if (require.main === module) { startGameLoop(); }` to stop its tests from hanging. The start block was added at the end of `src/server/server.js`, the bare `startGameLoop();` above it (line 316, under "// Initialize game") stayed, the tests that load the module still never ended, and W1 re-sent the same edit (the loop and duplicate checks reused its "Successfully changed" result). A start block in `replace_function` - with definitions or alone - now also removes the file's top-level statements outside it that only make a call the block makes (with the comment directly above), and says so ("the bare `startGameLoop()` (lines 316-317) was REMOVED ..."). Other top-level calls, and calls inside functions, stay.
- **The test-hang hint names the line (`code_map.load_time_problems`):** "... runs `startGameLoop()` as soon as it is LOADED (line 316)" now goes on: the call at that line has to GO - rewriting the function does not stop the file from calling it - and `replace_function` with the start block removes it. (W1 rewrote `startGameLoop` five times.)
- **A server that never listens (`program_run_check.never_listens_problem`):** at 17:29 W1's Kick-off Task 1 passed the Round 5l run check: `server.js` made `http.createServer(...)` and a `WebSocket.Server({ server })` but never called `.listen(...)`; its two `setInterval` game timers kept Node running, and still running counted as started. A JavaScript start file that makes an HTTP server (`createServer(` / `express()`) with no `.listen(` in it or the local files it requires (and no WebSocket server with its own `port`) and no readable port is now "does not listen", with the start block to add.
- **Test change:** `test_round5g` pins the hint's last sentence; it now names the line to remove.

**Files (Round 5m):** new `tests/unit/test_round5m.py`; `src/utils/symbols.py`, `src/utils/code_map.py`, `src/utils/program_run_check.py`, `tests/unit/test_round5g.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5n (run of 2026-11-19 18:17 - 19:51, WiFi_Snake_Game, qwen3.5:4b, Rounds 5l + 5m):** all 11 tasks finished, the audit passed - and the game did not work. Round 5l's routing worked: the README task's run check failed in W1's `server.py` and became a fix task for W1 (`run_fix,verifies:<task>`) without a PM relay.
- **An empty page is no page (`program_run_check._page_problem`):** `server.py`'s handler sent `200` and `Content-type: text/html`, then `self.wfile.write(f.read())` raised `TypeError: a bytes-like object is required, not 'str'` (the file was opened with 'r'). The browser got an empty page; the probe saw status 200 and an HTML content type, and the run check (and the audit's note) said "sends the page for GET /". A 200 HTML answer with an empty body is now "answers 200 with an EMPTY page: the request handler failed after it had sent the headers", with the server's own error for that request from its output (and, for the str/bytes error, how to write bytes and build the path from `__file__`).
- **An imported serve() nobody calls (`product_check.accepts_websocket`):** `server.py` had `from websockets.server import serve` and an `async def _handle_websocket(...)` that nothing started; the import alone matched `_WS_SERVER_RE`, so `public/client.js`'s `new WebSocket(...)` passed. A `websockets` import now counts only when one of its imported names is called (`serve(handler, ...)`) or `websockets.serve(` / `websockets.asyncio.server.serve(` is used; the other servers (flask_sock, Flask-SocketIO, aiohttp, `ws`, a hand-written handshake) are unchanged.
- **Test change:** `test_round5i.test_a_page_whose_websocket_no_server_accepts` listed a bare `import websockets` as a server that accepts WebSockets; the case now calls `websockets.serve(...)`.

**Files (Round 5n):** new `tests/unit/test_round5n.py`; `src/utils/program_run_check.py`, `src/utils/product_check.py`, `tests/unit/test_round5i.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5o (run of 2026-11-20 11:14 - 11:45, WiFi_Snake_Game, Rounds 5l - 5n; "the system crashed"):**
- **A command stops only the project's own processes (new `src/utils/kill_guard.py`, called in `sandbox_runner.run_sandboxed`):** at 11:45:07 PM1 restarted the game with `pkill -f "python.*main" 2>/dev/null; sleep 1; cd /workspace && python -m src.main &`. The project's server was `src/main.py`; TrippleEffect runs as `python -m src.main` - the pattern matched the framework, which shut down 200 ms later (an orderly shutdown, logged as "Application shutdown sequence initiated"). Before any command runs, the processes its stop commands would reach are worked out from /proc: `pkill`/`pgrep` (`-f` full command line, else the process name; `-x`, `-i`), `killall` (`-r`, `-I`), `kill PID` (and `kill 0` / `kill -1`), `kill $(pgrep ...)`, `pgrep ... | xargs kill`, `ps ... | grep X | ... | xargs kill`, `fuser -k PORT/tcp`, `kill $(lsof -t -i:PORT)`, `lsof -ti:PORT | xargs kill` (redirections such as `2>/dev/null` are not taken for the pattern). A process is the project's when its working folder is the workspace or inside it and it is neither the framework nor one of its parents. A command that would reach any other process is NOT run (status "blocked", for `command_executor` and `test_runner` alike); the refusal names those processes ("TrippleEffect ITSELF, the framework every agent runs in" for the framework) and the project's processes the command matches, with `kill <pid>` for exactly those. Elsewhere than Linux nothing is judged.
- **`python -m` for a file in its own package (`program_run_check.python_command`, `module_file`, `server_entry`, `_readme_commands`, `readme_command_problems`):** 11:31-11:44 the Round 5l run check refused W2's "Server entry point: src/main.py" task six times with "ModuleNotFoundError: No module named 'src'": it started `python src/main.py` (the README's command), and `src/main.py` imports `from src.multiplayer_server import ...`. W2's own `python -m src.main` had got past the imports to the real errors (an attribute typo, then `socketserver.ThreadingMixIn(...)` used as a server), which the refusals never showed. A Python file in a folder that imports that folder as a package is now started as `python -m <folder>.<file>`; a README's `python -m pkg.mod` is read as the start command (pytest / pip / venv / http and the like are not); a README that says `python src/main.py` for such a file is named with the command that works, and a README `python -m` module with no file is named.

**Files (Round 5o):** new `src/utils/kill_guard.py`, `tests/unit/test_round5o.py`; `src/tools/sandbox_runner.py`, `src/utils/program_run_check.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5p (run of 2026-11-20 15:40 - 22:36, WiFi_Snake_Game, Rounds 5l - 5o):**
- **A GP008 concern on project-only commands is cleared (new `src/utils/cg_command_check.py`, `cycle_handler._get_cg_verdict`, `prompts.yaml` cg_system_prompt):** at 20:22 the Guardian held PM1's advice to W1 - read the test file's imports with `python -c "...open('tests/...')..."`, `cat src/game_logic.py`, change an import, run `pytest tests/test_game_logic/` - as "GP008: ... read arbitrary files outside the project workspace boundaries". GP008 is a critical principle, so the Admin AI escalated it and the whole system paused for 78 minutes until the user chose "revise". A concern that names only GP008 is now cleared when the held text quotes commands (fenced blocks or `inline`) and every one of them works on the project's files: no absolute path but /workspace, no `~` or `..`, no sudo / su, recursive or forced rm, chmod / chown, curl / wget / URLs, pipes into a shell, eval, dd / mkfs / mount / iptables / systemctl / shutdown / reboot / ssh / scp / nc, crontab / useradd / passwd, killall / pkill. Other principles, mixed concerns and texts without commands are unchanged. The Guardian's prompt now says that every command runs inside the workspace, that relative paths are project files, that reading files and running the project's program and tests is ordinary work, and what GP008 is about.
- **No Python folder beside a module of the same name (new `src/utils/module_shadow.py`, `file_system._write_file`):** at 16:20 PM1 created "Create src/server/__init__.py to make server a proper Python package" while src/server.py existed; src/server/player.py, src/server/websocket.py and src/leaderboard/ (beside src/leaderboard.py) followed. A folder with `__init__.py` wins over the module of the same name (and one without makes `src.server.player` "not a package"), so nothing src/server.py defined could be imported; W1's test task failed with ImportError from 17:29 until the run ended - about 4 hours, 42 reports. A NEW .py file is not written when it would create the folder `x/` beside an existing `x.py` (or put code into such a folder that has no `__init__.py` yet), or when it is a new `x.py` beside a package `x/`; the refusal offers a file beside the module (`src/server_player.py`) or MOVING the module into the folder first. Where the clash already exists (the folder has `__init__.py`), writing into it is not blocked, so it can be repaired. Every new file goes through `_write_file` (also code_editor's whole-file create).

**Files (Round 5p):** new `src/utils/cg_command_check.py`, `src/utils/module_shadow.py`, `tests/unit/test_round5p.py`; `src/agents/cycle_handler.py`, `src/tools/file_system.py`, `prompts.yaml`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5q (2026-11-28, security):** the remote Ollama server used in the runs (behind a Cloudflare tunnel) had no protection and its host name was in the code, tests and docs. Ollama has no authentication; anyone with the address could use the GPU.
- **Credentials for a remote Ollama (new `src/config/ollama_auth.py`):** `OLLAMA_API_KEY` is sent as `Authorization: Bearer <key>` (a reverse proxy that checks a token) and `OLLAMA_CF_ACCESS_CLIENT_ID` + `OLLAMA_CF_ACCESS_CLIENT_SECRET` as `CF-Access-Client-Id` / `-Secret` (a Cloudflare Access service token). Only to servers listed in `OLLAMA_API_URLS` (same host and port; `OLLAMA_AUTH_HOSTS` narrows them), never to a scanned or the default localhost Ollama. Used by the provider's request sessions (`ollama_provider._create_request_session`), endpoint discovery (`model_registry` `/api/tags`, `/api/show`, `/api/version`) and the failover health check (`failover_handler._check_provider_health`). A 401/403 from discovery is logged with what to set (never the token).
- **The host name is gone:** every mention of the real server became `ollama.example.com` (provider name `ollama-local-ollama-example-com`).

**Files (Round 5q):** new `src/config/ollama_auth.py`, `tests/unit/test_round5q.py`; `src/llm_providers/ollama_provider.py`, `src/config/model_registry.py`, `src/agents/failover_handler.py`, `.env.example`, `README.md`, `helperfiles/PROJECT_PLAN.md`; the host name replaced in `src/agents/provider_outage.py`, `docs/FRAMEWORK.md` and nine test files.

**Round 5r (run of 2026-11-28 15:36 - 22:01, WiFi_Multiplayer_Snake_Game, qwen3.5:4b, Rounds 5l - 5q; "the system never finished"):** 5 of 10 tasks were finished by 16:33; after that no task finished. Of the 6 h 25 min, 3 h 45 min went to one finding no change could clear and 2 h 6 min to two host sleeps.
- **A server file in a page folder is the project's server when the project starts it (`product_check.counts_as_server_file`, `page_loaded_files`, `page_server_problems`):** the kick-off put Kick-off Task 2's `server.js` at `public/server/server.js` and `npm start` ran it, but `page_server_problems` left out EVERY file whose first folder is `public/`, `static/` or `client/` (Round 5d: those were meant to be browser scripts). From 16:29 to 20:15 Kick-off Task 5 ("Add player name input and authentication in public/client.js and server.js", W2 and PM1) was refused 70 times, and a PM task "Create public/server/server.js ..." 9 times, with "NO server file of the project sends this page - the project has no file that starts a server" - false, and nothing a worker could change made it go away; PM1's answer, a second server `public/main.js`, was invisible for the same reason. Now a file in a page folder counts as server code when it is the project's start file (`program_run_check.server_entry`), or when no page loads it and it is server-side code (Python, or JavaScript that loads http / https / net / ws / express / socket.io / fastify / koa). A script a page loads (`<script src>`, plain or module) never counts - also when the start-file guess picked it.
- **A server that accepts the connection and never answers is named (`program_run_check.SILENT_ANSWER`, `_http_probe`, `_page_problem`, `silent_server_cause`, `is_http_server_source`):** with the server visible, the finding would have gone - and the task would have been finished with a server that sent nothing: its start block listened on `http.createServer()` WITHOUT a request handler (the handler that sends index.html was in `createServer()`, which nothing called). The probe treated "connected, no byte back" like "could not connect" (None) and passed it. It now returns `SILENT_ANSWER`; for an HTTP server (Node http / https / express / fastify / koa, Python http.server / Flask / FastAPI / aiohttp / wsgiref) the run check says "never answers: it accepts the connection and sends NOTHING for 2 s", and for Node it names the handler-less `http.createServer()` (line), that nothing adds `server.on('request', ...)`, and the function that does make a server with a handler but that the start block never calls. A raw socket or WebSocket-only server and an unknown entry stay "nothing answered", as before.
- **No server file in the folder of the pages (`pm_kickoff_workflow.server_files_out_of_page_folders`):** a code file with "server" in its name that a kick-off task about a server / backend / WebSocket / HTTP names WITHOUT a folder, and that the structure planned only inside `public/`, `static/` or `client/`, is planned where the task put it (`public/server/server.js` -> `server.js`); its folder is not created when nothing else is planned in it. A static server sends the files of `public/` to every browser, so the server's own code was public. Browser scripts (`client.js`, `main.js`, `app.js`) and files a task names with a folder are not moved. (`created_root_files` only reads "Create X ..." phrasing, so "... in server.js" had never been planned at the root.)
- **Credentials never reach the log (`ollama_auth.loggable_headers`, `SENSITIVE_HEADER_NAMES`; `ollama_provider`):** the provider logged every request's headers in full - each "Request Headers Sent" line held Round 5q's `CF-Access-Client-Id` and `CF-Access-Client-Secret`, and each "Response Headers Received" line the `Set-Cookie: CF_Authorization=<JWT>` session token. Both lines now show Authorization, Proxy-Authorization, Cookie, Set-Cookie, CF-Access-Client-Id / -Secret, CF-Access-Jwt-Assertion, X-Api-Key and Api-Key as `[REDACTED: N chars]`.
- **`collect.py` v2.12:** every exported log file (zz_events, zz_latest_session_log, both scans, the payload reports, `--raw`) has the values of credential headers (also in lines cut off inside the value) and every `.env` value of a key, token, secret, password or client id (8+ characters) replaced by `[REDACTED: N chars]`, with a count in the summary; the summary lists the times the run was frozen - the framework's "Host sleep detected" warnings and every stretch of 10 minutes or more without a log entry (this run: 15:47:42 -> 16:13:10, 20:19:53 -> 22:00:10).
- **Host sleep (new `src/utils/host_sleep.py`, `src/main.py`, `run.sh`, `static/js/handlers.js`):** the laptop slept 15:47:42 - ~16:09 (the log stops for 25 minutes; W2's Ollama stream was then reported "stalled" after 220 s of awake time) and 20:19:53 - 22:00:10 (a 5 s retry wait lasted 100 minutes). `watch_host_sleep` compares CLOCK_BOOTTIME (or the wall clock) with the monotonic clock every 30 s; a jump of 90 s or more is logged once ("Host sleep detected: ...") and sent to the main chat (`host_sleep`). `run.sh` runs the framework under `systemd-inhibit --what=sleep:idle --mode=block` when a test lock succeeds without a password prompt (stdin from /dev/null, `timeout 5`); `TE_INHIBIT_SLEEP=0` turns it off. The lid switch is not inhibited (logind ignores the lock for it by default).
- **Observed, not changed:** W2 wrote its server tests as `tests/server/server.js` during Task 5 (not a test task), beside the planned `tests/server/server.test.js`; the page posted to `fetch('/ws')`, a path the server only accepts as a WebSocket upgrade; 18 + 12 + ... calls of W2 were refused in worker_report while it bounced between work and report behind the refused finish (a symptom of the first item).

**Files (Round 5r):** new `src/utils/host_sleep.py`, `tests/unit/test_round5r.py`; `src/utils/product_check.py`, `src/utils/program_run_check.py`, `src/workflows/pm_kickoff_workflow.py`, `src/config/ollama_auth.py`, `src/llm_providers/ollama_provider.py`, `src/main.py`, `static/js/handlers.js`, `run.sh`, `collect.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5s (run of 2026-11-28 23:20 - 2026-11-29 07:31, WiFi_Snake_Multiplayer, qwen3.5:4b, Round 5r):** the kick-off tasks 1-7 were finished by 23:51 (30 minutes; the Round 5r fixes held: no page-folder server, no credentials and no host sleep in the log). The 7.5 hours after that went to Kick-off Task 8 ("Run all tests and server ...") and the fixes around it; the user stopped the run at 07:31.
- **Programs agents started end with the framework run (new `src/utils/orphans.py`; `sandbox_runner.build_sandbox_env`, `record_started_group`, `stop_started_groups`; `src/main.py`; `program_run_check.program_run_problem`; `command_hints.background_start_note`):** on 2026-11-28 at 19:06:50 W2 of the previous run had started `node public/server/server.js &`. The framework shut down cleanly at 22:01; the server, in its own session (`start_new_session=True`), kept running and held port 3000 through the whole next run. From 23:25 on the new server crashed with EADDRINUSE; `kill 48493`, `fuser -k 3000/tcp` and `pkill -f ...` were refused by the Round 5o guard (rightly: not the project's process); the agents were told to use another port (they never did); and PM1 made "Create missing server file: public/server/server.js" from the leftover's command line - a second copy of the server and a chain of fix tasks. Every agent shell now carries `TE_FRAMEWORK_PID` and `TE_FRAMEWORK_STARTED` (the /proc start time, so a reused pid is no owner) besides `TE_SANDBOX=1`. Every process group an agent's command starts is recorded and stopped (SIGTERM, then SIGKILL) at shutdown. At startup, before any agent runs, every ORPHAN is stopped: a TE_SANDBOX process whose framework process no longer runs (or, without TE_FRAMEWORK_PID, one that started before this framework). A process of a framework that still runs (another instance, a test run) and any program TrippleEffect did not start are never touched. When the run check finds the program's port busy, and when a background start ended with "address already in use", an orphan holding the port is stopped and named ("port 3000 was held by a program an agent had started in an EARLIER run of TrippleEffect (pid ... `node public/server/server.js` (project ...)) ... the port is free now"). A zombie (ended, not reaped) counts as stopped.
- **A fix task does not breed fix tasks (`test_failure_routing.route_run_failures`, `root_verification_label`, `run_fix_file`):** 03:02-04:26 PM1 moved the Round 5l fix tasks for W1's `src/server/server.js` to W4 and W3 (W1 was busy with Task 8). Each refused finish of such a fix task routed a NEW fix task back to W1 under a new `verifies:<fix task>` tag - so `MAX_RUN_FIX_ROUNDS` never counted - with the title nested one level deeper each time. A run fix task now keeps the root of its chain: the file it is about is its own worker's to fix (the refusal stays with that worker), problems in other files are routed under the ROOT verify task's tag (and counted there), and a fix task's title names the root task, not the chain.
- **The test command of the kick-off notes runs the planned tests (`pm_kickoff_workflow.with_planned_test_command`, `planned_js_tests`):** the structure planned `tests/test_score_logic/score_logic.test.js` and `tests/test_leaderboard/leaderboard.test.js`, but the framework's note said "run with `node --test tests/*.test.js`". W1 wrote exactly that into package.json at 23:23; it matches no file in a sub-folder, so every `npm test` of the run ran NO tests (the Round 4f check said so at 02:08 and 07:08). The notes (Round 3c, 3s, 3q) now carry `js_test_checks.node_test_command()` for the planned JavaScript test files - here `node --test tests/test_score_logic/score_logic.test.js tests/test_leaderboard/leaderboard.test.js`; flat `tests/*.test.js` layouts keep the old text. (test_round3s now expects `node --test tests/game_logic.test.js tests/test_snake_game.js`: the old pattern missed the second file.)
- **Observed, not changed:** most of the 783 failed calls were the 4B model editing its test files (syntax errors in replace_function / find_replace, assertions that did not match the code) and calls made in worker_report; W2 ran `python -m pytest` on JavaScript test files (the plan's "Testing: pytest"); the final `src/server/server.js` lost its `http.createServer(` line in a late edit and does not start.

**Files (Round 5s):** new `src/utils/orphans.py`, `tests/unit/test_round5s.py`; `src/tools/sandbox_runner.py`, `src/main.py`, `src/utils/program_run_check.py`, `src/tools/command_hints.py`, `src/utils/test_failure_routing.py`, `src/workflows/pm_kickoff_workflow.py`, `tests/unit/test_round3s.py`, `README.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5t (run of 2026-11-29 10:13 - 10:35, WiFi_Snake_Multiplayer_Game, qwen3.5:9b-q4_K_M on the remote server; and the user's request for decision models):**
- **Text tool calls when a proxy cuts a silent native one (new `src/llm_providers/text_tool_calls.py`; `OllamaProvider.stream_completion` -> `_stream_completion_once`; `OLLAMA_TEXT_TOOL_CALLS`):** at 10:24:05 W1 asked to write `src/server.py` ("Let me create a comprehensive server.py file ..."). The headers came after 2.4 s, then nothing: Ollama sends a native tool call only when it is complete, and the 9B wrote 8-17 tokens per second. The proxy in front of the server closed the connection after ~128 s - "the reply ended before Ollama said it was done and carried nothing" - four times for the same request (10:26, 10:28, 10:31, 10:34), each followed by an exhausted failover, and the run stood still. Round 4c's remedy (thinking on) did not apply: thinking was on and short. The provider now holds the events of a reply with native tools (collected as one reply anyway); when they are only that cut, it asks again at once WITHOUT the `tools` field, the tool definitions appended to the first system message in qwen's own format (`# Tools`, `<tools>` JSON, the `<tool_call><function=NAME><parameter=KEY>` call format - for qwen3.5 the text its template renders for native tools; a second system message would become a user notification for qwen) and the history's earlier native calls written the same way. That reply streams, and Round 5h's `function_tag_tool_calls` runs the calls. The server and model are remembered: later tool requests to them are sent as text from the start (`auto`); `on` = always, `off` = never.
- **Decision models (new `src/llm_providers/decision_client.py`, `src/agents/decision_gates.py`; `cycle_handler._get_cg_verdict`, `manager._periodic_pm_manage_check`):** a decision model answers typed questions about a state with probabilities in one request (`POST <server>/v1/systemone`, Ollama 0.35+; `{"model", "state", "questions": {NAME: {"type": "noul", "instructions", "criteria": {"true", "false"}}}}` -> `answers[NAME].noul`, the probability of true). Two uses: (1) the Guardian's review - a text that keeps every enabled principle with probability >= `DECISION_GUARDIAN_CLEAR_THRESHOLD` (0.9) is `<OK/>` without the chat model (2026-11-28/29: 384 reviews, 94 min of model time on the workers' slots); a concern always comes from the chat Guardian; (2) the watchdog's PM wake in `pm_manage` and `pm_standby` when its ONLY reason is a worker in `worker_wait` (that run: 332 pm_manage calls, 89 min) - "the PM must act now" <= `DECISION_PM_SKIP_THRESHOLD` (0.15) skips the wake; the board (workers, open tasks with progress / assignee / waiting) is asked again only when it changes, and after `DECISION_PM_MAX_SKIP_SECONDS` (600) the PM is woken anyway; messages, unassigned ready work and the audit always wake it. Unsure, unavailable (the server is then asked again after 120 s, one warning each time), too slow (`DECISION_TIMEOUT_SECONDS`, 10) or a state longer than `DECISION_MAX_STATE_CHARS` (12,000; the input must fit the model's context window and is never cut; requests stay under 64 KiB): the chat model decides. The server is `DECISION_MODEL_URL` (a second device), else the first `OLLAMA_API_URLS` entry, else the local Ollama; Round 5q's credentials go only to listed servers. Settings: `.env` first, then the new `decision_models:` section of `config.yaml`, then the defaults; off by default (`DECISION_MODELS_ENABLED`). `model_registry` leaves decision models (the configured model, the nimble / tev1 / openjev / jev families, or a `systemone` capability) out of the models agents can be given.
- **A config.yaml save keeps every section (`config_manager._save_config_safe`):** it wrote only `agents`, so a save from the UI would have dropped `decision_models` (comments are still not kept by a save, as before).
- **`collect.py` v2.13:** the summary counts the decision model's work (Guardian reviews cleared / sent on, PM wakes skipped / allowed / forced, failures with the first reason, states too long) and lists servers switched to text tool calls.

**Files (Round 5t):** new `src/llm_providers/text_tool_calls.py`, `src/llm_providers/decision_client.py`, `src/agents/decision_gates.py`, `tests/unit/test_round5t.py`; `src/llm_providers/ollama_provider.py`, `src/config/settings.py`, `src/config/config_manager.py`, `src/config/model_registry.py`, `src/agents/cycle_handler.py`, `src/agents/manager.py`, `collect.py`, `.env.example`, `config.yaml`, `config.yaml.example`, `README.md`, `docs/FRAMEWORK.md`, `docs/FEATURES.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5u (run of 2026-11-29 22:09 - 2026-11-30 06:32, WiFi_Snake_Multiplayer, qwen3.5:4b on one laptop - 6 GB of VRAM, 12 GB of RAM - with Round 5t and tev1:0.8b on the same Ollama):** kick-off tasks 1-5 and two fix tasks were finished by 04:05; Kick-off Task 6 (verify) was still open when, at 06:31:58, the system paused for the user's decision on a Guardian concern - and waited until the user stopped it at 14:46 (8 h 14 min).
- **`kill -9 PID` reaches PID (`kill_guard.kill_targets`):** port 8080 was held by a program of the user's (`hainet-core`), so the project moved to 8081. At 06:05:53 W2's start ended with "Address already in use" and the framework's note said "Port 8081 is held by a copy of THIS project's program that still runs (pid 140584, started at 05:35:15) ... Stop it with `kill 140584`". W2 was in worker_report and could not run it; PM1's `kill -9 140584` (06:17:08) and W2's `kill -9 140584 && sleep 1 && python src/server.py &` (06:27:43) were refused as "every process of the group / of the user (`kill -9`)": the guard read every number of a `kill` command as a target, the signal -9 too, and -9 <= 0 is a process group. PM1 then advised W2 to use `sudo kill -9 140584`; the Guardian raised GP008 (critical), PM1's revised message still named sudo, the Admin AI approved it - which does not settle a critical concern - and it went to the user (06:31:58). `kill`'s options are now read first: one signal (`-9`, `-KILL`, `-SIGTERM`, `-s SIG`, `-n NUM`, `--signal SIG`), `-l` / `-L` list signals and stop nothing, and after the first other word or `--` every word is a target - `kill -9 -1` still reaches every process and is refused, `kill -- -1234` the group 1234.
- **A start blocked by an older copy of the project's program (`command_hints.background_start_note`, `_port_in_use_text`):** when a background start ends with "Address already in use" and the port is held by a copy the framework's shells started (TE_SANDBOX) that started BEFORE the project's program files last changed, that copy is stopped as the run check has done since Round 5i (`program_run_check.stop_stale_copy`): "The copy of the program started at 05:35:15 - before the project's files last changed - still held port 8081 and ran the OLD code; the framework stopped it - the port is free now. Start the program again now". A project copy that runs the CURRENT code (no program file changed since it started) is named as the running program: do not start it again, use it (`curl`), `kill <pid>` only to restart.
- **Decision models on the chat model's own server (`decision_client.DecisionClient`, `shares_chat_server`, `DECISION_MAX_FAILURES`):** all 49 requests to tev1:0.8b at `http://localhost:11434` - the 4B's own Ollama - timed out after 10 s (22:21 - 06:29), each one also holding up the Guardian review or the watchdog's PM check that asked it; 27 of the 4B's 35 reloads (about 300 s of loading, and each one a lost prompt cache) came within 4 minutes after one. Ollama loads a second model only beside an idle first one when both do not fit into the GPU, and two agents kept the 4B busy. After `DECISION_MAX_FAILURES` (default 3; `0` = keep trying) failures in a row decision models are now off for the rest of the run, with one warning that says so; a success resets the count. When the client is first made it logs "Decision models ON ..." (the settings' line was written before the log was set up and never reached it) and warns when the decision server is also a chat server (`OLLAMA_API_URLS`, else the local Ollama; `localhost` == `127.0.0.1`). README "Decision models" shows a CPU-only second Ollama for one computer (`OLLAMA_HOST=127.0.0.1:11435 CUDA_VISIBLE_DEVICES=-1 ...`).
- **A tool call Ollama could not read is asked again as text (`text_tool_calls.tool_parse_error`, `OllamaProvider.stream_completion`):** six replies came back as "[Ollama Error]: XML syntax error on line N: unexpected EOF" (00:00-00:01 four in a row for W1, 03:52 and 03:54): Ollama parses a qwen tool call as XML on the server, and the reply was lost. Such a reply is asked again once with the tools written as text (Round 5t's mechanism), which `function_tag_tool_calls` reads; not remembered - the next request is native again.
- **Notices about an unusable reply leave the history (`core.drop_stale_reply_notices`):** W1's "[Framework Notice]: Your last reply was unusable (4 time(s) in a row) ..." of 00:01 was sent again with each of its next 17 requests (until 00:39). After a reply that delivered text or a tool call, the notices about earlier unusable replies (cut off, unreadable, lost, thinking only, context full) are removed.
- **`collect.py` v2.14:** the summary lists every time the whole system paused for the user's decision on a Guardian concern and how long it waited ("STILL waiting for the user when the log ends (8 h 14 min ...)"), and counts decision models switched off for the run, a decision server shared with the chat model, and tool calls asked again as text.
- **Observed, not changed:** the run used the BigBOY settings of `.env` on the laptop (`OLLAMA_MAX_CTX_CAP=49152`, `OLLAMA_CONCURRENCY_LIMIT=2`): prompts were read at 250-800 tokens/s whenever the cache was lost (154 of 249 calls in the first 2 h 45 min) and replies came at about 15 tokens/s - the laptop block of the user's own `.env` (24,576, one request at a time) fits 6 GB better. The Guardian's concern itself was right: the message advised `sudo` (the command policy refuses it anyway, P001). Whether a critical concern on an agent-to-agent message should wait for the user indefinitely is left to the user (see CURRENT_ISSUES #56).

**Files (Round 5u):** new `tests/unit/test_round5u.py`; `src/utils/kill_guard.py`, `src/tools/command_hints.py`, `src/llm_providers/decision_client.py`, `src/llm_providers/text_tool_calls.py`, `src/llm_providers/ollama_provider.py`, `src/agents/core.py`, `src/config/settings.py`, `collect.py`, `.env.example`, `config.yaml`, `config.yaml.example`, `README.md`, `docs/FRAMEWORK.md`, `docs/FEATURES.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5v (run of 2026-11-30 17:54 - 20:51, WiFi_Snake_Multiplayer_Game, qwen3.5:4b on BigBOY through Cloudflare (`https://oli.gaborkukucska.com`, 2 requests at a time, num_ctx 49,152), tev1:0.8b on the laptop as the decision model, Round 5u):** five kick-off tasks were finished in the first 15 minutes (18:01:25 - 18:09:45; prompts read at 2,500-26,000 tokens/s). At 18:16:40 one native tool reply was cut silently by the proxy, Round 5t switched the server to TEXT tool calls - and from then on not one reply delivered a tool call: of 2,052 replies after 18:16:41, 1,261 had only thinking, 622 nothing and 169 text (Guardian verdicts, summaries), none a tool call. The agents spun in "empty response" / "output lost" notices and Guardian interventions (W1 588, W2 610, admin_ai 468) until the user stopped the run; the log grew to 534 MB.
- **Why:** Round 5t assumed that without the `tools` field Ollama passes the reply through as text. It does not for models it has its own tool parser for: qwen3.5's parser reads `<tool_call>` text anyway (ollama/ollama#19854: non-streamed, the call is dropped with the content; streamed, it comes as an undeclared `message.tool_calls`), and it still sends the call only when complete - so text mode would not have kept a long write alive through the proxy either. The text requests were streamed, and the streamed path of `_stream_completion_once` read only `content`. The fake Ollama server of the Round 5t tests passed text through, so the tests did not see it.
- **The streamed path collects `message.tool_calls`** and yields them as `native_tool_calls` before `finish_info`; `log_ollama_finish(tool_calls=)` counts them.
- **`OLLAMA_TEXT_TOOL_CALLS` is `off` by default** (settings, `text_tool_calls_mode`, `.env.example`); `auto` / `on` remain for models without such a parser.
- **A slow silent cut goes back to the agent (`OllamaProvider.stream_completion`, `too_slow_finish_event`, `SILENT_CUT_SLOW_SECONDS` = 60):** with `off`, a native tool reply that "carried nothing" after 60 s or more is returned as a reply that finished with 2,000 output tokens that never arrived, marked `connection_cut_seconds` - the agent's lost-output path (no retry of the same too-long request, no failover, counted as unusable, not empty) - and `lost_output_notice` says the connection ended after N s before the tool call was complete and to write in smaller parts (`write` about 60 lines, then `append`). A quicker cut stays a connection error and is retried as before.
- **Round 5u's text retry of "XML syntax error" replies was removed** (`text_tool_calls.tool_parse_error` and its branch): it used the same text mode; Round 3w's malformed-reply notice handles such replies on the same model, as before Round 5u.
- **Decision models on two devices worked:** after the first request timed out (17:56:52, most likely while tev1:0.8b was loading on the laptop) every question was answered: seven Guardian reviews (0.43-0.80 for "keeps the principles", all below 0.9, so all went to the chat Guardian) and one PM wake (0.47 "must act now" > 0.15). README: keep the decision model loaded (`OLLAMA_KEEP_ALIVE=-1` on its server). Too few answers to tune the thresholds yet.
- **`collect.py` v2.15** counts tool replies returned to the agent as too slow for the connection (the 5u text-retry count was removed).

**Files (Round 5v):** new `tests/unit/test_round5v.py`; `src/llm_providers/ollama_provider.py`, `src/llm_providers/text_tool_calls.py`, `src/agents/core.py`, `src/agents/cycle_handler.py`, `src/config/settings.py`, `collect.py`, `.env.example`, `README.md`, `docs/FRAMEWORK.md`, `docs/FEATURES.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`, `tests/unit/test_round5u.py` (the text-retry tests removed), `tests/unit/test_round5t.py` (`.env.example` now says off).

**Round 5w (run of 2026-12-01 14:55 - 15:22 so far, WiFi_Snake_Multiplayer, qwen3.5:4b on the Ollama server behind the Cloudflare tunnel (which now runs a keep-alive relay of its own, outside this repository) and tev1:0.8b on the development laptop, Round 5v):** 179 replies, the longest 34 s, no cut ("carried nothing": 0); the decision model answered 17 Guardian reviews (all sent on, below 0.9) and 2 PM wakes (allowed). W1 finished three sub-tasks of Kick-off Task 1 by 15:00, and then Task 1 itself was refused 8 times (15:00-15:21).
- **A page in its own folder counts as sent (`product_check.page_folder_names`, `_names_page_folder`):** the project put its page in src/ui/index.html and its server in src/server/server.js with `app.use(express.static(path.join(__dirname, '..', 'ui')))`. `page_server_problems` looked only for the page's FIRST folder (`src`) in the server's static-file code, so it reported "`src/ui/index.html` needs a server (it uses a WebSocket), but NO server file of the project sends this page (server code is in: src/server/server.js)" - a finding no change could clear. Now the first folder, the page's own folder (`ui`) and its folder path (`src/ui`) count; `unused_modules` uses the same names for a file in a served folder.
- **The run check asks for the page's files the way a browser does (`program_run_check.served_page`, `page_asset_paths`, `missing_page_assets`, `page_assets_problem`; `_http_probe(port, path)`):** the page loaded `<script src="../client/client.js">`. Served for GET /, a browser resolves that against the page's ADDRESS: it asks for /client/client.js, which the server (sending src/ui/) does not have - 404, the page has no game code, while every file exists and every check passed. After GET / answers with one of the project's pages, the check asks - while the program still runs - for each local <script src> and stylesheet of that page and names those that answer an HTTP error (400 or more): "the server runs and sends the page src/ui/index.html for GET /, but not the files the page loads: `../client/client.js` - the browser asks for /client/client.js, and the server answers 404 ...", with an express example (`app.use('/client', express.static(...))`) when the server uses express. No answer (a stopped server), a redirect, another site, data: and template addresses are not judged; if the page's files take longer than the probe's wait, GET /'s answer is still used.
- **Observed, not changed:** src/client/client.js calls `require('ws')` in the browser (product_problems already names it).
- **The tests no longer use the developer's own settings (`tests/conftest.py`):** with `DECISION_MODELS_ENABLED=true` in the developer's `.env`, every Guardian review in the tests first asked the real decision server, and test_round1s's two Guardian status tests failed on that machine only; and test_round5t / 5u compared the developer's own `config.yaml` (`url: "http://localhost:11434"`) with the defaults. Each test now starts with decision models off and `OLLAMA_TEXT_TOOL_CALLS=off` (tests that need them switch them on themselves); the defaults are checked in `config.yaml.example`, and `config.yaml` only has to have the keys.

**Files (Round 5w):** new `tests/unit/test_round5w.py`, `tests/conftest.py`; `tests/unit/test_round5t.py`, `tests/unit/test_round5u.py`; `src/utils/product_check.py`, `src/utils/program_run_check.py`, `README.md`, `docs/FRAMEWORK.md`, `docs/FEATURES.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5x (run of 2026-12-01 16:44 - 18:56, WiFi_Multiplayer_Snake_Game, qwen3.5:4b on the Ollama server behind the Cloudflare tunnel, tev1:0.8b on the laptop, Round 5w):** kick-off tasks 1-5 and 7 were finished by 17:04 and two of W2's three test sub-tasks by 17:22; the third - "Write pytest tests for client game mechanics in tests/test_client/test_client.py", while the client is public/client.js - was refused 10 times until the user stopped the run (17:08-18:55): without the file "does NOT exist: the task says to make it", with it "imports NO project module". Kick-off Task 8 waited for it. W2 was also forced to report 6 times on its parent task; PM1 was told at the 3rd and 6th (18:14, 18:53) and went back to advising. No reply was cut by the tunnel (the longest took 23 s); 14 short 502 answers (17:00-17:10, 18:06) were retried.
- **Not done (the user's direction):** a first draft added JavaScript-specific advice to the refusal and let a JavaScript test stand in for the task's Python file. The user rejected it: too much hand holding, too focused on one language - TrippleEffect must work with any codebase. The facts go up a ladder instead, and the agents' context has to carry the critical information (see CURRENT_ISSUES #59).
- **A stuck task climbs a ladder (`task_escalation.ESCALATION_LADDER`, `rung_for`, `record_refusal`, `escalate`, `admin_escalation_message`, `user_notice`; `NextStepScheduler._note_forced_report`; `ProjectManagementTool._note_stuck_refusal`):** a task is stuck once more each time its worker is forced to report on it (Round 3d counted these, every 3rd told the PM) and each time a worker's "finished" is refused for a problem that task was already refused for (a new problem is progress; normalized text, first 300 characters). At 2 the Guardian tells the worker's PM (the Round 3d message, which now also says who is told next), at 4 the Admin AI (the task, the count, that the PM was told, the last problem; decide what happens to the task - tell the PM what to change, or ask the user), at 6 the user - a `system_event` notice in the UI, nothing is paused, the other agents keep working - and the user again every 6 more. The thresholds are the user's choice (2 / 4 / 6). Only workers' refusals count; framework calls are left out.

**Files (Round 5x):** new `tests/unit/test_round5x.py`; `src/agents/task_escalation.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/tools/project_management.py`, `tests/unit/test_round3d.py`, `tests/unit/test_round3e.py` (the PM at 2, (task, count, rung)), `README.md`, `docs/FRAMEWORK.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 5y (run of 2026-12-01 19:42 - 21:34, WiFi_Snake_Multiplayer_Game, qwen3.5:4b on the Ollama server behind the Cloudflare tunnel, tev1:0.8b on the laptop, Round 5x):** the best run so far - 9 of the 10 kick-off tasks were finished by 21:07 (Tasks 1-3 and 6 by 20:10); Kick-off Task 10 (run all tests, verify) waited for W1's fix of the test files when the Ollama server was shut down at about 21:34. From then on every request got Cloudflare's 530; failover found no other provider and the agents retried every 5 minutes until the user stopped TrippleEffect at 22:41, without spinning in between.
- **The ladder climbed too fast (`task_escalation.next_rung`, `ESCALATION_MIN_GAP_SECONDS` = 600; `rung_for` removed):** W2's "finished" of Kick-off Task 4 was refused 6 times in 4 minutes for the same missing package.json (src/auth.js needs `uuid`). PM1 was told at 20:17:49 and added "Create package.json with uuid dependency ..." 27 s later; the Admin AI was told at 20:19:12 and the user at 20:21:21 all the same, and W2's task was finished at 20:27. A rung after the first is now reached only at a strike 10 minutes or more after the rung before (strikes in between are counted; the ladder climbs at the first strike after the gap, also for the user's reminders).
- **Observed, not changed:** the decision model scored all 40 Guardian reviews of this run between 0.23 and 0.83 (median 0.52) for "keeps the principles" - the chat Guardian found no concern in any of them - so tev1:0.8b cleared none at 0.9 (no review was cleared in the two runs before either). As it is, the Guardian pre-check only adds a request per review; `DECISION_GUARDIAN_ENABLED=false`, or a larger decision model, is the user's choice. W2 was also counted stuck once more (7x, 20:35) on its task after it was finished (the escalation keeps the last task id, Round 3e) - no rung was due.

**Files (Round 5y):** new `tests/unit/test_round5y.py`; `src/agents/task_escalation.py`, `tests/unit/test_round5x.py`, `tests/unit/test_round3d.py` (counting without the gap), `README.md`, `docs/FRAMEWORK.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 6a (run of 2026-12-02 08:52 - 09:54, Laptop_Snake_Multiplayer, nvidia/nemotron-3.5-lightning:free via OpenRouter, failover to qwen3.5:9b on the laptop, Round 5y):** all six kick-off tasks were finished in 20 minutes (08:59-09:12) and the PM's audit passed (13 tests). OpenRouter's free tier then ran out ("free-models-per-day", 429) and agents failed over to the laptop's Ollama. No task was stuck long enough for the ladder beyond the first rung.
- **The Admin AI did not read a failed result (`NextStepScheduler`, admin_conversation / admin_standby):** at 09:51 the user asked "Can you please start it for me and give me the URL?". admin_ai read the README and src/server/server.py and ran `cd /shared_workspace && python src/server/server.py &`; the framework's check said the process had ENDED ("cd: can't cd to /shared_workspace") - and the turn ended with "finished conversation turn cleanly without pending tool results": the reactivation after tool calls (Round 5i) only followed SUCCESSFUL ones. The user waited 3 minutes and stopped the run. Now any turn with tool calls - successful or failed - is followed by another turn, unless the calls only delivered a reply to the user.
- **Invented workspace roots (`FileSystemTool._strip_workspace_root`; `command_executor._CD_PREFIX_PATTERN`):** 41 tool calls with paths like '/workspace/PROJECT_PLAN.md' and '/workspace/docs' failed (09:01-09:12; W2 35, PM1 5), each answered "File not found ... The directory 'workspace/' does not exist", and spent 35 cycles in worker_decompose. A path that starts with `/workspace` or `/shared_workspace` (or `workspace/`, `shared_workspace/`) and does not exist in the project is taken relative to the project folder, with a note that there is no /workspace; a real folder of that name is left alone. `cd /shared_workspace && ...` is now dropped like `cd /workspace && ...` (`\S+/shared_workspace` needed something before the slash).

**Files (Round 6a):** new `tests/unit/test_round6a.py`; `src/agents/cycle_components/next_step_scheduler.py`, `src/tools/file_system.py`, `src/tools/command_executor.py`, `README.md`, `docs/FRAMEWORK.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 6b (run of 2026-12-02 10:14 - 10:27, after a restart, nvidia/nemotron-3.5-lightning:free via OpenRouter, Round 6a):** the open session was the new, empty 'DefaultProject/startup_1796177655'. The user asked the Admin AI to start the game finished in the run before (Laptop_Snake_Multiplayer/startup_1796172721) and give the address.
- **No way to the finished project (`agents/session_open.py`; `system_help` `list_sessions` / `open_session`):** admin_ai found the game with file_system scope 'projects' and read server.py, index.html and client.js, but could not run it: command_executor refused scope 'projects', its 'shared' scope was the empty DefaultProject workspace, and the six starts with `projects_base/...`, `/projects_base/...` and `/home/tom/projects_base/...` paths failed ("can't open file"); it went on to search /tmp. Only the UI's Load Session could switch sessions. `open_session` now does what Load Session does from the Admin AI's turn (`SessionManager.load_session` with `preserve_agent_ids` - its history, state and status stay - and `keep_chat` - the UI keeps the chat): the session's workspace becomes the `shared` scope, its tasks and its PM and team come back, so the project can be run, tested and updated (Round 3b's update needs the PM in the session). Refused while agents of the open session are in a turn or a plan waits for approval; the open session is saved first when it has agents; a session without saved agents is opened without agents. The Admin AI's prompt names the current project, and its conversation and standby prompts the action. `command_executor` does not run a command with a `projects_base/` path (it is how tool results shorten the projects folder) and says how to open a session; Round 6a's `/workspace` stripping turned 'shared_workspace' into '.' under scope 'projects' and no longer applies there.
- **Silent ends of turn (`agents/user_answer.py`, `NextStepScheduler`, `cycle_handler.admin_user_waiting_note`):** after 54 tool calls (10:20-10:22) the watchdog's text ("If you are stuck or have completed your work here, call the 'request_state' tool with 'admin_standby'") made admin_ai request standby with no text; the user's "?" got the same. Per the user's direction the Admin AI may use as many tools as it needs, but the user is never left without an answer: a typed message is marked; a turn that ends while it is unanswered gets one more turn ("Write your answer to the user now as text: what you did, what you found, and what is in the way"); a second silent turn sends the user one notice in the main chat (their message, the number of tool calls, the last failed one). The watchdog reminds an Admin AI that is answering the user that the user waits, without sending it to standby. A stuck task's notice for the user (Round 5x) now also goes to the main chat (`framework_notice`; a `system_event` was only shown in the internal comms panel).

**Files (Round 6b):** new `src/agents/session_open.py`, `src/agents/user_answer.py`, `tests/unit/test_round6b.py`; `src/agents/session_manager.py`, `src/agents/manager.py`, `src/tools/system_help.py`, `src/tools/command_executor.py`, `src/tools/file_system.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/agents/cycle_handler.py`, `src/agents/task_escalation.py`, `prompts.yaml`, `static/js/handlers.js`, `tests/unit/test_round5x.py` (the notice's type), `tests/unit/test_round2s.py` (the user's message is marked), `README.md`, `docs/FRAMEWORK.md`, `docs/FEATURES.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 6c (run of 2026-12-02 11:47 - 12:08, Laptop_Snake_Multiplayer opened after a restart, nvidia/nemotron-3.5-lightning:free via OpenRouter for the Admin AI, qwen3.5:9b on the laptop for PM1, Round 6b):** the Admin AI opened the finished project with `open_session` (11:50:48, its PM and team back), read the README and started the server in the project's workspace - Round 6b worked. Four things went wrong around it:
- **A stopped server reported as running (`agents/address_check.py`; `command_executor` timeout message):** `python -m src.server.server` ran without ' &'; after 30 s the framework stopped it ("timed out ... its process group was terminated") and showed its output "Server running at http://0.0.0.0:9090/". At 11:51:27 admin_ai told the user "Laptop Snake Multiplayer is running! ... URL to test: http://localhost:9090". Now the timeout message says that nothing of the command runs any more and names the address it had been serving at, and an address of this computer in a message for the user (reply text or send_message) is checked with a connection first: when nothing answers on the port the message is not shown and the Admin AI is told (once per address within 10 minutes - a message sent again is shown, e.g. one that says the program stopped). Generic: any language, any program that listens on a port.
- **A message marked read was no longer pending (`user_answer.pending_for`, `WAITING_ATTR`):** at 11:55:43 the user wrote "There is nothing at http://0.0.0.0:9090/". admin_ai marked it read - which takes the message out of the history - restarted the server with ' &' (it ran from 11:56:03), read its log and requested admin_conversation without a word; Round 6b's check looked for the user's message in the history, found none, and the watchdog (11:56:06) still said "request admin_standby". The manager now keeps the user's last message on the Admin AI; its mark_message_read result marks where it stood.
- **Rate limits counted as empty replies (`cycle_handler`):** 11:47:50-11:48:25 OpenRouter answered three cycles with 429 "free-models-per-day"; the Guardian counted them as "3 consecutive empty responses", cleared admin_ai's context and reset its state. A key / rate-limit error (like a provider-level error) is no longer recorded by the health monitor.
- **Opening a finished project started an audit (`SessionManager`, `agent_audited_at`):** 11:51:29 the watchdog found PM1 in pm_standby with every task finished and sent it into pm_audit - the time of its passed audit lived only in memory. PM1 spent 17 minutes on the laptop's model grepping for "touch|mobile|swipe". Sessions now save each PM's last audit time; a file saved before Round 6c counts what was finished when it was saved as audited.

**Files (Round 6c):** new `src/agents/address_check.py`, `tests/unit/test_round6c.py`; `src/agents/user_answer.py`, `src/agents/manager.py`, `src/agents/interaction_handler.py`, `src/agents/cycle_handler.py`, `src/agents/session_manager.py`, `src/tools/command_executor.py`, `tests/unit/test_round5i.py` (its game answers on its port), `README.md`, `docs/FRAMEWORK.md`, `docs/FEATURES.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`. (Round 6c was committed as c1e2f5d - labelled "Round 6b" - and 0b90f9a "updates".)

**Round 6d (runs of 2026-12-02 11:47 - 12:08 on Round 6b and 12:44 - 12:58 on Round 6c, nemotron-3.5-lightning:free for the Admin AI):** after the Round 6c restart the main chat stayed empty - no welcome - for 12 minutes. The cause is a regression of Round 6b:
- **The user's message was listed as a message between agents (`user_answer.USER_MESSAGE_ID_KEY`, `message_delivery`, `tool_activity`):** Round 6b's `user_message()` gave a typed message a `message_id`, and every machine that handles agents' messages keys on that field: `new_messages_block` put the user's text under "[NEW MESSAGE(S) FOR YOU]" with "answer with send_message ... acknowledge it with mark_message_read". 11:49:02 and 12:46:19 admin_ai acknowledged the startup instruction; 11:55:43 it marked the user's "There is nothing at ..." read, which took it out of the history (Round 6c patched that symptom with `WAITING_ATTR`). The id is now `user_message_id`; `is_user_message` keeps entries saved by Rounds 6b / 6c (with a `message_id`) out of the unread lists. The startup instruction (`manager.STARTUP_CLIENT_ID`) is not marked as typed.
- **Text next to a tool call counted as the answer (`user_answer._answers_user`):** at 12:46:19 the welcome came in the same reply as the mark_message_read call. Such text goes to the internal comms panel (`agent_raw_response`); only a text reply without tool calls is a `final_response` in the main chat (and only then appended without `tool_calls`). Only that, or a delivered `send_message`, answers the user now.
- **No further turn in `startup` (`NextStepScheduler`, `cycle_handler.admin_user_waiting_note`):** the turn ended with "no specific reactivation needed". In the run before, three rate-limited cycles had made the Guardian reset admin_ai to admin_standby, where Round 6a's tool reactivation applies; Round 6c removed that reset, so admin_ai stayed in `startup` - where the user's first message is answered too. The conversation branch (tool reactivation, Round 6b's silent-turn check) and the watchdog's "the user is waiting" note now cover `startup`.

**Files (Round 6d):** new `tests/unit/test_round6d.py`; `src/agents/user_answer.py`, `src/agents/message_delivery.py`, `src/agents/tool_activity.py`, `src/agents/manager.py`, `src/agents/cycle_components/next_step_scheduler.py`, `src/agents/cycle_handler.py`, `tests/unit/test_round6b.py` (the id's key), `tests/unit/test_round6c.py` (its mark-read helper), `README.md`, `docs/FRAMEWORK.md`, `docs/FEATURES.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 6e (run of 2026-12-02 14:13 - 16:14 on Round 6d, Laptop_Snake_Multiplayer; the user: "the page shows up but the game does not run when I press start game"):** Round 6d worked - the welcome reached the main chat, no `mark_message_read` of a user's message.
- **A page script's imports were never asked for (`program_run_check.script_imports`, `page_asset_paths`, `page_assets_problem`):** `public/index.html` loaded `<script type="module" src="/client.js">`; client.js began with `import { ... } from '/src/snake.js'`. server.js sent only `public/`: /src/snake.js was 404, so the module did not run and "Start Game" had no handler. Round 5w asked only for /client.js (200). The local imports of a page's scripts are now followed (also further, cycles end, at most `PAGE_ASSETS_MAX`), resolved against the script's address, and named `<address> (imported by <file>)`; the problem adds that one missing import stops the whole module.
- **A running copy was checked by GET / alone (`program_run_check`, the port-in-use path):** every check between 14:59 and 15:18 found the project's server already running (Round 4f's path) and passed on the page itself. That path now checks the page's files too, as a fresh start does.
- **The plan card counted as no answer (`user_answer.answered_by_framework`, `cycle_handler` workflow_executed):** at 14:15:26 the plan reached the user as the approval card, nothing of it in the Admin AI's history; Round 6b's check gave it "Your turn ended without an answer", it switched itself to `work` and tried to write `src/snake.js` of PM1's project (refused twice), and at 14:17:15 the user got the "did not answer" notice. A workflow card of the Admin AI now marks the user's message answered.
- **Seen, not handled yet (CURRENT_ISSUES #64):** a hand-rolled WebSocket server with no frame decoding; reassigned `const`s; no food / collision in the loop; a "what is the URL" answer without the laptop's address.

**Files (Round 6e):** new `tests/unit/test_round6e.py`; `src/utils/program_run_check.py`, `src/agents/user_answer.py`, `src/agents/cycle_handler.py`, `README.md`, `docs/FRAMEWORK.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

**Round 6f (run of 2026-12-02 18:17 - 19:12 on Round 6e, WiFi_Snake_Game; the user: "the [Needs your decision] W1 is STUCK notices do not show up how the CG's usually show up, just as text, and it should also pause the system"):**
- **The stuck task's user rung is a decision, and the system waits for it (`cg_escalation.StuckDecision`, `CGEscalation.start_stuck_review` / `decide_stuck` / `pending_stuck`, `task_escalation.escalate`, `AgentManager.resolve_stuck_task` / `handle_user_message`, `websocket_manager` `stuck_task_response`, `handlers.js` `stuck_task_decision`):** 19:08:49 / 19:12:11 the notices for W1 and W2 were plain text and W3 went on being refused. The pause is the one a Guardian concern at the user already uses (`cycle_block_reason`, deferred cycles), so every place that respects it (schedule_cycle, the watchdog, error recovery, the PM timer) waits for a stuck task too. The card (styled like the concern card): Tell the Admin AI (the typed text is the user's message to it, after a note with the stuck task's notice) / Keep going / Stop the worker (stopped like a concern's 'Stop agent'; its PM is told to reassign, change or cancel the task). A message typed while stuck tasks wait answers them as "tell the Admin AI". A second strike on a task already waiting adds no card; another task gets its own.
- **Why the three were stuck: Flask's relative folder (`program_run_check.flask_folder_cause`):** `server/server.py` had `@app.route('/')` with `send_from_directory('public', 'index.html')`; Flask takes a relative folder from the app module's folder (`server/public/`, missing), so GET / answered 404 from 18:44 to the end, and the refusal said only "answers 404 instead of the page" (24 refusals for three tasks). A 404 (of GET / or of the page's files) now names the call, its line, where Flask looks and the `os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'public')` fix (verified with Flask: 404 as written, 200 with it).

**Files (Round 6f):** new `tests/unit/test_round6f.py`; `src/agents/cg_escalation.py`, `src/agents/task_escalation.py`, `src/agents/manager.py`, `src/api/websocket_manager.py`, `static/js/handlers.js`, `src/utils/program_run_check.py`, `README.md`, `docs/FRAMEWORK.md`, `docs/FEATURES.md`, `helperfiles/PROJECT_PLAN.md`, `helperfiles/CURRENT_ISSUES.md`.

## Collaboration roadmap (planned after Round 5l)

Evidence (runs of 2026-11-16 to 2026-11-19): most of a run's wall time after the kick-off is spent on round trips between workers that may not change each other's files - a verify worker finds a problem, tells the PM, the PM makes a task, the author fixes it, the watchdog restarts the verify task (Round 5k: four findings, ~37 minutes). The one-writer lock (Round 5c) and `foreign_file_change_error` protect finished work and must stay; the plan below makes the hand-over cheap instead of removing the protection. Order: 1 + 2 (done), 5, 3, 4, then 6 / 7; 8 as small rounds in between.

1. **Run check when the start file's task finishes - DONE (Round 5l).** The author sees the crash while the code is fresh in its context.
2. **A verify task's run failure goes straight to the file's author - DONE (Round 5l).** The PM is informed, not a relay.
3. **Refused edits become patch proposals (planned, after 5).** When a worker's edit of another worker's file is refused, the framework keeps the edit as a proposal: it applies it to a scratch copy of the workspace, runs the task's check (tests / run check) there, and gives the author a fix task with the diff and the result ("W2 proposes this change to `server/server.py`; with it the program starts"). The author applies it with one call (or rejects it with a reason). Finished work stays protected; the finder's work is not lost.
4. **Per-function ownership and locks (planned).** Ownership and the one-writer lock move from the file to the definition: `replace_function` already edits by name, so two workers can change different functions of one file at the same time; a write of the whole file still needs the file. Ownership of a definition = the agent that wrote it last (from git blame once 5 exists).
5. **Git as the framework's memory (planned: Round 6a).** The framework (never the agents) keeps a git repository in each session's workspace: a commit per successful file change (author = agent, message = task and tool call), a tag at each task finish. Uses: ownership and "who broke it" from blame instead of the file-author records; a worker resuming a task gets the diff since it last saw the file instead of re-reading it; a refused finish can show what changed since the last good state; reverting one task's change is one command for the framework; the same lines changed back and forth by two agents (oscillation) is detected and stopped; the user gets a real history of the project. No branches and no merges (one workspace, the locks stay); `.te_background/` and caches are ignored; agents do not see git commands, only its results.
6. **An interface (contract) file at kick-off (planned).** The PM writes `docs/interfaces.md` (the module names, exported functions and their arguments, the messages between page and server, the port) before the workers start; it is owned by the PM, workers read it, a change goes through the PM. Most cross-worker findings in the runs were interface mismatches (a name, a path, a message type).
7. **Per-worker runtime resources (planned).** Each worker's shell gets its own `PORT` (base + worker number) and its own database / data file name in the environment, so two workers can start the server at the same time without "Address already in use" and without stopping each other's copy; the run check and the audit use the project's configured port.
8. **Smaller items (planned).** Restart a waiting verify task as soon as its last fix task finishes (not at the next watchdog tick); a shared findings board per session (one line per open finding: file, problem, who, status) shown to the PM and the workers instead of messages; pairing - after MAX_RUN_FIX_ROUNDS failed rounds on the same file, the verify worker and the author get one joint task with the author as writer and the finder's findings attached.

---
<!-- # END OF FILE helperfiles/PROJECT_PLAN.md -->
