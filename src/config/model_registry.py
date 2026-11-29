# START OF FILE src/config/model_registry.py
import asyncio
import logging
import re
from typing import Dict, List, Optional, Set, Tuple, TYPE_CHECKING, Any
import aiohttp
from src.config.ollama_auth import auth_failure_hint, ollama_auth_headers
import json
import copy # Import copy for deepcopy in getters
import ipaddress # For naming discovered providers

# Import the new network scanner utility
from src.utils.network_utils import scan_for_local_apis

# Use type hinting to avoid circular import runtime error
if TYPE_CHECKING:
    from src.config.settings import Settings

logger = logging.getLogger(__name__)

# Default Ports and Public Endpoints
DEFAULT_OLLAMA_PORT = 11434
DEFAULT_VLLM_PORT = 8000
DEFAULT_LITELLM_PORT = 4000 # Adjust if your LiteLLM default is different

# --- Explicit Ollama URLs (Round 2l) -------------------------------------------------------------------------------------
# 2026-10-20 13:08: the user set OLLAMA_API_URLS="https://ollama.example.com" to run on a bigger machine, but the default
# localhost:11434 was still checked and registered as 'ollama-local', and agents were spread round-robin over both
# (Admin AI and PM1 on the slow local machine). Explicit Ollama URLs now REPLACE the default localhost Ollama, unless
# OLLAMA_INCLUDE_LOCALHOST=true (or a localhost URL is listed explicitly).
from urllib.parse import urlparse

_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1"})


def url_host_port(url: str) -> Tuple[str, int]:
    """(lower-case host, port) of an http(s) URL; the port defaults to 443 for https and 80 for http."""
    parsed = urlparse(url if "//" in url else f"http://{url}")
    host = (parsed.hostname or "").lower()
    try:
        port = parsed.port
    except ValueError:
        port = None
    return host, port or (443 if parsed.scheme == "https" else 80)


# --- Provider names (Round 2m) ----------------------------------------------------------------------------------------------
# A discovered local API is named '<type>-local-<host>' ('ollama-local-192-168-1-5'), '<type>-local-<host>-<n>' for a
# duplicate, and the localhost Ollama gets the canonical name 'ollama-local' (no suffix). The old rule
# name.split('-local-')[0] and the test '"-local-" in name' missed that canonical name, so the localhost Ollama counted
# as a REMOTE provider: failover never tried it, models chosen on it were stored without the 'ollama/' prefix, and the
# comprehensive model selection skipped it in the LOCAL tier.
LOCAL_PROVIDER_TYPES = ("ollama", "vllm", "litellm")
_PROVIDER_INSTANCE_RE = re.compile(r"^(?P<base>.+?)-(?:local|proxy)(?:-.*)?$")


def base_provider_type(provider_name: Optional[str]) -> str:
    """'ollama' for 'ollama-local', 'ollama-local-10-0-0-5', 'ollama-proxy'; other names ('openrouter') unchanged."""
    name = provider_name or ""
    match = _PROVIDER_INSTANCE_RE.match(name)
    return match.group("base") if match else name


def is_local_provider_name(provider_name: Optional[str]) -> bool:
    """True for a local API instance or proxy of Ollama, vLLM or LiteLLM ('ollama-local', 'vllm-local-...', 'ollama-proxy')."""
    name = provider_name or ""
    return bool(_PROVIDER_INSTANCE_RE.match(name)) and base_provider_type(name) in LOCAL_PROVIDER_TYPES


def provider_suffix_for_host(host: str) -> str:
    """The name suffix of a discovered provider: '127-0-0-1' for localhost, the dashed IP, or the dashed host name."""
    host = (host or "").lower()
    if host == "localhost":
        return "127-0-0-1"
    try:
        return str(ipaddress.ip_address(host)).replace('.', '-').replace(':', '-')
    except ValueError:
        return re.sub(r"[^a-z0-9]+", "-", host).strip("-") or "unknown-host"


def drop_default_localhost_ollama(urls: Set[str], explicit_ollama_urls: List[str], include_localhost: bool) -> Set[str]:
    """
    The URLs to verify without the default localhost Ollama (port 11434) when Ollama URLs are given explicitly and
    localhost is not wanted. Localhost URLs that are themselves in the explicit list are kept.
    """
    if not explicit_ollama_urls or include_localhost:
        return set(urls)
    explicit = {url_host_port(url) for url in explicit_ollama_urls}
    kept = set()
    for url in urls:
        host, port = url_host_port(url)
        if host in _LOOPBACK_HOSTS and port == DEFAULT_OLLAMA_PORT and (host, port) not in explicit:
            continue
        kept.add(url)
    return kept


# --- NEW: TypedDict for ModelInfo ---
from typing import TypedDict

class ModelInfo(TypedDict, total=False):
    """Structure for storing model information."""
    id: str
    name: Optional[str]
    description: Optional[str]
    provider: str
    num_parameters: Optional[int] # Field for parameter count
    family: Optional[str] # Model family (e.g., 'gemma3', 'qwen3', 'llama')
    model_stop_tokens: Optional[List[str]] # Stop tokens from model's Modelfile parameters
    model_num_ctx: Optional[int] # Native num_ctx from model's Modelfile parameters
    model_template: Optional[str] # Template string for raw-template detection
    model_capabilities: Optional[List[str]] # Round 2n: Ollama /api/show 'capabilities' (e.g. ['completion', 'tools'])
    model_renderer: Optional[str] # Round 2o: Ollama /api/show 'renderer' (built-in chat formatter, e.g. 'qwen3.5')
    model_parser: Optional[str] # Round 2o: Ollama /api/show 'parser' (built-in output/tool-call parser)
# --- END NEW ---

async def log_ollama_server_version(session: Any, base_url: str) -> Optional[str]:
    """
    Round 2y: log the Ollama server's version (GET /api/version) and return it, or None. Tool calls that the server cannot
    parse are dropped without a word in the reply (2026-10-22: PM1's modify_task five times, W2's file writes); the
    server's version is the first thing to know when that happens - the same endpoint served an older Ollama once
    (Round 2u). Never raises.
    """
    try:
        async with session.get(f"{base_url}/api/version", timeout=aiohttp.ClientTimeout(total=5)) as response:
            if response.status != 200:
                logger.info(f"Ollama endpoint {base_url}: /api/version answered HTTP {response.status}.")
                return None
            data = await response.json(content_type=None)
        version = str(data.get("version") or "").strip() if isinstance(data, dict) else ""
        if version:
            logger.info(f"Ollama endpoint {base_url}: server version {version}.")
            return version
    except Exception as version_err:
        logger.info(f"Ollama endpoint {base_url}: could not read /api/version ({type(version_err).__name__}).")
    return None


class ModelRegistry:
    """
    Handles discovery, filtering, and storage of available LLM models
    from various providers. Includes local network scanning for Ollama/LiteLLM.
    Applies filtering based on the MODEL_TIER setting (LOCAL, FREE, ALL).
    Accepts settings object for configuration access.
    """

    def __init__(self, settings_obj: 'Settings'):
        """
        Initializes the registry.

        Args:
            settings_obj (Settings): The loaded application settings instance.
        """
        self.settings = settings_obj # Store settings instance
        self._raw_models: Dict[str, List[ModelInfo]] = {}
        self.available_models: Dict[str, List[ModelInfo]] = {}
        self._reachable_providers: Dict[str, str] = {}
        self._verified_local_canonical_services: Set[Tuple[str, int]] = set()
        self._model_tier: str = getattr(self.settings, 'MODEL_TIER', 'FREE').upper()
        logger.info(f"ModelRegistry initialized. Effective MODEL_TIER='{self._model_tier}'.")

    def _parse_ollama_parameter_string_to_int(self, param_str: str) -> Optional[int]:
        """
        Parses Ollama's parameter string (e.g., "7B", "13B", "3.5M", "180K") into an integer.
        Returns None if parsing fails.
        """
        if not param_str or not isinstance(param_str, str):
            return None
        
        param_str = param_str.upper().strip()
        multiplier = 1
        
        if param_str.endswith('K'):
            multiplier = 1_000
            param_str = param_str[:-1]
        elif param_str.endswith('M'):
            multiplier = 1_000_000
            param_str = param_str[:-1]
        elif param_str.endswith('B') or param_str.endswith('G'): # G for some models, e.g. Llama variants
            multiplier = 1_000_000_000
            param_str = param_str[:-1]
            
        try:
            # Allow for float values like "3.5B"
            num_value = float(param_str)
            return int(num_value * multiplier)
        except ValueError:
            logger.warning(f"Could not parse parameter string '{param_str}' to number.")
            return None

    def _parse_ollama_parameters_string(self, parameters_str: str) -> Tuple[Optional[List[str]], Optional[int]]:
        """
        Parses the 'parameters' text block from Ollama's /api/show response.
        Extracts stop tokens and num_ctx.
        
        The parameters block looks like:
            num_ctx     65536
            stop        "<end_of_turn>"
            temperature 0.7
        
        Returns:
            Tuple of (stop_tokens_list, num_ctx_value)
        """
        stop_tokens = []
        num_ctx = None
        
        if not parameters_str or not isinstance(parameters_str, str):
            return None, None
        
        for line in parameters_str.strip().splitlines():
            line = line.strip()
            if not line:
                continue
            
            # Parse 'stop' entries (can appear multiple times)
            stop_match = re.match(r'^stop\s+["\']?(.*?)["\']?\s*$', line)
            if stop_match:
                stop_val = stop_match.group(1).strip()
                if stop_val:
                    stop_tokens.append(stop_val)
                continue
            
            # Parse 'num_ctx' entry
            ctx_match = re.match(r'^num_ctx\s+(\d+)', line)
            if ctx_match:
                try:
                    num_ctx = int(ctx_match.group(1))
                except ValueError:
                    pass
                continue
        
        return (stop_tokens if stop_tokens else None), num_ctx

    async def _verify_and_fetch_models(self, base_url: str) -> Optional[Tuple[str, str, List[ModelInfo]]]:
        """
        Verifies a potential local API endpoint and fetches its models.
        For Ollama, it also attempts to get parameter counts for each model.
        Returns (unique_provider_name, verified_base_url, models_list) or None.
        """
        logger.debug(f"Verifying potential local API at {base_url}...")
        verified_provider_name: Optional[str] = None
        raw_models_list: List[Dict[str, Any]] = [] # Store raw model data from /api/tags
        final_models_list: List[ModelInfo] = []

        # --- Generate unique provider name based on IP ---
        ip_suffix = "unknown-host" # Default
        host = "unknown"
        try:
            # Round 2l: a host name (https://ollama.example.com) gives 'ollama-local-ollama-example-com'
            host = url_host_port(base_url)[0] or "unknown"
            ip_suffix = provider_suffix_for_host(host)
        except Exception as e: logger.warning(f"Could not parse the host in base_url {base_url} for naming: {e}")

        # 1. Try Ollama check first (/api/tags)
        ollama_check_url = f"{base_url}/api/tags"
        try:
            # Round 5q: a protected remote server gets its credentials (only servers listed in OLLAMA_API_URLS).
            async with aiohttp.ClientSession(headers=ollama_auth_headers(base_url)) as session:
                async with session.get(ollama_check_url, timeout=aiohttp.ClientTimeout(total=5)) as response:
                    auth_hint = auth_failure_hint(response.status, base_url)
                    if auth_hint:
                        logger.warning(f"Ollama endpoint: {auth_hint}")
                    if response.status == 200:
                        data = await response.json(content_type=None) # Ollama might not set content_type correctly
                        raw_models_data = data.get("models", [])
                        if isinstance(raw_models_data, list):
                            unique_provider_name = f"ollama-local-{ip_suffix}"
                            # Store raw data to fetch details later
                            raw_models_list = [m for m in raw_models_data if m.get("name")] 
                            logger.info(f"Verified Ollama endpoint at {base_url} ({unique_provider_name}). Found {len(raw_models_list)} models from /api/tags.")
                            await log_ollama_server_version(session, base_url)  # Round 2y
                            verified_provider_name = unique_provider_name # Mark as Ollama for detailed fetching

                            # Now fetch details for each model using /api/show
                            for raw_model_data in raw_models_list:
                                model_name = raw_model_data.get("name")
                                if not model_name: continue

                                model_info_dict: ModelInfo = {"id": model_name, "provider": unique_provider_name, "name": model_name}
                                try:
                                    show_url = f"{base_url}/api/show"
                                    async with session.post(show_url, json={"name": model_name}, timeout=aiohttp.ClientTimeout(total=10)) as show_response: # Use POST as per Ollama docs
                                        if show_response.status == 200:
                                            details_data = await show_response.json(content_type=None)
                                            # --- Extract parameter_size (existing) ---
                                            details_block = details_data.get("details", {})
                                            param_str = details_block.get("parameter_size")
                                            if param_str:
                                                num_params = self._parse_ollama_parameter_string_to_int(param_str)
                                                if num_params is not None:
                                                    model_info_dict["num_parameters"] = num_params
                                                    logger.debug(f"Ollama model '{model_name}': parameters '{param_str}' -> {num_params}")
                                                else:
                                                    logger.debug(f"Ollama model '{model_name}': could not parse parameter string '{param_str}'.")
                                            else:
                                                logger.debug(f"Ollama model '{model_name}': 'parameter_size' not found in /api/show details.")
                                            
                                            # --- Extract family ---
                                            family = details_block.get("family")
                                            if family:
                                                model_info_dict["family"] = family
                                                logger.debug(f"Ollama model '{model_name}': family='{family}'")
                                            
                                            # --- Round 2n: capabilities ('tools', 'thinking', ...) ---
                                            # 2026-10-21 00:02 failover gave W1 codellama:34b, which "does not support tools",
                                            # and skipped gemma4:12b (tools supported) for its RAW template. Ollama says which
                                            # models support tools; that beats guessing from the template.
                                            capabilities = details_data.get("capabilities")
                                            if isinstance(capabilities, list):
                                                model_info_dict["model_capabilities"] = [str(c) for c in capabilities]
                                                logger.debug(f"Ollama model '{model_name}': capabilities={capabilities}")
                                            # --- Round 2o: built-in renderer/parser (newer Ollama). With one, '{{ .Prompt }}' is not a RAW template ---
                                            for show_key, info_key in (("renderer", "model_renderer"), ("parser", "model_parser")):
                                                value = details_data.get(show_key)
                                                if isinstance(value, str) and value.strip():
                                                    model_info_dict[info_key] = value.strip()
                                                    logger.debug(f"Ollama model '{model_name}': {show_key}='{value.strip()}'")

                                            # --- Extract template (for raw-template detection) ---
                                            template = details_data.get("template")
                                            if template:
                                                model_info_dict["model_template"] = template
                                                # Warn about raw templates that won't work well with /api/chat
                                                stripped_template = template.strip()
                                                # Round 2o: Ollama formats models with a built-in renderer itself (qwen3.5, gemma4 show
                                                # '{{ .Prompt }}'); only warn when it reports neither a renderer nor capabilities.
                                                formatted_by_ollama = bool(model_info_dict.get("model_renderer")) or "completion" in (model_info_dict.get("model_capabilities") or [])
                                                if stripped_template in ('{{ .Prompt }}', '{{ .Response }}', '{{ .System }}{{ .Prompt }}') and formatted_by_ollama:
                                                    logger.info(f"Ollama model '{model_name}': template '{stripped_template}' - Ollama formats its chat "
                                                                f"with a built-in renderer (renderer={model_info_dict.get('model_renderer')}, "
                                                                f"capabilities={model_info_dict.get('model_capabilities')}).")
                                                elif stripped_template in ('{{ .Prompt }}', '{{ .Response }}', '{{ .System }}{{ .Prompt }}'):
                                                    logger.warning(f"Ollama model '{model_name}': Has RAW template '{stripped_template}'. "
                                                                   f"This model may not work correctly with /api/chat for multi-turn conversations. "
                                                                   f"Consider updating its Modelfile with a proper chat template.")
                                            
                                            # --- Extract stop tokens and num_ctx from parameters block ---
                                            parameters_text = details_data.get("parameters")
                                            if parameters_text:
                                                parsed_stop, parsed_num_ctx = self._parse_ollama_parameters_string(parameters_text)
                                                if parsed_stop:
                                                    model_info_dict["model_stop_tokens"] = parsed_stop
                                                    logger.debug(f"Ollama model '{model_name}': stop_tokens={parsed_stop}")
                                                if parsed_num_ctx is not None:
                                                    model_info_dict["model_num_ctx"] = parsed_num_ctx
                                                    logger.debug(f"Ollama model '{model_name}': num_ctx={parsed_num_ctx} (from parameters block)")
                                            
                                            # --- Fallback: Extract context_length from model_info dict ---
                                            # Models like qwen3 don't put num_ctx in the parameters text block,
                                            # but store it in model_info under keys like "qwen3.context_length".
                                            if not model_info_dict.get("model_num_ctx"):
                                                model_info_data = details_data.get("model_info", {})
                                                if isinstance(model_info_data, dict):
                                                    for key, val in model_info_data.items():
                                                        if key.endswith(".context_length") and isinstance(val, int):
                                                            model_info_dict["model_num_ctx"] = val
                                                            logger.debug(f"Ollama model '{model_name}': num_ctx={val} (from model_info key '{key}')")
                                                            break
                                        else:
                                            logger.warning(f"Failed to get details for Ollama model '{model_name}' from {show_url}. Status: {show_response.status}")
                                except Exception as detail_err:
                                    logger.warning(f"Error fetching details for Ollama model '{model_name}': {detail_err}", exc_info=False)
                                # Round 5t: a decision model answers /v1/systemone questions and writes no text - never an agent's model
                                from src.llm_providers.decision_client import is_decision_model
                                if is_decision_model(model_name, model_info_dict.get("model_capabilities")):
                                    logger.info(f"Ollama model '{model_name}' at {base_url} is a decision model: not offered "
                                                "to agents as a chat model.")
                                    continue
                                final_models_list.append(model_info_dict)
                            if not final_models_list and raw_models_list: # If detail fetching failed for all but tags worked
                                logger.warning(f"Ollama endpoint {base_url}: Failed to fetch details for any models, using names from /api/tags only.")
                                from src.llm_providers.decision_client import is_decision_model
                                final_models_list = [ModelInfo(id=str(m.get("name")), provider=unique_provider_name) for m in raw_models_list
                                                     if m.get("name") and not is_decision_model(m.get("name"))]

                        else: logger.debug(f"Endpoint {ollama_check_url} returned 200 but response format doesn't match Ollama /api/tags.")
                    else: logger.debug(f"Ollama check failed for {base_url}. Status: {response.status}")
        except (aiohttp.ClientConnectorError, asyncio.TimeoutError): logger.debug(f"Ollama check: Connection failed or timed out for {base_url}.")
        except Exception as e: logger.warning(f"Error during Ollama check for {base_url}: {e}", exc_info=False)

        # 2. If not verified as Ollama, try OpenAI standard check (/v1/models or /models)
        if not verified_provider_name: # Only proceed if not already identified as Ollama
            openai_check_urls = [f"{base_url}/v1/models", f"{base_url}/models"]
            for check_url in openai_check_urls:
                logger.debug(f"Trying OpenAI compatible check: {check_url}")
                try:
                    async with aiohttp.ClientSession() as session: # New session for LiteLLM check
                        async with session.get(check_url, timeout=aiohttp.ClientTimeout(total=5)) as response:
                            if response.status == 200:
                                data = await response.json(content_type=None)
                                models_data_openai = data.get("data", [])
                                if isinstance(models_data_openai, list) and models_data_openai and isinstance(models_data_openai[0], dict) and "id" in models_data_openai[0]:
                                    is_vllm = any(m.get("owned_by") == "vllm" for m in models_data_openai)
                                    if is_vllm:
                                        unique_provider_name = f"vllm-local-{ip_suffix}"
                                        logger_msg = "vLLM"
                                    else:
                                        unique_provider_name = f"litellm-local-{ip_suffix}" # Assume LiteLLM if OpenAI compatible
                                        logger_msg = "assumed LiteLLM"
                                    final_models_list = [ModelInfo(id=m.get("id"), provider=unique_provider_name) for m in models_data_openai if m.get("id")]
                                    
                                    # Ensure we save the correct base_url that includes /v1 if the endpoint matched /v1/models
                                    verified_base_url = check_url.replace('/models', '')
                                    logger.info(f"Verified OpenAI compatible endpoint ({logger_msg}) at {verified_base_url} ({unique_provider_name}). Found {len(final_models_list)} models.")
                                    verified_provider_name = unique_provider_name
                                    base_url = verified_base_url # Update base_url to be returned correctly
                                    break 
                                else: logger.debug(f"Endpoint {check_url} returned 200 but response format doesn't match OpenAI /models.")
                            else: logger.debug(f"OpenAI compatible check failed for {check_url}. Status: {response.status}")
                except (aiohttp.ClientConnectorError, asyncio.TimeoutError): logger.debug(f"OpenAI compatible check: Connection failed or timed out for {check_url}.")
                except Exception as e: logger.warning(f"Error during OpenAI compatible check for {check_url}: {e}", exc_info=False)
                if verified_provider_name: break # Exit loop if verified

        if verified_provider_name and final_models_list:
            # Provider already set in model_info_dict during creation
            return verified_provider_name, base_url, final_models_list
        else:
            logger.debug(f"Could not verify {base_url} as either Ollama or OpenAI compatible.")
            return None


    async def discover_models_and_providers(self):
        """ Coordinates provider reachability checks and model discovery, respecting MODEL_TIER setting. """
        current_tier = self.settings.MODEL_TIER
        logger.info(f"Model Registry: Starting discovery. Effective MODEL_TIER = {current_tier}")

        self._reachable_providers.clear()
        self._raw_models = {}
        self._verified_local_canonical_services.clear()

        # --- 1. Discover Remote Providers (Conditional based on Tier) ---
        remote_discovery_tasks = []
        if current_tier in ["FREE", "ALL"]:
            logger.info(f"MODEL_TIER is {current_tier}, enabling remote provider discovery.")
            if self.settings.is_provider_configured("openrouter"):
                # ** FIX: Get base URL from settings object, which has default **
                or_base = self.settings.OPENROUTER_BASE_URL
                if or_base: # Ensure it's not None
                    self._reachable_providers["openrouter"] = or_base.rstrip('/')
                    logger.debug(f"Adding OpenRouter for discovery. Base: {self._reachable_providers['openrouter']}")
                    remote_discovery_tasks.append(self._discover_openrouter_models())
                else:
                    logger.warning("OpenRouter base URL is None in settings, cannot add for discovery.")
            else: logger.debug("Skipping OpenRouter discovery: Provider not configured in settings.")

            if self.settings.is_provider_configured("openai"):
                # ** FIX: Get base URL from settings object **
                oa_base = self.settings.OPENAI_BASE_URL or "https://api.openai.com/v1" # Fallback needed if None in settings
                self._reachable_providers["openai"] = oa_base.rstrip('/')
                logger.debug(f"Adding OpenAI for discovery. Base: {self._reachable_providers['openai']}")
                remote_discovery_tasks.append(self._discover_openai_models())
            else: logger.debug("Skipping OpenAI discovery: Provider not configured in settings.")
        else: # current_tier == "LOCAL"
             logger.info("MODEL_TIER=LOCAL, skipping remote provider discovery.")

        # --- 2. Discover Local Providers (Runs for all tiers) ---
        # (No changes needed in local discovery itself)
        urls_to_verify = set()
        processed_urls = set()
        logger.info("Adding default localhost endpoints for verification...")
        urls_to_verify.add(f"http://localhost:{DEFAULT_OLLAMA_PORT}")
        urls_to_verify.add(f"http://127.0.0.1:{DEFAULT_OLLAMA_PORT}")
        urls_to_verify.add(f"http://localhost:{DEFAULT_LITELLM_PORT}")
        urls_to_verify.add(f"http://127.0.0.1:{DEFAULT_LITELLM_PORT}")
        urls_to_verify.add(f"http://localhost:{DEFAULT_VLLM_PORT}")
        urls_to_verify.add(f"http://127.0.0.1:{DEFAULT_VLLM_PORT}")

        # Add explicit custom local API URLs
        for url in self.settings.OLLAMA_API_URLS:
            if not url.startswith(('http://', 'https://')): url = f"http://{url}"
            urls_to_verify.add(url)
            
        for url in self.settings.VLLM_API_URLS:
            if not url.startswith(('http://', 'https://')): url = f"http://{url}"
            urls_to_verify.add(url)

        # Also add any custom ports defined in LOCAL_API_SCAN_PORTS to localhost checks
        if self.settings.LOCAL_API_SCAN_PORTS:
            for port in self.settings.LOCAL_API_SCAN_PORTS:
                urls_to_verify.add(f"http://localhost:{port}")
                urls_to_verify.add(f"http://127.0.0.1:{port}")

        # Round 2l: explicit Ollama URLs replace the default localhost Ollama unless OLLAMA_INCLUDE_LOCALHOST=true
        include_localhost = bool(getattr(self.settings, "OLLAMA_INCLUDE_LOCALHOST", False))
        before_drop = set(urls_to_verify)
        urls_to_verify = drop_default_localhost_ollama(urls_to_verify, list(self.settings.OLLAMA_API_URLS), include_localhost)
        if before_drop != urls_to_verify:
            logger.info(f"OLLAMA_API_URLS is set, so the default localhost Ollama is not used ({sorted(before_drop - urls_to_verify)} "
                        "skipped). Set OLLAMA_INCLUDE_LOCALHOST=true to use it as well.")

        network_scan_urls = set()
        if self.settings.LOCAL_API_SCAN_ENABLED:
            logger.info("Local API network scan is ENABLED. If you are on a large, restricted, or unreliable network (e.g., public WiFi), this scan may take a very long time or fail. Consider setting LOCAL_API_SCAN_ENABLED: false in your config.yaml and relying on direct localhost checks or manually specified provider URLs if issues occur.")
            logger.info("Starting network scan for local APIs...")
            try:
                scanned_urls = await scan_for_local_apis(ports=self.settings.LOCAL_API_SCAN_PORTS, timeout=self.settings.LOCAL_API_SCAN_TIMEOUT)
                network_scan_urls = {url for url in scanned_urls if not ("localhost" in url or "127.0.0.1" in url)}
                logger.info(f"Network scan completed. Found {len(network_scan_urls)} potential non-localhost endpoints.")
                urls_to_verify.update(network_scan_urls)
            except Exception as scan_err: logger.error(f"Error during local network scan: {scan_err}", exc_info=True)
        else: logger.info("Local network scan is disabled in settings.")

        logger.info(f"ModelRegistry: Full list of URLs to verify for local providers: {list(urls_to_verify)}")

        if urls_to_verify:
            logger.info(f"Verifying {len(urls_to_verify)} potential local endpoints...")
            urls_to_actually_verify = [url for url in urls_to_verify if url not in processed_urls]
            verification_tasks = [self._verify_and_fetch_models(url) for url in urls_to_actually_verify]
            verification_results = await asyncio.gather(*verification_tasks, return_exceptions=True)
            logger.info(f"ModelRegistry: Received {len(verification_results)} results from local provider verification tasks.")

            for result in verification_results:
                if isinstance(result, tuple) and len(result) == 3:
                    provider_name, verified_url, models = result
                    if provider_name and verified_url and models:
                        is_loopback = False
                        port_part = 0
                        canonical_service_id = ("unknown", 0)
                        try:
                            host_part, port_part = url_host_port(verified_url)  # Round 2l: URLs without a port
                            is_loopback = host_part == "localhost" or host_part == "127.0.0.1"
                            if is_loopback:
                                service_type = "unknown"
                                if provider_name.startswith("ollama-"): service_type = "ollama"
                                elif provider_name.startswith("vllm-"): service_type = "vllm"
                                elif provider_name.startswith("litellm-"): service_type = "litellm"
                                canonical_service_id = (service_type, port_part)
                                if canonical_service_id in self._verified_local_canonical_services: logger.debug(f"Skipping registration for {verified_url}: Canonical service {canonical_service_id} already registered."); processed_urls.add(verified_url); continue
                        except Exception as e: logger.warning(f"Error during duplicate check for {verified_url}: {e}."); is_loopback = False

                        base_name = provider_name; counter = 1; unique_provider_name = provider_name
                        while unique_provider_name in self._reachable_providers: unique_provider_name = f"{base_name}-{counter}"; counter += 1
                        if provider_name.startswith("ollama-local-") and is_loopback:
                            canonical_name = "ollama-local"
                            if canonical_name not in self._reachable_providers: unique_provider_name = canonical_name; logger.info(f"Assigning canonical name '{unique_provider_name}' to verified localhost Ollama at {verified_url}")
                            else: logger.warning(f"Canonical name '{canonical_name}' already assigned. Using dynamic name '{unique_provider_name}' for Ollama at {verified_url}")

                        self._reachable_providers[unique_provider_name] = verified_url
                        for m in models: m['provider'] = unique_provider_name
                        self._raw_models[unique_provider_name] = models
                        processed_urls.add(verified_url)
                        if is_loopback: self._verified_local_canonical_services.add(canonical_service_id); processed_urls.add(f"http://localhost:{port_part}"); processed_urls.add(f"http://127.0.0.1:{port_part}")
                        logger.info(f"Successfully registered discovered provider '{unique_provider_name}' at {verified_url} with {len(models)} models.")
                elif isinstance(result, Exception): logger.error(f"Error during local API verification task: {result}", exc_info=result)
                elif result is None: pass
                else: logger.warning(f"Unexpected result type from verification task: {type(result)}")
        else: logger.info("No local endpoints found or configured to verify.")

        # Check if any local providers were actually added to _reachable_providers
        local_providers_found_this_run = [p for p in self._reachable_providers if p.startswith("ollama-local") or p.startswith("litellm-local") or p.startswith("vllm-local") or p == "ollama-proxy"]
        if not local_providers_found_this_run:
            logger.warning("ModelRegistry: No local LLM providers were successfully verified or registered in this discovery cycle, despite attempts.")
        else:
            logger.info(f"ModelRegistry: Successfully verified and registered the following local providers in this cycle: {local_providers_found_this_run}")

        # --- 3. Run Remote Discovery Tasks Concurrently ---
        if remote_discovery_tasks:
            logger.info(f"Running {len(remote_discovery_tasks)} remote discovery tasks concurrently...")
            results = await asyncio.gather(*remote_discovery_tasks, return_exceptions=True)
            for i, result in enumerate(results):
                 if isinstance(result, Exception):
                     provider_map = []
                     if current_tier in ["FREE", "ALL"]:
                        if self.settings.is_provider_configured("openrouter"): provider_map.append("openrouter")
                        if self.settings.is_provider_configured("openai"): provider_map.append("openai")
                     failed_task_provider = provider_map[i] if i < len(provider_map) else "Unknown Remote"
                     logger.error(f"Error during model discovery for provider '{failed_task_provider}': {result}", exc_info=result)
        else: logger.info("No remote discovery tasks scheduled based on MODEL_TIER setting.")

        # --- 4. Final Filtering and Logging ---
        if not self._reachable_providers:
             logger.warning("No providers found reachable after all checks. Model registry will be empty.")
             self.available_models = {}; return

        self._apply_filters() # Call the refactored filtering method
        logger.info("Provider and model discovery/filtering complete.")
        self._log_available_models()

    # --- Helper for Formatting/Logging (Unchanged) ---
    def _format_model_list_output(self, include_header: bool = True) -> str:
        if not self.available_models: return "Model Availability: No models discovered or available after filtering." if include_header else "No models available."
        lines = []; found_any = False
        provider_groups: Dict[str, List[Tuple[str, List[ModelInfo]]]] = {"ollama": [], "litellm": [], "vllm": [], "openrouter": [], "openai": [], "other": []}
        for provider, models in self.available_models.items():
            base_type = "other"
            if provider.startswith("ollama"): base_type = "ollama"
            elif provider.startswith("vllm"): base_type = "vllm"
            elif provider.startswith("litellm"): base_type = "litellm"
            elif provider == "openrouter": base_type = "openrouter"
            elif provider == "openai": base_type = "openai"
            provider_groups[base_type].append((provider, models))
        try:
            for base_type in ["ollama", "vllm", "litellm", "openrouter", "openai", "other"]:
                group = sorted(provider_groups[base_type], key=lambda item: item[0])
                if not group: continue
                for provider, models in group:
                     model_names = sorted([m.get("id", "?") for m in models])
                     if model_names:
                         tag = ""; prefix = ""
                         if provider == "ollama-proxy": tag = " (Local Proxy)" # Keep proxy tag if it appears
                         elif is_local_provider_name(provider): tag = " (Local Discovered)"
                         elif provider in ["openrouter", "openai"]: tag = " (Remote)"
                         if provider.startswith("ollama") or provider.startswith("litellm") or provider.startswith("vllm"): prefix = base_provider_type(provider) + "/"
                         display_names = [f"{prefix}{name}" for name in model_names]
                         if include_header: lines.append(f"- **{provider}{tag}**: `{', '.join(display_names)}`")
                         else: lines.append(f"  {provider}{tag}: {len(display_names)} models -> {display_names}")
                         found_any = True
            if not found_any: return "Model Availability: No models discovered or available after filtering." if include_header else "No models available."
            return "\n".join(lines)
        except Exception as e: logger.error(f"Error formatting available models: {e}"); return "**Error:** Could not format available models list." if include_header else "Error formatting model list."

    # --- Remote Model Discovery Methods (Unchanged) ---
    async def _discover_openrouter_models(self):
        logger.debug("Discovering OpenRouter models...")
        provider_url = self._reachable_providers.get("openrouter")
        if not provider_url: logger.warning("Skipping OpenRouter model discovery: provider not marked as reachable."); return
        openrouter_keys = self.settings.PROVIDER_API_KEYS.get("openrouter")
        if not openrouter_keys: logger.error("Cannot discover OpenRouter models: No API key found."); self._reachable_providers.pop("openrouter", None); return
        discovery_key = openrouter_keys[0]; models_url = f"{provider_url}/models"; headers = {"Authorization": f"Bearer {discovery_key}"}
        try:
            async with aiohttp.ClientSession(headers=headers) as session:
                logger.debug(f"Requesting OpenRouter models from {models_url} using key ending '...{discovery_key[-4:]}'")
                async with session.get(models_url, timeout=aiohttp.ClientTimeout(total=20)) as response:
                    if response.status == 200:
                        data = await response.json(); models_data = data.get("data", [])
                        if models_data:
                            processed_models = []
                            for m_data in models_data:
                                if m_data.get("id"):
                                    model_info: ModelInfo = {
                                        "id": m_data.get("id"),
                                        "name": m_data.get("name"),
                                        "description": m_data.get("description"),
                                        "provider": "openrouter"
                                    }
                                    # Attempt to get parameter count for OpenRouter models
                                    # This path might vary; common is architecture.n_parameters or similar
                                    architecture = m_data.get("architecture", {})
                                    if isinstance(architecture, dict):
                                        n_params = architecture.get("n_parameters")
                                        if isinstance(n_params, (int, float)): # Can be float for e.g. scientific notation
                                            model_info["num_parameters"] = int(n_params)
                                            logger.debug(f"OpenRouter model '{model_info['id']}': parameters {model_info['num_parameters']}")
                                        # Fallback: 'modality_max_tokens' is not num_params, but sometimes related to size
                                        # else:
                                        # context_length = m_data.get("context_length") # Example of another field
                                    processed_models.append(model_info)
                            self._raw_models["openrouter"] = processed_models
                            logger.info(f"Discovered {len(self._raw_models['openrouter'])} models from OpenRouter.")
                        else: logger.warning("OpenRouter models endpoint returned empty data list.")
                    else: error_text = await response.text(); logger.error(f"Failed to fetch OpenRouter models. Status: {response.status}, Response: {error_text[:200]}"); self._reachable_providers.pop("openrouter", None); logger.warning("Removed OpenRouter from reachable providers.")
        except Exception as e: logger.error(f"Error fetching OpenRouter models: {e}", exc_info=True); self._reachable_providers.pop("openrouter", None); logger.warning("Removed OpenRouter from reachable providers.")

    async def _discover_openai_models(self):
        logger.debug("Checking for configured OpenAI...")
        if "openai" not in self._reachable_providers: logger.debug("Skipping OpenAI model adding: provider not marked as reachable."); return
        common_openai = ["gpt-4o", "gpt-4-turbo", "gpt-3.5-turbo"]
        if "openai" not in self._raw_models: self._raw_models["openai"] = []
        added_count = 0
        # OpenAI API does not directly provide parameter counts for standard models via /v1/models
        # So, num_parameters will remain None for these unless manually added or fetched differently.
        for model_name in common_openai:
             if not any(existing_m.get('id') == model_name for existing_m in self._raw_models["openai"]):
                 self._raw_models["openai"].append(ModelInfo(id=model_name, name=model_name, provider="openai", num_parameters=None))
                 added_count += 1
        if added_count > 0: logger.info(f"Manually added {added_count} common models for OpenAI: {common_openai} (parameter counts not available from API).")
        else: logger.debug("Common OpenAI models already present or none to add.")


    # --- _apply_filters (REFACTORED for new MODEL_TIER logic) ---
    def _apply_filters(self):
        """ Filters raw models based on reachability and the MODEL_TIER setting. """
        self.available_models = {} # Start fresh
        current_tier = self.settings.MODEL_TIER # Get tier from settings
        logger.info(f"Model Registry: Applying filters. Tier='{current_tier}'. Reachable providers: {list(self._reachable_providers.keys())}")

        for provider, models in self._raw_models.items():
            if provider not in self._reachable_providers:
                logger.warning(f"Provider '{provider}' found in raw models but not in reachable list. Skipping filtering.")
                continue

            # Identify provider type (more robustly)
            is_local = provider.startswith("ollama-local") or provider.startswith("litellm-local") or provider.startswith("vllm-local") or provider == "ollama-proxy"
            logger.debug(f"Filtering provider '{provider}'. Identified as Local: {is_local}")

            if is_local:
                 # Local providers are always included, regardless of tier.
                 self.available_models[provider] = models
                 logger.info(f"Tier Filter ({current_tier}): Included all {len(models)} discovered models for reachable local provider '{provider}'.")
            elif current_tier != "LOCAL": # Process remote providers only if tier is FREE or ALL
                filtered_list = []
                skipped_count = 0
                for model in models:
                    model_id = model.get("id", "")
                    # **FIX**: Assume only OpenRouter uses ':free' suffix for now
                    is_free_remote = provider == "openrouter" and ":free" in model_id.lower()

                    if current_tier == "FREE":
                        if is_free_remote:
                            filtered_list.append(model)
                        else:
                            # Log skipped non-free models when tier is FREE
                            logger.debug(f"Tier Filter (FREE): Skipping remote model '{provider}/{model_id}' (not marked as free).")
                            skipped_count += 1
                    elif current_tier == "ALL":
                        # Include all models (free and non-free) for reachable remote providers
                        filtered_list.append(model)

                if filtered_list:
                    self.available_models[provider] = filtered_list
                    logger.info(f"Tier Filter ({current_tier}): Included {len(filtered_list)} models for reachable remote provider '{provider}'. Skipped: {skipped_count}.")
                else:
                    logger.info(f"Tier Filter ({current_tier}): No models included for remote provider '{provider}'. Skipped: {skipped_count}.")
            # else: current_tier is LOCAL, remote providers were already skipped during discovery initiation

        # Clean up empty provider entries
        original_count = len(self.available_models)
        self.available_models = {p: m for p, m in self.available_models.items() if m}
        if len(self.available_models) < original_count:
             logger.info(f"Removed {original_count - len(self.available_models)} providers with no available models after filtering.")

        logger.info(f"Filtering complete. Final available provider count: {len(self.available_models)}")


    # --- Getter Methods (Unchanged) ---
    def get_available_models_list(self, provider: Optional[str] = None) -> List[str]:
        """ Gets a list of available model IDs, optionally filtered by provider (base name or specific instance). """
        model_ids = set()
        provider_order = ["ollama", "vllm", "litellm", "openrouter", "openai"]
        if provider:
            if provider in self.available_models: return sorted([m.get("id", "unknown") for m in self.available_models[provider]])
            else:
                 matching_providers = [p for p in self.available_models if p.startswith(f"{provider}-local-") or p == f"{provider}-proxy"]
                 if matching_providers:
                      for p_match in matching_providers: model_ids.update([m.get("id", "unknown") for m in self.available_models[p_match]])
                      return sorted(list(model_ids))
                 else: return []
        processed_providers = set(); final_model_list = []
        for p_base in provider_order:
             matching_local = sorted([p for p in self.available_models if p.startswith(f"{p_base}-local-") or p == f"{p_base}-proxy"])
             for p_local in matching_local:
                  if p_local not in processed_providers: final_model_list.extend([m.get("id", "unknown") for m in self.available_models[p_local]]); processed_providers.add(p_local)
             if p_base in self.available_models and p_base not in processed_providers: final_model_list.extend([m.get("id", "unknown") for m in self.available_models[p_base]]); processed_providers.add(p_base)
        for p_rem in sorted(self.available_models.keys()):
            if p_rem not in processed_providers: final_model_list.extend([m.get("id", "unknown") for m in self.available_models[p_rem]])
        return sorted(list(set(final_model_list)))


    def get_available_models_dict(self) -> Dict[str, List[ModelInfo]]:
        """ Returns a deep copy of the available models dictionary. """
        return copy.deepcopy(self.available_models)

    def find_provider_for_model(self, model_id: str) -> Optional[str]:
        """ Finds the unique provider name (potentially dynamic) for a given model ID. """
        # 1. Exact match first (handles HuggingFace repos with slashes like 'wizardeur/Qwen3.5')
        for provider_name, models in self.available_models.items():
            if any(m.get("id") == model_id for m in models):
                return provider_name
                
        # 2. Fallback: try splitting off provider prefix (e.g. 'vllm/qwen3.5')
        target_model_name = model_id; provider_prefix_search = None
        if '/' in model_id: provider_prefix_search, target_model_name = model_id.split('/', 1)
        for provider_name, models in self.available_models.items():
            if any(m.get("id") == target_model_name for m in models):
                if provider_prefix_search:
                    if base_provider_type(provider_name) == provider_prefix_search: return provider_name
                else: return provider_name
        if provider_prefix_search and provider_prefix_search in self.available_models:
             if any(m.get("id") == target_model_name for m in self.available_models[provider_prefix_search]): return provider_prefix_search
        logger.debug(f"Could not find provider for model ID '{model_id}' (target name: '{target_model_name}')")
        return None

    def get_model_info(self, model_id: str) -> Optional[ModelInfo]:
        """
        Looks up the full ModelInfo dict for a given model_id.
        Searches across all available providers, preferring local Ollama providers.
        The model_id can be a suffix (e.g., 'gemma3:4b-it-q4_K_M') or prefixed (e.g., 'ollama/gemma3:4b-it-q4_K_M').
        
        Returns:
            The ModelInfo dict if found, or None.
        """
        # 1. Exact match across all providers (crucial for HF repo IDs like 'wizardeur/Qwen3.5')
        for provider_name, models in sorted(self.available_models.items(), 
                                             key=lambda x: (0 if x[0].startswith("ollama-local") else 1)):
            for m in models:
                if m.get("id") == model_id:
                    return m
                    
        # 2. Try stripping provider prefix
        target_model_name = model_id
        if '/' in model_id:
            _, target_model_name = model_id.split('/', 1)
        
            for provider_name, models in sorted(self.available_models.items(), 
                                                 key=lambda x: (0 if x[0].startswith("ollama-local") else 1)):
                for m in models:
                    if m.get("id") == target_model_name:
                        return m
        
        logger.debug(f"get_model_info: Could not find ModelInfo for model ID '{model_id}' (target: '{target_model_name}')")
        return None

    def get_formatted_available_models(self) -> str:
        """ Formats the available models for display using the helper method. """
        return self._format_model_list_output(include_header=True)

    def is_model_available(self, provider: str, model_id: str) -> bool:
        """ Checks if a specific model ID is available under a given provider name (potentially dynamic). """
        if provider not in self.available_models: return False
        return any(m.get("id") == model_id for m in self.available_models[provider])

    def get_reachable_provider_url(self, provider: str) -> Optional[str]:
        """ Gets the base URL for a reachable provider (potentially dynamic). """
        return self._reachable_providers.get(provider)

    def is_provider_discovered(self, provider_name: str) -> bool:
        """ Checks if a provider is discovered. """
        return provider_name in self.available_models

    # --- _log_available_models (Unchanged) ---
    def _log_available_models(self):
        """ Logs the available models using the helper method. """
        log_output = self._format_model_list_output(include_header=False)
        if log_output == "No models available.":
             logger.warning("Model Availability: No models discovered or available after filtering.")
        else:
             logger.info("--- Available Models (Filtered by Reachability & Tier) ---")
             for line in log_output.splitlines(): logger.info(line)
             logger.info("-------------------------------------------------------------")

# END OF FILE src/config/model_registry.py
