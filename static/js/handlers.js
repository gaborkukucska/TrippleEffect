// START OF FILE static/js/handlers.js

import * as ui from './ui.js';
import * as api from './api.js';
import * as ws from './websocket.js';
// --- MODIFIED: Import specific state functions ---
import {
    getAttachedFile,
    setAttachedFile,
    updateKnownAgentStatus, // Import directly
    setFullKnownAgentStatuses, // Import directly
    removeKnownAgentStatus, // Import directly
    setCurrentProjectAndSession, // Import directly
    getCurrentProject, // Import directly
    getCurrentSession // Import directly
} from './state.js';
// --- END MODIFIED ---
import * as DOM from './domElements.js';
import * as session from './session.js'; // Import session functions
import * as configView from './configView.js'; // Import config view functions
import { escapeHTML } from './utils.js';
import { clearStoredMessages } from './chatPersistence.js'; // Clear stored messages on session load

/**
 * Central handler for WebSocket messages. Determines where to display messages
 * and triggers UI updates or specific actions based on message type.
 * @param {object} data Parsed message data.
 */
export const handleWebSocketMessage = (data) => {
    console.log("Handler: Processing WebSocket message", data);
    try {
        const messageType = data.type;
        const agentId = data.agent_id || 'system'; // Default to 'system' if no agent_id
        const agentPersona = data.persona; // Persona might be included for context

        console.log(`Handler: Message type: ${messageType}, Agent: ${agentId}`);

        // --- State Update Logic (Cache agent statuses) ---
        let triggerStatusRedraw = false;
        if (messageType === 'agent_status_update') {
            console.log(`Handler: Handling agent_status_update for ${agentId}`);
            if (data.status && typeof data.status === 'object') {
                const statusPayload = { ...data.status };
                if (!statusPayload.agent_id && agentId) statusPayload.agent_id = agentId;
                updateKnownAgentStatus(agentId, statusPayload);
                triggerStatusRedraw = true;
                
                // Trigger UI loading indicator
                ui.updateAgentLoadingIndicator(agentId, statusPayload.status, statusPayload.persona || agentPersona);
            } else {
                 console.warn("Handler: Received agent_status_update without valid status object:", data);
            }
        } else if (messageType === 'full_status') {
             console.log("Handler: Handling full_status update");
             if (data.agents && typeof data.agents === 'object') {
                 setFullKnownAgentStatuses(data.agents);
                 triggerStatusRedraw = true;
             } else {
                  console.warn("Handler: Received full_status without valid agents object:", data);
             }
             if (data.current_project && data.current_session) {
                 const previousSession = sessionStorage.getItem('te_current_session');
                 if (previousSession && previousSession !== data.current_session) {
                     console.log(`Handler: Session changed from ${previousSession} to ${data.current_session}. Clearing obsolete chat and requesting new history.`);
                     if (DOM.conversationArea) DOM.conversationArea.innerHTML = '';
                     if (DOM.internalCommsArea) DOM.internalCommsArea.innerHTML = '';
                     clearStoredMessages();
                     ws.sendMessage(JSON.stringify({ type: "request_chat_history" }));
                 }
                 sessionStorage.setItem('te_current_session', data.current_session);

                 setCurrentProjectAndSession(data.current_project, data.current_session);
                 api.fetchProjectTasks(data.current_project, data.current_session)
                     .then(response => ui.renderProjectTasks(response.tasks || []))
                     .catch(err => console.error("Error fetching tasks on full status:", err));
             }
        } else if (messageType === 'project_tasks_updated') {
            console.log("Handler: Handling project_tasks_updated event.", data);
            const projName = data.project_name || getCurrentProject();
            const sessName = data.session_name || getCurrentSession();
            if (projName && sessName) {
                setCurrentProjectAndSession(projName, sessName);
                api.fetchProjectTasks(projName, sessName)
                    .then(response => ui.renderProjectTasks(response.tasks || []))
                    .catch(err => console.error("Error refreshing tasks:", err));
            } else {
                console.warn("Received project_tasks_updated but project/session context is unknown.");
            }
        } else if (messageType === 'agent_deleted') {
             console.log(`Handler: Handling agent_deleted event for ${agentId}`);
             removeKnownAgentStatus(agentId);
             triggerStatusRedraw = true;
        } else if (messageType === 'agent_added') {
             console.log(`Handler: Handling agent_added event for ${agentId}`);
             if (data.config && typeof data.config === 'object') {
                updateKnownAgentStatus(agentId, {
                    agent_id: agentId,
                    status: data.status?.status || 'idle',
                    persona: data.config.persona,
                    model: data.config.model,
                    team: data.team,
                    provider: data.config.provider
                 });
                triggerStatusRedraw = true;
             } else {
                  console.warn("Handler: Received agent_added without valid config object:", data);
             }
        } else if (messageType === 'agent_moved_team') {
             console.log(`Handler: Handling agent_moved_team event for ${agentId}`);
             updateKnownAgentStatus(agentId, { team: data.new_team_id });
             triggerStatusRedraw = true;
        } else if (messageType === 'system_event' && data.event === 'session_loaded') {
            console.log("Handler: Handling session_loaded event.");
            // Round 6b: the Admin AI opened the session in the middle of a conversation - the chat stays
            if (DOM.conversationArea && !data.keep_chat) {
                DOM.conversationArea.innerHTML = ''; // Clear chat
                clearStoredMessages(); // Clear persisted messages for new session
                
                // Show System Loading message
                const loadingMsg = document.createElement('div');
                loadingMsg.id = 'system-loading-indicator';
                loadingMsg.className = 'message status loading-indicator agent_response';
                loadingMsg.innerHTML = '<span class="agent-label">System:</span><span class="message-content" style="opacity:0.6"><i>System Loading...</i></span>';
                DOM.conversationArea.appendChild(loadingMsg);
            }
            ws.sendMessage(JSON.stringify({ type: 'request_full_agent_status' }));
            triggerStatusRedraw = true;
        }

        // --- Message Display Logic ---
        const connectingMsg = DOM.internalCommsArea?.querySelector('.initial-connecting');
        if (connectingMsg) connectingMsg.remove();

        let targetAreaId = 'internal-comms-area'; // Default
        let displayType = messageType;
        let displayContent = data.content;
        let displayAgentId = agentId;
        let displayPersonaForUI = agentPersona;
        let shouldDisplay = true;

        // --- Routing and Formatting ---
        switch (messageType) {
            case 'agent_state_change':
                console.log("Handler: Explicitly handling agent_state_change for", data.agent_id); // Diagnostic log
                displayContent = `Agent ${escapeHTML(data.agent_id || 'Unknown Agent')} state changed from '${escapeHTML(data.old_state || 'N/A')}' to '${escapeHTML(data.new_state || 'N/A')}'. ${data.message ? escapeHTML(data.message) : ''}`;
                displayAgentId = data.agent_id || 'system_event_source_agent';
                displayType = 'agent_state_transition';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;
            case 'agent_state_change_requested':
                console.log("Handler: Explicitly handling agent_state_change_requested for", data.agent_id); // Diagnostic log
                displayContent = `🔄 Agent ${escapeHTML(data.agent_id || 'Unknown Agent')} requested state change to '${escapeHTML(data.requested_state || 'N/A')}'`;
                displayAgentId = data.agent_id || 'system_event_source_agent';
                displayType = 'agent_state_request';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;
            case 'info':
                console.log("Handler: Explicitly handling info message from", data.agent_id); // Diagnostic log
                displayContent = `Info from ${escapeHTML(data.agent_id || 'System')}: ${escapeHTML(data.content || data.message || 'No details.')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'log'; // Or 'system_event'
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;
            // --- State-only updates ---
            case 'agent_status_update':
            case 'full_status':
            case 'project_tasks_updated':
                shouldDisplay = false;
                break;

            // --- Chat History Replay Markers ---
            case 'chat_history_start':
                console.log("Handler: chat_history_start — clearing conversation area for replay.");
                if (DOM.conversationArea) {
                    DOM.conversationArea.innerHTML = '';
                }
                shouldDisplay = false;
                break;
            case 'chat_history_end':
                console.log("Handler: chat_history_end — scrolling to bottom.");
                // Round 1k: after a RECONNECT (not first load) end the replay with one small UI-only notice.
                if (typeof ws.consumeWelcomeBack === 'function' && ws.consumeWelcomeBack()) {
                    ui.displayMessage('Reconnected - chat history restored. Welcome back!', 'system_event', 'conversation-area', 'system');
                }
                if (DOM.conversationArea) {
                    DOM.conversationArea.scrollTop = DOM.conversationArea.scrollHeight;
                }
                shouldDisplay = false;
                break;
            case 'internal_comms_history_start':
                console.log("Handler: internal_comms_history_start — clearing internal comms for replay.");
                if (DOM.internalCommsArea) {
                    DOM.internalCommsArea.innerHTML = '';
                }
                shouldDisplay = false;
                break;
            case 'internal_comms_history_end':
                console.log("Handler: internal_comms_history_end — scrolling comms to bottom.");
                if (DOM.internalCommsArea) {
                    DOM.internalCommsArea.scrollTop = DOM.internalCommsArea.scrollHeight;
                }
                shouldDisplay = false;
                break;
            case 'internal_comms_message':
                // Replayed internal comms history message — route to internal comms area
                targetAreaId = 'internal-comms-area';
                displayContent = escapeHTML(data.content || '');
                displayAgentId = data.agent_id || 'system';
                // Map category to display type for correct CSS styling
                const categoryMap = { 'system': 'system_event', 'agent': 'log', 'tool': 'tool_result', 'cg': 'system_event', 'error': 'error' };
                displayType = categoryMap[data.category] || 'log';
                shouldDisplay = true;
                break;

            // --- System Events (Internal Comms) ---
            case 'agent_deleted':
            case 'agent_added':
            case 'team_created':
            case 'team_deleted':
            case 'system_event':
            case 'agent_moved_team':
            case 'project_approved': // NEW: Handle approval confirmation
            case 'project_stopped': // NEW: Handle project paused
            case 'project_started': // NEW: Handle project resumed
                 const eventType = (messageType === 'system_event') ? data.event : messageType;
                 const eventMap = {
                    'agent_added': `Agent Added: ${data.agent_id} (${data.config?.persona || 'N/A'}) to team ${data.team || 'N/A'}`,
                    'agent_deleted': `Agent Deleted: ${data.agent_id}`,
                    'team_created': `Team Created: ${data.team_id}`,
                    'team_deleted': `Team Deleted: ${data.team_id}`,
                    'session_saved': `Session Saved: ${data.project}/${data.session}`,
                    'session_loaded': `Session Loaded: ${data.project}/${data.session}.`,
                    'agent_moved_team': `Agent Moved: ${data.agent_id} to team ${data.new_team_id || 'None'} from ${data.old_team_id || 'N/A'}`,
                    'project_approved': `Project Approved: ${data.message || `Project for PM ${data.pm_agent_id} started.`}`,
                    'project_stopped': `⏸️ ${data.message || 'Project paused.'}`,
                    'project_started': `▶️ ${data.message || 'Project resumed.'}`
                 };
                 displayContent = escapeHTML(eventMap[eventType] || data.message || `Event: ${eventType}`);
                 displayAgentId = 'system';
                 displayType = 'system_event';
                 targetAreaId = 'internal-comms-area';
                 break;

            // --- Project Approval Request (Main Chat Area) ---
            case 'project_pending_approval':
                console.log("Handler: Formatting project_pending_approval for main chat");
                const safeTitle = escapeHTML(data.project_title);
                const safePlan = escapeHTML(data.plan_content);
                const safePmId = escapeHTML(data.pm_agent_id);
                // Round 2o: a project with this name exists already - the user continues it or starts a new one
                const existingProject = data.existing_project;
                let approvalButtons = `<button class="approve-project-btn" data-pm-id="${safePmId}">Approve Project Start</button>`;
                let existingNote = '';
                if (existingProject && Array.isArray(existingProject.sessions)) {
                    const latest = existingProject.sessions[existingProject.sessions.length - 1] || {};
                    const safeNewName = escapeHTML(existingProject.suggested_new_name || 'a new name');
                    existingNote = `<p><strong>A project named ${safeTitle} already exists</strong> (${existingProject.sessions.length} earlier session(s); ` +
                        `latest: <code>${escapeHTML(latest.name || '?')}</code> with ${escapeHTML(String(latest.files ?? 0))} file(s), ` +
                        `last changed ${escapeHTML(latest.last_changed || '?')}). Continue it, or start this plan as a new project?</p>`;
                    // Round 2t: say which files 'continue' carries over (2026-10-21 20:52 it carried the latest, EMPTY session)
                    if (existingProject.carry_session) {
                        const carryCount = Number(existingProject.carry_work_file_count || 0);
                        const shownFiles = Array.isArray(existingProject.carry_work_files) ? existingProject.carry_work_files : [];
                        if (carryCount > 0) {
                            const fileList = shownFiles.map(name => `<code>${escapeHTML(String(name))}</code>`).join(', ') +
                                (carryCount > shownFiles.length ? ` and ${carryCount - shownFiles.length} more` : '');
                            existingNote += `<p>Continue carries over the ${escapeHTML(String(carryCount))} work file(s) of session ` +
                                `<code>${escapeHTML(existingProject.carry_session)}</code>: ${fileList}.</p>`;
                        } else {
                            existingNote += `<p>No earlier session has work files: Continue carries over only the earlier plan.</p>`;
                        }
                    }
                    approvalButtons =
                        `<button class="approve-project-btn" data-pm-id="${safePmId}" data-mode="continue">Continue existing project</button> ` +
                        `<button class="approve-project-btn" data-pm-id="${safePmId}" data-mode="new">Start new project</button>` +
                        `<p>A new project is named <code>${safeNewName}</code>.</p>`;
                }
                // Round 3b: an UPDATE of a project that already runs in this session - its PM and team make the changes
                const projectUpdate = data.update;
                let cardHeading = 'Project Approval Required';
                if (projectUpdate && typeof projectUpdate === 'object') {
                    const updateNumber = escapeHTML(String(projectUpdate.number ?? '?'));
                    const updateTitle = escapeHTML(projectUpdate.title || '');
                    const workers = Array.isArray(projectUpdate.workers) ? projectUpdate.workers : [];
                    const teamText = workers.length ? ` and its team (${workers.map(w => escapeHTML(String(w))).join(', ')})` : '';
                    cardHeading = `Project Update Approval Required`;
                    existingNote = `<p>This plan is <strong>Update ${updateNumber}</strong> of the existing project <strong>${safeTitle}</strong>` +
                        (updateTitle ? ` (${updateTitle})` : '') + `: <code>${safePmId}</code>${teamText} make the changes in the ` +
                        `project's own workspace.</p>`;
                    approvalButtons =
                        `<button class="approve-project-btn" data-pm-id="${safePmId}" data-mode="update" data-label="Approve update">Approve update</button> ` +
                        `<button class="approve-project-btn" data-pm-id="${safePmId}" data-mode="new" data-label="Start as a new project instead">Start as a new project instead</button>`;
                }
                displayContent = `
                    <strong>${cardHeading}</strong><br>
                    Project Title: <strong>${safeTitle}</strong><br>
                    PM Agent ID: <code>${safePmId}</code><br>
                    ${existingNote}
                    <details>
                        <summary>View Plan</summary>
                        <pre>${safePlan}</pre>
                    </details>
                    <div class="approval-buttons">${approvalButtons}</div>
                `;
                targetAreaId = 'conversation-area'; // Route to main chat
                displayType = 'system_request'; // Use a specific class for styling
                displayAgentId = 'system'; // Display as from the system
                shouldDisplay = true; // Let displayMessage handle it
                break;

            case 'constitutional_guardian_intervention':
                console.log("Handler: Formatting constitutional_guardian_intervention for internal comms", data);
                displayAgentId = escapeHTML(data.agent_id || 'system');
                displayPersonaForUI = 'Constitutional Guardian';
                const severity = escapeHTML(data.severity || 'info');
                const interventionType = escapeHTML(data.intervention_type || 'general');
                const desc = escapeHTML(data.description || 'Intervention triggered.');
                
                displayContent = `<strong style="color:var(--accent-color);">[GUARDIAN INTERVENTION: ${interventionType.toUpperCase()}]</strong>
                                  <br>Severity: <em>${severity}</em>
                                  <br>${desc}`;
                
                displayType = 'system_event';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'cg_concern': // Renamed from constitutional_concern
                console.log("Handler: Formatting cg_concern for main chat", data);
                // Fields based on observed log: { agent_id, concern_details, original_text, type: "cg_concern" }
                displayAgentId = escapeHTML(data.agent_id || 'system');
                displayPersonaForUI = escapeHTML(data.persona || 'Constitutional Guardian');

                const guardianReportDetails = escapeHTML(data.concern_details || "No details provided.");
                const originalReviewedText = data.original_text ? escapeHTML(data.original_text) : ''; // Already escaped if not empty

                // Round 2o: the concern reached the user after the escalation ladder (PM -> Admin AI); all agents are paused
                const defaultOptions = [
                    { text: "Approve", command: "acknowledge_cg_concern" },
                    { text: "Revise with feedback", command: "feedback_cg_concern" },
                    { text: "Stop agent", command: "stop_cg_concern" }
                ];
                const concernWhat = data.kind === 'message'
                    ? `${escapeHTML(data.agent_id || 'agent')}'s message to ${escapeHTML(data.target_id || 'another agent')}`
                    : `${escapeHTML(data.agent_id || 'agent')}'s reply`;
                const trailItems = Array.isArray(data.trail) ? data.trail.map(step => `<li>${escapeHTML(String(step))}</li>`).join('') : '';

                let buttonsHTML = '';
                defaultOptions.forEach(option => {
                    buttonsHTML += `<button class="message-button" data-command="${escapeHTML(option.command)}" data-original-text="${originalReviewedText}" data-agent-id="${escapeHTML(data.agent_id || 'unknown_agent')}">${escapeHTML(option.text)}</button>`;
                });

                displayContent = `
                    <div class="cg-concern-card">
                        <p><strong>${displayPersonaForUI} held ${concernWhat}:</strong></p>
                        <p>${guardianReportDetails}</p>
                        ${data.critical ? `<p><strong>Critical principle(s): ${escapeHTML((data.principles || []).join(', '))}</strong></p>` : ''}
                        ${data.system_paused ? '<p><em>All agents are paused until you decide.</em></p>' : ''}
                        ${trailItems ? `<details><summary>How it got here</summary><ul>${trailItems}</ul></details>` : ''}
                        ${originalReviewedText ? `
                        <details>
                            <summary>View Original Text Reviewed</summary>
                            <pre>${originalReviewedText}</pre> {/* originalReviewedText is already escaped */}
                        </details>
                        ` : ''}
                        <textarea class="cg-feedback-input" rows="2" placeholder="Feedback for 'Revise with feedback' (what must change)"></textarea>
                        <div class="options-container">${buttonsHTML}</div>
                    </div>
                `;
                targetAreaId = 'conversation-area';
                displayType = 'cg_concern_message'; // New specific display type
                shouldDisplay = true;
                break;

            // --- Round 6f: a worker's task stayed STUCK after its PM and the Admin AI were told; all agents are paused ---
            case 'stuck_task_decision': {
                const stuckAgent = escapeHTML(data.agent_id || 'worker');
                const stuckDecisionId = escapeHTML(data.decision_id || '');
                const stuckOptions = [
                    { text: "Tell the Admin AI", action: "tell_admin" },
                    { text: "Keep going", action: "keep_going" },
                    { text: `Stop ${stuckAgent}`, action: "stop_worker" }
                ];
                let stuckButtonsHTML = '';
                stuckOptions.forEach(option => {
                    stuckButtonsHTML += `<button class="message-button" data-stuck-decision-id="${stuckDecisionId}" data-stuck-action="${escapeHTML(option.action)}">${escapeHTML(option.text)}</button>`;
                });
                displayAgentId = 'system';
                displayContent = `
                    <div class="cg-concern-card stuck-task-card">
                        <p><strong>Needs your decision: ${stuckAgent} is stuck on ${escapeHTML(data.description || ('task ' + (data.task_id || '')))}</strong></p>
                        <p>${escapeHTML(data.content || data.message || '')}</p>
                        ${data.system_paused ? '<p><em>All agents are paused until you decide (typing a message in the chat also answers it).</em></p>' : ''}
                        <textarea class="cg-feedback-input" rows="2" placeholder="For 'Tell the Admin AI': what should happen to this task (change it, drop it, a hint)"></textarea>
                        <div class="options-container">${stuckButtonsHTML}</div>
                    </div>
                `;
                targetAreaId = 'conversation-area';
                displayType = 'cg_concern_message';
                shouldDisplay = true;
                break;
            }

            // --- Round 4h: the model server is down / answers again (Main Chat Area) ---
            case 'provider_outage':
                displayContent = escapeHTML(data.content || 'The model server does not answer.');
                displayAgentId = 'system';
                displayType = 'error';
                targetAreaId = 'conversation-area';
                break;
            case 'provider_recovered':
                displayContent = escapeHTML(data.content || 'The model server answers again.');
                displayAgentId = 'system';
                displayType = 'system_confirmation';
                targetAreaId = 'conversation-area';
                break;
            // --- Round 6b: a framework notice for the user (e.g. the Admin AI ended its turn without an answer) ---
            case 'framework_notice':
                displayContent = escapeHTML(data.content || '');
                displayAgentId = 'system';
                displayType = 'error';
                targetAreaId = 'conversation-area';
                break;
            // --- Round 5r: the computer was asleep (the agents were frozen, no hang) ---
            case 'host_sleep':
                displayContent = escapeHTML(data.content || 'This computer was asleep; the agents continue.');
                displayAgentId = 'system';
                displayType = 'system_confirmation';
                targetAreaId = 'conversation-area';
                break;

            // --- Project Approved Confirmation (Main Chat Area) ---
             case 'project_approved':
                 displayContent = `✅ Project Approved: ${escapeHTML(data.message || `Project for PM ${data.pm_agent_id} started.`)}`;
                 displayAgentId = 'system';
                 displayType = 'system_confirmation'; // Use a specific class
                 targetAreaId = 'conversation-area'; // Route to main chat
                 break;

            // --- Admin AI Responses ---
            case 'response_chunk':
                 if (agentId === 'admin_ai') {
                     targetAreaId = 'internal-comms-area'; // <<< CORRECT: Chunks go to internal comms
                     displayType = 'response_chunk'; // Style as chunk
                 } else {
                     // Other agents' chunks also go to internal comms for now
                     targetAreaId = 'internal-comms-area';
                     displayType = 'response_chunk';
                 }
                 
                 // Clear indicator when stream starts
                 ui.clearAgentLoadingIndicator(displayAgentId);
                 
                 // Handle empty chunks if necessary
                 if (displayContent === undefined || displayContent === null) {
                     displayContent = '[Empty Chunk]';
                     console.warn(`Handler: Received empty response_chunk from ${agentId}.`);
                 }
                 break;
            case 'agent_response': // Assuming this is used for the final complete message from Admin AI
            case 'final_response': // Handling both just in case
                 // Remove System Loading message if it exists
                 const sysLoading = document.getElementById('system-loading-indicator');
                 if (sysLoading) sysLoading.remove();
                 
                 // Clear indicator when stream completes
                 ui.clearAgentLoadingIndicator(displayAgentId);
                 
                 if (agentId === 'admin_ai') {
                     targetAreaId = 'conversation-area'; // <<< CORRECT: Final message goes to main chat
                     displayType = 'agent_response'; // Style as agent response
                 } else {
                    // Check if it's a constitutional agent's final response, should not go to internal-comms
                    if (agentId !== data.agent_id || messageType !== 'cg_concern') { // Avoid double display or wrong routing for constitutional concerns
                        targetAreaId = 'internal-comms-area';
                        displayType = 'log';
                    } else {
                        // This case should ideally be handled by 'cg_concern' block if that's the final message format
                        // If not, and it's a final response from constitutional agent meant for chat, this might need adjustment
                        // For now, prevent display if it's a duplicate or misrouted cg_concern message
                        shouldDisplay = false;
                    }
                 }
                 // Handle empty final messages
                 if (displayContent === undefined || displayContent === null) {
                    if(targetAreaId === 'internal-comms-area') {
                        displayContent = '[Empty Final Response/Msg]'; // This is a literal, no need to escape
                    } else {
                        shouldDisplay = false; // Don't show empty final messages in main chat
                    }
                    console.warn(`Handler: Received ${messageType} from ${agentId} with no content.`);
                 } else {
                    // Escape the content if it's not empty and is meant for display
                    // This ensures that if displayContent was data.content, it gets escaped.
                    displayContent = escapeHTML(displayContent);
                 }
                 break;

            // --- Other Internal Comms ---
            case 'status':
                if (data.backend_instance_id) {
                    const storedId = sessionStorage.getItem('te_backend_instance_id');
                    if (storedId && storedId !== data.backend_instance_id) {
                        console.log("Handler: Backend restart detected! Clearing frontend caches.");
                        clearStoredMessages();
                        if (DOM.conversationArea) {
                            DOM.conversationArea.innerHTML = '';
                        }
                        if (DOM.internalCommsArea) {
                            // Don't clear completely, just clear old messages out of it
                            // Or completely clear it, connecting message got removed anyway
                            DOM.internalCommsArea.innerHTML = '';
                        }
                    }
                    sessionStorage.setItem('te_backend_instance_id', data.backend_instance_id);
                }
                // Fallthrough to the other generic logging
            case 'system_event': // Catchall if not handled above
            case 'log':
                displayContent = escapeHTML(data.content || data.message || `Event: ${messageType}`);
                displayAgentId = agentId || 'system';
                targetAreaId = 'internal-comms-area';
                break;
            case 'error':
                displayContent = `❗ Error (${escapeHTML(agentId)}): ${escapeHTML(data.content || 'Unknown error')}`;
                displayAgentId = agentId || 'system';
                displayType = 'error';
                targetAreaId = 'internal-comms-area';
                break;
            case 'tool_requests':
                displayContent = `Requesting Tool(s): ${escapeHTML(JSON.stringify(data.calls))}`;
                displayType = 'log-tool-use';
                targetAreaId = 'internal-comms-area';
                 break;
            case 'tool_result': // Corrected type name from backend? Assuming 'tool_result'
                displayContent = `Tool Result (${escapeHTML(data.call_id || 'N/A')}): ${escapeHTML(data.content)}`;
                displayType = 'log-tool-use';
                targetAreaId = 'internal-comms-area';
                break;
             case 'system_feedback': // Handle system feedback explicitly
                 displayContent = `System Feedback: ${escapeHTML(data.content)}`;
                 displayType = 'system_event'; // Style like other system events
                 targetAreaId = 'internal-comms-area';
                 break;

            // --- NEW: Missing message type handlers ---
            case 'agent_thought':
                console.log("Handler: Explicitly handling agent_thought for", data.agent_id);
                displayContent = `🤔 Thought (${escapeHTML(data.agent_id || 'Unknown Agent')}): ${escapeHTML(data.content || 'No thought content')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'agent_thought';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'system_error_feedback':
                console.log("Handler: Explicitly handling system_error_feedback for", data.agent_id);
                displayContent = `⚠️ System Error Feedback (${escapeHTML(data.agent_id || 'System')}): ${escapeHTML(data.content || 'No feedback content')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'system_error_feedback';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'system_notification':
                console.log("Handler: Explicitly handling system_notification for", data.agent_id);
                displayContent = `📢 System Notification (${escapeHTML(data.agent_id || 'System')}): ${escapeHTML(data.content || 'No notification content')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'system_notification';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'malformed_tool_call':
                console.log("Handler: Explicitly handling malformed_tool_call for", data.agent_id);
                const toolName = data.tool_name || 'Unknown Tool';
                const errorMsg = data.error_message || 'Unknown error';
                displayContent = `❌ Malformed Tool Call (${escapeHTML(data.agent_id || 'Unknown Agent')}): Tool '${escapeHTML(toolName)}' - ${escapeHTML(errorMsg)}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'malformed_tool_call';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'workflow_executed':
                console.log("Handler: Explicitly handling workflow_executed for", data.agent_id);
                const workflowName = data.workflow_name || 'Unknown Workflow';
                const workflowSuccess = data.success ? '✅' : '❌';
                displayContent = `${workflowSuccess} Workflow (${escapeHTML(data.agent_id || 'Unknown Agent')}): '${escapeHTML(workflowName)}' - ${escapeHTML(data.message || 'No details')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'workflow_executed';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'pm_startup_missing_task_list_after_think':
                console.log("Handler: Explicitly handling pm_startup_missing_task_list_after_think for", data.agent_id);
                displayContent = `⚠️ PM Startup Issue (${escapeHTML(data.agent_id || 'Unknown PM')}): Missing task list after think block`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'pm_startup_error';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'pm_completion_verification_triggered':
                console.log("Handler: Explicitly handling pm_completion_verification_triggered for", data.agent_id);
                displayContent = `🔍 PM Completion Check (${escapeHTML(data.agent_id || 'Unknown PM')}): Verifying project completion status`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'pm_completion_verification';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'invalid_state_request_output':
                console.log("Handler: Explicitly handling invalid_state_request_output for", data.agent_id);
                displayContent = `❌ Invalid State Request (${escapeHTML(data.agent_id || 'Unknown Agent')}): ${escapeHTML(data.content || 'No details')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'invalid_state_request';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            // Additional message types that may appear in logs but don't have explicit handlers yet
            case 'cg_escalation': // Round 2o: a Guardian concern moving along the ladder (worker -> PM -> Admin AI -> user)
                displayContent = `⚖️ ${escapeHTML(data.content || 'Constitutional Guardian concern')}` +
                    (data.concern ? ` - ${escapeHTML(data.concern)}` : '');
                displayAgentId = data.agent_id || 'system';
                displayType = 'constitutional_concern';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'cg_concern_raised': // Alternative name for constitutional concerns
                console.log("Handler: Explicitly handling cg_concern_raised for", data.agent_id);
                displayContent = `⚖️ Constitutional Concern Raised (${escapeHTML(data.agent_id || 'Unknown Agent')}): ${escapeHTML(data.content || data.concern_details || 'No details')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'constitutional_concern';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'constitutional_guardian_intervention':
                console.log("Handler: Explicitly handling constitutional_guardian_intervention for", data.agent_id);
                displayContent = `🚨 CG Intervention (${escapeHTML(data.agent_id || 'Unknown Agent')}): ${escapeHTML(data.intervention_type || data.content || 'Pattern Detected')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'system_event';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'awaiting_user_review_cg': // From logs: "Final status for this attempt: awaiting_user_review_cg"
                console.log("Handler: Explicitly handling awaiting_user_review_cg for", data.agent_id);
                displayContent = `⏳ Awaiting User Review (${escapeHTML(data.agent_id || 'Unknown Agent')}): Constitutional Guardian review pending`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'awaiting_review';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'cg_review_complete': // Potential follow-up message type
                console.log("Handler: Explicitly handling cg_review_complete for", data.agent_id);
                displayContent = `✅ Constitutional Review Complete (${escapeHTML(data.agent_id || 'Unknown Agent')}): ${escapeHTML(data.content || 'Review completed')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'review_complete';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'agent_cycle_complete': // When agent cycles finish
                console.log("Handler: Explicitly handling agent_cycle_complete for", data.agent_id);
                displayContent = `🔄 Agent Cycle Complete (${escapeHTML(data.agent_id || 'Unknown Agent')}): ${escapeHTML(data.status || 'Cycle finished')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'cycle_complete';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'agent_raw_response': // Raw response from agent before post-processing
                console.log("Handler: Explicitly handling agent_raw_response for", data.agent_id);
                const rawContent = data.content || 'No raw content';
                // Format the raw response with >>> and <<< markers like in the logs
                displayContent = `📄 Raw Response (${escapeHTML(data.agent_id || 'Unknown Agent')}):<br><pre>>>><br>${escapeHTML(rawContent)}<br><<<</pre>`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'agent_raw_response';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'tool_execution_start': // Tool execution started
                console.log("Handler: Explicitly handling tool_execution_start for", data.agent_id);
                const startToolName = data.tool_name || 'Unknown Tool';
                const toolArgsStr = data.tool_args ? JSON.stringify(data.tool_args).substring(0, 100) : '{}';
                displayContent = `🔧 Tool Execution Started (${escapeHTML(data.agent_id || 'Unknown Agent')}): '${escapeHTML(startToolName)}' with args: ${escapeHTML(toolArgsStr)}${toolArgsStr.length > 100 ? '...' : ''}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'tool_execution_start';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'tool_execution_complete': // Tool execution completed
                console.log("Handler: Explicitly handling tool_execution_complete for", data.agent_id);
                const completedToolName = data.tool_name || 'Unknown Tool';
                const success = data.success;
                const statusIcon = success ? '✅' : '❌';
                
                if (success) {
                    const resultSummary = data.result_summary || 'No result summary';
                    displayContent = `${statusIcon} Tool Execution Complete (${escapeHTML(data.agent_id || 'Unknown Agent')}): '${escapeHTML(completedToolName)}' - Success<br><small>Result: ${escapeHTML(resultSummary)}</small>`;
                } else {
                    const errorMessage = data.error_message || 'Unknown error';
                    displayContent = `${statusIcon} Tool Execution Failed (${escapeHTML(data.agent_id || 'Unknown Agent')}): '${escapeHTML(completedToolName)}'<br><small>Error: ${escapeHTML(errorMessage)}</small>`;
                }
                
                displayAgentId = data.agent_id || 'system';
                displayType = success ? 'tool_execution_complete_success' : 'tool_execution_complete_failure';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;
            case 'context_summarization':
                console.log("Handler: Explicitly handling context_summarization for", data.agent_id);
                displayContent = `📝 Context Summarized (${escapeHTML(data.agent_id || 'Unknown Agent')}): ${data.original_message_count || '?'} → ${data.summarized_message_count || '?'} messages`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'system_event';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'cg_cycle_blocked':
            case 'cycle_blocked':
                console.log(`Handler: Explicitly handling ${messageType} for`, data.agent_id);
                displayContent = `⏸️ Cycle Blocked (${escapeHTML(data.agent_id || 'Unknown Agent')}): ${escapeHTML(data.message || 'Blocked')}`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'system_event';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            case 'xml_recovery_success':
                console.log("Handler: Explicitly handling xml_recovery_success for", data.agent_id);
                displayContent = `🔧 XML Recovery (${escapeHTML(data.agent_id || 'Unknown Agent')}): Recovered ${data.recovered_calls || '?'} tool call(s)`;
                displayAgentId = data.agent_id || 'system';
                displayType = 'system_event';
                targetAreaId = 'internal-comms-area';
                shouldDisplay = true;
                break;

            // --- END NEW handlers ---

            default:
                console.warn(`Handler: Received unknown message type: ${messageType}`, data);
                targetAreaId = 'internal-comms-area';
                displayContent = `Unknown msg type '${escapeHTML(messageType)}': ${escapeHTML(JSON.stringify(data))}`;
                displayAgentId = 'system';
                displayType = 'status';
        }

        // --- Display Message ---
        if (shouldDisplay && targetAreaId && displayContent !== undefined) {
             console.log(`Handler: Final display call: target=${targetAreaId}, type=${displayType}, agentId=${displayAgentId}`);
             ui.displayMessage(displayContent, displayType, targetAreaId, displayAgentId, displayPersonaForUI);
        }

        // --- Trigger Agent Status UI Redraw ---
        if (triggerStatusRedraw) {
            console.log("Handler: Triggering agent status UI redraw.");
            ui.updateAgentStatusUI();
        }

    } catch (error) {
        console.error("Error in handleWebSocketMessage:", error);
        ui.displayMessage(`!! JS Error handling WebSocket message: ${escapeHTML(error.message)} !!`, 'error', 'internal-comms-area', 'frontend');
    }
};

// --- NEW: Generic Button Click Handler ---
export const handleMessageButtonClick = (event) => {
    console.log("Handler: handleMessageButtonClick triggered.", event);
    const clickedElement = event.target;
    console.log("Handler: Clicked element:", clickedElement);

    const actualMessageButton = clickedElement.closest('button.message-button');
    const actualApproveButton = clickedElement.closest('button.approve-project-btn');

    if (actualMessageButton) {
        console.log("Handler: Clicked .message-button:", actualMessageButton);
        console.log("Handler: Button dataset:", actualMessageButton.dataset);

        const command = actualMessageButton.dataset.command;
        const originalText = actualMessageButton.dataset.originalText;
        const concernId = actualMessageButton.dataset.concernId; // For older constitutional_response
        const payloadString = actualMessageButton.dataset.payload; // For older constitutional_response
        const buttonText = actualMessageButton.textContent;

        if (command) {
            let messageToSend;
            let messageObject;

            if (actualMessageButton.dataset.stuckDecisionId) { // Round 6f: a stuck-task card's answer
                const stuckCard = actualMessageButton.closest('.stuck-task-card');
                const stuckFeedbackBox = stuckCard ? stuckCard.querySelector('textarea.cg-feedback-input') : null;
                const stuckFeedback = stuckFeedbackBox ? stuckFeedbackBox.value.trim() : '';
                const stuckAction = actualMessageButton.dataset.stuckAction;
                messageObject = {
                    type: "stuck_task_response",
                    decision_id: actualMessageButton.dataset.stuckDecisionId,
                    action: stuckAction,
                    user_feedback: (stuckAction === "tell_admin" && stuckFeedback) ? stuckFeedback : null
                };
                if (stuckCard) {
                    stuckCard.querySelectorAll('button.message-button').forEach(button => { button.disabled = true; });
                    if (stuckFeedbackBox) { stuckFeedbackBox.disabled = true; }
                }
                messageToSend = JSON.stringify(messageObject);
                const chosen = (stuckAction === "tell_admin" && stuckFeedback) ? `${buttonText}: ${stuckFeedback}` : buttonText;
                ui.displayMessage(escapeHTML(`You chose to: ${chosen}`), 'user', 'conversation-area', 'human_user');

            } else if (originalText !== undefined) { // CG Concern Response Path
                console.log("Handler: 'originalText' condition met. Processing as cg_concern button.");
                const agentIdForConcern = actualMessageButton.dataset.agentId;
                if (!agentIdForConcern || agentIdForConcern === 'unknown_agent') {
                    console.warn("Handler: agentIdForConcern is missing or 'unknown_agent' on the CG concern button. This may lead to issues targeting the correct agent for resolution.");
                    // Potentially send without agent_id or handle as an error, depending on backend strictness
                }

                // Round 2o: 'Revise with feedback' sends the text typed into the card's feedback box
                const concernCard = actualMessageButton.closest('.cg-concern-card');
                const feedbackBox = concernCard ? concernCard.querySelector('textarea.cg-feedback-input') : null;
                const typedFeedback = feedbackBox ? feedbackBox.value.trim() : '';
                messageObject = {
                    type: "cg_concern_response",
                    action: command,
                    original_text: originalText,
                    user_feedback: (command === "feedback_cg_concern" && typedFeedback) ? typedFeedback : null,
                    agent_id: agentIdForConcern // Add the agent_id to the message
                };
                if (concernCard) {
                    concernCard.querySelectorAll('button.message-button').forEach(button => { button.disabled = true; });
                }
                messageToSend = JSON.stringify(messageObject);
                ui.displayMessage(escapeHTML(`You chose to: ${buttonText}`), 'user', 'conversation-area', 'human_user');

            } else if (concernId) { // Older Constitutional Response Path
                console.log("Handler: Handling button click with data-concern-id (older constitutional_response flow).");
                messageObject = {
                    type: "constitutional_response",
                    action: command,
                    concern_id: concernId,
                    user_feedback: null,
                };
                if (payloadString) {
                    try {
                        messageObject.payload = JSON.parse(payloadString);
                    } catch (e) {
                        console.error("Handler: Failed to parse payload JSON for button command:", payloadString, e);
                    }
                }
                messageToSend = JSON.stringify(messageObject);
                ui.displayMessage(escapeHTML(`Decision: ${buttonText} (for concern ${concernId})`), 'user', 'conversation-area', 'human_user');

            } else { // Generic message button (if any other)
                console.log("Handler: Clicked .message-button does not seem to be a cg_concern or older constitutional_response button.");
                messageToSend = command; // Assuming command is a simple string for other cases
                ui.displayMessage(escapeHTML(command), 'user', 'conversation-area', 'human_user');
            }

            console.log("Handler: Preparing to send WebSocket message:", messageToSend);
            if (messageToSend) {
                ws.sendMessage(messageToSend);
            } else {
                console.warn("Handler: messageToSend was not defined, WebSocket message aborted.", "Command was:", command);
            }

            // Disable all buttons in the same options container
            const parentOptionsContainer = actualMessageButton.closest('.options-container') || actualMessageButton.closest('.options');
            if (parentOptionsContainer) {
                parentOptionsContainer.querySelectorAll('.message-button').forEach(btn => {
                    btn.disabled = true;
                    btn.style.opacity = '0.5';
                });
            }
        } else {
            console.warn("Handler: Clicked .message-button has no data-command attribute.");
        }

    } else if (actualApproveButton) {
        console.log("Handler: Clicked .approve-project-btn:", actualApproveButton);
        const pmId = actualApproveButton.dataset.pmId;
        const commandText = `approve project ${pmId}`;
        console.log(`Handler: Approve Project button clicked for PM: ${pmId}`);

        ui.displayMessage(escapeHTML(commandText), 'user', 'conversation-area', 'human_user');
        ws.sendMessage(commandText);

        actualApproveButton.disabled = true;
        actualApproveButton.textContent = 'Approval Sent';
        actualApproveButton.style.backgroundColor = '#ccc';
        // Round 2o: with two choices (continue / new), the other button is disabled too
        const approvalGroup = actualApproveButton.closest('.approval-buttons');
        if (approvalGroup) {
            approvalGroup.querySelectorAll('button.approve-project-btn').forEach(button => { button.disabled = true; });
        }

    } else {
        console.log("Handler: Clicked element is not a recognized button type (message-button or approve-project-btn):", clickedElement);
    }
};
// --- END NEW ---


// --- UI Event Handlers ---

export const handleSendMessage = () => {
    console.log("Handler: Send button clicked or Enter pressed.");
    const message = DOM.messageInput?.value?.trim();
    // --- MODIFIED: Use imported getter ---
    const currentAttachedFile = getAttachedFile();
    // --- END MODIFIED ---

    if (message || currentAttachedFile) {
        if (currentAttachedFile) {
            // Send structured message with file content
            const messageData = {
                type: 'user_message_with_file',
                text: message,
                filename: currentAttachedFile.name,
                file_content: currentAttachedFile.content
            };
             ws.sendMessage(JSON.stringify(messageData));
             // Display user message *locally* in chat area
             ui.displayMessage(escapeHTML(message) + `<br><small><i>[Attached: ${escapeHTML(currentAttachedFile.name)}]</i></small>`, 'user', 'conversation-area', 'human_user'); // Added agentId
             handleClearAttachment(); // Clear file after sending
        } else {
            // Send plain text message
            ws.sendMessage(message);
            // Display user message *locally* in chat area
            ui.displayMessage(escapeHTML(message), 'user', 'conversation-area', 'human_user'); // Added agentId
        }
        if (DOM.messageInput) {
            DOM.messageInput.value = '';
            DOM.messageInput.style.height = '60px'; // Reset height
            DOM.messageInput.focus(); // Keep focus on input
        }
    } else {
        console.log("Handler: Send ignored, no message or file.");
    }
};

export const handleMessageInputKeypress = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault(); // Prevent default newline
        console.log("Handler: Enter pressed in message input.");
        handleSendMessage(); // Trigger send logic
    }
};

export const handleMessageInput = () => {
    if (DOM.messageInput) {
        DOM.messageInput.style.height = 'auto'; // Reset height
        const newHeight = Math.min(Math.max(DOM.messageInput.scrollHeight, 50), 150); // Clamp height between 50 and 150
        DOM.messageInput.style.height = newHeight + 'px';
    }
};

export const handleNavButtonClick = (event) => {
    const viewId = event.currentTarget.getAttribute('data-view');
    console.log(`Handler: Nav button clicked for view: ${viewId}`);
    if (viewId) {
        ui.switchView(viewId); // Call UI function
    }
};

export const handleFileSelect = (event) => {
    const file = event.target.files[0];
    if (file) {
        console.log(`Handler: File selected: ${file.name}, Size: ${file.size}, Type: ${file.type}`);
        // Basic validation
        if (!file.type.startsWith('text/') && !/\.(py|js|json|yaml|yml|md|log|csv|html|css|xml|txt)$/i.test(file.name)) {
             alert('Error: Only text-based files are currently supported.');
             if (DOM.fileInput) DOM.fileInput.value = '';
             return;
         }
         const maxSize = 5 * 1024 * 1024; // 5MB limit
         if (file.size > maxSize) {
             alert(`Error: File size exceeds the limit of ${maxSize / 1024 / 1024}MB.`);
             if (DOM.fileInput) DOM.fileInput.value = '';
             return;
         }

        const reader = new FileReader();
        reader.onload = (e) => {
            // --- MODIFIED: Use imported setter ---
            setAttachedFile({
                name: file.name,
                content: e.target.result
            });
            ui.displayFileInfo(getAttachedFile()); // Use getter to update UI
            // --- END MODIFIED ---
        };
        reader.onerror = (e) => {
            console.error("Handler: File reading error:", e);
            alert("Error reading file.");
            handleClearAttachment();
        };
        reader.readAsText(file);
    }
    // Reset the input value so the 'change' event fires even if the same file is selected again
    event.target.value = null;
};

export const handleClearAttachment = () => {
    console.log("Handler: Clearing attachment.");
    // --- MODIFIED: Use imported setter ---
    setAttachedFile(null);
    // --- END MODIFIED ---
    if (DOM.fileInput) DOM.fileInput.value = ''; // Clear the actual file input
    ui.displayFileInfo(null); // Update UI
};

// --- Config View Handlers ---
export const handleRefreshConfig = () => {
    console.log("Handler: Refresh config button clicked.");
    configView.loadStaticAgentConfig();
};

export const handleAddAgentClick = () => {
    console.log("Handler: Add agent button clicked.");
    configView.openAgentModal(null); // Open modal for adding
};

export const handleAgentFormSubmit = async (event) => {
    event.preventDefault();
    console.log("Handler: Agent form submitted.");
    if (!DOM.agentForm) return;

    const formData = new FormData(DOM.agentForm);
    const agentId = formData.get('agent_id');
    const isEditing = !!DOM.editAgentIdInput?.value;

    // Basic validation (redundant with HTML5 required, but safe)
    if (!agentId || !formData.get('provider') || !formData.get('model')) {
        alert("Please fill in Agent ID, Provider, and Model.");
        return;
    }

    // Basic pattern check again just in case
    if (!/^[a-zA-Z0-9_-]+$/.test(agentId)) {
         alert("Agent ID can only contain alphanumeric characters, underscores, and hyphens.");
         return;
    }

    const extraArgs = {}; // Placeholder for future extra args collection

    const agentConfigData = {
        provider: formData.get('provider'),
        model: formData.get('model'),
        system_prompt: formData.get('system_prompt') || '', // Ensure string
        temperature: parseFloat(formData.get('temperature')) || 0.7, // Default if parsing fails
        persona: formData.get('persona') || 'Assistant Agent', // Default persona
        ...extraArgs
    };

    const payload = {
        agent_id: agentId,
        config: agentConfigData
    };

    const endpoint = isEditing ? `/api/config/agents/${agentId}` : '/api/config/agents';
    const method = isEditing ? 'PUT' : 'POST';
    const actionVerb = isEditing ? 'update' : 'create';

    console.log(`Handler: Attempting to ${actionVerb} agent ${agentId}...`, payload);

    try {
        // Send only config data for PUT
        const dataToSend = isEditing ? agentConfigData : payload;
        const result = await api.makeApiCall(endpoint, method, dataToSend);
        console.log(`Handler: Agent ${actionVerb} successful.`, result);
        ui.displayMessage(escapeHTML(result.message), 'system_event', 'internal-comms-area', 'system');
        ui.closeModal('agent-modal');
        configView.loadStaticAgentConfig(); // Refresh list
    } catch (error) {
        console.error(`Handler: Error ${actionVerb} agent config:`, error);
        // Error should be displayed by makeApiCall, but we can alert too
        alert(`Error ${actionVerb} agent config: ${error.responseBody?.detail || error.message || 'Unknown error'}`);
    }
};


export const handleDeleteAgentConfig = async (agentId) => {
    console.log(`Handler: Delete config requested for agent: ${agentId}`);
    if (!confirm(`Are you sure you want to delete the static configuration for agent '${agentId}'? This requires an application restart.`)) {
        return;
    }
    try {
        const result = await api.makeApiCall(`/api/config/agents/${agentId}`, 'DELETE');
        console.log(`Handler: Agent delete successful.`, result);
        ui.displayMessage(escapeHTML(result.message), 'system_event', 'internal-comms-area', 'system');
        configView.loadStaticAgentConfig(); // Refresh list
    } catch (error) {
        // Error message displayed by makeApiCall
        console.error(`Handler: Error deleting agent config for ${agentId}:`, error);
    }
};

// --- Session Management Handlers ---
export const handleProjectSelectionChange = () => {
    if (DOM.projectSelect) {
        const selectedProject = DOM.projectSelect.value;
        console.log(`Handler: Project selection changed to: ${selectedProject}`);
        session.loadSessions(selectedProject); // Call session module function
    }
};

export const handleLoadSession = async () => {
    const projectName = DOM.projectSelect?.value;
    const sessionName = DOM.sessionSelect?.value;
    console.log(`Handler: Load session clicked. Project: ${projectName}, Session: ${sessionName}`);

    if (!projectName || !sessionName) {
        ui.displaySessionStatus("Error: Please select both a project and a session.", false);
        return;
    }
    if (DOM.loadSessionButton) {
        DOM.loadSessionButton.disabled = true;
        DOM.loadSessionButton.textContent = "Loading...";
    }

    try {
        const result = await api.makeApiCall(`/api/projects/${projectName}/sessions/${sessionName}/load`, 'POST');
        console.log("Handler: Session load successful.", result);
        ui.displaySessionStatus(result.message, true);
        // UI update (clearing chat, refreshing status) should be triggered by session_loaded event from backend
        ui.switchView('chat-view'); // Switch view after successful load
    } catch (error) {
        console.error("Handler: Error loading session:", error);
        ui.displaySessionStatus(`Error loading session: ${error.responseBody?.detail || error.message || 'Unknown error'}`, false);
    } finally {
         if (DOM.loadSessionButton) {
             DOM.loadSessionButton.disabled = false;
             DOM.loadSessionButton.textContent = "Load Selected Session";
         }
    }
};

export const handleSaveSession = async () => {
    const projectName = DOM.saveProjectNameInput?.value?.trim();
    const sessionName = DOM.saveSessionNameInput?.value?.trim() || null;
    console.log(`Handler: Save session clicked. Project: ${projectName}, Session: ${sessionName || '(auto)'}`);

    if (!projectName) {
        ui.displaySessionStatus("Error: Project name is required to save.", false);
        return;
    }
    if (DOM.saveSessionButton) {
        DOM.saveSessionButton.disabled = true;
        DOM.saveSessionButton.textContent = "Saving...";
    }

    try {
        const payload = sessionName ? { session_name: sessionName } : {};
        const result = await api.makeApiCall(`/api/projects/${projectName}/sessions`, 'POST', payload);
        console.log("Handler: Session save successful.", result);
        ui.displaySessionStatus(result.message, true);
        // Refresh project list to show new project/session if created
        session.loadProjects();
        if (DOM.saveProjectNameInput) DOM.saveProjectNameInput.value = '';
        if (DOM.saveSessionNameInput) DOM.saveSessionNameInput.value = '';
    } catch (error) {
         console.error("Handler: Error saving session:", error);
         ui.displaySessionStatus(`Error saving session: ${error.responseBody?.detail || error.message || 'Unknown error'}`, false);
    } finally {
        if (DOM.saveSessionButton) {
            DOM.saveSessionButton.disabled = false;
            DOM.saveSessionButton.textContent = "Save Current Session";
        }
    }
};


export const handleShutdownServer = async () => {
    if (!confirm("Are you sure you want to gracefully power down the framework?")) {
        return;
    }
    console.log("Handler: Shutdown server requested.");
    
    ui.displaySessionStatus("Powering down framework... please wait.", true);
    
    try {
        const result = await api.makeApiCall('/api/shutdown', 'POST');
        console.log("Handler: Shutdown request sent.", result);
        ui.displaySessionStatus(result.message || "Shutdown initiated successfully. You can close this window securely.", true);
        ui.displayMessage("Framework is powering down.", 'system_event', 'internal-comms-area', 'system');
        if (DOM.shutdownServerButton) DOM.shutdownServerButton.disabled = true;
    } catch (error) {
        console.error("Handler: Error shutting down:", error);
        ui.displaySessionStatus(`Error shutting down: ${error.responseBody?.detail || error.message || 'Unknown error'}`, false);
    }
};

console.log("Frontend handlers module loaded.");

// --- Project Lifecycle Handlers ---

/**
 * Handles the Stop button click — pauses the active project.
 */
export const handleProjectStop = async () => {
    console.log("Handler: Project stop requested.");
    if (DOM.projectStopButton) {
        DOM.projectStopButton.disabled = true;
        DOM.projectStopButton.textContent = 'Stopping...';
    }
    try {
        const result = await api.stopProject();
        console.log("Handler: Project stop successful.", result);
        ui.displayMessage(`⏸️ ${result.message || 'Project paused.'}`, 'system_event', 'conversation-area', 'system');
    } catch (error) {
        console.error("Handler: Error stopping project:", error);
        ui.displayMessage(`Error stopping project: ${error.message || 'Unknown error'}`, 'error', 'conversation-area', 'system');
    } finally {
        if (DOM.projectStopButton) {
            DOM.projectStopButton.disabled = false;
            DOM.projectStopButton.textContent = '⏸️ Stop';
        }
    }
};

/**
 * Handles the Start button click — resumes the active project.
 */
export const handleProjectStart = async () => {
    console.log("Handler: Project start requested.");
    if (DOM.projectStartButton) {
        DOM.projectStartButton.disabled = true;
        DOM.projectStartButton.textContent = 'Starting...';
    }
    try {
        const result = await api.startProject();
        console.log("Handler: Project start successful.", result);
        ui.displayMessage(`▶️ ${result.message || 'Project resumed.'}`, 'system_event', 'conversation-area', 'system');
    } catch (error) {
        console.error("Handler: Error starting project:", error);
        ui.displayMessage(`Error starting project: ${error.message || 'Unknown error'}`, 'error', 'conversation-area', 'system');
    } finally {
        if (DOM.projectStartButton) {
            DOM.projectStartButton.disabled = false;
            DOM.projectStartButton.textContent = '▶️ Start';
        }
    }
};

/**
 * Handles the Download button click — shows the scope selection modal.
 */
export const handleProjectDownload = () => {
    console.log("Handler: Project download requested — showing scope modal.");
    const modal = DOM.downloadScopeModal;
    if (modal) {
        modal.style.display = 'block';
    } else {
        // Fallback: direct download with full scope
        api.downloadProject('full');
    }
};

/**
 * Handles the download scope selection from the modal.
 * @param {'full'|'workspace'} scope
 */
export const handleDownloadScopeSelect = (scope) => {
    console.log(`Handler: Download scope selected: ${scope}`);
    const modal = DOM.downloadScopeModal;
    if (modal) modal.style.display = 'none';
    api.downloadProject(scope);
};

// --- Add Event Listener (in main.js or here if appropriate) ---
// This part should ideally go in main.js where DOM elements are assigned,
// but adding it here for completeness of the logic.
// Ensure DOM.conversationArea is available before adding listener.
// document.addEventListener('DOMContentLoaded', () => {
//     if (DOM.conversationArea) {
//         DOM.conversationArea.addEventListener('click', handleMessageButtonClick);
//         console.log("Added generic message button click listener to conversation area.");
//     } else {
//         console.error("Could not attach message button listener: conversationArea not found.");
//     }
// });
