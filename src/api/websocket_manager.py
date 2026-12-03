# START OF FILE src/api/websocket_manager.py
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from typing import List, Dict, Optional, Any
import json
import asyncio # Import asyncio for create_task
import logging # Added logging
import uuid # Added for instance identification

# Import AgentManager for type hinting (optional but good practice)
# Use a forward reference string if AgentManager imports this module to avoid circular imports
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from src.agents.manager import AgentManager

logger = logging.getLogger(__name__) # Added logger

# Create an API router instance for WebSocket endpoints
router = APIRouter()

# In-memory storage for active WebSocket connections
active_connections: List[WebSocket] = []

# Generate a unique backend instance ID for each server restart
backend_instance_id = str(uuid.uuid4())

# Module-level variable to hold the AgentManager instance
# This will be set by the main application startup logic
agent_manager_instance: Optional['AgentManager'] = None

def set_agent_manager(manager: 'AgentManager'):
    """Sets the global AgentManager instance for this module."""
    global agent_manager_instance
    agent_manager_instance = manager
    logger.info("WebSocketManager: AgentManager instance set.") # Changed print to logger

async def broadcast(message: str):
    """
    Sends a message to all active WebSocket connections.
    """
    disconnected_connections: List[WebSocket] = []
    # Use a copy of the list to avoid issues if the list is modified during iteration
    connections_to_notify = list(active_connections)

    for connection in connections_to_notify:
        try:
            await connection.send_text(message)
        except WebSocketDisconnect:
            logger.warning("Broadcast: WebSocketDisconnect detected.") # Changed print to logger
            disconnected_connections.append(connection)
        except RuntimeError as e:
             # Handle cases where the connection might be closing
             logger.warning(f"Broadcast: Runtime error sending to a websocket: {e}") # Changed print to logger
             disconnected_connections.append(connection)
        except Exception as e:
            logger.error(f"Broadcast: Error sending message to a websocket: {type(e).__name__} - {e}") # Changed print to logger
            disconnected_connections.append(connection) # Assume connection is broken

    # Remove disconnected connections from the main active list
    if disconnected_connections:
        logger.info(f"Broadcast: Removing {len(disconnected_connections)} disconnected connection(s).") # Changed print to logger
        for connection in disconnected_connections:
            if connection in active_connections:
                active_connections.remove(connection)


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    Main WebSocket endpoint for handling client connections.
    - Authenticates via JWT cookie before accepting.
    - Handles incoming messages by forwarding them to the AgentManager.
    - Removes connections on disconnect.
    """
    # --- Authenticate WebSocket connection ---
    from src.api.auth import get_current_user_ws
    user = await get_current_user_ws(websocket)
    if user is None:
        await websocket.close(code=4001, reason="Authentication required")
        logger.warning(f"Rejected unauthenticated WebSocket connection from {websocket.client.host if websocket.client else 'unknown'}")
        return

    await websocket.accept()
    active_connections.append(websocket)
    client_host = websocket.client.host if websocket.client else "unknown"
    logger.info(f"New WebSocket connection from {client_host} (user: {user.username}). Total clients: {len(active_connections)}") # Changed print to logger

    # Send initial connection confirmation
    try:
        await websocket.send_text(json.dumps({
            "type": "status", 
            "message": "Connected to TrippleEffect backend!",
            "backend_instance_id": backend_instance_id,
            "username": user.username
            }))
    except Exception as e:
        logger.error(f"Error sending initial status to {client_host}: {e}") # Changed print to logger
        active_connections.remove(websocket) # Remove if initial send fails
        return # Don't proceed if we can't even send the first message

    try:
        while True:
            # Wait for a message from the client
            data = await websocket.receive_text()
            logger.debug(f"Received message from {client_host}: {data[:150]}...") # Changed print to logger, log more chars

            if not agent_manager_instance:
                # Fallback if AgentManager isn't initialized
                logger.error("WebSocket Error: AgentManager not initialized. Cannot process message.")
                await websocket.send_text(json.dumps({
                    "type": "error",
                    "content": "Backend AgentManager is not available. Please contact administrator."
                }))
                continue # Skip processing this message

            # --- Process incoming message ---
            try:
                # Check if it's a JSON message (for structured commands like override)
                message_data = json.loads(data)
                message_type = message_data.get("type")

                if message_type == "heartbeat":
                    # Respond to client heartbeat to maintain connection
                    await websocket.send_text(json.dumps({"type": "heartbeat_ack"}))
                elif message_type == "submit_user_override":
                    logger.info(f"Received user override submission from {client_host}.")
                    # Pass the override data to the AgentManager asynchronously
                    asyncio.create_task(agent_manager_instance.handle_user_override(message_data))
                elif message_type == "user_message_with_file":
                     logger.info(f"Received message with file attachment from {client_host}.")
                     # Combine text and file content for the manager (or adjust manager to handle dict)
                     # For now, let's prepend file info to the text message
                     file_info = f"[Attached File: {message_data.get('filename', 'N/A')}]\n```\n{message_data.get('file_content', '')}\n```\n\n"
                     combined_message = file_info + message_data.get('text', '')
                     asyncio.create_task(agent_manager_instance.handle_user_message(combined_message, client_id=client_host))
                elif message_type == "cg_concern_response":
                    logger.info(f"Received cg_concern_response from {client_host}.")
                    action = message_data.get("action")
                    original_text = message_data.get("original_text")
                    user_feedback = message_data.get("user_feedback")
                    agent_id_for_cg_response = message_data.get("agent_id")

                    if not agent_id_for_cg_response:
                        logger.error(
                            f"Received cg_concern_response from {client_host} without agent_id. "
                            f"Cannot correctly target agent for resolution. Defaulting to 'admin_ai' with a warning."
                        )
                        agent_id_for_cg_response = "admin_ai" # Fallback as per instructions
                    else:
                        logger.info(f"CG concern response is for agent_id: {agent_id_for_cg_response}")

                    if action and original_text is not None: # user_feedback can be None
                        if action == "acknowledge_cg_concern":
                            if agent_manager_instance and hasattr(agent_manager_instance, 'resolve_cg_concern_approve'):
                                logger.debug(f"Forwarding 'acknowledge' for CG concern for agent '{agent_id_for_cg_response}' to AgentManager.")
                                asyncio.create_task(
                                    agent_manager_instance.resolve_cg_concern_approve(agent_id=agent_id_for_cg_response)
                                )
                            else:
                                logger.error(f"AgentManager not available or missing 'resolve_cg_concern_approve' method for cg_concern_response from {client_host}.")
                                await websocket.send_text(json.dumps({
                                    "type": "error",
                                    "content": "Backend cannot process CG concern approval at this time."
                                }))
                        elif action == "stop_cg_concern":  # Round 2o: the card's 'Stop agent' button
                            if agent_manager_instance and hasattr(agent_manager_instance, 'resolve_cg_concern_stop'):
                                asyncio.create_task(agent_manager_instance.resolve_cg_concern_stop(agent_id=agent_id_for_cg_response))
                            else:
                                logger.error(f"AgentManager not available or missing 'resolve_cg_concern_stop' method for cg_concern_response from {client_host}.")
                                await websocket.send_text(json.dumps({
                                    "type": "error",
                                    "content": "Backend cannot stop the agent at this time."
                                }))
                        elif action in ["revise_plan_cg_concern", "feedback_cg_concern"]:
                            if agent_manager_instance and hasattr(agent_manager_instance, 'resolve_cg_concern_retry'):
                                # Round 2o: no typed feedback -> a default instruction (it used to send the agent its own text)
                                feedback_for_retry = user_feedback if isinstance(user_feedback, str) and user_feedback.strip() else None
                                logger.debug(f"Forwarding 'retry/feedback' for CG concern for agent '{agent_id_for_cg_response}' to AgentManager with feedback.")
                                asyncio.create_task(
                                    agent_manager_instance.resolve_cg_concern_retry(agent_id=agent_id_for_cg_response, user_feedback=feedback_for_retry)
                                )
                            else:
                                logger.error(f"AgentManager not available or missing 'resolve_cg_concern_retry' method for cg_concern_response from {client_host}.")
                                await websocket.send_text(json.dumps({
                                    "type": "error",
                                    "content": "Backend cannot process CG concern retry/feedback at this time."
                                }))
                        else:
                            logger.warning(f"Unknown action '{action}' received in cg_concern_response from {client_host}.")
                            await websocket.send_text(json.dumps({
                                "type": "error",
                                "content": f"Unknown action '{action}' for constitutional guardian response."
                            }))
                    else:
                        logger.warning(f"Received incomplete cg_concern_response from {client_host}: {message_data}")
                        # Optionally notify client of error
                        await websocket.send_text(json.dumps({
                            "type": "error",
                            "content": "Incomplete constitutional guardian response received."
                        }))
                elif message_type == "stuck_task_response":
                    # Round 6f: the user's answer on a stuck-task card (tell_admin / keep_going / stop_worker)
                    decision_id = message_data.get("decision_id")
                    action = message_data.get("action")
                    logger.info(f"Received stuck_task_response '{action}' for '{decision_id}' from {client_host}.")
                    if agent_manager_instance and hasattr(agent_manager_instance, 'resolve_stuck_task') and decision_id and action:
                        asyncio.create_task(agent_manager_instance.resolve_stuck_task(
                            decision_id=str(decision_id), action=str(action), user_feedback=message_data.get("user_feedback")))
                    else:
                        logger.warning(f"Received incomplete stuck_task_response from {client_host}: {message_data}")
                        await websocket.send_text(json.dumps({
                            "type": "error",
                            "content": "The answer to the stuck task could not be processed."
                        }))
                elif message_type == "request_full_agent_status":
                    logger.info(f"Received request_full_agent_status from {client_host}.")
                    if agent_manager_instance:
                        all_agent_statuses = agent_manager_instance.get_agent_status()
                        await websocket.send_text(json.dumps({
                            "type": "full_status",
                            "agents": all_agent_statuses,
                            "current_project": agent_manager_instance.current_project,
                            "current_session": agent_manager_instance.current_session
                        }))
                        logger.info(f"Sent full_status update to {client_host} with {len(all_agent_statuses)} agents.")
                    else:
                        logger.error("AgentManager not available. Cannot send full_status.")
                        await websocket.send_text(json.dumps({
                            "type": "error",
                            "content": "Backend AgentManager not available to provide full status."
                        }))
                elif message_type == "request_chat_history":
                    logger.info(f"Received request_chat_history from {client_host}.")
                    if agent_manager_instance:
                        admin_agent = agent_manager_instance.agents.get("admin_ai")
                        if admin_agent:
                            # --- Chat page history (user + assistant with content only) ---
                            await websocket.send_text(json.dumps({"type": "chat_history_start"}))
                            for msg in admin_agent.message_history:
                                role = msg.get("role")
                                content = msg.get("content")
                                # Skip system prompts and internal framework messages
                                if role == "system": continue
                                if role == "user" and "[System: Backend initialized" in (content or ""): continue
                                # Skip messages without meaningful content (e.g. pure tool_calls)
                                if not content or not content.strip(): continue
                                
                                msg_type = "user" if role == "user" else "agent_response"
                                await websocket.send_text(json.dumps({
                                    "type": msg_type,
                                    "agent_id": "admin_ai" if role != "user" else "human_user",
                                    "content": content
                                }))
                            await websocket.send_text(json.dumps({"type": "chat_history_end"}))
                            
                            # --- Internal comms history (everything for the comms page) ---
                            await websocket.send_text(json.dumps({"type": "internal_comms_history_start"}))
                            for msg in admin_agent.message_history:
                                role = msg.get("role")
                                content = msg.get("content", "")
                                tool_calls = msg.get("tool_calls")
                                
                                # Skip the initial system boot message
                                if role == "user" and "[System: Backend initialized" in (content or ""):
                                    continue
                                
                                if role == "system":
                                    await websocket.send_text(json.dumps({
                                        "type": "internal_comms_message",
                                        "category": "system",
                                        "agent_id": "system",
                                        "content": content
                                    }))
                                elif role == "assistant":
                                    if tool_calls:
                                        # Show tool call info in internal comms
                                        for tc in tool_calls:
                                            tc_name = tc.get("name", "unknown_tool")
                                            tc_args = tc.get("arguments", {})
                                            tc_summary = f"Tool call: {tc_name}({json.dumps(tc_args)[:200]})"
                                            await websocket.send_text(json.dumps({
                                                "type": "internal_comms_message",
                                                "category": "tool",
                                                "agent_id": "admin_ai",
                                                "content": tc_summary
                                            }))
                                    if content and content.strip():
                                        await websocket.send_text(json.dumps({
                                            "type": "internal_comms_message",
                                            "category": "agent",
                                            "agent_id": "admin_ai",
                                            "content": content
                                        }))
                                elif role == "tool":
                                    tool_content = content[:500] if content else "(empty)"
                                    await websocket.send_text(json.dumps({
                                        "type": "internal_comms_message",
                                        "category": "tool",
                                        "agent_id": msg.get("tool_call_id", "tool"),
                                        "content": f"Tool result: {tool_content}"
                                    }))
                            await websocket.send_text(json.dumps({"type": "internal_comms_history_end"}))
                            
                            logger.info(f"Sent chat history and internal comms history to {client_host}.")
                    else:
                        logger.error("AgentManager not available. Cannot send chat history.")
                        await websocket.send_text(json.dumps({
                            "type": "error",
                            "content": "Backend AgentManager not available to provide chat history."
                        }))
                else:
                    # Handle other potential JSON message types if added later
                    logger.warning(f"Received unknown JSON message type '{message_type}' from {client_host}.")
                    # Fallback: treat content as a plain message?
                    plain_text = message_data.get("text") or message_data.get("content") or str(message_data)
                    asyncio.create_task(agent_manager_instance.handle_user_message(plain_text, client_id=client_host))

            except json.JSONDecodeError:
                # If it's not JSON, treat it as a plain text message for the Admin AI
                logger.debug(f"Received plain text message from {client_host}. Forwarding to Admin AI.")
                asyncio.create_task(agent_manager_instance.handle_user_message(data, client_id=client_host))
            except Exception as e:
                 logger.error(f"Error processing incoming WebSocket message from {client_host}: {e}", exc_info=True)
                 logger.error(f"Original raw data: {data}")
                 try:
                     await websocket.send_text(json.dumps({"type": "error", "content": f"Error processing your message: {e}"}))
                 except: pass # Ignore send errors here

            # --- End message processing ---

    except WebSocketDisconnect:
        logger.info(f"WebSocket connection closed cleanly by {client_host}.") # Changed print to logger
    except Exception as e:
        # Handle other potential errors during communication
        logger.error(f"WebSocket error for {client_host}: {type(e).__name__} - {e}") # Changed print to logger
    finally:
        # Ensure connection removal on disconnect or error
        if websocket in active_connections:
            active_connections.remove(websocket)
        logger.info(f"WebSocket connection for {client_host} removed. Total clients: {len(active_connections)}") # Changed print to logger
        # Optionally try to close the websocket gracefully if connection is still open
        try:
            await websocket.close()
        except Exception:
            pass # Ignore errors during close after potential prior error
