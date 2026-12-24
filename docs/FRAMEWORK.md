<!-- # START OF FILE docs/FRAMEWORK.md -->
# TrippleEffect Framework: A Technical Explanation

## 1. Introduction

The TrippleEffect framework is an asynchronous, multi-agent system designed for collaborative task execution. Built on Python's `asyncio`, it facilitates complex workflows through a collection of specialized, state-driven AI agents. The architecture is centered around a main orchestrator, the `AgentManager`, which manages the lifecycle, communication, and execution of all agents within a session.

Agents operate in a semi-autonomous manner, driven by a state machine and interacting with their environment and each other through a structured tool-based system. Communication is primarily handled via an event-driven mechanism, where agents yield events (such as tool requests or state change proposals) that are processed by the framework's core handlers. This design allows for a clear separation of concerns between the agent's "thinking" process and the execution of actions, enabling robust error handling, workflow management, and observability.

The framework's core philosophy is to provide a structured yet flexible environment for agent collaboration, where high-level objectives are broken down and delegated through a hierarchy of specialized agents, from project management to individual task execution.

## 2. Core Concepts

### 2.1. The `AgentManager`: Central Orchestrator

The `AgentManager` is the singleton heart of the framework. It is instantiated once at application startup and holds the master state of the entire system. Its primary responsibilities include:

- **Agent Lifecycle Management**: Instantiating, deleting, and tracking all `Agent` objects. It holds the definitive dictionary of all active agents.
- **Session and State Management**: Managing the current project and session context, including database interactions for persistence and logging. It orchestrates the saving and loading of sessions.
- **Input Handling**: Acting as the primary entry point for user input, receiving messages and delegating them to the appropriate agent (typically the Admin AI).
- **Scheduling**: Initiating agent execution cycles by placing `AgentCycleHandler.run_cycle` tasks onto the `asyncio` event loop.
- **Component Hub**: Serving as a central service locator, providing agents with access to other core components like the `ToolExecutor`, `WorkflowManager`, and various handlers.

### 2.2. The `Agent`: A State-Driven Entity

The `Agent` class (`src/agents/core.py`) represents a single, independent actor within the framework. It is not just a conversational entity; it is a state-driven worker with a defined lifecycle and capabilities.

- **State Machine**: Each agent's behavior is dictated by its `agent_type` (e.g., `Admin`, `PM`, `Worker`) and its current `state` (e.g., `planning`, `work`, `manage`). State transitions are fundamental to the framework's workflow and are either requested by the agent itself or triggered by the `WorkflowManager`.
- **Asynchronous Processing**: The core of an agent's operation is the `process_message` async generator method. This method does not return a single, final response. Instead, it `yield`s a series of events representing its thought process and desired actions.
- **Event-Driven Communication**: Agents communicate their intentions by yielding structured dictionary events. Key event types include:
    - `tool_requests`: Indicates the agent wishes to execute one or more tools.
    - `agent_state_change_requested`: A proposal to transition to a new state.
    - `final_response`: A terminal text-based response intended for a user or another agent.
    - `agent_thought`: A meta-cognitive thought process, logged for observability but not part of the primary conversational history.
- **Encapsulation**: Each agent encapsulates its own configuration, message history, and a reference to its LLM provider, allowing for heterogeneous agents (using different models or providers) to coexist within the same session.

### 2.3. Asynchronous, Event-Driven Execution Flow

The framework's execution model is non-blocking and event-driven, orchestrated by the `AgentCycleHandler`. This handler mediates the interaction between an `Agent` and the framework.

1.  **Cycle Initiation**: The `AgentManager` schedules an agent's execution cycle by calling `AgentCycleHandler.run_cycle(agent)`.
2.  **Prompt Assembly**: The `AgentCycleHandler` prepares the necessary data for the LLM call, primarily by assembling the agent's current message history and injecting relevant system prompts or context.
3.  **Event Generation**: The handler calls the agent's `process_message` method, which begins yielding events.
4.  **Event Processing**: The `AgentCycleHandler` consumes events from the `process_message` generator and acts upon them.
    - If a `tool_requests` event is yielded, the handler passes the request to the `InteractionHandler` and `ToolExecutor` to perform the action. The results are then formatted and appended to the agent's message history.
    - If a `agent_state_change_requested` event is yielded, the `WorkflowManager` is invoked to validate and apply the state transition.
    - Other events (`final_response`, `agent_thought`) are logged and broadcast to the UI.
5.  **Cycle Continuation/Completion**: Based on the events processed, the `NextStepScheduler` component determines the agent's subsequent status. The agent might be set to `IDLE` if its turn is complete, or it might be immediately rescheduled for another cycle if the workflow requires it (e.g., after a tool call).

This decoupled, event-yielding architecture is a cornerstone of the TrippleEffect framework, enabling complex, multi-step agent actions and ensuring the system remains responsive.

## 3. The Agent Execution Loop: A Step-by-Step Guide

The agent execution loop is the core process that drives all agent activity. It is managed by the `AgentCycleHandler` and follows a precise, asynchronous sequence. The following steps detail a single, complete execution cycle, from scheduling to completion.

**Pre-condition**: An agent is in the `IDLE` state and an external event (e.g., a user message, a periodic timer, or another agent's action) has triggered the need for it to act.

---

**Step 1: Cycle Scheduling (`AgentManager`)**

- The `AgentManager.schedule_cycle(agent)` method is called.
- This creates an `asyncio.Task` for the `AgentCycleHandler.run_cycle(agent)` coroutine, placing it on the event loop for execution. The agent's status is immediately set to `PROCESSING`.

**Step 2: Context Preparation (`AgentCycleHandler` -> `PromptAssembler`)**

- Inside `run_cycle`, the `PromptAssembler.prepare_llm_call_data` method is invoked.
- It assembles the final list of messages to be sent to the LLM. This involves:
    1.  Retrieving the agent's persistent `message_history`.
    2.  Injecting the appropriate system prompt based on the agent's `type` and current `state` (retrieved from `WorkflowManager`).
    3.  Adding any dynamic context, such as the current time for the Admin AI or a specific task description for a Worker agent.

**Step 3: Event Generation (`Agent` -> `process_message`)**

- The `AgentCycleHandler` calls `agent.process_message()`, which returns an asynchronous generator.
- The `agent.llm_provider.stream_completion()` method is called, which begins streaming the LLM's response.
- As the LLM generates text, the `process_message` method parses it in real-time and `yield`s events. This is the critical step where the agent's raw output is translated into structured, actionable events for the framework.

**Step 4: Event Consumption and Handling (`AgentCycleHandler`)**

- The `AgentCycleHandler` iterates through the events yielded by `agent.process_message`. The handling logic branches based on the `type` of each event:

    - **`type: agent_thought`**: The thought content is logged to the database and broadcast to the UI for observability. Processing continues.

    - **`type: tool_requests`**:
        - The agent's turn is considered to be action-oriented.
        - The `AgentCycleHandler` loops through each tool call in the `calls` list.
        - For each call, it invokes `InteractionHandler.execute_single_tool`, which in turn finds the correct tool in the `ToolExecutor` and executes it.
        - The result from the tool (a dictionary) is formatted into a `role: "tool"` message and appended to the agent's `message_history`.
        - The `NextStepScheduler` is later informed that a tool was executed successfully, which typically results in the agent being immediately re-scheduled for another cycle to process the tool results.

    - **`type: agent_state_change_requested`**:
        - The handler calls `WorkflowManager.change_state(agent, requested_state)`.
        - The `WorkflowManager` validates if the transition is legal for the agent's type and current state.
        - If valid, the agent's `state` attribute is updated, and its status is reset to `IDLE`.
        - The agent is typically re-scheduled to begin work in its new state.

    - **`type: final_response`**:
        - This indicates a terminal text response.
        - The response is first passed to the `ConstitutionalGuardian` for a safety and compliance review.
        - If the review passes, the content is logged, broadcast to the UI, and appended to the agent's history. The agent's status is set to `IDLE`. The cycle is complete.
        - If the review fails, the agent's status is set to `AWAITING_USER_REVIEW_CG`, and the user is prompted for a decision.

    - **`type: error` or `type: malformed_tool_call`**:
        - The cycle is aborted.
        - An error message is constructed and added to the agent's history as a `role: "system"` message to provide context for a retry.
        - The `AgentHealthMonitor` logs the failure. If failure patterns are detected (e.g., repeated empty responses, looping), it may trigger an intervention.
        - The `FailoverHandler` may be invoked to attempt a retry with a different model or provider.

**Step 5: Cycle Outcome and Next Step Scheduling (`AgentCycleHandler` -> `OutcomeDeterminer` & `NextStepScheduler`)**

- After the event loop finishes (either by completion or by being broken by an event), the `OutcomeDeterminer` analyzes the context of the completed cycle (e.g., were there errors? was an action taken?).
- Based on this outcome, the `NextStepScheduler.schedule_next_step` method makes the final decision on the agent's fate:
    - **Re-schedule**: If the agent needs to continue its work (e.g., after a tool call), `AgentManager.schedule_cycle` is called again.
    - **Do Nothing**: If the agent's turn is complete and it should wait for a new trigger, its status is left as `IDLE`.

This structured, multi-component loop ensures that the agent's execution is predictable, observable, and resilient to errors, forming the backbone of the TrippleEffect framework's operational stability.

## 4. Key Components and Handlers

The framework's functionality is modularized into several key components and handlers. Understanding their individual roles is crucial to understanding the system as a whole.

### 4.1. `AgentManager` (`src/agents/manager.py`)

As the central orchestrator, the `AgentManager` is more than just a container for agents. It is an active component that manages the application's core logic.

- **Implementation Details**: It is instantiated as a singleton within the FastAPI application's `lifespan` context. It holds references to all other major handlers (`SessionManager`, `AgentCycleHandler`, `ToolExecutor`, etc.), making it the primary service locator.
- **Key Methods**:
    - `schedule_cycle()`: The entry point for starting an agent's execution.
    - `handle_user_message()`: The ingress point for all user interactions, responsible for queuing messages for the Admin AI.
    - `create_agent_instance()` / `delete_agent_instance()`: Methods that abstract the agent creation/deletion logic (defined in `agent_lifecycle.py`), including database record creation.
    - `save_session()` / `load_session()`: Coordinates with the `SessionManager` to persist and retrieve the entire framework state.
    - `_universal_framework_watchdog()`: An internal `asyncio` task (formerly `_periodic_pm_manage_check`) that periodically monitors all agents across the system, acting as a central pacemaker for autonomous oversight and triggering proactive status checks without user intervention.

### 4.2. `Agent` (`src/agents/core.py`)

The `Agent` class is the blueprint for all intelligent actors in the system.

- **Implementation Details**: It is initialized with a configuration dictionary, a reference to an LLM provider instance, and a reference back to the `AgentManager`. Its `message_history` is a simple list of dictionaries, adhering to the standard required by most LLM APIs.
- **Key Attributes**:
    - `agent_id`, `persona`, `agent_type`, `state`: The core identifiers and state machine attributes.
    - `llm_provider`: An instance of a class that inherits from `BaseLLMProvider`, ensuring a consistent interface for making LLM calls.
    - `raw_xml_tool_call_pattern`: A dynamically generated regex pattern, created at initialization based on the available tools in the `ToolExecutor`. This allows the agent to efficiently parse its own output for tool calls.

### 4.3. `AgentCycleHandler` (`src/agents/cycle_handler.py`)

This is the engine that drives the agent execution loop. It is stateless itself, operating purely on the `agent` and `context` it is given for each `run_cycle` call.

- **Implementation Details**: It is composed of several sub-components that handle specific parts of the cycle (`PromptAssembler`, `OutcomeDeterminer`, `NextStepScheduler`, etc.). This compositional design makes the cycle logic easier to manage and extend.
- **Cycle Components**:
    - **`PromptAssembler`**: Responsible for constructing the exact list of messages for the LLM, injecting system prompts and context. It actively queries the file system to inject a detailed `[SHARED WORKSPACE TREE]` structure directly into PM and Worker agents' history, guaranteeing deep ambient awareness of project deliverables without requiring costly CLI-probe turns.
    - **`XMLValidator`**: A legacy utility used to validate and attempt recovery of malformed XML tool calls from an agent's response if NATIVE_TOOL_CALLING_ENABLED is disabled.
    - **`ContextSummarizer`**: An intelligent component that monitors the token count of an agent's history and, if it exceeds a threshold, uses an LLM to summarize the context, preventing token overflow errors with smaller models.
    - **`AgentHealthMonitor`**: Tracks agent behavior over multiple cycles to detect problematic patterns like loops, empty responses, or repetitive actions, and can trigger recovery plans.
    - **Cross-Cycle Duplicate Detection**: A specialized mechanism that detects when PM agents repeat identical tool calls across consecutive cycles. When detected, tool execution is skipped (cached results are served), escalated directives are injected, and after 3+ consecutive duplicates the framework auto-advances the workflow by executing the next expected tool call on the agent's behalf.
    - **`OutcomeDeterminer` & `NextStepScheduler`**: These work together at the end of the cycle to analyze what happened and decide whether the agent should be set to `IDLE` or be immediately re-scheduled. The `NextStepScheduler` strictly enforces **State Resilience**, specifically ensuring that Project Managers (e.g., in `pm_report_check`) persist in their current specific interaction state after successfully executing tools, rather than being aggressively reset to baseline states, preventing premature workflow cutoffs. The scheduler maintains a `persistent_states` set that includes `pm_manage`, `pm_audit`, `worker_work`, `worker_test`, `worker_report`, and `admin_work` — agents in these states are always re-scheduled after completing a cycle unless they explicitly request a state change or are caught in a loop.

### 4.4. `InteractionHandler` & `ToolExecutor` (`src/agents/interaction_handler.py`, `src/tools/executor.py`)

This pair of components manages all agent interactions with the "outside world" via tools.

- **`VllmProvider`**: Connects to native, high-performance local vLLM instances using standard OpenAI API structures for flawless JSON tool calling and prompt caching without XML hacking.
- **`OllamaProvider` & XML Hallucination Guard**: Handles translations between the framework and local Ollama models. To prevent deeply autoregressive models (like Qwen) from getting stuck into XML-generation loops, this provider intentionally avoids wrapping execution results in native XML `<tool_response>` tags within the agent message history, converting them instead to plain ASCII markdown `--- Tool Response ---` wrappers to stabilize local model text generation.
- **`ToolExecutor`**: A simple but crucial component. It auto-discovers all available tool classes, instantiates them, and stores them in a dictionary keyed by the tool's name. It provides a single `execute_tool` method that takes the tool name and arguments. When a tool execution fails, the `ToolExecutor` automatically fetches action-specific documentation from the tool's `get_detailed_usage(sub_action=...)` method and includes it in the error message sent back to the agent via the `ToolErrorHandler`, enabling context-aware self-correction.
- **`InteractionHandler`**: Acts as a mediator between the `AgentCycleHandler` and the `ToolExecutor`. Its `execute_single_tool` method contains the boilerplate logic for calling the executor, handling exceptions, logging the result to the database, and formatting the output into the `role: "tool"` message structure that the agent expects in its history. Crucially, it manages **Synchronous Message Queuing**: All cross-agent communication is completely asynchronous and non-interruptive. When an agent receives a message, it is silently placed in their `message_inbox`. The inbox is exclusively flushed into their active history when the agent transitions into a safe idle state (`worker_wait`, `pm_standby`) OR immediately after the agent themselves successfully dispatches an outbound message, guaranteeing unbroken thought loops. **Duplicate Agent Prevention**: The `_handle_create_agent` method performs a strict `role`-based duplicate check before allowing agent creation. If a `team_id` is available, only the team is checked; if it is unavailable (a common LLM omission), the check falls back to scanning *all* agents in the manager registry, ensuring no duplicate roles slip through regardless of parameter completeness.
- **Modular Tool Help System**: Major tools (`FileSystemTool`, `ProjectManagementTool`, `ManageTeamTool`, `WebSearchTool`, `AssetSearchTool`) implement segmented `get_detailed_usage(sub_action=...)` methods. When called without a `sub_action`, they return a concise summary of all available actions. When called with a specific `sub_action` (e.g., `"read"`, `"add_task"`, `"create_agent"`), they return only the relevant action's detailed parameter documentation. **Note on Formatting:** When constructing these help strings using Python f-strings, developers must properly escape any literal JSON braces (`{{` and `}}`) to prevent `KeyError` crashes during the `PromptAssembler`'s `.format()` calls.
- **ProjectManagement Tool Safety Filters**: The PM's core tool monitors parameter requests to aggressively reduce token bloat. If a generic `list_tasks` command is issued without any constraints, the framework injects an automated `assignee_filter="unassigned"`. This protects local models by preventing full-dump outputs of hundreds of already delegated tasks.
- **Strict Path Sandboxing**: The `FileSystemTool` inherently enforces a hard partition at the `shared_workspace` directory. Regardless of what path the agent provides (even if they erroneously prepend session strings or project IDs), the `_resolve_and_validate_path` engine aggressively sanitizes and strips anomalous prefixes to ensure perfectly flat, consistent folder topologies across the entire session team.
- **Web Search Integration**: The `WebSearchTool` integrates deeply with **SearXNG** (configured via `.env`) as the primary open-source intelligence gathering mechanism, falling back to a custom DuckDuckGo scraper if the self-hosted engine is unavailable. It now also includes a fully-fledged HTML web scraper to extract readable text content and top outgoing links from specific URLs.
- **Asset Search Integration**: The `AssetSearchTool` enables agents to search and directly download royalty-free assets (sounds, 3D models, icons, images, textures) from numerous open public APIs (like Freesound, Unsplash, Poly Pizza) seamlessly into the shared workspace.

### 4.5. `WorkflowManager` (`src/agents/workflow_manager.py`)

The `WorkflowManager` handles high-level, framework-defined processes that are triggered by an agent's output, rather than direct tool calls.

- **Implementation Details**: It uses a dictionary of trigger patterns (e.g., a specific XML tag like `<plan>`) mapped to `Workflow` objects. The `process_agent_output_for_workflow` method checks an agent's response against these triggers.
- **Workflow Resilience and Error Feedback**: If an agent outputs a trigger but the workflow execution fails (e.g., malformed XML structure within the block like the PM Kickoff Plan), the framework intercepts the `WorkflowResult(success=False)` event. It injects a targeted `[Framework Feedback: Workflow Execution Error]` message directly into the agent's history and tracks consecutive failures. After 3 consecutive workflow failures, the agent is forcefully halted to an `ERROR` state to prevent infinite loops and token waste.
- **Example Workflow (`project_creation`)**: When the Admin AI outputs a plan enclosed in `<plan>` tags, the `WorkflowManager` intercepts this. The `ProjectCreationWorkflow` is executed, which performs the framework-level actions of creating a project task, creating a new Project Manager agent, and assigning the task to it. When the project is officially approved to start by the user via the `http_routes` endpoint, the framework automatically serializes the initial `<plan>` description and writes it permanently to the file system as `PROJECT_PLAN.md` acting as the architectural bedrock constraint for the PM. This entire process is transparent to the Admin AI, which simply sees its plan being accepted.
- **State Management**: The `WorkflowManager` is also the authority on state transitions. Its `change_state` method contains the logic defining all valid state transitions for each agent type, ensuring the integrity of the state machine.
- **Smart Decomposition Detection** (`worker_decompose` → `worker_work`): When a worker requests the `worker_work` transition, the `WorkflowManager` inspects the task database. It filters `depends`-linked tasks by **assignee** (`st.get('assignee') == agent.agent_id`) to determine if the worker actually created sub-tasks. If worker-owned sub-tasks are found, the parent task is marked `decomposed` and reassigned to the PM. If no worker-owned sub-tasks exist (the worker skipped decomposition for a simple task), the transition is approved **without** modifying the parent task — the worker retains it and works directly. This prevents the false-positive task-loss bug where unrelated kick-off tasks that happened to depend on the parent were mistaken for worker-created sub-tasks.

### 4.6. `ConstitutionalGuardian` & Safety Layers

The framework includes a dedicated safety and reliability layer, embodied by the `ConstitutionalGuardian` (CG) agent and the `AgentHealthMonitor`.

- **`ConstitutionalGuardian`**: A specialized, non-interactive agent (`constitutional_guardian_ai`). Before any `final_response` from another agent is committed, the text is sent to the CG. The CG uses a dedicated system prompt and the principles defined in `governance.yaml` to check for violations. It returns either `<OK/>` or `<CONCERN>...</CONCERN>`. If a concern is raised, the original agent is paused, and user intervention is required. The CG's verdict generation uses a configurable token limit (`CG_MAX_TOKENS`, default `4000`) to ensure models with internal reasoning processes (e.g., `<think>` blocks) have sufficient output space to complete their verdicts.
- **Decision-model pre-check (Round 5t)**: with `DECISION_MODELS_ENABLED` (and `DECISION_GUARDIAN_ENABLED`), `_get_cg_verdict` first asks a decision model (`src/agents/decision_gates.guardian_clears`, `src/llm_providers/decision_client.py`, `POST /v1/systemone`) whether the text keeps every enabled principle. A probability of `DECISION_GUARDIAN_CLEAR_THRESHOLD` or more returns `<OK/>` without the chat model; anything else, an error or a text longer than `DECISION_MAX_STATE_CHARS` runs the chat review below. The same client gates the watchdog's PM wakes that only have a waiting worker as their reason (`decision_gates.pm_wake_needed`, `manager._periodic_pm_manage_check`, `pm_manage` and `pm_standby`); messages, unassigned ready work and the audit always wake the PM, and `DECISION_PM_MAX_SKIP_SECONDS` bounds the skipping. Round 5u: after `DECISION_MAX_FAILURES` (3, `0` = no limit) failures in a row the client is off for the rest of the run (`DecisionClient.given_up`), and when the client is first made it logs "Decision models ON ..." and warns when the decision server is also a chat server (`decision_client.shares_chat_server`: Ollama loads a second model only beside an idle first one, so the requests time out and can unload the chat model).
- **`AgentHealthMonitor`**: As described in the `AgentCycleHandler` section, this component acts as an automated check against common agent failure modes. It is a key part of the framework's resilience, capable of intervening with corrective feedback or forcing an agent into an error state to prevent infinite loops. The monitor tracks `cycle_count_in_current_state` for each agent. **Proactive Escalation:** If an agent stalls relentlessly (e.g., empty response loops), the CG steps in, intercepts the loop, and dynamically constructs a diagnostic report containing recent errors and tool calls. It then dispatches this report directly into the `message_inbox` of the stalled agent's supervisor (Admin AI or Project Manager) via the `InteractionHandler`, instructing them to deploy targeted Human-in-the-Loop style recovery via their own `send_message` tools.

### 4.7. Failover Handler & Tool Support Blacklist

The `failover_handler.py` module manages automatic model/provider failover when agents encounter persistent errors. It follows a preference order: (1) same model on alternate local APIs, (2) alternative models on local providers, (3) external providers with API keys.

- **Tool Support Blacklist**: A module-level `_models_without_tool_support` set tracks `(provider, model)` pairs that have returned "does not support tools" errors at runtime. Before attempting any failover switch, both Pass 1 (preferred model on alternate APIs) and Pass 2 (alternative model candidates) check this blacklist, preventing cascade failures where agents cycle through multiple models that all lack native tool calling capability.
- **Health Checks**: Before switching to a local provider, the handler performs HTTP health checks on the target API endpoint.
- **Provider names (v2.51)**: a local API is `<type>-local-<host>` (`ollama-local-192-168-1-5`, `ollama-local-ollama-example-com`), a duplicate gets `-<n>`, the localhost Ollama is `ollama-local` and a proxy `<type>-proxy`. Always use `model_registry.base_provider_type()` (`'ollama'`) and `is_local_provider_name()` instead of splitting names by hand - the hand-written `split('-local-')` missed `ollama-local`, so failover and model selection treated the localhost Ollama as remote until Round 2m. `OLLAMA_API_URLS` replaces the default localhost Ollama unless `OLLAMA_INCLUDE_LOCALHOST=true`.
- **Text tool calls (Round 5t)**: `OllamaProvider.stream_completion` holds the events of a reply with native tools (it is collected as one reply anyway). When the reply "carried nothing" (a proxy closed the silent connection - Ollama sends a native tool call only when it is complete), it asks again at once without the `tools` field, with the tool definitions appended to the first system message in qwen's `<tools>` / `<function=NAME><parameter=KEY>` format and the history's earlier calls written the same way (`src/llm_providers/text_tool_calls.py`); the reply streams, and `tool_call_format.function_tag_tool_calls` turns it into calls. The server and model are remembered (`OLLAMA_TEXT_TOOL_CALLS=auto`; `on` = always). **Round 5v: `off` is the default** - Ollama's own tool parsers (qwen3.5, qwen3-coder, ...) read a call written as text too (ollama/ollama#19854) and send it only when complete, as `message.tool_calls` in a streamed reply, which the streamed path of `_stream_completion_once` now collects (it read only `content`: every text-mode call of 2026-11-30 18:16-20:51 was lost). With `off` a native tool reply cut silently after `SILENT_CUT_SLOW_SECONDS` (60) or more is not a connection error any more: the wrapper yields `too_slow_finish_event` (done_reason stop, `TOO_SLOW_OUTPUT_TOKENS`, `connection_cut_seconds`), the agent's lost-output path takes it (`Agent._last_reply_connection_cut`) and `cycle_handler.lost_output_notice` names the cut and says to write in smaller parts; a quicker cut stays a retried connection error. Decision models (`decision_client.is_decision_model`) are left out of the models discovered for agents. Round 5u's retry of Ollama's "XML syntax error" replies as text was removed in 5v (Round 3w's malformed-reply notice handles them). `core.drop_stale_reply_notices` removes the notices about earlier unusable replies (cut off, unreadable, lost, thinking only, context full) from the history after a reply that delivered text or a tool call.
- **Remote Ollama credentials (Round 5q)**: `src/config/ollama_auth.ollama_auth_headers(base_url)` gives the headers for a server - `Authorization: Bearer $OLLAMA_API_KEY` and/or `CF-Access-Client-Id`/`-Secret` (Cloudflare Access service token) - only when that host and port is listed in `OLLAMA_API_URLS` (and in `OLLAMA_AUTH_HOSTS`, if set). Every session that talks to an Ollama server (the provider, discovery in `model_registry`, the failover health check) must use it; never send credentials to a scanned server.

### 4.8. Cross-Cycle Duplicate Detection & Result Truncation

The `AgentCycleHandler` maintains a per-agent cache of recent tool calls and their results. When an agent calls the exact same tool with identical arguments across consecutive cycles, the framework:

1. Returns a **truncated** cached result (max 200 characters) to save context tokens, since the agent already received the full result previously.
2. Injects a `[Framework System Message - DUPLICATE BLOCKED]` directive instructing the agent to proceed to the next workflow step.
3. After 3+ consecutive duplicates, escalates with `[AUTO-ADVANCE]` — for PMs this forces a state transition; for workers it injects a strong corrective directive.
4. Calls `_deduplicate_pm_framework_messages()` before each injection to remove old framework messages, preventing context bloat.

Exceptions: a command or test run is run again when the workspace changed since the agent's last identical run (Round 3d), a read runs again after files changed, and a call that the agent's current state forbids is never answered from the cache - it goes to the executor, which refuses it with the state's rules (Round 3s).

### 4.9. Tool Action Alias Auto-Correction

Both `ProjectManagementTool` and `FileSystemTool` include `action_suggestions` dictionaries that automatically correct common LLM action hallucinations (e.g., `mark_completed` → `complete_task`, `create_directory` → `mkdir`). When an invalid action is detected and a mapping exists, the tool auto-corrects and continues execution, appending a correction note to the successful result so the agent learns the correct action name.

### 4.10. Persistent State Loop Overrides

Agents in persistent states (like `worker_work`, `worker_test`, `worker_report`, `pm_manage`) automatically reactivate to process results or wait for new input. However, smaller models occasionally enter autoregressive generation loops, repeating the identical tool call (e.g. `modify_task` or `send_message`) infinitely despite the `CycleHandler`'s duplicate block and `AUTO-ADVANCE` directives.
To prevent this death spiral, `NextStepScheduler.schedule_next_step` includes a hard framework intervention block. If an agent hits 4 consecutive duplicate cross-cycle failures while in a persistent state, the scheduler intercepts the cycle, skips the LLM generation entirely, and forces a hard state transition (e.g., `worker_work` -> `worker_report`, `worker_test` -> `worker_report`, `worker_report` -> `worker_wait`). This forces the agent into a completely different operational context, breaking the loop.

### 4.11. Small-Model Guard Rails (v2.51, Rounds 2d–2m)

These mechanisms were added after real runs with 4B–9B local models. Each one has regression tests in `tests/unit/test_round2X.py`.

- **One tool list per state** (`tool_activity.state_tool_allowlist()`): the same list builds the native tool schemas offered in `core.py` and is enforced in the executor (`state_tool_block_message`). PMs may not change project files; that is the workers' job. Framework-internal calls (the worker's automatic save of a code block) are marked so they pass.
- **Think-only replies**: the Ollama provider's `finish_info` event carries `done_reason`, `thinking_chars` and `thinking_tail`. A reply that only thought sets `Agent._think_off_next_call`, and the next call is sent with `think=False`. The cycle handler quotes the end of the thought ("Your thinking ended with: ...") so the model can make that call.
- **Cut-off replies**: a reply that hit the output limit without a tool call is named as cut off, not "empty", and the next call gets a larger budget (`boosted_max_tokens`, x2 per cut-off in a row, at most x4).
- **Open work nobody is doing** (`assignable_work.py`): unassigned ready tasks plus idle workers produce an assignment hint with the exact `modify_task` call. The watchdog wakes a PM in standby for it. A worker that asks for `worker_wait` while its own task is open and ready is told to mark it finished first (at most twice per task).
- **Resuming started tasks**: the watchdog resumes a worker's task that is already in progress in `worker_work` instead of `worker_decompose`.
- **Plans that are almost right**: `salvage_kickoff_plan()` keeps the valid top-level parts of a kick-off plan, and an Admin plan in Markdown without the JSON title block still creates the project.
- **Code feedback without blocking**: `python_static_check` reports missing imports, undefined names, stub functions, a declared return without `return`, tests that cannot fail and (since Round 2m) Python's own SyntaxWarnings as notes on every Python write. Hollow files and stubs block `task_progress=finished`. Agents' code is parsed with `parse_python()`, so its warnings never reach the server's stderr.
- **Governance principles** are validated on load (`settings.usable_governance_principles()`). An entry without `name` or `text` is dropped with a warning instead of breaking every system prompt.

### 4.12. Project Guard Rails (v2.52, Rounds 2n–3t)

The runs of Rounds 2n–3t built whole projects (CLI tools, browser games with a Python or Node.js server) with 4B–9B models. Most new guard rails sit in the `ToolExecutor`, run in this order before a file tool does anything, and answer with a refusal that says what to do instead:

1. **State allowlist** (`tool_activity.state_tool_block_message`): tools the agent's state does not offer; PMs never change project files.
2. **Another worker's new file** (`project_management.foreign_file_creation_error`, 3f): a worker does not create a file named by another worker's task.
3. **Admin AI and a PM's project** (`admin_project_change_error`, 3s): the Admin AI does not change files of a project a PM builds - it tells the PM.
4. **No Python copy of a JavaScript module** (`javascript_twin_creation_error`, 3s): `dir/x.py` is not created beside `dir/x.js` unless a task names it.
5. **Waiting workers** (`blocked_worker_change_error`, 3r): a worker whose open tasks all wait for unfinished tasks changes no files.
6. **Another worker's existing file** (`foreign_file_change_error`, 3o): a worker does not change a file named by another worker's task (open or finished), unless its own task names it, is a test-run task, or is follow-up work created after that task finished.
7. **Compaction placeholders** (3n) are not file text; then the deterministic policy gate checks shell commands.

**Task completion** (`project_management._completion_refusal`): `task_progress='finished'` is refused while the task's files (named in its text, or changed by the worker for it - `file_authorship`) are hollow, invalid (Python, JavaScript, JSON, shell) or have link problems (`project_links_check`: a test of a copy, a module that exports nothing, a missing npm package, a Python import of a JavaScript file), and - for a task that says to run, verify or fix the tests - until a full test run of the current files has passed (`utils/test_runs.py`). An open task of the approved plan keeps its text (`planned_task_rewrite_error`, 3t), so a PM cannot turn a test task into work that skips these checks; new work is a new task.

**Failed test runs** come back with the output and a diagnosis (`utils/test_diagnosis.py`): failing tests that pass when run alone, the same tests failing again and again although files changed (Round 6g: also per test - `long_failing_note` names a test that failed in every one of `LONG_FAIL_RUNS` (4) runs over `LONG_FAIL_SECONDS` (20 min) with files changed in between, whatever other tests did; counted outside the diagnosis cache, so runs of unchanged files count too), the project's data files the run itself wrote (3t), calls that do not match the project's code, objects a module creates at import that all tests share (and class attributes shared by all instances), a Python import of a JavaScript file, known jest traps, and runs in which no test ran.

**Python projects** get a framework-owned root `conftest.py` (`utils/framework_conftest.py`) that puts `src/` and the root on `sys.path` and makes `import src.x` and `import x` the same module, so a file is never loaded twice. An earlier framework version of that file is replaced before a pytest run; a project's own conftest is never touched. **Mixed projects:** a Python test planned for JavaScript code becomes a JavaScript test in the kick-off tasks and in PROJECT_STRUCTURE.md (`javascript_test_renames`).

**Context:** the summarizer works from the window actually sent; the history is compacted first (old write payloads, out-of-date reads, re-run outputs, `context_compaction.py`); messages reach busy agents at their next step and unread ones are shown last in the prompt (`message_delivery.py`).

**The Admin AI after a tool call** (`NextStepScheduler`, Rounds 5i, 6a): in `admin_conversation` / `admin_standby` a turn with tool calls - successful or failed - is followed by another turn to read the results, unless the calls only delivered a reply to the user. **Invented workspace roots** (Round 6a): `FileSystemTool._strip_workspace_root` takes `/workspace/...` and `/shared_workspace/...` as paths in the project folder (unless the project has such a folder) and says so in a note; `command_executor`'s `_CD_PREFIX_PATTERN` drops `cd /shared_workspace && ` like `cd /workspace && `.

**The Admin AI opens a saved session** (`agents/session_open.py`, Round 6b): `system_help` action `list_sessions` lists the saved project sessions (latest first, the open one marked); `open_session` (project, optional session - default: the latest with work files) does what the UI's Load Session does (`SessionManager.load_session`, now with `preserve_agent_ids` - the Admin AI keeps its history, state and status - and `keep_chat`, so the UI does not clear the main chat), making the session current: its workspace is the `shared` scope of `file_system` and `command_executor`, its tasks the ones `project_management` shows, its PM and team are back (idle). Refused while an agent of the open session is in the middle of a turn or a plan waits for approval; the open session is saved first when it has agents; a session without `agent_session_data.json` is opened without agents. The Admin AI's prompt names the current project, its conversation and standby prompts this action. `command_executor` does not run a command with a `projects_base/...` path (how `workspace_relative_paths` shortens the projects folder) and, for the Admin AI, says how to open a session (also for scope `projects`); `FileSystemTool._strip_workspace_root` no longer applies to scope `projects`.

**The user's message is answered** (`agents/user_answer.py`, Round 6b): a message the user types is marked in the Admin AI's history (`user_message`, `from_user`). When an Admin AI turn in `admin_conversation` / `admin_standby` ends while that message has no answer (no text reply, no `send_message` to the user after it - `pending_user_message`), the `NextStepScheduler` gives it one more turn with a note (`silent_turn_note`); if that turn ends silent too, the user gets one `framework_notice` in the main chat (their message, the number of tool calls, the last failed one) - once per message. The number of tool calls is not limited. The cycles watchdog (`cycle_handler.admin_user_waiting_note`) reminds an Admin AI that the user waits instead of telling it to request `admin_standby`.

**A card the user is shown answers them** (Round 6e): when a workflow of the Admin AI sends `ui_message_data` (the plan card `project_pending_approval`, the `project_update` card), `user_answer.answered_by_framework` marks the user's last typed message (`answered_by`) and forgets the waiting one, so no silent-turn note or notice follows.

**The user's message is no message between agents** (Round 6d): a typed message's id is `user_message_id` (`user_answer.USER_MESSAGE_ID_KEY`), not `message_id`, so `message_delivery.unread_messages` / `new_messages_block`, `tool_activity.unread_message_ids`, `mark_message_read` and the read-message filter never list or hide it; entries saved by Rounds 6b / 6c (with a `message_id`) are skipped by `is_user_message`. Only what the user saw answers them (`_answers_user`): an assistant text WITHOUT tool calls (the final_response that reached the main chat) or a `send_message` delivered to the user - text written next to tool calls goes to the internal comms panel only. The framework's startup instruction (`manager.STARTUP_CLIENT_ID`) is not a typed message. The `NextStepScheduler`'s conversation branch (tool reactivation, `after_silent_turn`) and `cycle_handler.admin_user_waiting_note` cover `startup` as well as `admin_conversation` / `admin_standby`.

**Addresses for the user are checked** (`agents/address_check.py`, Round 6c): before the Admin AI's reply text or its `send_message` to the user is shown, every address of this computer in it (`localhost`, `127.x.x.x`, `0.0.0.0`, `[::1]` with a port) is checked with a connection; when nothing answers, the message is held back and the Admin AI gets a `[Framework Check]` note - once per address and `ADDRESS_NOTE_SECONDS` (600), so a message sent again is shown. A command stopped at its timeout says that nothing it started runs any more, and names the address it was serving at (`command_executor._SERVED_ADDRESS_RE`). The user's last message is kept on the Admin AI (`user_answer.WAITING_ATTR`); after `mark_message_read` took it out of the history, its mark-read result marks its place (`pending_for`). A key / rate-limit error is not recorded by the Guardian's health monitor (like a provider-level error). Sessions save each PM's last audit time (`agent_audited_at`; a file without it counts what was finished at its `timestamp` as audited).

**A stuck task climbs a ladder** (`agents/task_escalation.py`, Rounds 3d, 5x): a forced `worker_report` on the worker's task (`record_forced_report`, from the `NextStepScheduler`) and a refused "finished" whose problem the task was already refused for (`record_refusal`, from `ProjectManagementTool._note_stuck_refusal` for workers) each count as a time the task was stuck; at `ESCALATION_LADDER`'s counts (2 / 4 / 6, then every `USER_REMINDER_EVERY` = 6 more) `escalate` has the Guardian tell the worker's PM, then the Admin AI (`admin_escalation_message`), then the user (`user_notice`), each with the task and its last error or refusal. Round 6f: the user's rung is a decision card (`stuck_task_decision`, `CGEscalation.start_stuck_review`, one per task) and the WHOLE SYSTEM PAUSES like for a Guardian concern at the user (`is_system_paused` / `cycle_block_reason` cover pending `StuckDecision`s; deferred cycles start on `resume(announce=True)`; Guardian concerns do not climb meanwhile). The card's answers come back as `stuck_task_response` (websocket) to `AgentManager.resolve_stuck_task`: `tell_admin` (the typed text becomes the user's message to the Admin AI, after a `stuck_answer_note` with the stuck task's notice), `keep_going` (nothing changes; the ladder reminds again) or `stop_worker` (the worker is stopped like with a concern's 'Stop agent', its PM is told to reassign, change or cancel the task). A message the user types while stuck tasks wait settles them as `tell_admin` (`handle_user_message`). Round 6h: at the Admin AI's rung the task's facts are kept (`task_escalation._AT_ADMIN`), and the Admin AI can hand it to the user at once with `system_help` `ask_user_about_stuck_task` (`task_id`, a prefix of 8+ characters, optional when one task waits; `reason` is added to the card) - the same card and pause; the task's ladder is then at the user's rung (the next card only after `USER_REMINDER_EVERY` more strikes). The escalation message names that call and says not to ask the user in a text reply. Without a `CGEscalation` the notice stays a `framework_notice`. Round 5y: `next_rung` reaches a rung after the first only at a strike `ESCALATION_MIN_GAP_SECONDS` (600) or more after the rung before, so the party told has time to act; strikes in between are still counted.

**The program as a user sees it** (`utils/program_run_check.py`, `utils/product_check.py`): a task that makes the project's start file is finished only when the program starts and keeps running; a server's page is fetched for GET /, and since Round 5w the page's script and style files are fetched the way a browser asks for them - resolved against the page's address, not its folder (`page_asset_paths`, `missing_page_assets`; only HTTP errors count, nothing / redirects are not judged) - and a file the server does not send is named (`page_assets_problem`). Round 6f: a 404 of a Flask app in a subfolder is explained by `flask_folder_cause` - a relative `send_from_directory('x', ...)` / `static_folder=` / `template_folder=` that does not exist beside the app module but does at the project root (Flask takes it from the module's folder). Round 6e: the local `import`s of those scripts (`script_imports`: `import ... from`, `export ... from`, `import()`, bare package names left out) are followed, resolved against the SCRIPT's address and listed as `<address> (imported by <file>)` (at most `PAGE_ASSETS_MAX` files); when the project's own server already holds the port, its page's files are checked too, not only GET /. `page_server_problems` counts a page as sent when a server's static-file code names its first folder, its own folder or its folder path (`page_folder_names`, Round 5w: src/ui/ sent as `path.join(__dirname, '..', 'ui')`); `unused_modules` does the same for files in a served folder.

**Processes the project starts** (Rounds 5i, 5o, 5s, 5u): a command with ` &` runs detached in its own process group, recorded and stopped at shutdown (`sandbox_runner`); leftovers of earlier runs are stopped at startup (`utils/orphans.py`). `utils/kill_guard.py` refuses a stop command (`kill`, `pkill`, `killall`, `fuser -k`, `lsof | xargs kill`) that would reach a process outside the workspace or the framework; `kill_targets` reads `kill`'s signal options first (`-9`, `-KILL`, `-s SIG`), so `kill -9 PID` reaches only PID while `kill -9 -1` still means every process (5u). The framework's look 2.5 s after a background start (`command_hints.background_start_note`) frees a port held by an orphan, or by a copy started in THIS run that runs OLD code (`program_run_check.stop_stale_copy`, 5u); a copy that runs the current code is named as the running program.

**Project updates** (`workflows/project_update.py`): feedback on a running project becomes "Update N" for the existing PM and team instead of a copy project.

### 4.13. Test Suite

`python -m pytest -q tests` runs the whole suite offline in about 5 minutes (`-n 4` with pytest-xdist: under 2): about 2300 tests after Round 6i (1663 at v2.52), 0 failures (Python 3.11, 3.13 and 3.14). `requirements-dev.txt` lists what it needs. `tests/conftest.py` gives every test the agents of `config.yaml.example`, its own projects / sandboxes / data folders outside the repository, and a temporary log folder (`TE_LOG_DIR`), so the developer's `config.yaml` and real runs play no part (Round 6i). `.github/workflows/tests.yml` runs it on every push on a clean checkout, with Taskwarrior and Node.js, and fails when the tests leave a file in the repository. `ruff check` (rules in `pyproject.toml`: undefined names, unused imports and variables) runs beside it (Round 6j). The model-discovery tests talk to a local `aiohttp` server that imitates Ollama and OpenRouter. The cycle-handler tests drive the real `AgentCycleHandler.run_cycle()` with a real `Agent`, because `MagicMock(spec=Agent)` does not know instance attributes. Async tests must use `unittest.IsolatedAsyncioTestCase` or `asyncio.run()`: an `async def` method of a plain `TestCase` is counted as passed without running.

## 5. State and Communication Model

The framework's operations are governed by a strict state machine and a well-defined communication model, which together ensure predictable and organized agent behavior.

### 5.1. The Agent State Machine

An agent's behavior, system prompt, and expected output are determined by the combination of its `agent_type` and its current `state`. The `WorkflowManager` enforces valid transitions between these states.

-   **Admin Agent (`admin_ai`) States**:
    -   `conversation`: The default state for interacting with the user. The Admin AI acts as the "Ultimate Orchestrator" and will seamlessly transition to the `work` state to run autonomous backend audits if queried about project progress.
    -   `planning`: A focused state where the agent's sole objective is to produce a detailed, structured plan in response to a user request. The output is expected to be wrapped in `<plan>` tags.
    -   `work`: The Proactive Orchestration & Investigation hub. The Admin AI employs `manage_team` and `project_management` tools autonomously to gather metrics across the framework and verify progress without interrupting active agents.
    -   `delegated`: A dormant oversight state where the Admin AI waits for the PM to declare a project finished. It performs periodic proactive sweeps (invoked by the framework watchdog) to ensure the PM hasn't stalled.

-   **Project Manager (PM) Agent States**:
    -   `startup`: The initial state for a new PM. Its goal is to take the initial plan from the Admin AI and break it down into a list of specific, actionable tasks for worker agents, outputting them in a `<task_list>` XML block.
    -   `build_team_tasks`: A guided state where the PM creates a team and then creates the necessary worker agents one by one. The framework injects system messages to guide the PM through this sequential process.
    -   `activate_workers`: A state where the PM assigns the previously defined tasks to the newly created worker agents.
    -   `manage`: The PM's main operational loop. It periodically activates to monitor task progress, review completed work, and assign new tasks.
    -   `report_check`: A focused, temporary state the PM automatically enters when receiving a message from a worker. After reading and replying, the PM auto-resolves back to its previous state (e.g., `manage` or `standby`).
    -   `audit`: A verification phase entered when the PM believes all assigned tasks are complete. The PM reviews documents, scans the codebase, and runs tests to ensure the overall project goals were met before formally declaring success.
    -   `standby`: A dormant state entered after a project is considered fully complete and the audit report has been filed to the Admin AI.

-   **Worker Agent States**:
    -   `decompose`: The initial state when a task is assigned. Workers evaluate task complexity here; for simple tasks they may skip decomposition and transition directly to `work`. If a worker does decompose, they must create sub-tasks via the `project_management` tool (`add_task` with a `depends` parameter pointing to their assigned task). Tool access is strictly limited in this state.
    -   `work`: The primary state where the agent executes a specific task or sub-task it has been assigned. **Note**: When transitioning into this state, the framework uses an active context condensation mechanism (clearing previous conversation history) to prevent the LLM from getting stuck in autoregressive state-request loops. The framework injects a `[Framework Note]` message informing the worker whether it is working on the original task directly (skipped decomposition) or on sub-tasks it created.
    -   `report`: A dedicated state for workers to compile progress reports or ask questions to the PM without mixing communication and tool workloads.
    -   `wait`: A state where the agent has completed its task and is waiting for the PM to review its work and provide a new task.

### 5.2. Communication Protocols

Communication within the framework is handled through several distinct channels.

-   **User <-> Framework**: All user messages are sent to the `AgentManager.handle_user_message` endpoint. These messages are placed in the Admin AI's message history, and a cycle is scheduled for the Admin AI to process them. This is the primary ingress point for new work.

-   **Agent -> Framework (Event Yielding)**: This is the main internal communication method. As detailed in the Execution Loop section, an agent's `process_message` generator yields events to the `AgentCycleHandler`. This is how an agent signals its intent to do anything other than send a simple text response.

-   **Framework -> Agent (System Messages)**: The framework, primarily through the `AgentCycleHandler` or `WorkflowManager`, can inject messages with `role: "system"` into an agent's history. This is a powerful mechanism used to:
    -   Provide feedback on errors (e.g., malformed tool calls).
    -   Give context for a new state (e.g., "You are now in the 'work' state. Your task is...").
    -   Intervene to break loops (e.g., "You appear to be stuck. Please try a different tool.").

-   **Agent <-> Tools (Native JSON default)**: The definitive method for an agent to request a tool execution is Native JSON schemas (tool_calls API parameter) automatically handled depending on the `NATIVE_TOOL_CALLING_ENABLED` setting (Enabled globally across all states). 
    - **Native JSON (Default):** For modern models (OpenAI, Anthropic, Qwen3), `BaseTool` automatically converts its Python properties into rich JSON schemas. The application orchestrator parses the returned `tool_calls` array, bypassing text parsing altogether.
    - **Legacy XML Fallback:** If native capability is completely turned off, the agent outputs a structured XML block in its textural response. The framework uses regex (`raw_xml_tool_call_pattern`) to parse these blocks. This format is fully deprecated for normal use. The format is:
    ```xml
    <tool_name>
        <action>action_to_perform</action>
        <param1>value1</param1>
        <param2>value2</param2>
    </tool_name>
    ```
    This hybrid system ensures backward compatibility while capitalizing on modern deterministic JSON tool execution.

-   **Agent <-> Agent (`SendMessageTool`) & Message Inboxing**: Agents can communicate directly with one another using the `SendMessageTool`. The tool takes a `target_agent_id` and `message_content` as parameters. 
    - **Safe State Delivery:** If the target agent is in a safe, interruptible state (like `wait`, `manage`, or `standby`), the framework appends the message directly to its history and schedules a cycle.
    - **Message Inboxing (Deferred Delivery):** If the target agent is in a high-focus or busy phase (like a PM in `startup` or a Worker in `report`), the `InteractionHandler` routes the message to the agent's `message_inbox`. The `WorkflowManager` later flushes this inbox securely when the agent naturally transitions to a safe state, preventing context pollution and infinite loops.

## 6. Conclusion and Intended Potential

The TrippleEffect framework is a robust system designed for building sophisticated multi-agent applications. Its core strengths lie in its asynchronous nature, its clear separation of concerns between agent logic and framework orchestration, and its resilient, state-driven execution model.

The intended potential of this architecture is to enable the creation of highly specialized agent teams that can tackle complex, long-running tasks with minimal human intervention. The hierarchical structure (Admin -> PM -> Workers) allows for a natural decomposition of problems. By leveraging the state machine, agents can be guided through complex workflows, ensuring that tasks like project planning, team building, task assignment, and execution occur in a reliable and predictable order.

An AI or developer using this documentation as a guide should be able to replicate the key architectural patterns: the central `AgentManager`, the event-yielding `Agent` core, the `AgentCycleHandler` as the execution engine, and the use of distinct handlers for tools, workflows, and state management. This modular design is the key to the framework's power and extensibility.