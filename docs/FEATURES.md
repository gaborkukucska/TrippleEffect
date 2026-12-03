# Features

*   **Asynchronous Backend:** Built with FastAPI and `asyncio`.
*   **Authentication & Security:** Robust JWT-based authentication system using `HTTPOnly` cookies, `bcrypt` password hashing, and complete route/WebSocket protection.
*   **WebSocket Communication:** Real-time updates via WebSockets.
*   **Dynamic Agent/Team Creation:** Manage agents and teams on the fly using `ManageTeamTool`.
*   **Advanced Agent Health System:** Comprehensive monitoring and recovery capabilities:
    *   **Loop Detection**: Automatically detects and resolves infinite loops, empty responses, and stuck patterns
    *   **Cross-Cycle Duplicate Prevention**: Detects and intercepts repeated identical tool calls across agent cycles, serving cached results and auto-advancing stalled workflows
    *   **XML Recovery**: Intelligent parsing and recovery of malformed XML tool calls
    *   **Context Optimization**: Automatic context summarization for improved performance
    *   **Workflow Continuation & Resilience**: Smart reactivation logic for multi-step agent workflows. Includes automatic detection of workflow execution failures (like malformed XML Kickoff Plans) with explicit feedback injection and consecutive failure limits to prevent infinite loops.
    *   **Health Analytics**: Detailed agent behavior analysis and intervention strategies
    *   **Team Work In Progress (WIP) Injection**: Dynamic injection of real-time team status updates into active agent prompts to ensure cross-agent situational awareness and minimize duplicated efforts.
    *   **Smart Decompose Detection**: Worker `decompose`→`work` transitions are validated by checking whether the worker actually created sub-tasks assigned to themselves. Workers who skip decomposition for simple tasks are allowed to proceed directly without losing their parent task.
*   **Test-Driven Agent Workflow:** Workers feature a dedicated `worker_test` multi-cycle state to explicitly run tests via `command_executor`. Code tasks must be validated before being marked complete, significantly improving output reliability.
*   **Configurable Model Selection:**
    *   Dynamic discovery of providers/models (vLLM, Ollama, OpenRouter, OpenAI).
    *   Filtering based on `MODEL_TIER` (.env: `FREE` or `ALL`).
    *   Automatic model selection for Admin AI and dynamic agents, now prioritizing: Tier -> Model Size (parameter count, larger preferred) -> Performance Score -> ID. `num_parameters` are discovered for some providers (e.g., OpenRouter, vLLM, Ollama).
*   **Decision Models (Round 5t):** optional small "System One" models (Ollama 0.35+: `tev1:0.8b`, `tev1`, `nimble`) answer narrow yes / no questions in one short request on their own server (e.g. a second device): the Constitutional Guardian's review of a message (a confident "keeps the principles" is `<OK/>` without a chat reply) and whether a PM woken only because a worker waits must act now (a confident "no" skips the wake). Unsure or unavailable: the chat model decides. Off by default (`DECISION_MODELS_ENABLED`, or `decision_models:` in `config.yaml`). After `DECISION_MAX_FAILURES` (3) failures in a row they are off for the rest of the run, and a decision server that is also the chat model's server is named (Round 5u; on one computer use a CPU-only second Ollama - README).
*   **Robust Error Handling:**
    *   Automatic retries for transient LLM API errors.
    *   Multi-key support and key cycling for providers (`PROVIDER_API_KEY_N` in `.env`).
    *   Automatic failover to different models/providers based on tiers (Local -> Free -> Paid).
    *   Key quarantining on persistent auth/rate limit errors.
    *   Advanced XML validation and recovery mechanisms.
    *   A tool reply a proxy cut while it was silent for a minute or more goes back to the agent with the advice to write the file in smaller parts (Round 5v; Round 5t's text tool calls, `OLLAMA_TEXT_TOOL_CALLS`, are off by default - Ollama's qwen parser reads them too). Tool calls in a streamed reply are collected.
    *   Notices about an earlier unusable reply are removed from the history once a reply works (Round 5u).
*   **Performance Tracking:** Monitors success rate and latency per model, saved to `data/model_performance_metrics.json`.
*   **State-Driven Admin AI Workflow:** Admin AI operates based on its current state (`conversation`, `planning`).
    *   **Conversation State:** Focuses on user interaction, KB search/save, monitoring PM updates, and identifying new tasks. Uses `<request_state state='planning'>` to signal task identification.
    *   **Planning State:** Focuses solely on creating a plan with a `<title>` tag. Framework handles project/PM creation upon plan submission.
*   **Dual-Mode Tooling (Native JSON primary, XML fallback):** Agents request tool use via native JSON tool calls (default) or XML format (legacy fallback). Controlled by `NATIVE_TOOL_CALLING_ENABLED` in `.env`. Available tools:
    *   `FileSystemTool`: Read, Write, List, Mkdir, Delete, Find/Replace, Fuzzy Search/Replace (`search_replace_block`), Copy, Move, Rename, Tree (recursive directory listing), Exists (quick existence/metadata check), and Git operations (`git_commit`, `git_status`, `git_diff`) in sandbox or shared workspaces. **Enhanced error recovery:** Read errors for missing files now automatically append the parent directory listing so agents immediately know what files actually exist. Write errors for existing files now include native-JSON `code_editor` usage examples rather than XML instructions. The tool explicitly documents `force_overwrite` to allow full file replacements when intended.
    *   `CodeEditorTool`: changes existing files - `replace_function` (one function, class or method by its name: `filename`, `function`, `code`; Python, JavaScript, TypeScript) and `replace_chunks` (line ranges or exact search text). Overwrites of other agents' files are blocked at the `FileSystemTool` level and agents are directed here instead.
    *   `GitHubTool`: List Repos, List Files (Recursive), Read File content using PAT.
    *   `ManageTeamTool`: Create/Delete Agents/Teams, Assign Agents, List Agents/Teams, Get Agent Details.
    *   `SendMessageTool`: Communicate between agents within a team or with Admin AI (using exact agent IDs).
    *   `WebSearchTool`: Search the web (uses SearXNG API if configured, falls back to DDG scraping). Now features an HTML web scraper for fetching readable text content and outgoing links from specific URLs.
    *   `AssetSearchTool`: Search and download open-source, royalty-free creative assets (sounds, 3D models, icons, photos, textures) from 7 supported sources directly into the shared workspace.
    *   `SystemHelpTool`: Get current time (UTC), Search application logs; list the saved project sessions and open one (Round 6b - the Admin AI can run and test a project finished before a restart; its PM and team come back).
    *   `KnowledgeBaseTool`: Save/Search distilled knowledge in the database. Now includes smarter keyword generation for saved thoughts and a `search_agent_thoughts` action.
    *   `ProjectManagementTool`: Add, list, modify, and complete project tasks (uses `tasklib` backend per session). **Assigns tasks via tags (`+agent_id`)** due to CLI UDA issues. Used primarily by the Project Manager agent.
    *   **Modular On-Demand Tool Help:** Implemented segmented `get_detailed_usage(sub_action=...)` in all major tools (`FileSystemTool`, `ProjectManagementTool`, `ManageTeamTool`). Agents can request action-specific help (e.g., just `read` or `add_task` docs) instead of the entire tool documentation. Error messages automatically include the relevant action's help context.
*   **Sequential Tool Execution:** Supports sequential execution of multiple tool calls from a single agent response.
*   **Constitutional Guardian (CG) System:**
    *   Dedicated CG agent (`constitutional_guardian_ai`) reviews agent outputs against `governance.yaml` principles.
    *   Uses a specific `cg_system_prompt`.
    *   `AgentCycleHandler` intercepts final responses for CG review via a direct LLM call.
    *   Original agents are paused (status `AGENT_STATUS_AWAITING_USER_REVIEW_CG`) if a concern is raised by CG.
    *   Backend methods in `AgentManager` (`resolve_cg_concern_approve`, `stop`, `retry`) are implemented to handle user decisions on concerns.
    *   Enhanced with comprehensive agent health monitoring and recovery capabilities.
*   **Session Persistence:** Save and load agent states, histories, team structures, and **project task data** (filesystem, including `tasklib` data with assignee tags). The Admin AI can open a saved session itself (Round 6b, `system_help` action `open_session`).
*   **Checked addresses (Round 6c):** an address of this computer the Admin AI gives the user is checked first; when nothing answers there the Admin AI is told instead of the user being sent to a dead page.
*   **No silent turns (Round 6b):** the Admin AI may use as many tools as it needs, but a turn that leaves the user's message unanswered gets one more turn to answer, and then a notice in the main chat. Since Round 6d only what reached the main chat counts as the answer, the user's message is never treated as a message to acknowledge, and the `startup` state (the user's first message) is covered too.
*   **Stuck tasks reach you as a decision (Round 6f):** a worker's task that stays stuck after its PM and the Admin AI were told shows a card like the Constitutional Guardian's - tell the Admin AI what to do, keep going, or stop the worker - and all agents pause until you answer (a message typed in the chat answers it too). Since Round 6h the Admin AI can bring you the same card at once when it wants your decision, instead of asking in a chat reply.
*   **Database Backend (SQLite):**
    *   Logs user, agent, tool, and system interactions.
    *   Stores long-term knowledge summaries and agent thoughts via `KnowledgeBaseTool`.
*   **Governance Review via CG Agent:** System principles from `governance.yaml` are reviewed by the dedicated Constitutional Guardian (CG) agent, replacing the previous global prompt injection method.
*   **Refined Web UI:**
    *   Separated view for User <-> Admin AI chat (`Chat` view).
    *   Dedicated view for internal Admin AI <-> Agent communication, tool usage, and system status updates (`Internal Comms` view).
    *   Improved message chunk grouping for concurrent streams.
    *   Increased message history limit in Internal Comms view.
    *   Session management interface.
    *   Static configuration viewer.
    *   **Sandboxing:** Agents operate within dedicated sandbox directories or a shared session workspace.
*   **Context Optimization:** Agents guided to use files for large outputs. Admin AI prompts are now state-specific. Advanced context summarization for improved performance.
*   **Admin AI Time Context:** Current UTC time is injected into Admin AI prompts.
*   **Local Provider Integration:** Automatic network discovery (`LOCAL_API_DISCOVERY_SUBNETS="auto"`).
