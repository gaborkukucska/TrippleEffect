# START OF FILE src/agents/failover_handler.py
import asyncio
from typing import Dict, Any, Optional, List, Tuple, Set, TYPE_CHECKING
import logging
import time
import openai # Import openai exceptions
import aiohttp # Import aiohttp exceptions for provider-level check
from src.config.ollama_auth import ollama_auth_headers  # Round 5q
import random # For selecting alternates if no performance data

# --- NEW: Import status and error constants ---
from src.agents.constants import (
    AGENT_STATUS_IDLE, AGENT_STATUS_ERROR,
    AGENT_TYPE_PM, AGENT_TYPE_WORKER,
    KEY_RELATED_ERRORS, KEY_RELATED_STATUS_CODES, # Import error constants
    RETRYABLE_EXCEPTIONS # Add this import
)
# --- END NEW ---

# Import base Agent class for type hinting
from src.agents.core import Agent

# Import necessary components from other modules
from src.llm_providers.base import BaseLLMProvider
from src.config.settings import settings, model_registry # Import settings and registry
from src.agents.agent_lifecycle import PROVIDER_CLASS_MAP, _get_base_provider_type_for_class_lookup  # Round 3b: + the base type
from src.agents.agent_utils import sort_models_by_size_performance_id # Import the new sorter
from src.config.model_registry import ModelInfo # For type hinting
from src.config.model_registry import base_provider_type as provider_base_type, is_local_provider_name  # Round 2m: 'ollama-local' is local

# Type hint AgentManager
if TYPE_CHECKING:
    from src.agents.manager import AgentManager

logger = logging.getLogger(__name__)

# Runtime blacklist: (provider, model) pairs that returned "does not support tools".
# Persists for the lifetime of the process to avoid repeated failures, pruned after TTL.
_models_without_tool_support: Dict[tuple, float] = {}

def is_model_blacklisted(provider: str, model_id: str) -> bool:
    key = (provider, model_id)
    if key in _models_without_tool_support:
        if time.time() - _models_without_tool_support[key] < 3600: # 1 hour TTL
            return True
        else:
            del _models_without_tool_support[key]
    return False

def add_model_to_blacklist(provider: str, model_id: str):
    _models_without_tool_support[(provider, model_id)] = time.time()


# RAW template patterns that indicate the model has no proper chat template 
# and therefore likely cannot support tool calling
_RAW_TEMPLATE_PATTERNS = frozenset({
    '{{ .Prompt }}',
    '{{ .Response }}',
    '{{ .System }}{{ .Prompt }}',
})

def _is_model_raw_template(model_id: str) -> bool:
    """Check if a model has a RAW template in the registry, indicating no tool support."""
    model_info = model_registry.get_model_info(model_id)
    if model_info:
        template = model_info.get("model_template")
        if template and template.strip() in _RAW_TEMPLATE_PATTERNS:
            return True
    return False


def model_supports_tools(model_id: str) -> Optional[bool]:
    """
    Round 2n: True/False from the model's Ollama 'capabilities' ('tools' in the list), or None when they are unknown
    (older Ollama, other providers).
    """
    model_info = model_registry.get_model_info(model_id)
    capabilities = model_info.get("model_capabilities") if model_info else None
    if isinstance(capabilities, list) and capabilities:
        return "tools" in capabilities
    return None


def _lacks_tool_support(model_id: str) -> bool:
    """
    Round 2n: True if the model cannot call tools. Its capabilities decide when known: on 2026-10-21 00:02 the RAW-template
    guess skipped gemma4:12b and qwen3.5:9b (both support tools) and chose codellama:34b, which does not. Without
    capabilities, a RAW template is still taken as 'no tool support'.
    """
    known = model_supports_tools(model_id)
    if known is not None:
        return not known
    return _is_model_raw_template(model_id)

# Define provider-level errors (connection, timeout, etc.)
PROVIDER_LEVEL_ERRORS = (
    aiohttp.ClientConnectorError,
    # Round 3z: every aiohttp CONNECTION error (connection reset, server disconnected, connection timeout) - 2026-10-27
    # 15:01:31-15:02:53 the Ollama server timed out 3x and then reset the connection ("[Errno 104] Connection reset by peer",
    # aiohttp.ClientOSError). That was an "unknown error", so failover switched W1 to gemma4:12b on the SAME server: the
    # server had to load a 12B model next to the 4B one the other agents used, and W1 stayed on it for the rest of the run.
    aiohttp.ClientConnectionError,
    ConnectionError,
    asyncio.TimeoutError,
    openai.APIConnectionError,
    # Add others if needed, e.g., certain auth errors affecting the whole provider
)


def is_provider_level_error(error: Any) -> bool:
    """
    True for an error that says the PROVIDER (server) could not be reached or did not answer: PROVIDER_LEVEL_ERRORS, and
    (Round 3u) a gateway / proxy status or a 5xx HTML error page after the provider's retries
    (src/llm_providers/server_errors.py). Such an error is not counted as the agent's reply, and failover skips the
    failing server instead of switching to another model on it. Never raises.
    """
    try:
        if isinstance(error, PROVIDER_LEVEL_ERRORS):
            return True
        from src.llm_providers.server_errors import is_server_unavailable_error
        return is_server_unavailable_error(error)
    except Exception:
        return False


is_provider_level_error_check = is_provider_level_error  # handle_agent_model_failover has a local of the same name

# Key-related errors imported from constants


# --- NEW: Helper Function to Check Provider Health ---
async def _check_provider_health(base_url: str, timeout: int = 3) -> bool:
    """Performs a quick health check on the provider's base URL."""
    if not base_url:
        return False
    check_url = base_url.rstrip('/') + "/" # Check root path
    logger.debug(f"Performing health check on: {check_url}")
    try:
        # Round 5q: a protected remote Ollama gets its credentials (only servers listed in OLLAMA_API_URLS).
        async with aiohttp.ClientSession(headers=ollama_auth_headers(base_url)) as session:
            # Use a HEAD request for efficiency, fallback to GET if needed
            async with session.head(check_url, timeout=aiohttp.ClientTimeout(total=timeout), allow_redirects=False) as response:
                # Consider any 2xx or 3xx status as reachable for basic check
                if 200 <= response.status < 400:
                    logger.debug(f"Health check successful for {check_url} (Status: {response.status})")
                    return True
                else:
                    # Try GET if HEAD failed or gave non-success status
                    logger.debug(f"HEAD request failed ({response.status}), trying GET for {check_url}")
                    async with session.get(check_url, timeout=aiohttp.ClientTimeout(total=timeout)) as get_response:
                         if 200 <= get_response.status < 400:
                              logger.debug(f"Health check successful for {check_url} via GET (Status: {get_response.status})")
                              return True
                         else:
                              logger.warning(f"Health check failed for {check_url}. Status: {get_response.status}")
                              return False
    except (aiohttp.ClientConnectorError, asyncio.TimeoutError) as conn_err:
        logger.warning(f"Health check connection failed for {check_url}: {conn_err}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error during health check for {check_url}: {e}", exc_info=True)
        return False # Assume failed on unexpected error


# --- Helper Function to Select Alternate Models ---
async def _select_alternate_models(
    manager: 'AgentManager',
    agent: Agent,
    provider: str,
    original_model: str,
    tried_models_on_key: Set[str],
    max_alternates: int = 3
) -> List[str]:
    """Selects up to max_alternates different models from the same provider."""
    logger.debug(f"Selecting alternate models for provider '{provider}', original: '{original_model}', tried: {tried_models_on_key}, max: {max_alternates}")
    
    candidate_model_infos: List[Dict[str, Any]] = []
    all_provider_models_from_registry = model_registry.get_available_models_dict().get(provider, [])

    for model_data in all_provider_models_from_registry:
        model_id = model_data.get("id")
        if not model_id:
            continue

        if model_id == original_model:
            logger.debug(f"Skipping '{model_id}' for alternates: same as original_model.")
            continue
        if model_id in tried_models_on_key:
            logger.debug(f"Skipping '{model_id}' for alternates: already in tried_models_on_key.")
            continue
        if is_model_blacklisted(provider, model_id):
            logger.debug(f"Skipping '{model_id}' for alternates: known to lack tool support.")
            continue
        # Pre-filter models that cannot call tools (Round 2n: by capabilities; RAW template if they are unknown)
        if _lacks_tool_support(model_id):
            logger.info(f"Skipping '{model_id}' for alternates: no tool support (capabilities / RAW template). Blacklisting.")
            add_model_to_blacklist(provider, model_id)
            continue
            
        # Heuristic check: filter out models that are obviously vision/ocr/embedding models if tools are needed
        if agent.agent_type in [AGENT_TYPE_PM, AGENT_TYPE_WORKER]:
            bad_strings = ["ocr", "embed", "vision", "llava"]
            if any(bs in model_id.lower() for bs in bad_strings):
                logger.debug(f"Skipping '{model_id}' heuristically: name suggests it lacks general tool capabilities.")
                continue

        # Tier check
        tier_compatible = True
        if settings.MODEL_TIER == "FREE" and provider == "openrouter":
            if ":free" not in model_id.lower():
                logger.debug(f"Skipping '{model_id}' for alternates: Does not match FREE tier for openrouter.")
                tier_compatible = False
        # Add other provider/tier specific checks if necessary for 'FREE' tier
        # elif settings.MODEL_TIER == "FREE" and provider == "some_other_provider":
        #     if "free_indicator" not in model_id.lower(): tier_compatible = False
        
        if tier_compatible:
            # Ensure 'provider' key is in model_data for the sorter
            model_data_copy = dict(model_data)
            model_data_copy["provider"] = provider # The specific provider name
            candidate_model_infos.append(model_data_copy)
        else:
            logger.debug(f"Skipping '{model_id}' due to tier incompatibility with '{settings.MODEL_TIER}'.")

    if not candidate_model_infos:
        logger.info(f"No suitable candidate models found for provider '{provider}' after initial filtering.")
        return []

    # Fetch performance metrics for the specific provider
    # The sorter expects metrics format: {provider_name: {model_id: {"score": ...}}}
    # PerformanceTracker stores by "base_provider/model_id"
    # We need to prepare metrics for the sorter for the *specific provider instance*.
    provider_metrics = {}
    base_provider_name = provider_base_type(provider) # Get base name like "ollama"
    
    provider_specific_metrics_for_sorter = {}

    for model_info_dict in candidate_model_infos:
        model_id_suffix = model_info_dict["id"]
        # Construct the key as used in PerformanceTracker
        # However, performance_tracker.get_metrics expects base_provider and model_id suffix.
        metrics = manager.performance_tracker.get_metrics(base_provider_name, model_id_suffix)
        if metrics:
            if provider not in provider_specific_metrics_for_sorter:
                provider_specific_metrics_for_sorter[provider] = {}
            provider_specific_metrics_for_sorter[provider][model_id_suffix] = metrics
        else: # Ensure a default entry if no metrics found, so sorter doesn't break
            if provider not in provider_specific_metrics_for_sorter:
                provider_specific_metrics_for_sorter[provider] = {}
            provider_specific_metrics_for_sorter[provider][model_id_suffix] = {"score": 0.0, "latency": float('inf'), "calls": 0}


    logger.debug(f"Candidate models for provider '{provider}' before sorting: {[m['id'] for m in candidate_model_infos]}")
    
    # Extract target_num_parameters from the originally configured preferred model
    target_num_parameters = None
    preferred_model_id = agent.agent_config.get('config', {}).get('model', original_model)
    preferred_model_info = model_registry.get_model_info(preferred_model_id)
    if preferred_model_info and "num_parameters" in preferred_model_info:
        target_num_parameters = preferred_model_info["num_parameters"]
        logger.debug(f"Failover sorting will target preferred model '{preferred_model_id}' size: {target_num_parameters} params.")
    
    sorted_model_infos = sort_models_by_size_performance_id(
        candidate_model_infos,
        performance_metrics=provider_specific_metrics_for_sorter,
        target_num_parameters=target_num_parameters
    )
    
    logger.debug(f"Sorted models for provider '{provider}': {[m['id'] for m in sorted_model_infos]}")

    # Extract just the model IDs for the result, up to max_alternates
    alternates = [model_info["id"] for model_info in sorted_model_infos[:max_alternates]]
    
    logger.info(f"Selected {len(alternates)} alternates for provider '{provider}': {alternates} (sorted by size, perf, id)")
    return alternates

# --- Helper Function to Attempt Switching Agent ---
async def _try_switch_agent(
    manager: 'AgentManager',
    agent: Agent,
    target_provider: str,
    target_model: str,
    api_key_config: Optional[Dict[str, Any]] = None # Pass key config for remote
) -> bool:
    """Attempts to switch the agent to a new provider/model/key config."""
    agent_id = agent.agent_id
    current_provider = agent.provider_name
    current_model = agent.model
    # Use plain model name for UI message, but full provider/model for internal logs
    ui_status_model_name = target_model
    internal_log_target_name = f"{target_provider}/{target_model}"

    logger.info(f"Attempting switch for Agent '{agent_id}': Target='{internal_log_target_name}'")
    # Send clearer message to UI
    await manager.send_to_ui({"type": "status", "agent_id": agent_id, "content": f"Failover: Trying model '{ui_status_model_name}' on provider '{target_provider}'..."})

    old_provider_instance = agent.llm_provider
    new_provider_instance = None
    api_key_used = None

    try:
        # Use the imported PROVIDER_CLASS_MAP directly
        ProviderClass = PROVIDER_CLASS_MAP.get(target_provider)
        if not ProviderClass:
            # Handle dynamically discovered local providers. Round 3b: the same mapping agent creation uses - 2026-10-22
            # 20:14:31 every local model failed with "Provider class not found for 'ollama-local'": only 'ollama-local-<ip>'
            # was mapped here, not the plain 'ollama-local' (nor 'vllm-local').
            ProviderClass = PROVIDER_CLASS_MAP.get(_get_base_provider_type_for_class_lookup(target_provider))

            if not ProviderClass: # Check again after handling dynamic names
                 raise ValueError(f"Provider class not found for '{target_provider}' in PROVIDER_CLASS_MAP")

        # Prepare arguments for the provider class constructor
        current_agent_cfg = agent.agent_config.get("config", {})
        # Base args from agent config, excluding provider-specific and agent-specific ones
        provider_kwargs = {
            k: v for k, v in current_agent_cfg.items()
            if k not in ['provider', 'model', 'system_prompt', 'temperature', 'persona', 'agent_type', 'api_key', 'base_url', 'referer'] # Added agent_type exclusion
        }

        # Get base URL from registry for local, or settings for remote
        base_url = model_registry.get_reachable_provider_url(target_provider)
        # Note: get_provider_config is mainly for non-key config like referer
        provider_base_config = settings.get_provider_config(target_provider)

        final_provider_args = {**provider_kwargs, **provider_base_config} # Combine agent generic args + provider base config
        if base_url: # Override base_url if found in registry (especially for dynamic local)
            final_provider_args['base_url'] = base_url

        # Add API key config if provided (for remote providers)
        if api_key_config:
            final_provider_args.update(api_key_config) # Add/override key and potentially other key-specific settings
            api_key_used = api_key_config.get('api_key')
        elif target_provider.startswith("ollama"): # Special handling for local ollama key
             final_provider_args['api_key'] = 'ollama' # Required by some ollama clients

        # Remove None values before passing to constructor
        final_provider_args = {k: v for k, v in final_provider_args.items() if v is not None}

        # --- Explicitly remove agent_type just in case ---
        final_provider_args.pop('agent_type', None)
        # --- End explicit removal ---

        # Pass model_registry to OllamaProvider so it can look up per-model metadata at runtime
        from src.llm_providers.ollama_provider import OllamaProvider as OllamaProviderClass
        if ProviderClass == OllamaProviderClass:
            final_provider_args['model_registry'] = model_registry
            logger.debug(f"Failover: Passing model_registry to OllamaProvider for agent '{agent_id}'.")

        logger.debug(f"Instantiating {ProviderClass.__name__} with args: { {k: (v[:10]+'...' if k=='api_key' and isinstance(v, str) else v) for k,v in final_provider_args.items()} }")
        new_provider_instance = ProviderClass(**final_provider_args)

        # --- Update Agent State ---
        agent.provider_name = target_provider
        agent.model = target_model # Use the model ID the provider expects
        agent.llm_provider = new_provider_instance
        # Update last key used tracker
        if api_key_used:
            agent._last_api_key_used = api_key_used
        elif hasattr(agent, '_last_api_key_used'):
            delattr(agent, '_last_api_key_used') # Clear if switching to local

        # Update agent's stored config (use canonical ID if local)
        is_local = is_local_provider_name(target_provider)
        # Construct canonical ID ONLY for config storage
        config_model_id = f"{provider_base_type(target_provider)}/{target_model}" if is_local else target_model
        if hasattr(agent, 'agent_config') and isinstance(agent.agent_config, dict) and "config" in agent.agent_config and isinstance(agent.agent_config["config"], dict):
            agent.agent_config["config"].update({"provider": target_provider, "model": config_model_id}) # Store canonical ID in config
            logger.debug(f"Updated agent config dict: provider='{target_provider}', model='{config_model_id}'") # Log the config update

        # --- Cleanup ---
        # Close the old provider instance safely
        await manager._close_provider_safe(old_provider_instance)
        # Set status to idle, ready for the rescheduled cycle (done by caller)
        agent.set_status(AGENT_STATUS_IDLE)
        # Log success using internal name
        logger.info(f"Agent '{agent_id}' configuration switched successfully to '{internal_log_target_name}'.")
        return True # Indicate successful reconfiguration

    except Exception as switch_err:
        # Log failure using internal name
        logger.error(f"Failover switch failed for Agent '{agent_id}' -> '{internal_log_target_name}': {switch_err}", exc_info=True)
        # Attempt to close the newly created provider instance if it exists
        if new_provider_instance:
            await manager._close_provider_safe(new_provider_instance)
        # Restore old provider if possible (best effort) - This might be problematic if old one is truly broken
        # agent.provider_name = current_provider
        # agent.model = current_model
        # agent.llm_provider = old_provider_instance
        # Consider just leaving the agent in error state or trying next failover immediately
        return False


# --- Round 3z: back to the configured model ---------------------------------------------------------------------------
# A failover switch used to be for good: the agent kept the other model for the rest of the run (Round 3u noted it; on
# 2026-10-27 W1 stayed on gemma4:12b after one connection reset while every other agent used qwen3.5:4b on the same server).
# The model an agent had before its first failover is remembered (agent._configured_model); when the agent starts a NEW task,
# or FAILOVER_RETURN_AFTER_SECONDS after the switch at the end of a cycle without an error, it is switched back if that model
# is listed on its provider again (and a local server answers its health check).
FAILOVER_RETURN_AFTER_SECONDS = 600

# Round 4h+: a failover to another model of the SAME server prefers models up to this many times the size of the agent's
# own model. 2026-10-30 10:39 and 10:56 W1 (qwen3.5:4b) was failed over to qwen3.5:27b - the largest model on the one GPU
# server: prompts took 25 s, the proxy timed out (524) for other agents' requests in the queue, two replies came back empty
# (the Guardian stopped W1) and W1 made six tool calls in 28 minutes. Larger models stay possible, after the others.
FAILOVER_SIZE_FACTOR = 2.5


def model_size(all_available: Dict[str, Any], model_id: Any) -> Optional[float]:
    """The parameter count the registry knows for a model id (any provider), or None."""
    for models in (all_available or {}).values():
        for info in models or []:
            if isinstance(info, dict) and info.get("id") == model_id:
                size = info.get("num_parameters")
                if isinstance(size, (int, float)) and not isinstance(size, bool) and size > 0:
                    return float(size)
    return None


def size_capped_order(sorted_models: List[Dict[str, Any]], base_size: Optional[float],
                      factor: float = FAILOVER_SIZE_FACTOR) -> List[Dict[str, Any]]:
    """Round 4h+: the models up to factor x base_size first (in their order), then the larger ones (in their order)."""
    if not base_size or base_size <= 0:
        return list(sorted_models)
    limit = base_size * factor

    def size_of(info: Dict[str, Any]) -> float:
        value = info.get("num_parameters_sortable", info.get("num_parameters"))
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0
    within = [m for m in sorted_models if 0 < size_of(m) <= limit]
    return within + [m for m in sorted_models if m not in within]


async def return_to_configured_model(manager: 'AgentManager', agent: Any, reason: str, min_age: float = 0.0) -> bool:
    """Round 3z: switches the agent back to its configured model (see above). True if it switched. Never raises."""
    try:
        configured = getattr(agent, '_configured_model', None)
        if not isinstance(configured, dict):
            return False
        provider, model = configured.get("provider"), configured.get("model")
        if not provider or not model or (getattr(agent, 'provider_name', None), getattr(agent, 'model', None)) == (provider, model):
            agent._configured_model = None  # nothing to return to: the agent uses its configured model
            return False
        if time.time() - float(configured.get("since") or 0) < min_age:
            return False
        configured["since"] = time.time()  # the next attempt waits again, whatever happens now
        available = model_registry.get_available_models_dict().get(provider, [])
        if not any(isinstance(m, dict) and m.get("id") == model for m in available):
            logger.info(f"Failover return: '{provider}/{model}' of agent '{agent.agent_id}' is not available; it stays on "
                        f"'{agent.provider_name}/{agent.model}'.")
            return False
        if is_model_blacklisted(provider, model):
            return False
        key_config = None
        if is_local_provider_name(provider):
            url = model_registry.get_reachable_provider_url(provider)
            if not url or not await _check_provider_health(url):
                logger.info(f"Failover return: '{provider}' does not answer; agent '{agent.agent_id}' stays on '{agent.model}'.")
                return False
        else:
            key_config = await manager.key_manager.get_active_key_config(provider)
            if not key_config:
                return False
        current = f"{agent.provider_name}/{agent.model}"
        if await _try_switch_agent(manager, agent, provider, model, key_config):
            agent._configured_model = None
            if hasattr(agent, '_failover_state'):
                agent._failover_state = None
            logger.warning(f"Failover return: agent '{agent.agent_id}' is back on its configured model '{provider}/{model}' "
                           f"(was '{current}'; {reason}).")
            return True
        return False
    except Exception as err:
        logger.warning(f"Failover return for agent '{getattr(agent, 'agent_id', '?')}' failed: {err}")
        return False


# --- Main Failover Handler ---
async def _try_same_model_next_key(manager: 'AgentManager', agent: Agent, failover_state: Dict[str, Any],
                                   provider: str, model: str) -> bool:
    """
    Round 3b: switches the agent to the next key of 'provider' that this failover sequence has not tried, keeping its model.
    False when every key was tried (or none could be set).
    """
    tried_keys = failover_state["tried_keys_per_external_provider"].setdefault(provider, set())
    last_key = getattr(agent, '_last_api_key_used', None)
    if last_key:
        tried_keys.add(last_key)
    for _ in range(len(settings.PROVIDER_API_KEYS.get(provider) or [])):
        key_config = await manager.key_manager.get_active_key_config(provider)
        key = (key_config or {}).get('api_key')
        if not key:
            break
        if key in tried_keys:
            continue
        tried_keys.add(key)
        logger.info(f"Failover Step 0: trying the same model '{model}' with the next key ending '...{key[-4:]}' of '{provider}'.")
        if await _try_switch_agent(manager, agent, provider, model, key_config):
            return True
    logger.info(f"Failover Step 0: every key of '{provider}' was tried for '{model}'.")
    return False


async def handle_agent_model_failover(manager: 'AgentManager', agent_id: str, last_error_obj: Exception) -> bool:
    """
    Handles failover with refined logic:
    1. Try all models on all discovered/configured local providers.
    2. If local fails, try external providers:
       a. Get an active, untried key.
       b. Try initial model + up to 3 alternates with that key.
       c. If models fail, check if the original error was key-related.
       d. If key-related, quarantine key, get next key, repeat step 2b.
       e. If not key-related (or no more keys), try next external provider (step 2a).
    3. If all options exhausted, set agent to ERROR.

    Returns: True if a new configuration was successfully set for the agent to retry, False otherwise.
    """
    agent = manager.agents.get(agent_id)
    if not agent:
        logger.error(f"Failover Error: Agent '{agent_id}' not found during failover.")
        return False

    # --- Round 3z: remember the model the agent was configured with, to return to it later (return_to_configured_model) ---
    if not isinstance(getattr(agent, '_configured_model', None), dict):
        agent._configured_model = {"provider": agent.provider_name, "model": agent.model, "since": time.time()}

    # --- Initialize Failover State ---
    # Use a dictionary attached to the agent instance to track state across potential retries *within* the failover sequence.
    if not hasattr(agent, '_failover_state') or not agent._failover_state:
        agent._failover_state = {
          "original_provider": agent.provider_name,
          "original_model": agent.model,
          "last_error_obj": last_error_obj, # Store the error that triggered this
          "tried_local_providers": set(), # Stores unique provider names (e.g., ollama-local-...)
          "tried_models_per_local_provider": {}, # Dict[str, Set[str]]
          "tried_external_providers": set(), # Stores base provider names (e.g., openrouter)
          "tried_keys_per_external_provider": {}, # Dict[str, Set[str]]
          "tried_models_per_external_key": {}, # Dict[str, Set[str]]
          "failover_attempt_count": 0, 
          "current_external_provider": None,
          # --- ADD THESE TWO LINES ---
          "tried_keys_on_current_external": set(), # Initialize as empty set
          "tried_models_on_current_external_key": set() # Initialize as empty set
          # --- END ADDED LINES ---
      }
    else: # Update error if this is somehow re-entrant
        agent._failover_state["last_error_obj"] = last_error_obj
    # --- ALSO INITIALIZE IF MISSING ON RE-ENTRY (DEFENSIVE) ---
        if "tried_keys_on_current_external" not in agent._failover_state:
            agent._failover_state["tried_keys_on_current_external"] = set()
        if "tried_models_on_current_external_key" not in agent._failover_state:
            agent._failover_state["tried_models_on_current_external_key"] = set()
        if "failover_attempt_count" not in agent._failover_state:
            agent._failover_state["failover_attempt_count"] = 0
    # --- END DEFENSIVE INITIALIZATION ---

    failover_state = agent._failover_state
    failover_state["failover_attempt_count"] += 1

    # --- NEW: Mark the FAILED provider/model as tried BEFORE searching ---
    failed_provider = agent.provider_name # Provider that just failed
    failed_model = agent.model          # Model that just failed
    is_failed_local = is_local_provider_name(failed_provider)

    if is_failed_local:
        if failed_provider not in failover_state["tried_models_per_local_provider"]:
            failover_state["tried_models_per_local_provider"][failed_provider] = set()
        failover_state["tried_models_per_local_provider"][failed_provider].add(failed_model)
        logger.debug(f"Marked recently failed local model '{failed_provider}/{failed_model}' as tried in failover state.")
    else: # External provider
        # Need to associate with the key used, if available
        last_key_used = getattr(agent, '_last_api_key_used', None)
        if last_key_used:
            # Ensure the provider itself is tracked if this is the first key failure for it
            if failed_provider not in failover_state["tried_keys_per_external_provider"]:
                 failover_state["tried_keys_per_external_provider"][failed_provider] = set()
            failover_state["tried_keys_per_external_provider"][failed_provider].add(last_key_used)

            # Track the model failure for this specific key
            if last_key_used not in failover_state["tried_models_per_external_key"]:
                failover_state["tried_models_per_external_key"][last_key_used] = set()
            failover_state["tried_models_per_external_key"][last_key_used].add(failed_model)
            logger.debug(f"Marked recently failed external model '{failed_provider}/{failed_model}' (Key: ...{last_key_used[-4:]}) as tried in failover state.")
        else:
            # This case might be tricky - if we don't know the key, how to track?
            # Maybe add to a generic "tried_without_key" set for the provider?
            # For now, log a warning. This might need refinement if external providers without keys are common.
            logger.warning(f"Could not mark recently failed external model '{failed_provider}/{failed_model}' as tried: No last API key recorded.")
    # --- END NEW ---

    original_provider = failover_state["original_provider"] # Keep original for reference if needed
    original_model = failover_state["original_model"]
    # Use the error stored in the state for checks
    triggering_error_obj = failover_state["last_error_obj"]
    error_type_name = type(triggering_error_obj).__name__
    last_error_str = str(triggering_error_obj)

    # --- Detect "does not support tools" errors and blacklist the model ---
    if "does not support tools" in last_error_str.lower():
        blacklist_key = (failed_provider, failed_model)
        if not is_model_blacklisted(*blacklist_key):
            add_model_to_blacklist(*blacklist_key)
            logger.warning(
                f"Failover: Blacklisting model '{failed_model}' on provider '{failed_provider}' "
                f"— it does not support native tool calling. Blacklist size: {len(_models_without_tool_support)}"
            )
    # --- END tool support detection ---

    logger.warning(f"Failover Handler (Attempt {failover_state['failover_attempt_count']}): Initiating for Agent '{agent_id}' (Original: {original_provider}/{original_model}) due to error: {error_type_name} - {last_error_str[:150]}")
    await manager.send_to_ui({"type": "status", "agent_id": agent_id, "content": f"Failover: Encountered '{error_type_name}'. Trying recovery..."})

    # --- Check if error warrants failover ---
    is_provider_level_error = is_provider_level_error_check(triggering_error_obj)  # Round 3u: + gateway errors
    is_key_related_error = isinstance(triggering_error_obj, KEY_RELATED_ERRORS) or \
                         (isinstance(triggering_error_obj, openai.APIStatusError) and 
                          triggering_error_obj.status_code in KEY_RELATED_STATUS_CODES)
    
    # Only trigger failover for specific error types
    should_trigger_failover = (is_provider_level_error or 
                             is_key_related_error or
                             not isinstance(triggering_error_obj, RETRYABLE_EXCEPTIONS))
    
    if not should_trigger_failover:
        logger.info(f"Failover Handler: Error '{error_type_name}' does not warrant failover. Will retry with same configuration.")
        return False

    if is_provider_level_error:
        logger.warning(f"Error '{error_type_name}' suggests provider '{failed_provider}' is unreachable. Will skip trying models on this specific instance.")

    # Check overall attempt limit (heuristic)
    # Adjust limit based on number of providers/keys/models? For now, a high fixed limit.
    if failover_state["failover_attempt_count"] > settings.MAX_FAILOVER_ATTEMPTS * 10:
         fail_reason = f"[Failover Safety Limit Reached] Too many attempts ({failover_state['failover_attempt_count']}). Last error: {error_type_name}"
         logger.error(f"Agent '{agent_id}': {fail_reason}")
         agent.set_status(AGENT_STATUS_ERROR); await manager.send_to_ui({"type": "error", "agent_id": agent_id, "content": fail_reason})
         # Keep state for debugging? Or clear it? Let's clear it for now.
         if hasattr(agent, '_failover_state'): del agent._failover_state
         return False # Indicate failover exhausted

    # --- 0. Round 3b: a key error (rate limit, auth) of an EXTERNAL provider: the SAME model with that provider's next key ---
    # The local providers came first even for a 429 of one key. Until Round 3b that step always failed ("Provider class not
    # found for 'ollama-local'", see _try_switch_agent), so the agent went on with its own model on the next key; now that
    # local models can be reached, the next key of the same model is still tried first, local models when the keys are used up.
    if not is_failed_local and is_key_related_error and settings.PROVIDER_API_KEYS.get(failed_provider):
        if await _try_same_model_next_key(manager, agent, failover_state, failed_provider, failed_model):
            return True

    # --- 1. Try Local Providers ---
    logger.info("Failover Step 1: Trying available local providers...")
    all_available = model_registry.get_available_models_dict()
    # Get unique provider names that indicate local instances
    local_provider_names = sorted([p for p in all_available if is_local_provider_name(p)])

    # --- PASS 1: Try the SAME (original/preferred) model on a DIFFERENT healthy local API ---
    # This is the cheapest failover path as it avoids model reloads on Ollama instances.
    logger.info(f"Failover Step 1a: Trying preferred model '{original_model}' on alternative local APIs...")
    for local_provider in local_provider_names:
        # Skip the provider that just failed
        if local_provider == failed_provider:
            logger.debug(f"Pass 1 - Skipping local provider '{local_provider}': same as failed provider.")
            if is_provider_level_error:
                failover_state["tried_local_providers"].add(local_provider)
            continue
        # Skip providers already fully tried
        if local_provider in failover_state["tried_local_providers"]:
            logger.debug(f"Pass 1 - Skipping local provider '{local_provider}': already marked as tried.")
            continue

        # Initialize tried set for this provider
        if local_provider not in failover_state["tried_models_per_local_provider"]:
            failover_state["tried_models_per_local_provider"][local_provider] = set()

        # Skip if original model already tried on this provider
        if original_model in failover_state["tried_models_per_local_provider"][local_provider]:
            logger.debug(f"Pass 1 - Skipping '{original_model}' on '{local_provider}': already tried.")
            continue

        # Check if the original model is available on this provider
        models_on_provider = all_available.get(local_provider, [])
        has_original_model = any(m.get("id") == original_model for m in models_on_provider)
        if not has_original_model:
            logger.debug(f"Pass 1 - Skipping '{local_provider}': preferred model '{original_model}' not available.")
            continue

        # Health check
        provider_url = model_registry.get_reachable_provider_url(local_provider)
        if not provider_url:
            logger.warning(f"Pass 1 - Could not get URL for '{local_provider}'. Skipping.")
            failover_state["tried_local_providers"].add(local_provider)
            continue
        provider_seems_healthy = await _check_provider_health(provider_url)
        if not provider_seems_healthy:
            logger.warning(f"Pass 1 - Health check failed for '{local_provider}'. Skipping.")
            failover_state["tried_local_providers"].add(local_provider)
            continue

        # Check tool support blacklist before trying
        if is_model_blacklisted(local_provider, original_model):
            logger.info(f"Pass 1 - Skipping '{original_model}' on '{local_provider}': blacklisted (no tool support).")
            failover_state["tried_models_per_local_provider"][local_provider].add(original_model)
            continue

        # Try switching to the same model on the healthy alternative API
        logger.info(f"Failover Pass 1: Trying PREFERRED model '{original_model}' on alternative API '{local_provider}' (no model reload expected).")
        switched = await _try_switch_agent(manager, agent, local_provider, original_model, None)
        if switched:
            logger.info(f"Failover Pass 1 SUCCESS: Agent '{agent_id}' switched to same model '{original_model}' on '{local_provider}'.")
            return True
        else:
            logger.warning(f"Failover Pass 1: _try_switch_agent failed for '{local_provider}/{original_model}'.")
            failover_state["tried_models_per_local_provider"][local_provider].add(original_model)

    logger.info("Failover Step 1a: Preferred model not available on any alternative healthy local API.")

    # --- PASS 2: Try alternative models on all healthy local providers ---
    logger.info("Failover Step 1b: Trying alternative models on local providers...")
    for local_provider in local_provider_names:
        # --- Skip this specific provider instance if it's the one that just failed with a provider-level error ---
        if local_provider == failed_provider and is_provider_level_error:
            logger.debug(f"Skipping local provider '{local_provider}': It just failed with a provider-level error ({error_type_name}).")
            failover_state["tried_local_providers"].add(local_provider)
            continue
        # --- Also skip if it was marked tried in a previous failover step (e.g., exhausted models) ---
        if local_provider in failover_state["tried_local_providers"]:
             logger.debug(f"Skipping local provider '{local_provider}': Already marked as tried in a previous step.")
             continue

        logger.info(f"Considering local provider: {local_provider}")

        # Perform health check
        provider_seems_healthy = True
        if not (local_provider == failed_provider and is_provider_level_error):
            provider_url = model_registry.get_reachable_provider_url(local_provider)
            if provider_url:
                logger.debug(f"Checking health of local provider '{local_provider}' at {provider_url} before trying models...")
                provider_seems_healthy = await _check_provider_health(provider_url)
                if not provider_seems_healthy:
                    logger.warning(f"Health check failed for local provider '{local_provider}'. Skipping model attempts.")
                    failover_state["tried_local_providers"].add(local_provider)
                    continue
            else:
                logger.warning(f"Could not get URL for local provider '{local_provider}' to perform health check. Assuming unhealthy.")
                failover_state["tried_local_providers"].add(local_provider)
                continue

        # --- Proceed only if provider seems healthy ---
        logger.info(f"Trying models on local provider: {local_provider}")
        
        if local_provider not in failover_state["tried_models_per_local_provider"]:
            failover_state["tried_models_per_local_provider"][local_provider] = set()
        tried_on_this_provider = failover_state["tried_models_per_local_provider"][local_provider]

        all_models_for_this_local_provider_raw = all_available.get(local_provider, [])
        
        candidate_local_model_infos: List[Dict[str, Any]] = []
        for model_data in all_models_for_this_local_provider_raw:
            model_id = model_data.get("id")
            if not model_id: continue
            if model_id in tried_on_this_provider:
                logger.debug(f"Skipping local model '{model_id}' on '{local_provider}': already tried.")
                continue
            
            model_data_copy = dict(model_data)
            model_data_copy["provider"] = local_provider
            candidate_local_model_infos.append(model_data_copy)

        if not candidate_local_model_infos:
            logger.warning(f"No untried models found for local provider '{local_provider}'.")
        else:
            local_provider_metrics_for_sorter = {}
            base_local_provider_name = provider_base_type(local_provider)
            
            for m_info_dict in candidate_local_model_infos:
                m_id_suffix = m_info_dict["id"]
                metrics = manager.performance_tracker.get_metrics(base_local_provider_name, m_id_suffix)
                if metrics:
                    if local_provider not in local_provider_metrics_for_sorter:
                         local_provider_metrics_for_sorter[local_provider] = {}
                    local_provider_metrics_for_sorter[local_provider][m_id_suffix] = metrics
                else:
                    if local_provider not in local_provider_metrics_for_sorter:
                         local_provider_metrics_for_sorter[local_provider] = {}
                    local_provider_metrics_for_sorter[local_provider][m_id_suffix] = {"score": 0.0, "latency": float('inf'), "calls": 0}

            logger.debug(f"Sorting {len(candidate_local_model_infos)} candidate models for local provider '{local_provider}'.")
            sorted_local_models_to_try = sort_models_by_size_performance_id(
                candidate_local_model_infos,
                performance_metrics=local_provider_metrics_for_sorter
            )
            # Round 4h+: models of about the agent's own size first (not the largest model of a shared server)
            sorted_local_models_to_try = size_capped_order(sorted_local_models_to_try,
                                                           model_size(all_available, original_model))

            models_available_on_provider_tried = False
            for sorted_model_info in sorted_local_models_to_try:
                local_model_id_to_try = sorted_model_info["id"]
                if local_model_id_to_try in tried_on_this_provider: continue
                # Check tool support blacklist
                if is_model_blacklisted(local_provider, local_model_id_to_try):
                    logger.info(f"Failover: Skipping '{local_model_id_to_try}' on '{local_provider}': blacklisted (no tool support).")
                    failover_state["tried_models_per_local_provider"][local_provider].add(local_model_id_to_try)
                    continue
                # Pre-filter models that cannot call tools (Round 2n: by capabilities; RAW template if they are unknown)
                if _lacks_tool_support(local_model_id_to_try):
                    logger.info(f"Failover: Skipping '{local_model_id_to_try}' on '{local_provider}': no tool support (capabilities / RAW template). Blacklisting.")
                    add_model_to_blacklist(local_provider, local_model_id_to_try)
                    failover_state["tried_models_per_local_provider"][local_provider].add(local_model_id_to_try)
                    continue

                models_available_on_provider_tried = True
                logger.info(f"Failover: Attempting switch to (comprehensively sorted) local model: {local_provider}/{local_model_id_to_try} "
                            f"(Size: {sorted_model_info.get('num_parameters_sortable', 0)}, Score: {sorted_model_info.get('performance_score', 0.0):.2f})")
                switched = await _try_switch_agent(manager, agent, local_provider, local_model_id_to_try, None)
                if switched:
                    logger.info(f"Failover handler successfully reconfigured agent '{agent_id}' to try '{local_provider}/{local_model_id_to_try}'.")
                    return True
                else:
                    logger.warning(f"Failover: _try_switch_agent failed for local model: {local_provider}/{local_model_id_to_try}")
                    failover_state["tried_models_per_local_provider"][local_provider].add(local_model_id_to_try)
            
            if not models_available_on_provider_tried:
                 logger.warning(f"No untried models found or switch failed for all models on local provider: {local_provider} after comprehensive sort.")
        
        failover_state["tried_local_providers"].add(local_provider)
        logger.warning(f"Exhausted all models for local provider: {local_provider}")

    logger.info("Failover Step 1: Finished trying local providers.")

    # --- 2. Try External Providers ---
    logger.info("Failover Step 2: Trying available external providers...")
    external_provider_order = ["openrouter", "openai"] # Define order
    current_model_tier = settings.MODEL_TIER

    for external_provider in external_provider_order:
        # --- Skip this specific provider instance if it's the one that just failed with a provider-level error ---
        # Note: Comparing base name (e.g., 'openrouter') with the potentially dynamic failed_provider name
        # This comparison might need refinement if failed_provider can be dynamic external. Assuming failed_provider is base name for external for now.
        if external_provider == failed_provider and is_provider_level_error:
             logger.debug(f"Skipping external provider '{external_provider}': It just failed with a provider-level error ({error_type_name}).")
             # Ensure it's marked as tried
             failover_state["tried_external_providers"].add(external_provider)
             continue
        # --- Also skip if it was marked tried in a previous failover step ---
        if external_provider in failover_state["tried_external_providers"]:
             logger.debug(f"Skipping external provider '{external_provider}': Already marked as tried in a previous step.")
             continue

        if external_provider not in all_available:
             logger.debug(f"Skipping external provider '{external_provider}': Not available/reachable.")
             continue

        # Check tier compatibility
        if current_model_tier == "FREE" and external_provider != "openrouter": # Only OpenRouter has free tier currently
             logger.info(f"Skipping external provider '{external_provider}': MODEL_TIER=FREE")
             continue

        logger.info(f"Trying external provider: {external_provider}")
        # Reset key tracking for this new provider
        failover_state["tried_keys_on_current_external"].clear()
        failover_state["current_external_provider"] = external_provider
        keys_available_for_provider = True

        while keys_available_for_provider:
            # Get next *active* key for this provider, skipping already tried ones
            next_key_config = None
            potential_keys = settings.PROVIDER_API_KEYS.get(external_provider, [])
            key_found = False

            if not potential_keys:
                 logger.warning(f"No API keys configured for provider '{external_provider}'. Cannot proceed.")
                 keys_available_for_provider = False
                 continue # Break key loop

            # Use ProviderKeyManager to get the next *valid* key, respecting quarantine
            # This simplifies the logic here significantly.
            logger.debug(f"Requesting next active key for '{external_provider}' from KeyManager.")
            next_key_config = await manager.key_manager.get_active_key_config(external_provider)

            if not next_key_config or not next_key_config.get('api_key'):
                 logger.warning(f"KeyManager returned no active keys for provider: {external_provider}")
                 keys_available_for_provider = False
                 continue # Break key loop

            current_key = next_key_config['api_key']

            # Check if we've already tried this key *in this failover sequence*
            if current_key in failover_state["tried_keys_on_current_external"]:
                 logger.warning(f"Key ending '...{current_key[-4:]}' for '{external_provider}' already tried in this failover sequence. Assuming key depletion.")
                 keys_available_for_provider = False # Assume we've cycled through all
                 continue # Break key loop

            logger.info(f"Trying key ending '...{current_key[-4:]}' for provider '{external_provider}'.")
            failover_state["tried_models_on_current_external_key"].clear()

            # Try initial model (or a default) with this key
            initial_model_to_try = None
            all_external_provider_models_raw = all_available.get(external_provider, [])

            # --- New Logic: Prioritize agent's original_model on new provider/key ---
            agent_original_model_on_this_provider = None
            if any(m_info.get('id') == original_model for m_info in all_external_provider_models_raw):
                original_model_suitable_tier = False
                if current_model_tier == "ALL": original_model_suitable_tier = True
                elif current_model_tier == "FREE" and external_provider == "openrouter" and ":free" in original_model.lower(): original_model_suitable_tier = True
                
                if original_model_suitable_tier and original_model not in failover_state["tried_models_on_current_external_key"]:
                    agent_original_model_on_this_provider = original_model
                    logger.info(f"Prioritizing agent's original model '{agent_original_model_on_this_provider}' for '{external_provider}' on current key.")

            if agent_original_model_on_this_provider:
                initial_model_to_try = agent_original_model_on_this_provider
            else:
                # --- Existing Logic: Attempt to select initial model using comprehensive sort if original_model not prioritized ---
                logger.debug(f"Agent's original model not prioritized for '{external_provider}'. Attempting comprehensive sort.")
                candidate_external_model_infos: List[Dict[str, Any]] = []
                for model_data in all_external_provider_models_raw:
                    m_id = model_data.get("id")
                    if not m_id: continue
                    if m_id == original_model: continue # Already considered or not suitable

                    if m_id in failover_state["tried_models_on_current_external_key"]:
                        logger.debug(f"Skipping model '{m_id}' for initial try on '{external_provider}': already tried on current key.")
                        continue

                    tier_compatible = False
                    if current_model_tier == "ALL": tier_compatible = True
                    elif current_model_tier == "FREE" and external_provider == "openrouter" and ":free" in m_id.lower(): tier_compatible = True

                    if not tier_compatible:
                        logger.debug(f"Skipping model '{m_id}' for initial try on '{external_provider}': not compatible with tier '{current_model_tier}'.")
                        continue

                    model_data_copy = dict(model_data)
                    model_data_copy["provider"] = external_provider # Specific provider name
                    candidate_external_model_infos.append(model_data_copy)

                if candidate_external_model_infos:
                    external_provider_metrics_for_sorter = {}
                    for m_info_dict_ext in candidate_external_model_infos:
                        m_id_suffix_ext = m_info_dict_ext["id"]
                        metrics_ext = manager.performance_tracker.get_metrics(external_provider, m_id_suffix_ext)
                        if metrics_ext:
                            if external_provider not in external_provider_metrics_for_sorter: external_provider_metrics_for_sorter[external_provider] = {}
                            external_provider_metrics_for_sorter[external_provider][m_id_suffix_ext] = metrics_ext
                        else:
                            if external_provider not in external_provider_metrics_for_sorter: external_provider_metrics_for_sorter[external_provider] = {}
                            external_provider_metrics_for_sorter[external_provider][m_id_suffix_ext] = {"score": 0.0, "latency": float('inf'), "calls": 0}
                    
                    sorted_external_models = sort_models_by_size_performance_id(
                        candidate_external_model_infos,
                        performance_metrics=external_provider_metrics_for_sorter
                    )
                    if sorted_external_models:
                        initial_model_to_try = sorted_external_models[0]["id"]
                        logger.info(f"Selected initial model '{initial_model_to_try}' for '{external_provider}' based on comprehensive sort "
                                    f"(Size: {sorted_external_models[0].get('num_parameters_sortable',0)}, Score: {sorted_external_models[0].get('performance_score',0.0):.2f}).")
                    else: logger.debug(f"Comprehensive sort yielded no models for '{external_provider}'.")
                else: logger.debug(f"No candidate models for comprehensive sort for '{external_provider}' after filtering.")

                # --- Fallback B (first from registry) if comprehensive sort also fails ---
                if not initial_model_to_try:
                    logger.debug(f"Comprehensive sort failed. Using Fallback B for '{external_provider}'.")
                    if all_external_provider_models_raw: # Ensure there are models to iterate
                        for m_info_fb in all_external_provider_models_raw:
                            m_id_fb = m_info_fb.get('id')
                            if not m_id_fb: continue
                            if m_id_fb == original_model: continue # Already considered

                            model_suitable_tier_fb = False
                            if current_model_tier == "ALL": model_suitable_tier_fb = True
                            elif current_model_tier == "FREE" and external_provider == "openrouter" and ":free" in m_id_fb.lower(): model_suitable_tier_fb = True

                            if not model_suitable_tier_fb: continue
                            if m_id_fb in failover_state["tried_models_on_current_external_key"]: continue
                            
                            initial_model_to_try = m_id_fb
                            logger.info(f"Selected initial model '{initial_model_to_try}' for '{external_provider}' by fallback B (first from registry).")
                            break
            
            # Attempt the selected initial_model_to_try
            if initial_model_to_try:
                 logger.info(f"Attempting initial model '{initial_model_to_try}' with current key for provider '{external_provider}'.")
                 switched = await _try_switch_agent(manager, agent, external_provider, initial_model_to_try, next_key_config)
                 if switched:
                      logger.info(f"Failover handler successfully reconfigured agent '{agent_id}' to try '{external_provider}/{initial_model_to_try}'.")
                      return True
                 else:
                      logger.warning(f"Failover: _try_switch_agent failed for external initial model: {external_provider}/{initial_model_to_try}")
                 failover_state["tried_models_on_current_external_key"].add(initial_model_to_try)
            else:
                 logger.warning(f"No suitable initial models available for provider '{external_provider}' and tier '{current_model_tier}' after all fallbacks.")

            # Try alternate models with this key if initial failed or wasn't available
            alternate_models = await _select_alternate_models(
                manager, agent, external_provider, original_model, failover_state["tried_models_on_current_external_key"]
            )
            logger.info(f"Attempting {len(alternate_models)} alternate models with current key.")
            for alt_model in alternate_models:
                 # Ensure alternate respects tier
                 if current_model_tier == "FREE" and ":free" not in alt_model.lower() and external_provider == "openrouter":
                      logger.debug(f"Skipping alternate model '{alt_model}': Does not match FREE tier.")
                      continue

                 logger.debug(f"Failover: Attempting switch to external alternate model: {external_provider}/{alt_model}") # ADDED LOGGING
                 switched = await _try_switch_agent(manager, agent, external_provider, alt_model, next_key_config)
                 if switched: # Reconfiguration successful
                      logger.info(f"Failover handler successfully reconfigured agent '{agent_id}' to try alternate '{external_provider}/{alt_model}'.")
                      # CycleHandler will schedule the next attempt.
                      return True # Signal to CycleHandler
                 else: # ADDED LOGGING
                      logger.warning(f"Failover: _try_switch_agent failed for external alternate model: {external_provider}/{alt_model}") # ADDED LOGGING

                 # If switch failed or cycle fails later, mark model as tried for this key
                 failover_state["tried_models_on_current_external_key"].add(alt_model)
                 # failover_state["failover_attempt_count"] += 1 # REMOVE: Don't increment overall count for model switch failure

            # All models (initial + alternates) failed for this key. Check error reason.
            logger.warning(f"All model attempts failed for key ending '...{current_key[-4:]}' on provider '{external_provider}'.")
            failover_state["tried_keys_on_current_external"].add(current_key) # Mark key as tried for this failover sequence

            # Check if the *original* error that triggered failover was key-related OR provider-level
            is_key_related_error = isinstance(triggering_error_obj, KEY_RELATED_ERRORS) or \
                                   (isinstance(triggering_error_obj, openai.APIStatusError) and triggering_error_obj.status_code in KEY_RELATED_STATUS_CODES)

            # If the error was provider-level, we likely already marked the provider tried earlier.
            # If it was key-related (and not provider-level), quarantine the key.
            if is_key_related_error and not is_provider_level_error:
                logger.warning(f"Original error ({error_type_name}) was key-related. Quarantining key ending '...{current_key[-4:]}' and trying next key for '{external_provider}'.")
                await manager.key_manager.quarantine_key(external_provider, current_key)
            elif not is_provider_level_error: # Not key-related and not provider-level
                logger.info(f"Original error ({error_type_name}) was not key or provider-level. Trying next key for '{external_provider}' without quarantining.")
            # If it was provider-level, we don't quarantine the key, just move to the next provider (already handled by marking tried_external_providers)

            # Check if the provider is now depleted or marked tried
            # Use the base provider name for checking depletion and tried status
            provider_base_name = external_provider # Assuming external_provider is the base name like 'openrouter'
            if await manager.key_manager.is_provider_depleted(provider_base_name) or provider_base_name in failover_state["tried_external_providers"]:
                 logger.warning(f"Provider '{provider_base_name}' is now depleted of active keys or marked as tried.")
                 keys_available_for_provider = False # Exit key loop

        # If key loop finishes, all keys for this provider are exhausted or provider marked tried
        failover_state["tried_external_providers"].add(external_provider) # Ensure it's marked tried
        logger.warning(f"Exhausted all keys/attempts for external provider: {external_provider}")

    # --- 3. All Options Exhausted ---
    logger.error(f"Failover exhausted for Agent '{agent_id}'. No working local or external provider/model/key combination found.")
    fail_reason = f"[Failover Exhausted after {failover_state['failover_attempt_count']} attempts] Last error: {error_type_name}"
    agent.set_status(AGENT_STATUS_ERROR); await manager.send_to_ui({"type": "error", "agent_id": agent_id, "content": fail_reason})
    if hasattr(agent, '_failover_state'): del agent._failover_state # Clean up state
    return False # Indicate failover exhausted

# END OF FILE src/agents/failover_handler.py
