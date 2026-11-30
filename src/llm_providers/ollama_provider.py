# START OF FILE src/llm_providers/ollama_provider.py
import aiohttp
from src.config.ollama_auth import loggable_headers, ollama_auth_headers
import json
import math
import asyncio
import logging
import random
import time
from typing import List, Dict, Any, Optional, AsyncGenerator, Tuple

from .base import BaseLLMProvider, MessageDict, ToolDict, ToolResultDict
from .server_errors import mark_response_error  # Round 3u
from src.agents.constants import (
    MAX_RETRIES, RETRY_DELAY_SECONDS, RETRYABLE_STATUS_CODES, KNOWN_OLLAMA_OPTIONS
)

logger = logging.getLogger(__name__)


THINKING_LOG_HEAD = 300
THINKING_LOG_TAIL = 700


def thinking_excerpt(thinking: Any) -> str:
    """Round 1z: the start and the end of a thinking text on one line ('' if there is none)."""
    text = " | ".join(line.strip() for line in str(thinking or "").splitlines() if line.strip())
    if len(text) <= THINKING_LOG_HEAD + THINKING_LOG_TAIL + 20:
        return text
    return f"{text[:THINKING_LOG_HEAD]} [... {len(text) - THINKING_LOG_HEAD - THINKING_LOG_TAIL} chars ...] {text[-THINKING_LOG_TAIL:]}"


def no_thinking_kwargs(provider: Any) -> Dict[str, Any]:
    """
    Round 1z: extra stream_completion() arguments for short framework verdicts (Constitutional Guardian). For Ollama they
    ask the model not to think: a Guardian review spent 4 min 48 s and 1337 tokens thinking before answering '<OK/>'.
    Set CG_THINKING=true in .env to let the Guardian think again. Other providers get nothing.
    """
    import os
    if os.getenv("CG_THINKING", "false").strip().lower() in ("1", "true", "yes", "on"):
        return {}
    return thinking_off_kwargs(provider)


def thinking_off_kwargs(provider: Any) -> Dict[str, Any]:
    """
    Round 2h: stream_completion() arguments that switch thinking off for ONE agent reply (Ollama only, {} otherwise).
    Used to retry after a reply that only thought (2026-10-19 19:17-19:39, qwen3.5:9b: PM1 sent 7 replies whose thinking
    ended with the next tool call, e.g. "Next action: modify_task for ba793058... with assignee_agent_id='W1'", but that
    contained no tool call and no text).
    """
    return {"think": False} if isinstance(provider, OllamaProvider) else {}


def think_field_value(think: Any) -> Optional[bool]:
    """Round 4b: the request's 'think' field - the call's own value, else OLLAMA_THINK ('on' True, 'off' False, 'auto' None:
    the field is left out and the model thinks as it does by default)."""
    if think is not None:
        return bool(think)
    from src.config.settings import settings as current_settings
    return {"on": True, "off": False}.get(str(getattr(current_settings, "OLLAMA_THINK", "auto")).strip().lower())


# --- Round 4c: OLLAMA_THINK=off and a proxy that waits for the first byte ----------------------------------------------------
# 2026-10-28 19:19-19:27 (granite4.2:8b, OLLAMA_THINK=off, Cloudflare in front of the server) Ollama sends a reply that is ONE
# tool call only when the call is complete: the 498-token write of 19:19:57 got its first byte after 52 s, together with the
# end. With thinking on, the thinking streams first (the first byte came within 2 s in the run before). The admin's next
# reply, a longer file, sent nothing for 125 s, and the proxy answered 524 three times (the same request, so the same 524,
# and each lowered the server's request limit). After such a timeout the retry thinks (the limit stays: the cause is known),
# and later requests with tools to that server and model keep thinking on; requests without tools stay off.
_THINKING_KEEPS_REPLY_ALIVE: set = set()


def thinking_keeps_reply_alive(base_url: Any, model: Any) -> bool:
    """True once a tool request without thinking to this server and model timed out at a proxy (Round 4c)."""
    return (str(base_url or ""), str(model or "")) in _THINKING_KEEPS_REPLY_ALIVE


def remember_thinking_keeps_reply_alive(base_url: Any, model: Any) -> None:
    key = (str(base_url or ""), str(model or ""))
    if key not in _THINKING_KEEPS_REPLY_ALIVE:
        _THINKING_KEEPS_REPLY_ALIVE.add(key)
        logger.warning(f"Ollama server {key[0]}: the proxy timed out a reply with tools and without thinking "
                       "(OLLAMA_THINK=off): such a reply is ONE tool call that Ollama sends only when it is complete, so a "
                       f"long one sends nothing before the proxy's limit. Requests with tools to it ('{key[1]}') now think, "
                       "so the thinking streams while the reply is written; requests without tools stay without thinking.")


THINKING_TAIL_CHARS = 600


def thinking_tail(thinking: Any, limit: int = THINKING_TAIL_CHARS) -> str:
    """Round 2h: the end of a thinking text on one line ('' if there is none), cut at a word boundary."""
    text = " ".join(str(thinking or "").split())
    if len(text) <= limit:
        return text
    tail = text[-limit:]
    space = tail.find(" ")
    return tail[space + 1:] if 0 <= space < 40 else tail


# Round 3c: the server's own timings (nanoseconds) of a finished reply
OLLAMA_TIMING_KEYS = ("total_duration", "load_duration", "prompt_eval_duration", "eval_duration")


def ollama_timing_text(data: Any) -> str:
    """
    Round 3c: ', timing: load 0.1s, prompt 3,097 tok in 28.1s (110 tok/s), output 94 tok in 23.0s (4.1 tok/s), total 51.5s'
    from a finished Ollama reply, or '' when it has no timings. 2026-10-22/23 (qwen3.5:4b) calls took about 2 minutes and
    the log could not tell reading the prompt from writing the reply, nor a model reload.
    """
    if not isinstance(data, dict) or not any(key in data for key in OLLAMA_TIMING_KEYS):
        return ""
    try:
        def seconds(key: str) -> Optional[float]:
            value = data.get(key)
            return float(value) / 1e9 if isinstance(value, (int, float)) and not isinstance(value, bool) else None

        def part(label: str, count_key: str, duration_key: str) -> Optional[str]:
            duration, count = seconds(duration_key), data.get(count_key)
            if duration is None:
                return None
            if isinstance(count, int) and not isinstance(count, bool):
                rate = f" ({count / duration:.1f} tok/s)" if duration > 0 else ""
                return f"{label} {count:,} tok in {duration:.1f}s{rate}"
            return f"{label} {duration:.1f}s"

        parts = []
        load = seconds("load_duration")
        if load is not None:
            parts.append(f"load {load:.1f}s")
        for label, count_key, duration_key in (("prompt", "prompt_eval_count", "prompt_eval_duration"),
                                               ("output", "eval_count", "eval_duration")):
            text = part(label, count_key, duration_key)
            if text:
                parts.append(text)
        total = seconds("total_duration")
        if total is not None:
            parts.append(f"total {total:.1f}s")
        return (", timing: " + ", ".join(parts)) if parts else ""
    except Exception:
        return ""


def log_ollama_finish(data: Any, thinking_chars: Optional[int] = None, content_chars: Optional[int] = None,
                      thinking_text: Optional[str] = None, tool_calls: Optional[int] = None) -> Optional[str]:
    """
    Round 1x: one log line per finished Ollama reply (done_reason, token counts, thinking size). A reply cut off at the
    output limit (done_reason 'length') is logged as a WARNING. Returns the done_reason, or None. Never raises.
    Round 1z: streamed replies pass the counts of ALL chunks (the 'done' chunk alone has no content), and a line with the
    start and end of the thinking text is logged first.
    """
    try:
        if not isinstance(data, dict) or not data.get("done"):
            return None
        reason = data.get("done_reason") or "?"
        msg = data.get("message") if isinstance(data.get("message"), dict) else {}
        if thinking_text is None:
            thinking_text = msg.get("thinking") or ""
        if thinking_chars is None:
            thinking_chars = len(thinking_text)
        if content_chars is None:
            content_chars = len(msg.get("content") or "")
        excerpt = thinking_excerpt(thinking_text)
        if excerpt:
            logger.info(f"Ollama thinking ({len(thinking_text)} chars): {excerpt}")
        text = (f"Ollama finished: done_reason={reason}, prompt_tokens={data.get('prompt_eval_count', '?')}, "
                f"output_tokens={data.get('eval_count', '?')}, content_chars={content_chars}, "
                f"thinking_chars={thinking_chars}, "
                f"tool_calls={tool_calls if tool_calls is not None else len(msg.get('tool_calls') or [])}"
                + ollama_timing_text(data))  # Round 3c
        if reason == "length":
            logger.warning(text + " -> the reply was CUT OFF at the output token limit (num_predict / per-state max_tokens).")
        else:
            logger.info(text)
        return reason
    except Exception:
        return None

def finish_info_event(data: Any, reason: Optional[str], thinking_text: Optional[str] = None,
                      num_ctx: Optional[int] = None, num_predict: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """
    Round 2d: a 'finish_info' event for the agent (done_reason and output token count), or None. The agent uses it to tell
    the model that a reply was CUT OFF at the output limit instead of calling it "empty" (2026-10-18: 4 complete-file
    replies of W1 were cut off at 1024 tokens and each time the framework said "Your last response was empty").
    Round 2h: it also carries the size and the end of the reply's thinking, so a reply that only thought can be told so.
    Round 2n: and the prompt size with the num_ctx / num_predict the request used, so the agent can tell a FULL CONTEXT
    WINDOW from an output cut-off (2026-10-20 23:59: W1 had 32,675 prompt tokens + 93 output tokens = num_ctx 32,768).
    """
    if not reason or not isinstance(data, dict):
        return None
    if thinking_text is None:
        msg = data.get("message")
        thinking_text = msg.get("thinking") if isinstance(msg, dict) else None
    thinking_text = str(thinking_text or "")
    return {"type": "finish_info", "done_reason": reason, "output_tokens": data.get("eval_count"),
            "thinking_chars": len(thinking_text), "thinking_tail": thinking_tail(thinking_text),
            "prompt_tokens": data.get("prompt_eval_count"), "num_ctx": num_ctx, "num_predict": num_predict}


# Round 5v: a silent cut after this long is a tool call too slow for the connection (a proxy's time limit), not a blip
SILENT_CUT_SLOW_SECONDS = 60.0
TOO_SLOW_OUTPUT_TOKENS = 2000  # what such a reply counts as: a large lost tool call (cycle_handler.lost_output_notice)


def too_slow_finish_event(seconds: float) -> Dict[str, Any]:
    """Round 5v: the 'finish_info' event of a native tool reply a proxy cut after `seconds` with nothing sent: a reply
    that finished with a large output that never arrived - the agent's 'output lost' path - marked connection_cut_seconds
    so its notice names the real cause."""
    return {"type": "finish_info", "done_reason": "stop", "output_tokens": TOO_SLOW_OUTPUT_TOKENS, "thinking_chars": 0,
            "thinking_tail": "", "prompt_tokens": None, "num_ctx": None, "num_predict": None,
            "connection_cut_seconds": round(float(seconds))}


CONTEXT_FULL_MARGIN = 16  # tokens


def is_context_window_full(done_reason: Any, prompt_tokens: Any, output_tokens: Any, num_ctx: Any,
                           num_predict: Any = None) -> bool:
    """
    Round 2n: True if a reply stopped because the CONTEXT WINDOW was full (prompt + output reached num_ctx) rather than
    because it reached its output limit (num_predict). A full window is not helped by a larger output budget: the history
    has to shrink.
    """
    try:
        if done_reason != "length" or not num_ctx or prompt_tokens is None:
            return False
        prompt, output, window = int(prompt_tokens), int(output_tokens or 0), int(num_ctx)
        if num_predict and int(num_predict) > 0:
            # Round 3c: a reply stops at 'length' for one of two limits. Below its output budget it was the window - also
            # when the server counted only the prompt tokens it did not have cached (a reused prompt reports fewer).
            return output < int(num_predict)
        return prompt + output >= window - CONTEXT_FULL_MARGIN
    except (TypeError, ValueError):
        return False


# Round 2y: calibrated on every reply of the 2026-10-22 runs (11:24-12:29 and 14:43-14:53): with the thinking counted as
# 3.5 characters per token, replies that only thought had at most 35 tokens left over; replies whose tool call was
# dropped had 78 or more (PM1's modify_task calls 14:48:08-14:48:31: 85-106; W2's file writes: 433-1,944).
LOST_OUTPUT_MIN_TOKENS = 50   # output tokens beyond the thinking that must have gone somewhere
THINKING_CHARS_PER_TOKEN = 3.5


def lost_output_tokens(done_reason: Any, output_tokens: Any, thinking_chars: Any, content_chars: Any,
                       tool_call_count: Any) -> int:
    """
    Round 2y: how many output tokens of a reply that finished NORMALLY (done_reason 'stop') delivered nothing - no text,
    no tool call and more tokens than its thinking explains - or 0. The server dropped that output: in practice a tool
    call it could not parse.
    """
    try:
        if done_reason != "stop" or int(content_chars or 0) > 0 or int(tool_call_count or 0) > 0:
            return 0
        thinking_tokens = math.ceil(int(thinking_chars or 0) / THINKING_CHARS_PER_TOKEN)
        unexplained = int(output_tokens or 0) - thinking_tokens
        return unexplained if unexplained >= LOST_OUTPUT_MIN_TOKENS else 0
    except (TypeError, ValueError):
        return 0


def is_output_lost(done_reason: Any, output_tokens: Any, thinking_chars: Any, content_chars: Any,
                   tool_call_count: Any) -> bool:
    """
    Round 2x: True if a reply that finished NORMALLY (done_reason 'stop') produced output tokens but delivered nothing: no
    text, no tool call, and far more tokens than its thinking explains (see lost_output_tokens). The server dropped that
    output - in practice a tool call it could not parse (2026-10-22 11:44:07 W2: 1,392 output tokens, 410 thinking chars,
    no text, no tool call; 11:44:30: 981 output tokens, nothing at all). Such a reply is not "empty": the model tried to act.
    """
    return lost_output_tokens(done_reason, output_tokens, thinking_chars, content_chars, tool_call_count) > 0


def sampling_penalty_options(options: Dict[str, Any], kwargs: Optional[Dict[str, Any]] = None) -> Dict[str, float]:
    """
    Round 2y: the penalty options to add to a request: repeat_penalty = OLLAMA_REPEAT_PENALTY (default 1.0, i.e. off) and
    presence_penalty = OLLAMA_PRESENCE_PENALTY (default 0.0) - unless the call or the agent config sets them, or the
    setting is empty (then the model's own default applies).
    The provider used to add repeat_penalty 1.15 to every request, and qwen3.5's own default adds presence_penalty 1.5
    (Ollama server log, 2026-10-22 15:29: "repeat_penalty = 1.150 ... presence_penalty = 1.500"). Both penalise tokens
    the model has just written, and a tool call repeats '<parameter=...>' and '</parameter>' for every argument: PM1's
    three-argument modify_task was dropped five times in a row while one-argument request_state calls always arrived.
    """
    given = dict(kwargs or {})
    added: Dict[str, float] = {}
    for option, setting in (("repeat_penalty", "OLLAMA_REPEAT_PENALTY"), ("presence_penalty", "OLLAMA_PRESENCE_PENALTY")):
        if option in options or option in given:
            continue
        value = getattr(settings, setting, None)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            added[option] = float(value)
    return added


_sampling_logged: set = set()


def log_sampling_once(model: Any, options: Dict[str, Any]) -> None:
    """Round 2y: one INFO line per model with the sampling options the framework sends (the rest are the model's)."""
    key = str(model)
    if key in _sampling_logged:
        return
    _sampling_logged.add(key)
    shown = {k: options[k] for k in ("temperature", "repeat_penalty", "presence_penalty", "frequency_penalty", "top_k",
                                     "top_p", "min_p") if k in options}
    logger.info(f"OllamaProvider: sampling options sent for '{model}': {shown} (options not listed use the model's own "
                "defaults).")


def effective_ollama_num_ctx(native_num_ctx: Any) -> int:
    """
    Round 2n: the num_ctx the provider really sends for a model: its native context length capped at OLLAMA_MAX_CTX_CAP
    (default 32768), or the cap when the native value is unknown. The context summarizer must use the same number: it used
    the native 262,144 of qwen3.5:9b (threshold 131,072 tokens), so it never ran before the 32,768-token window was full.
    """
    cap = int(getattr(settings, 'OLLAMA_MAX_CTX_CAP', 32768) or 32768)
    try:
        native = int(native_num_ctx) if native_num_ctx else 0
    except (TypeError, ValueError):
        native = 0
    return min(native, cap) if native > 0 else cap


CONTINUE_AFTER_OWN_REPLY_NOTE = (
    "[Framework Note]: It is your turn again. Continue with your next step now. If your last reply above described an "
    "action, do it with a real tool call - text alone does not run anything."
)


# --- Round 3w: the messages of an /api/chat request ---------------------------------------------------------------------------
# Until Round 3v every tool result went to qwen, llama, mistral, gemma, phi and deepseek models as a USER message
# ("--- Tool Response (file_system) ---"), also with native tool calling: the model's own tool call was never answered by a
# tool message, which is not how these models were trained to see tool results (2026-10-27: 42 repeated calls, 28 edits that
# changed nothing). Now a result that answers a tool call of the payload keeps the 'tool' role (with 'tool_name', as Ollama's
# chat API expects) while tools are attached; a result whose call is no longer in the history (condensed away) and every
# result of a request without tools stay user messages, as for the OpenAI-style providers (tool_call_format).
USER_WORKAROUND_MODEL_FAMILIES = ("llama", "qwen", "mistral", "gemma", "phi", "deepseek")


def _tool_response_text(message: Dict[str, Any], content: str) -> str:
    return f"--- Tool Response ({message.get('name', 'unknown')}) ---\n{content}\n-----------------------"


def ollama_chat_messages(messages: Any, model: str, native_tools: bool) -> List[Dict[str, Any]]:
    """
    The 'messages' of an Ollama /api/chat request. `native_tools`: tools are attached (native tool calling) - the assistant
    messages carry their tool calls and the results that answer them keep the 'tool' role. Never raises on odd messages.
    """
    needs_user_workaround = any(family in str(model or "").lower() for family in USER_WORKAROUND_MODEL_FAMILIES)
    result: List[Dict[str, Any]] = []
    first_system_seen = False
    pending_calls: List[Tuple[Optional[str], Optional[str]]] = []  # (id, name) of the latest assistant tool calls
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        original_role = msg.get("role")
        role = original_role
        content = msg.get("content")
        if content is None:
            text = ""
        elif isinstance(content, str):
            text = content
        else:
            try:
                text = json.dumps(content)
                logger.warning(f"Message content for role '{role}' was not a string ({type(content)}), serialized to JSON.")
            except (TypeError, ValueError):
                text = str(content)
                logger.warning(f"Message content for role '{role}' was not a string ({type(content)}) and could not be JSON serialized. Converted to string.")
        answers_a_call = False
        if original_role == "system":
            if first_system_seen:
                if needs_user_workaround:
                    role = "user"
                    if not text.lstrip().startswith("["):
                        text = f"[System Notification]:\n{text}"
            else:
                first_system_seen = True
        elif original_role == "tool":
            if native_tools:
                call_id, name = msg.get("tool_call_id"), msg.get("name")
                match = next((i for i, (cid, _n) in enumerate(pending_calls) if call_id and cid == call_id), None)
                if match is None and not call_id:
                    match = next((i for i, (_c, n) in enumerate(pending_calls) if name and n == name), None)
                if match is not None:
                    pending_calls.pop(match)
                    answers_a_call = True
            if not answers_a_call and needs_user_workaround:
                role = "user"
                text = _tool_response_text(msg, text)
        elif original_role == "assistant":
            pending_calls = []
        elif original_role == "user":
            pending_calls = []
        to_send: Dict[str, Any] = {"role": role, "content": text}
        if answers_a_call and msg.get("name"):
            to_send["tool_name"] = msg.get("name")
        if native_tools and original_role == "assistant" and msg.get("tool_calls"):
            calls = []
            for call in msg.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                function = call.get("function") if isinstance(call.get("function"), dict) else {}
                name = call.get("name") or function.get("name")
                arguments = call.get("arguments", function.get("arguments", {}))
                calls.append({"function": {"name": name, "arguments": arguments if arguments is not None else {}}})
                pending_calls.append((call.get("id"), name))
            if calls:
                to_send["tool_calls"] = calls
        result.append(to_send)
    return result


def ends_with_assistant_message(messages: Any) -> bool:
    """
    Round 2p: True if a chat payload ends with an assistant message. Ollama then renders it as a prefill (qwen3.5 renderer:
    prefill := lastMessage && role == 'assistant') and the model only continues it - usually with a single end token.
    """
    return bool(messages) and isinstance(messages[-1], dict) and messages[-1].get("role") == "assistant"


RAW_TEMPLATES = ('{{ .Prompt }}', '{{ .Response }}', '{{ .System }}{{ .Prompt }}')
_RAW_TEMPLATE_WARNED: set = set()


def uses_builtin_renderer(model_info: Any) -> bool:
    """
    Round 2o: True if Ollama formats this model's chat itself (a built-in Go renderer, e.g. 'qwen3.5'), so a template of
    '{{ .Prompt }}' is NOT a missing chat template. /api/show reports 'renderer' (newer Ollama) and 'capabilities'.
    Ollama's /api/chat has no 'template' field: the ChatML override the provider used to send was ignored, and the renderer
    already shows the model its earlier calls as <tool_call> blocks.
    """
    if not isinstance(model_info, dict):
        return False
    if model_info.get("model_renderer"):
        return True
    capabilities = model_info.get("model_capabilities")
    return isinstance(capabilities, list) and "completion" in capabilities


# --- Round 3u: tool-call replies are streamed and collected ------------------------------------------------------------------
# 2026-10-26 19:53-21:47 (WiFi_Snake_Multiplayer, Ollama 0.40.8 behind a Cloudflare proxy) 76 requests ended with "Status 524"
# after 47-120 s: a request with tools attached was sent with stream=false, so the server sent NOTHING until the whole reply was
# done, and the proxy gave up waiting. Streamed, the reply's thinking and text flow while it is generated. The lines are
# collected and turned into the same events a non-streamed reply gives (one 'native_tool_calls' or 'response_chunk' event), so
# the agents see no difference. OLLAMA_STREAM_TOOL_CALLS=false sends such requests without streaming again.
def collect_ndjson_reply(lines: Any) -> Tuple[Dict[str, Any], int, str]:
    """
    One reply from Ollama's NDJSON lines (a streamed reply, or a non-streamed answer that came as several lines): the
    message with all tool calls, the whole content and thinking, 'done' and the statistics of the last line; plus the
    number of thinking characters and the thinking text. Lines that are not JSON are logged and skipped. Never raises.
    """
    accumulated_tool_calls: List[Any] = []
    accumulated_content = ""
    accumulated_thinking_chars = 0  # Round 1x: finish statistics
    accumulated_thinking_parts: List[str] = []  # Round 1z: thinking excerpt in the log
    done_stats: Dict[str, Any] = {}
    is_done = False
    has_error = None
    for line in lines or []:
        if not str(line).strip():
            continue
        try:
            chunk_data = json.loads(line)
        except json.JSONDecodeError:
            logger.error(f"Failed to decode NDJSON fallback line: {str(line)[:100]}...")
            continue
        if not isinstance(chunk_data, dict):
            continue
        if chunk_data.get("error"):
            has_error = chunk_data["error"]
        msg = chunk_data.get("message", {})
        if not isinstance(msg, dict):
            msg = {}
        if msg.get("tool_calls"):
            accumulated_tool_calls.extend(msg["tool_calls"])
        if msg.get("content"):
            accumulated_content += msg["content"]
        if msg.get("thinking"):
            accumulated_thinking_chars += len(msg["thinking"])
            accumulated_thinking_parts.append(str(msg["thinking"]))
        if chunk_data.get("done"):
            is_done = True
            done_stats = {k: chunk_data[k] for k in ("done_reason", "eval_count", "prompt_eval_count") + OLLAMA_TIMING_KEYS
                          if k in chunk_data}  # Round 3c: + the timings
    thinking_text = "".join(accumulated_thinking_parts)
    response_data: Dict[str, Any] = {
        "message": {
            "role": "assistant",
            "content": accumulated_content,
            "thinking": thinking_text  # Round 2h: for finish_info
        },
        "done": is_done
    }
    if accumulated_tool_calls:
        response_data["message"]["tool_calls"] = accumulated_tool_calls
    if has_error:
        response_data["error"] = has_error
    response_data.update(done_stats)
    return response_data, accumulated_thinking_chars, thinking_text


def complete_reply_events(response_data: Any) -> List[Dict[str, Any]]:
    """
    The events of a COMPLETE reply (non-streamed, or streamed and collected): an 'error' event, a 'native_tool_calls' event,
    or the whole text as one 'response_chunk' (a text that is only a tool call written as JSON becomes that call). The
    finish_info event is made separately. Never raises.
    """
    events: List[Dict[str, Any]] = []
    try:
        if not isinstance(response_data, dict):
            logger.error(f"Unexpected non-streaming structure: {response_data}")
            return [{"type": "error", "content": "[Ollama Error]: Unexpected non-streaming structure."}]
        if response_data.get("error"):
            error_msg = response_data["error"]
            logger.error(f"Ollama non-streaming error: {error_msg}")
            events.append({"type": "error", "content": f"[Ollama Error]: {error_msg}",
                           "_exception_obj": ValueError(f"[Ollama Error]: {error_msg}")})
        elif response_data.get("message") and isinstance(response_data["message"], dict):
            msg = response_data["message"]
            tool_calls = msg.get("tool_calls")
            full_content = msg.get("content", "")
            if tool_calls:
                logger.info(f"Ollama returned native tool_calls: {tool_calls}")
                events.append({"type": "native_tool_calls", "tool_calls": tool_calls})
            elif full_content:
                # Fallback: check if content is a JSON string representing a tool call (Qwen2.5 behavior)
                try:
                    parsed_content = json.loads(full_content)
                    if isinstance(parsed_content, dict) and "name" in parsed_content and "arguments" in parsed_content:
                        logger.info(f"Ollama (Qwen workaround) parsed raw JSON content as tool_call: {parsed_content}")
                        events.append({"type": "native_tool_calls", "tool_calls": [{"function": parsed_content}]})
                    else:
                        logger.info(f"Non-streaming len: {len(full_content)}")
                        events.append({"type": "response_chunk", "content": full_content})
                except json.JSONDecodeError:
                    logger.info(f"Non-streaming len: {len(full_content)}")
                    events.append({"type": "response_chunk", "content": full_content})
            else:
                logger.warning("Non-streaming message content empty.")
            if response_data.get("done", False):
                logger.debug("Non-streaming done=true.")
            else:
                logger.warning("Non-streaming missing done=true.")
                if not tool_calls and not full_content:
                    # Round 4h+: NOTHING arrived and the reply never said it was done - the connection ended early (2026-10-30
                    # 10:41:23-10:44:19 a 27B reply of W1's: it counted as an EMPTY reply, the second one in a row, and the
                    # Guardian cleared W1's history and put it in worker_wait in the middle of its task). That is the
                    # server's connection, not the agent's reply: a connection error (retried, the agent keeps its work).
                    cut = aiohttp.ServerDisconnectedError(
                        "the reply ended before Ollama said it was done (no 'done': true) and carried nothing")
                    events.append({"type": "error", "content": f"[Ollama Error]: Connection ended early - {cut}",
                                   "_exception_obj": cut})
        else:
            logger.error(f"Unexpected non-streaming structure: {response_data}")
            events.append({"type": "error", "content": "[Ollama Error]: Unexpected non-streaming structure."})
    except Exception as err:
        logger.error(f"Error processing non-streaming: {err}", exc_info=True)
        events.append({"type": "error", "content": f"[Ollama Error]: Non-streaming processing error - {type(err).__name__}",
                       "_exception_obj": err})
    return events


def stream_tool_calls_enabled() -> bool:
    """Round 3u: True when a request with tools attached is streamed and collected (OLLAMA_STREAM_TOOL_CALLS, default on)."""
    return bool(getattr(settings, "OLLAMA_STREAM_TOOL_CALLS", True))

# --- Concurrency Limiter ---
# Round 3w: one limiter per Ollama server (it was one semaphore for all servers), and it adapts. 2026-10-27 00:33-08:03 the
# Cloudflare proxy in front of the server answered 93 requests with "524" (it waited 100 s for the first byte). The replies
# are streamed (Round 3u) and the prompt was evaluated in under 3 s, so those requests had waited in the SERVER's queue
# behind other replies (55-110 s each): OLLAMA_CONCURRENCY_LIMIT=3 was more than the server answers at once
# (OLLAMA_NUM_PARALLEL). A proxy timeout now lowers the number of requests sent to that server at the same time by one
# (down to 1); after LIMIT_RAISE_AFTER_CLEAN_REPLIES replies without one it is raised again (up to the configured limit).
PROXY_TIMEOUT_STATUSES = frozenset({504, 524})
LIMIT_RAISE_AFTER_CLEAN_REPLIES = 20


class OllamaRequestLimiter:
    """At most `limit` concurrent requests to one Ollama server; the limit adapts to proxy timeouts (Round 3w)."""

    def __init__(self, base_url: str, configured: int):
        self.base_url = base_url
        self.configured = max(1, int(configured or 1))
        self.limit = self.configured
        self.active = 0
        self.clean_replies = 0
        self._condition = asyncio.Condition()

    async def __aenter__(self) -> "OllamaRequestLimiter":
        async with self._condition:
            await self._condition.wait_for(lambda: self.active < self.limit)
            self.active += 1
        return self

    async def __aexit__(self, *exc_info: Any) -> None:
        async with self._condition:
            self.active -= 1
            self._condition.notify_all()

    def proxy_timed_out(self, status: int) -> None:
        """A request to this server waited too long for its first byte (a proxy's 524 / 504)."""
        self.clean_replies = 0
        if self.limit > 1:
            self.limit -= 1
            logger.warning(f"Ollama server {self.base_url}: the proxy timed out (status {status}) while the request waited in "
                           f"the server's queue - it answers fewer requests at once than OLLAMA_CONCURRENCY_LIMIT="
                           f"{self.configured}. Now at most {self.limit} request(s) at a time are sent to it (set "
                           f"OLLAMA_CONCURRENCY_LIMIT to the server's OLLAMA_NUM_PARALLEL).")

    def reply_started(self) -> None:
        """A request got its answer's first byte in time."""
        if self.limit >= self.configured:
            return
        self.clean_replies += 1
        if self.clean_replies >= LIMIT_RAISE_AFTER_CLEAN_REPLIES:
            self.clean_replies = 0
            self.limit += 1
            logger.info(f"Ollama server {self.base_url}: {LIMIT_RAISE_AFTER_CLEAN_REPLIES} replies without a proxy timeout - "
                        f"now at most {self.limit} request(s) at a time.")

    def describe(self) -> str:
        return f"{self.active}/{self.limit} in use, configured {self.configured}"


_ollama_limiters: Dict[Tuple[Any, str], OllamaRequestLimiter] = {}


def get_ollama_semaphore(base_url: str = "") -> OllamaRequestLimiter:
    """The request limiter of this Ollama server (per event loop): OLLAMA_CONCURRENCY_LIMIT, adapted to proxy timeouts."""
    loop = asyncio.get_running_loop()
    key = (loop, str(base_url or ""))
    if key not in _ollama_limiters:
        _ollama_limiters[key] = OllamaRequestLimiter(str(base_url or ""), getattr(settings, 'OLLAMA_CONCURRENCY_LIMIT', 2))
    return _ollama_limiters[key]
# ---------------------------

RETRYABLE_AIOHTTP_EXCEPTIONS = (
    aiohttp.ClientConnectionError,
    aiohttp.ClientPayloadError,
    asyncio.TimeoutError, 
)

DEFAULT_OLLAMA_BASE_URL = "http://localhost:11434"
DEFAULT_CONNECT_TIMEOUT = 15.0
DEFAULT_READ_TIMEOUT = 1800.0 
DEFAULT_TOTAL_TIMEOUT = 3600.0 

# --- Round 3f: a stream that stops AFTER it started -----------------------------------------------------------------------
# 2026-10-23 20:53:51 (WiFi_Snake_Multiplayer_Game) the Ollama stream of a context summary stopped after 2,608 characters;
# the per-chunk timeout (DEFAULT_READ_TIMEOUT, 30 minutes, needed for the FIRST chunk: a long prompt on slow hardware or a
# request queued behind others) fired at 21:24:02, and the whole team waited. Once replies have streamed, the slowest output
# rate seen for the model tells how long the longest silent stretch can be (Ollama holds back a native tool call until it
# is complete, so a whole reply of num_predict tokens may arrive at once): after the first data the timeout is
# num_predict / slowest rate x 1.5 + 60 s, at least STREAM_STALL_MIN_SECONDS and at most DEFAULT_READ_TIMEOUT.
STREAM_STALL_MIN_SECONDS = 180.0
STREAM_STALL_MARGIN_SECONDS = 60.0
_MIN_TOKENS_FOR_RATE = 20
_RATE_HISTORY = 20
_output_rates: Dict[str, List[float]] = {}
_prompt_rates: Dict[str, List[float]] = {}   # Round 3k
_MIN_PROMPT_TOKENS_FOR_RATE = 200
NON_STREAM_MIN_SECONDS = 300.0
NON_STREAM_MARGIN_SECONDS = 120.0


def _note_prompt_rate(rate_key: str, data: Dict[str, Any]) -> None:
    """Round 3k: the prompt reading rate (tokens/s) of a finished reply, for the non-streaming read timeout."""
    count, duration = data.get("prompt_eval_count"), data.get("prompt_eval_duration")
    if isinstance(count, int) and not isinstance(count, bool) and count >= _MIN_PROMPT_TOKENS_FOR_RATE \
            and isinstance(duration, (int, float)) and not isinstance(duration, bool) and duration > 0:
        rates = _prompt_rates.setdefault(str(rate_key), [])
        rates.append(count / (float(duration) / 1e9))
        del rates[:-_RATE_HISTORY]


def non_stream_read_timeout(rate_key: str, prompt_chars: int, num_predict: Any) -> float:
    """
    Round 3k: how long a NON-streaming request may wait for its answer (Ollama answers only when the whole reply is done):
    the prompt at the slowest reading rate seen plus num_predict tokens at the slowest output rate, x 1.5, plus
    NON_STREAM_MARGIN_SECONDS (x 1 more reply per further parallel request, OLLAMA_CONCURRENCY_LIMIT) - at least
    NON_STREAM_MIN_SECONDS, at most DEFAULT_READ_TIMEOUT (also when no rate is known).
    2026-10-24 14:50:38 (WiFi_Snake_Game) W1's request (tools attached, so not streamed) was sent while the laptop lost its
    internet connection; it waited for the answer until 15:20:38 - 30 minutes in which the whole team stood still.
    """
    output_rates = _output_rates.get(str(rate_key)) or []
    prompt_rates = _prompt_rates.get(str(rate_key)) or []
    if not output_rates or not prompt_rates:
        return DEFAULT_READ_TIMEOUT
    try:
        budget = int(num_predict) if num_predict and int(num_predict) > 0 else 8192
    except (TypeError, ValueError):
        budget = 8192
    prompt_tokens = max(0, int(prompt_chars or 0)) / 3.0  # a generous token estimate
    # one reply x 1.5, plus room for the replies of the other requests the server may handle first
    try:
        parallel = max(1, int(getattr(settings, 'OLLAMA_CONCURRENCY_LIMIT', 2) or 1))
    except (TypeError, ValueError):
        parallel = 2
    factor = 1.5 + (parallel - 1)
    seconds = (prompt_tokens / min(prompt_rates) + budget / min(output_rates)) * factor + NON_STREAM_MARGIN_SECONDS
    return round(min(DEFAULT_READ_TIMEOUT, max(NON_STREAM_MIN_SECONDS, seconds)), 1)


def note_output_rate(rate_key: str, data: Any) -> Optional[float]:
    """Remembers the output rate (tokens/s) of a finished reply for rate_key (base URL + model). Returns it, or None."""
    try:
        if not isinstance(data, dict):
            return None
        _note_prompt_rate(rate_key, data)  # Round 3k
        count, duration = data.get("eval_count"), data.get("eval_duration")
        if not isinstance(count, int) or isinstance(count, bool) or count < _MIN_TOKENS_FOR_RATE:
            return None
        if not isinstance(duration, (int, float)) or isinstance(duration, bool) or duration <= 0:
            return None
        rate = count / (float(duration) / 1e9)
        rates = _output_rates.setdefault(str(rate_key), [])
        rates.append(rate)
        del rates[:-_RATE_HISTORY]
        return rate
    except Exception:
        return None


def stream_stall_timeout(rate_key: str, num_predict: Any) -> float:
    """Seconds without data after a stream has started before it counts as stopped (DEFAULT_READ_TIMEOUT if no rate known)."""
    rates = _output_rates.get(str(rate_key)) or []
    if not rates:
        return DEFAULT_READ_TIMEOUT
    try:
        budget = int(num_predict) if num_predict and int(num_predict) > 0 else 8192
    except (TypeError, ValueError):
        budget = 8192
    seconds = budget / min(rates) * 1.5 + STREAM_STALL_MARGIN_SECONDS
    return round(min(DEFAULT_READ_TIMEOUT, max(STREAM_STALL_MIN_SECONDS, seconds)), 1)


def reset_output_rates() -> None:
    """For tests."""
    _output_rates.clear()
    _prompt_rates.clear()

from src.config.settings import settings 
import copy

class OllamaProvider(BaseLLMProvider):
    """
    LLM Provider implementation for local Ollama models using aiohttp.
    Handles streaming by reading raw bytes and splitting by newline.
    Creates a new ClientSession for each request to ensure clean state.
    """

    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None, model_registry=None, **kwargs):
        self.base_url = (base_url or DEFAULT_OLLAMA_BASE_URL).rstrip('/')
        logger.info(f"OllamaProvider initialized. Using Base URL: {self.base_url}")

        if api_key and api_key != 'ollama': logger.warning("OllamaProvider Warning: API key provided but not used.")
        self._model_registry = model_registry  # Reference to ModelRegistry for per-model metadata lookup
        self._session_timeout_config = kwargs.pop('timeout', None) # Pop before logging ignored, as it's handled
        if kwargs: # Log any other unexpected kwargs passed to constructor
            logger.warning(f"OllamaProvider __init__: Ignoring unexpected kwargs: {kwargs}")
            
        self.streaming_mode = True 
        mode_str = "Streaming"
        logger.info(f"OllamaProvider initialized with aiohttp. Effective Base URL: {self.base_url}. Mode: {mode_str}. Sessions created per-request. ModelRegistry: {'available' if model_registry else 'not provided'}.")

    async def _create_request_session(self) -> aiohttp.ClientSession:
        if isinstance(self._session_timeout_config, aiohttp.ClientTimeout):
            timeout = self._session_timeout_config
        elif isinstance(self._session_timeout_config, (int, float)):
             timeout = aiohttp.ClientTimeout(
                 total=float(self._session_timeout_config), connect=DEFAULT_CONNECT_TIMEOUT, sock_read=DEFAULT_READ_TIMEOUT
             )
             logger.debug(f"Using provided single timeout value ({timeout.total}s) for total.")
        else:
             timeout = aiohttp.ClientTimeout(
                 total=DEFAULT_TOTAL_TIMEOUT, connect=DEFAULT_CONNECT_TIMEOUT, sock_read=DEFAULT_READ_TIMEOUT
             )
             if self._session_timeout_config is not None: logger.warning(f"Invalid timeout config '{self._session_timeout_config}', using defaults.")

        connector = aiohttp.TCPConnector(limit=10, limit_per_host=5)
        headers = {
            'Accept': 'application/json, text/event-stream',
        }
        # Round 5q: the credentials a protected remote server asks for (only for servers listed in OLLAMA_API_URLS).
        headers.update(ollama_auth_headers(self.base_url))
        session = aiohttp.ClientSession(
            base_url=self.base_url,
            timeout=timeout,
            connector=connector,
            headers=headers 
        )
        logger.debug(f"OllamaProvider: Created new aiohttp ClientSession for request. Timeout: {timeout}")
        return session

    async def close_session(self):
        logger.debug("OllamaProvider: close_session called (no-op - sessions are per-request).")
        pass

    async def stream_completion(
        self,
        messages: List[MessageDict],
        model: str,
        temperature: float,
        max_tokens: Optional[int] = None,
        tools: Optional[List[ToolDict]] = None,
        tool_choice: Optional[str] = None,
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], Optional[List[ToolResultDict]]]:
        """
        Round 5t: one reply. Round 5v: a request with native tools whose reply a proxy cut while it was silent ("carried
        nothing": a tool call is sent only when it is complete) after SILENT_CUT_SLOW_SECONDS or more is returned to the
        agent as a reply whose output was lost because it was too slow for the connection - its notice says to make the
        call smaller (a file in parts) - instead of a connection error that retries the same too-long request (the 9B
        run of 2026-11-29 10:13-10:35: four cuts, then failover was exhausted). OLLAMA_TEXT_TOOL_CALLS=auto / on still
        write the tools into the prompt as text (src/llm_providers/text_tool_calls.py), but that does not help with
        Ollama's own tool parsers - see there. Everything else is _stream_completion_once.
        """
        from contextlib import aclosing
        from src.llm_providers.text_tool_calls import (is_silent_cut, remember_text_tool_calls, text_tool_call_messages,
                                                       text_tool_calls_mode, text_tool_calls_wanted)
        native = bool(tools) and bool(settings.NATIVE_TOOL_CALLING_ENABLED)
        if native and text_tool_calls_wanted(self.base_url, model):
            logger.info(f"OllamaProvider: tools for '{model}' at {self.base_url} are written into the prompt as text "
                        "(OLLAMA_TEXT_TOOL_CALLS).")
            async with aclosing(self._stream_completion_once(text_tool_call_messages(messages, tools), model, temperature,
                                                             max_tokens, None, tool_choice, **kwargs)) as events:
                async for event in events:
                    yield event
            return
        if not native:
            async with aclosing(self._stream_completion_once(messages, model, temperature, max_tokens, tools, tool_choice,
                                                             **kwargs)) as events:
                async for event in events:
                    yield event
            return
        # a reply with native tools comes as ONE collected reply anyway: its events are held until it is complete
        held: List[Dict[str, Any]] = []
        started = time.monotonic()
        async with aclosing(self._stream_completion_once(messages, model, temperature, max_tokens, tools, tool_choice,
                                                         **dict(kwargs))) as events:
            async for event in events:
                held.append(event)
        if is_silent_cut(held):
            seconds = time.monotonic() - started
            if text_tool_calls_mode() == "auto":
                remember_text_tool_calls(self.base_url, model)
                yield {"type": "status", "content": "The reply was cut before anything arrived; asking again with the tool "
                                                    "calls written as text."}
                async with aclosing(self._stream_completion_once(text_tool_call_messages(messages, tools), model,
                                                                 temperature, max_tokens, None, tool_choice,
                                                                 **kwargs)) as events:
                    async for event in events:
                        yield event
                return
            if seconds >= SILENT_CUT_SLOW_SECONDS:
                logger.warning(f"OllamaProvider: '{model}' at {self.base_url}: the connection ended after {seconds:.0f} s "
                               "before anything of the reply arrived - a tool call that takes longer than the connection "
                               "allows (a proxy ends a request in which nothing was sent for about 100 s). Returned to the "
                               "agent as a reply too slow for the connection: it is told to make the call smaller.")
                yield {"type": "status", "content": "The tool call took longer than the connection to the model server "
                                                    "allows; the agent is asked to make it smaller."}
                yield too_slow_finish_event(seconds)
                return
        for event in held:
            yield event

    async def _stream_completion_once(
        self,
        messages: List[MessageDict],
        model: str,
        temperature: float,
        max_tokens: Optional[int] = None,
        tools: Optional[List[ToolDict]] = None, 
        tool_choice: Optional[str] = None,   
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], Optional[List[ToolResultDict]]]:

        logger.debug(f"OllamaProvider.stream_completion received messages (length {len(messages)}):")
        for i, msg_to_log in enumerate(messages):
            content_preview = str(msg_to_log.get('content'))[:200] 
            tool_calls_preview = msg_to_log.get('tool_calls')
            log_line = f"  [{i}] Role: {msg_to_log.get('role')}, Content: {content_preview}{'...' if len(str(msg_to_log.get('content'))) > 200 else ''}"
            if tool_calls_preview:
                try:
                    tool_calls_str = json.dumps(tool_calls_preview)
                    log_line += f", ToolCalls: {tool_calls_str}"
                except TypeError:
                    log_line += f", ToolCalls: [UnserializableData:{type(tool_calls_preview).__name__}]"
                except Exception as e_json: 
                    log_line += f", ToolCalls: [SerializationError:{str(e_json)}]"
            if msg_to_log.get('role') == 'tool':
                if 'name' in msg_to_log: 
                    log_line += f", ToolName: {msg_to_log['name']}"
                if 'tool_call_id' in msg_to_log:
                    log_line += f", ToolCallID: {msg_to_log['tool_call_id']}"
            tool_results_db_preview = msg_to_log.get('tool_results_json') 
            if tool_results_db_preview: 
                try:
                    tool_results_db_str = json.dumps(tool_results_db_preview)
                    log_line += f", ToolResults (from DB?): {tool_results_db_str}"
                except TypeError:
                    log_line += f", ToolResults (from DB?): [UnserializableData:{type(tool_results_db_preview).__name__}]"
                except Exception as e_json:
                    log_line += f", ToolResults (from DB?): [SerializationError:{str(e_json)}]"
            logger.debug(log_line)

        session = await self._create_request_session()
        chat_endpoint = "/api/chat"

        if tools or tool_choice: logger.debug(f"OllamaProvider ignoring tools/tool_choice arguments as XML parsing is primary.")

        # --- Explicitly remove 'project_name' if present in kwargs, as it's not an Ollama option ---
        if 'project_name' in kwargs:
            logger.debug(f"OllamaProvider: Removing 'project_name' from kwargs before processing options. Value: {kwargs['project_name']}")
            kwargs.pop('project_name')
        # --- End explicit removal ---
        # Round 1z: 'think' is a top-level /api/chat field, not a model option (see no_thinking_kwargs()).
        think = kwargs.pop('think', None)

        raw_options = {"temperature": temperature, **kwargs}
        valid_options = {k: v for k, v in raw_options.items() if k in KNOWN_OLLAMA_OPTIONS and v is not None}
        
        # --- Sampling penalties (Round 2y: OLLAMA_REPEAT_PENALTY / OLLAMA_PRESENCE_PENALTY, see sampling_penalty_options) ---
        for option, value in sampling_penalty_options(valid_options, kwargs).items():
            valid_options[option] = value
        log_sampling_once(model, valid_options)
            
        if max_tokens is not None:
            valid_options["num_predict"] = max_tokens 
            logger.debug(f"Setting Ollama num_predict (max_tokens) to: {max_tokens}")
        else:
            valid_options["num_predict"] = 8192
            logger.debug(f"Setting Ollama default num_predict to: 8192 to prevent infinite hallucination loops")
        # --- Per-model metadata lookup from ModelRegistry ---
        model_info = None
        if self._model_registry and hasattr(self._model_registry, 'get_model_info'):
            model_info = self._model_registry.get_model_info(model)
            if model_info:
                logger.debug(f"OllamaProvider: Found model metadata for '{model}': family={model_info.get('family')}, "
                             f"num_ctx={model_info.get('model_num_ctx')}, stop_tokens={model_info.get('model_stop_tokens')}, "
                             f"template_preview={repr(str(model_info.get('model_template', ''))[:60])}")
            else:
                logger.debug(f"OllamaProvider: No model metadata found in registry for '{model}'.")
        
        # --- Set num_ctx: use model's native value, then fallback to 8192 ---
        if "num_ctx" not in valid_options and "num_ctx" not in kwargs:
            if model_info and model_info.get('model_num_ctx'):
                native_num_ctx = model_info['model_num_ctx']
                capped_num_ctx = effective_ollama_num_ctx(native_num_ctx)  # Round 2n: shared with the context summarizer
                valid_options["num_ctx"] = capped_num_ctx
                logger.info(f"OllamaProvider: Using model-native num_ctx={native_num_ctx} (capped to {capped_num_ctx}) for '{model}'.")
            else:
                valid_options["num_ctx"] = getattr(settings, 'OLLAMA_MAX_CTX_CAP', 8192)  # Conservative fallback when no metadata available
                logger.debug(f"OllamaProvider: No model-specific num_ctx found for '{model}', using default {valid_options['num_ctx']}.")
        
        # --- Set stop tokens: use model's native tokens, do NOT inject wrong defaults ---
        if "stop" not in valid_options and "stop" not in kwargs:
            if model_info and model_info.get('model_stop_tokens'):
                native_stops = model_info['model_stop_tokens']
                valid_options["stop"] = native_stops
                logger.info(f"OllamaProvider: Using model-native stop tokens {native_stops} for '{model}'.")
            else:
                # Do NOT inject any stop token — let Ollama use the model's built-in template stop handling
                logger.debug(f"OllamaProvider: No model-specific stop tokens found for '{model}'. "
                             f"Relying on Ollama's built-in template stop handling (no stop token injected).")
        
        # --- RAW templates (Round 2o) ---
        # Ollama's /api/chat takes no 'template' field (api.ChatRequest), so the ChatML override sent here until Round 2n was
        # silently ignored. A '{{ .Prompt }}' template usually means a built-in renderer formats the chat (qwen3.5, gemma4).
        if (model_info and model not in _RAW_TEMPLATE_WARNED and not uses_builtin_renderer(model_info)
                and str(model_info.get('model_template') or '').strip() in RAW_TEMPLATES):
            _RAW_TEMPLATE_WARNED.add(model)
            logger.warning(f"OllamaProvider: Model '{model}' has a RAW template and Ollama reports no renderer or capabilities "
                           f"for it: multi-turn /api/chat conversations may not be formatted correctly.")

        ignored_options = {k: v for k, v in raw_options.items() if k not in KNOWN_OLLAMA_OPTIONS and k != "stop"}
        if ignored_options: logger.warning(f"OllamaProvider ignoring unknown options: {ignored_options}")

        # Round 3w: built by ollama_chat_messages() - a tool result that answers a tool call of this payload keeps its
        # 'tool' role while tools are attached (it was always turned into a user message for qwen and other models)
        native_tools_attached = bool(settings.NATIVE_TOOL_CALLING_ENABLED and tools)
        messages_for_ollama_payload = ollama_chat_messages(messages, model, native_tools_attached)

        # Round 2p: a history that ENDS with an assistant message is a "prefill" for Ollama - the model continues that
        # finished message instead of starting a new reply and stops at once (2026-10-21 18:24:29: PM1 got 1 output token
        # after its own text "...I should assign them immediately", counted as an empty reply 8 times in that run).
        if ends_with_assistant_message(messages_for_ollama_payload):
            messages_for_ollama_payload.append({"role": "user", "content": CONTINUE_AFTER_OWN_REPLY_NOTE})
            logger.info(f"OllamaProvider: the history for '{model}' ended with an assistant message; added a continue note "
                        "so the model starts a new reply instead of continuing its last one.")

        payload = { "model": model, "messages": messages_for_ollama_payload, "stream": self.streaming_mode, "options": valid_options }
        call_think = think
        think = think_field_value(think)  # Round 4b: OLLAMA_THINK when the call does not set it
        think_from_setting = call_think is None and think is not None  # Round 4c
        if think is not None:
            payload["think"] = bool(think)

        use_streaming_mode = self.streaming_mode
        collect_stream = False  # Round 3u: streamed, but handled as ONE complete reply
        if settings.NATIVE_TOOL_CALLING_ENABLED and tools:
            payload["tools"] = tools
            use_streaming_mode = False  # the reply is handled as a whole (cleaner tool-call parsing)
            if stream_tool_calls_enabled():
                payload["stream"] = True
                collect_stream = True
                logger.info("OllamaProvider: Native tool calling enabled. Attaching tools; the reply is streamed and "
                            "collected (OLLAMA_STREAM_TOOL_CALLS).")
            else:
                payload["stream"] = False
                logger.info("OllamaProvider: Native tool calling enabled. Attaching tools and forcing stream=False.")
            # Round 4c: a server whose proxy timed out a tool reply without thinking gets tool requests with thinking
            if think_from_setting and payload.get("think") is False and thinking_keeps_reply_alive(self.base_url, model):
                payload["think"] = True
                logger.info(f"OllamaProvider: thinking stays on for this request with tools to {self.base_url} ('{model}'): "
                            "without it a long tool call sent nothing before the proxy's time limit (OLLAMA_THINK=off).")
        
        try:
            full_payload_json_str_for_debug = json.dumps(payload, indent=2)
            logger.debug(f"OllamaProvider '{model}': EXACT JSON payload being sent to {chat_endpoint} (before request):\n{full_payload_json_str_for_debug}")
        except Exception as e_debug_log:
            logger.error(f"OllamaProvider '{model}': Could not serialize payload for detailed pre-request logging: {e_debug_log}")

        try:
            payload_for_log_str = json.dumps(payload, indent=2)
            if len(payload_for_log_str) > 2000: 
                 payload_copy_for_log = copy.deepcopy(payload) 
                 if "messages" in payload_copy_for_log and isinstance(payload_copy_for_log["messages"], list):
                      messages_summary_str = f"[Summarized: {len(payload_copy_for_log['messages'])} messages. First role: {payload_copy_for_log['messages'][0].get('role') if payload_copy_for_log['messages'] else 'N/A'}, Last role: {payload_copy_for_log['messages'][-1].get('role') if payload_copy_for_log['messages'] else 'N/A'}]"
                      payload_copy_for_log["messages"] = messages_summary_str  # type: ignore[assignment]
                      payload_for_log_str_summary = json.dumps(payload_copy_for_log, indent=2)
                      logger.debug(f"OllamaProvider: Payload being sent to {chat_endpoint} (Messages Summarized for Log):\n{payload_for_log_str_summary}")
                 else:
                      logger.debug(f"OllamaProvider: Payload being sent to {chat_endpoint}:\n{payload_for_log_str}")
            else:
                 logger.debug(f"OllamaProvider: Payload being sent to {chat_endpoint}:\n{payload_for_log_str}")
        except Exception as e_payload_log:
            logger.error(f"OllamaProvider: Could not serialize/log payload: {e_payload_log}")
            logger.debug(f"OllamaProvider: Basic payload info - model={payload.get('model')}, num_messages={len(payload.get('messages', []))}, options={payload.get('options')}")  # type: ignore[arg-type]

        mode_log = "Streaming" if self.streaming_mode else "Non-Streaming"
        options_log = valid_options 
        logger.info(f"OllamaProvider preparing request ({mode_log}). Model: {model}, Endpoint: {chat_endpoint}, Options: {options_log}.")
        yield {"type": "status", "content": f"Contacting Ollama model '{model}' ({mode_log})..."}

        last_exception = None
        response: Optional[aiohttp.ClientResponse] = None

        semaphore = get_ollama_semaphore(self.base_url)
        logger.debug(f"OllamaProvider '{model}': Waiting for semaphore ({semaphore.describe()})...")
        async with semaphore:
            logger.debug(f"OllamaProvider '{model}': Semaphore acquired!")
            try: 
                for attempt in range(MAX_RETRIES + 1):
                    last_exception = None
                    response = None
                    try:
                        logger.info(f"OllamaProvider making API call (Attempt {attempt + 1}/{MAX_RETRIES + 1}).")
                        try:
                            json_payload_str = json.dumps(payload)
                            custom_headers = session.headers.copy() 
                            custom_headers['Content-Type'] = 'application/json' 
                            
                            post_kwargs: Dict[str, Any] = {}
                            if not use_streaming_mode:
                                # Round 3k: a non-streamed answer comes in one piece when the reply is done - do not wait
                                # 30 minutes for one that never comes (a lost connection)
                                read_timeout = non_stream_read_timeout(f"{self.base_url}|{model}", len(json_payload_str),
                                                                       valid_options.get("num_predict"))
                                if read_timeout < DEFAULT_READ_TIMEOUT:
                                    if collect_stream:
                                        # Round 3u: the headers come with the first streamed line; after it the per-line
                                        # stall timeout applies, so the whole reply may take longer than read_timeout
                                        post_kwargs["timeout"] = aiohttp.ClientTimeout(
                                            total=DEFAULT_TOTAL_TIMEOUT, connect=DEFAULT_CONNECT_TIMEOUT,
                                            sock_read=read_timeout)
                                    else:
                                        post_kwargs["timeout"] = aiohttp.ClientTimeout(
                                            total=read_timeout + DEFAULT_CONNECT_TIMEOUT, connect=DEFAULT_CONNECT_TIMEOUT,
                                            sock_read=read_timeout)
                            response = await session.post(
                                chat_endpoint,
                                **post_kwargs,
                                data=json_payload_str.encode('utf-8'), 
                                headers=custom_headers 
                            )
                        except TypeError as ser_err:
                            logger.error(f"OllamaProvider: TypeError during manual JSON serialization of payload: {ser_err}", exc_info=True)
                            logger.error(f"Problematic payload structure (details may be limited by error): {payload}")
                            last_exception = ser_err
                            if attempt < MAX_RETRIES:
                                backoff_delay = RETRY_DELAY_SECONDS * (2 ** attempt) + random.uniform(0, 1)
                                logger.info(f"Serialization error, but retrying attempt {attempt + 2} in {backoff_delay:.2f}s...")
                                await asyncio.sleep(backoff_delay)
                                continue 
                            else:
                                logger.error(f"Max retries reached after serialization error.")
                                yield {"type": "error", "content": f"[OllamaProvider Error]: Failed to serialize payload after retries - {ser_err}", "_exception_obj": ser_err}
                                if session and not session.closed: await session.close() 
                                return 
                            
                        req_info = response.request_info
                        # Round 5r: credential headers (Round 5q's Cloudflare Access token, a bearer key, the answer's
                        # Set-Cookie) are masked - they were in every 'Request Headers Sent' line of the log
                        logger.info(f"Request Headers Sent: {loggable_headers(req_info.headers)}")
                        logger.info(f"Response Status: {response.status}, Reason: {response.reason}")
                        logger.info(f"Response Headers Received: {loggable_headers(response.headers)}")
                        response_status = response.status

                        if response_status >= 400:
                            response_text = await self._read_response_safe(response)
                            logger.debug(f"Ollama API error status {response_status}. Body: {response_text[:500]}...")

                            # Round 1z: an Ollama version or model that does not accept "think" gets the request without it.
                            if response_status == 400 and "think" in payload and "think" in response_text.lower():
                                logger.warning(f"Ollama rejected the 'think' field ({response_text[:100]!r}). Sending the request without it.")
                                del payload["think"]
                                if response and not response.closed: response.release()
                                continue

                            # --- NATIVE TOOL FALLBACK START ---
                            is_xml_crash = response_status == 500 and "XML syntax error" in response_text
                            is_unsupported_tools = response_status == 400 and "does not support tools" in response_text
                            
                            if (is_xml_crash or is_unsupported_tools) and "tools" in payload:
                                logger.warning(f"Ollama native tool execution failed ({response_status}): '{response_text[:100]}'. Stripping tools from payload and falling back to RAW mode!")
                                del payload["tools"]
                                payload["stream"] = self.streaming_mode
                                use_streaming_mode = self.streaming_mode
                                collect_stream = False  # Round 3u

                                # Round 3w: without tools no message carries tool calls and every tool result is
                                # shown as a user message (as before Round 3w)
                                rebuilt = ollama_chat_messages(messages, model, False)
                                if ends_with_assistant_message(rebuilt):
                                    rebuilt.append({"role": "user", "content": CONTINUE_AFTER_OWN_REPLY_NOTE})
                                payload["messages"] = rebuilt
                                        
                                if response and not response.closed: response.release()
                                continue
                            # --- NATIVE TOOL FALLBACK END ---

                            if response_status in PROXY_TIMEOUT_STATUSES:
                                if think_from_setting and payload.get("think") is False and "tools" in payload:
                                    # Round 4c: the reply sent nothing because it was one tool call without thinking
                                    remember_thinking_keeps_reply_alive(self.base_url, model)
                                    payload["think"] = True
                                else:
                                    semaphore.proxy_timed_out(response_status)  # Round 3w: fewer requests at once to this server
                            if response_status in RETRYABLE_STATUS_CODES or response_status >= 500:
                                last_exception = aiohttp.ClientResponseError(req_info, response.history, status=response_status, message=f"Status {response_status}", headers=response.headers)
                                mark_response_error(last_exception, response_text)  # Round 3u: a proxy page or Ollama's own error
                                logger.warning(f"Ollama API Error attempt {attempt + 1}: Status {response_status}, Resp: {response_text[:200]}...")
                                if attempt < MAX_RETRIES:
                                    backoff_delay = RETRY_DELAY_SECONDS * (2 ** attempt) + random.uniform(0, 1)
                                    logger.info(f"Status {response_status} retryable. Wait {backoff_delay:.2f}s...")
                                    if response and not response.closed: response.release() 
                                    await asyncio.sleep(backoff_delay)
                                    continue
                                else:
                                    logger.error(f"Max retries ({MAX_RETRIES}) after status {response_status}.")
                                    yield {"type": "error", "content": f"[Ollama Error]: Max retries. Last: Status {response_status} - {response_text[:100]}", "_exception_obj": last_exception}
                                    if session and not session.closed: await session.close()
                                    return
                            else: 
                                client_err = aiohttp.ClientResponseError(req_info, response.history, status=response_status, message=f"Status {response_status}", headers=response.headers)
                                logger.error(f"Ollama API Client Error: Status {response_status}, Resp: {response_text[:200]}")
                                yield {"type": "error", "content": f"[Ollama Error]: Client Error {response_status} - {response_text[:100]}", "_exception_obj": client_err}
                                if session and not session.closed: await session.close()
                                return
                        else: 
                            logger.info(f"API call headers OK (Status {response_status}) attempt {attempt + 1}. Start stream.")
                            semaphore.reply_started()  # Round 3w
                            break

                    except RETRYABLE_AIOHTTP_EXCEPTIONS as e:
                        last_exception = e
                        logger.warning(f"Retryable aiohttp error attempt {attempt + 1}/{MAX_RETRIES + 1}: {type(e).__name__} - {e}")
                        if attempt < MAX_RETRIES:
                            backoff_delay = RETRY_DELAY_SECONDS * (2 ** attempt) + random.uniform(0, 1)
                            logger.info(f"Waiting {backoff_delay:.2f}s...")
                            if response and not response.closed: response.release()
                            if session and not session.closed: await session.close() 
                            session = await self._create_request_session() 
                            await asyncio.sleep(backoff_delay)
                            continue
                        else:
                            logger.error(f"Max retries ({MAX_RETRIES}) reached after {type(e).__name__}.")
                            yield {"type": "error", "content": f"[Ollama Error]: Max retries after connection/timeout. Last: {e}", "_exception_obj": e}
                            if session and not session.closed: await session.close()
                            return
                    except Exception as e:
                        last_exception = e
                        logger.exception(f"Unexpected Error during API call attempt {attempt + 1}: {type(e).__name__} - {e}")
                        if attempt < MAX_RETRIES:
                             backoff_delay = RETRY_DELAY_SECONDS * (2 ** attempt) + random.uniform(0, 1)
                             logger.info(f"Waiting {backoff_delay:.2f}s...")
                             if response and not response.closed: response.release()
                             if session and not session.closed: await session.close()
                             session = await self._create_request_session()
                             await asyncio.sleep(backoff_delay)
                             continue
                        else:
                             logger.error(f"Max retries ({MAX_RETRIES}) after unexpected error.")
                             yield {"type": "error", "content": f"[Ollama Error]: Unexpected Error after retries - {type(e).__name__}", "_exception_obj": e}
                             if session and not session.closed: await session.close()
                             return

                if response is None or response.status >= 400: 
                    logger.error(f"Ollama API request failed. Last exception: {type(last_exception).__name__ if last_exception else 'N/A'}")
                    err_content = f"[Ollama Error]: API request failed after {MAX_RETRIES} retries. Error: {type(last_exception).__name__ if last_exception else 'Request Failed'}"
                    yield {"type": "error", "content": err_content, "_exception_obj": last_exception}
                    if session and not session.closed: await session.close()
                    return

                byte_buffer = b""
                processed_lines = 0
                stream_error_occurred = False
                stream_error_obj = None
                streamed_content_chars = 0      # Round 1z: finish statistics over all streamed chunks
                streamed_thinking: List[str] = []
                # Round 5v: tool calls in a streamed reply. Ollama's own tool parsers (qwen3.5, qwen3-coder, ...) read a
                # tool call the model writes even when the request sent no tools, and send it as message.tool_calls -
                # this loop only took 'content': 2026-11-30 18:16-20:51 every reply of the Round 5t "text tool calls"
                # (tools=None, streamed) lost its call: 1,883 replies came back with nothing but thinking.
                streamed_tool_calls: List[Any] = []
                try:
                    if use_streaming_mode:
                        logger.debug("Starting streaming using response.content.iter_any()")
                        # Use manual async iteration with per-chunk timeout to prevent
                        # indefinite hangs when Ollama unloads/stops model mid-stream.
                        # aiohttp's sock_read timeout does not always fire in chunked
                        # transfer-encoding edge cases, so this is a hard safety net.
                        rate_key = f"{self.base_url}|{model}"  # Round 3f
                        stall_timeout = stream_stall_timeout(rate_key, valid_options.get("num_predict"))
                        stream_iter = response.content.iter_any().__aiter__()
                        keep_alive_count = 0
                        while True:
                            # Round 3f: the long timeout only until the first reply line arrived
                            chunk_read_timeout = stall_timeout if processed_lines > 0 else DEFAULT_READ_TIMEOUT
                            try:
                                chunk = await asyncio.wait_for(stream_iter.__anext__(), timeout=chunk_read_timeout)
                            except StopAsyncIteration:
                                break  # Stream ended normally
                            except asyncio.TimeoutError:
                                logger.error(f"OllamaProvider: Hard per-chunk read timeout ({chunk_read_timeout}s) fired "
                                             f"after {processed_lines} reply line(s). Ollama likely stopped mid-stream.")
                                stream_error_obj = asyncio.TimeoutError(f"No data received from Ollama for {chunk_read_timeout}s during streaming")
                                yield {"type": "error", "content": f"[Ollama Error]: Stream stalled - no data for {chunk_read_timeout}s. Model may have been unloaded.", "_exception_obj": stream_error_obj}
                                stream_error_occurred = True
                                break
                            if not chunk: continue
                            byte_buffer += chunk
                            while b'\n' in byte_buffer:
                                line_bytes, byte_buffer = byte_buffer.split(b'\n', 1)
                                line = line_bytes.decode('utf-8').strip()
                                if not line:
                                    keep_alive_count += 1
                                    if keep_alive_count % 5 == 0:  # Yield status every 5 keep-alives
                                        yield {"type": "status", "content": f"Ollama is actively processing context (keep-alive {keep_alive_count})..."}
                                    continue
                                processed_lines += 1
                                try:
                                    chunk_data = json.loads(line)
                                    if chunk_data.get("error"):
                                        error_msg = chunk_data["error"]
                                        logger.error(f"Ollama stream error: {error_msg}")
                                        stream_error_obj = ValueError(f"[Ollama Error]: {error_msg}") 
                                        yield {"type": "error", "content": f"[Ollama Error]: {error_msg}", "_exception_obj": stream_error_obj}
                                        stream_error_occurred = True
                                    if not stream_error_occurred:
                                         if isinstance(chunk_data.get("message"), dict) and chunk_data["message"].get("thinking"):
                                             streamed_thinking.append(str(chunk_data["message"]["thinking"]))
                                         if isinstance(chunk_data.get("message"), dict) and \
                                                isinstance(chunk_data["message"].get("tool_calls"), list):
                                             streamed_tool_calls.extend(chunk_data["message"]["tool_calls"])
                                         if "message" in chunk_data and isinstance(chunk_data["message"], dict) and \
                                            "content" in chunk_data["message"]:
                                             content_chunk = chunk_data["message"]["content"]
                                             if content_chunk:
                                                 streamed_content_chars += len(content_chunk)
                                                 # logger.debug(f"OllamaProvider: Yielding response_chunk: {content_chunk[:100]}...") # Disabled to prevent log spam
                                                 yield {"type": "response_chunk", "content": content_chunk}
                                    if chunk_data.get("done", False):
                                        note_output_rate(f"{self.base_url}|{model}", chunk_data)  # Round 3f
                                        if streamed_tool_calls:
                                            logger.info(f"Ollama returned native tool_calls in a streamed reply: "
                                                        f"{streamed_tool_calls}")
                                            yield {"type": "native_tool_calls", "tool_calls": streamed_tool_calls}
                                        all_thinking = "".join(streamed_thinking)
                                        finish_reason = log_ollama_finish(chunk_data, thinking_chars=len(all_thinking),
                                                                          content_chars=streamed_content_chars, thinking_text=all_thinking,
                                                                          tool_calls=len(streamed_tool_calls))
                                        finish_event = finish_info_event(chunk_data, finish_reason, all_thinking,
                                                                         num_ctx=valid_options.get("num_ctx"),
                                                                         num_predict=valid_options.get("num_predict"))
                                        if finish_event:
                                            yield finish_event
                                        total_duration = chunk_data.get("total_duration")
                                        logger.debug(f"Received done=true. Total duration: {total_duration}ns")
                                        if total_duration: yield {"type": "status", "content": f"Ollama turn finished ({total_duration / 1e9:.2f}s)"}
                                        stream_error_occurred = False 
                                        if session and not session.closed: await session.close()
                                        return 
                                except json.JSONDecodeError as e:
                                    logger.error(f"JSONDecodeError: {e} - Line: {line[:200]}")
                                    stream_error_obj = ValueError(f"Invalid JSON response: {line[:100]}")
                                    yield {"type": "error", "content": f"Invalid JSON response: {line[:100]}", "_exception_obj": stream_error_obj}
                                    stream_error_occurred = True
                                except Exception as e:
                                    logger.error(f"Stream processing error: {str(e)}")
                                    stream_error_obj = e
                                    yield {"type": "error", "content": f"Stream error: {str(e)}", "_exception_obj": e}
                                    stream_error_occurred = True
                            if stream_error_occurred: break 
                        if stream_error_occurred: 
                            if session and not session.closed: await session.close()
                            return

                        logger.debug(f"Finished streaming loop (iter_any). Processed lines: {processed_lines}. Error occurred: {stream_error_occurred}")
                        if byte_buffer.strip() and not stream_error_occurred:
                            logger.warning(f"Processing remaining buffer after loop: {byte_buffer.decode('utf-8', errors='ignore')[:200]}...")
                            line = byte_buffer.decode('utf-8', errors='ignore').strip()
                            if line: 
                                try:
                                    chunk_data = json.loads(line)
                                    if "message" in chunk_data and isinstance(chunk_data["message"], dict) and \
                                       "content" in chunk_data["message"]:
                                        content_chunk = chunk_data["message"]["content"]
                                        if content_chunk:
                                            logger.debug("Yielding final content chunk from buffer.")
                                            yield {"type": "response_chunk", "content": content_chunk}
                                    if chunk_data.get("done", False):
                                        logger.debug("Processed final 'done' from remaining buffer.")
                                        total_duration = chunk_data.get("total_duration")
                                        if total_duration: yield {"type": "status", "content": f"Ollama turn finished ({total_duration / 1e9:.2f}s)"}
                                    else:
                                        logger.warning("Final buffer chunk did not contain 'done': True.")
                                except json.JSONDecodeError as final_e:
                                    logger.error(f"Could not parse final buffer as JSON: {final_e}")
                                except Exception as final_e:
                                    logger.error(f"Unexpected error processing final buffer: {final_e}")
                    elif collect_stream:
                        # Round 3u: a streamed reply with tools attached, collected into ONE complete reply. The lines keep
                        # the connection busy while the reply is generated (a proxy in front of Ollama gave up on silent
                        # non-streamed requests with "524"); the events are the same as for a non-streamed reply.
                        logger.debug("Collecting a streamed tool-call reply...")
                        rate_key = f"{self.base_url}|{model}"
                        first_line_timeout = non_stream_read_timeout(rate_key, len(json_payload_str),
                                                                     valid_options.get("num_predict"))
                        stall_timeout = stream_stall_timeout(rate_key, valid_options.get("num_predict"))
                        collected_lines: List[str] = []
                        reply_done = False
                        stream_iter = response.content.iter_any().__aiter__()
                        while not reply_done:
                            chunk_read_timeout = stall_timeout if collected_lines else first_line_timeout
                            try:
                                chunk = await asyncio.wait_for(stream_iter.__anext__(), timeout=chunk_read_timeout)
                            except StopAsyncIteration:
                                break
                            except asyncio.TimeoutError:
                                logger.error(f"OllamaProvider: no data for {chunk_read_timeout}s while collecting a streamed "
                                             f"tool-call reply ({len(collected_lines)} line(s) so far).")
                                stream_error_obj = asyncio.TimeoutError(
                                    f"No data received from Ollama for {chunk_read_timeout}s during streaming")
                                yield {"type": "error", "content": f"[Ollama Error]: Stream stalled - no data for "
                                                                   f"{chunk_read_timeout}s. Model may have been unloaded.",
                                       "_exception_obj": stream_error_obj}
                                stream_error_occurred = True
                                break
                            if not chunk:
                                continue
                            byte_buffer += chunk
                            while b'\n' in byte_buffer:
                                line_bytes, byte_buffer = byte_buffer.split(b'\n', 1)
                                line = line_bytes.decode('utf-8', errors='replace').strip()
                                if not line:
                                    continue
                                collected_lines.append(line)
                                try:
                                    parsed_line = json.loads(line)
                                except json.JSONDecodeError:
                                    continue
                                if isinstance(parsed_line, dict) and (parsed_line.get("done") or parsed_line.get("error")):
                                    reply_done = True
                        if not stream_error_occurred:
                            if byte_buffer.strip():
                                collected_lines.append(byte_buffer.decode('utf-8', errors='replace').strip())
                            processed_lines = len(collected_lines)
                            response_data, thinking_chars, thinking_text = collect_ndjson_reply(collected_lines)
                            finish_reason = log_ollama_finish(response_data, thinking_chars=thinking_chars,
                                                              thinking_text=thinking_text)
                            note_output_rate(rate_key, response_data)  # Round 3f
                            finish_event = finish_info_event(response_data, finish_reason,
                                                             num_ctx=valid_options.get("num_ctx"),
                                                             num_predict=valid_options.get("num_predict"))
                            if finish_event:
                                yield finish_event
                            for reply_event in complete_reply_events(response_data):
                                yield reply_event
                    else: 
                        logger.debug("Processing non-streaming response...")
                        response_data_text = ""
                        try:
                             response_data_text = await response.text()
                             try:
                                 response_data = json.loads(response_data_text)
                             except json.JSONDecodeError:
                                 logger.warning(f"Failed strict non-streaming JSON decode. Attempting NDJSON fallback. Raw preview: {response_data_text[:200]}")
                                 # Round 3u: the line collection is shared with the streamed tool-call replies
                                 response_data, accumulated_thinking_chars, accumulated_thinking_text = collect_ndjson_reply(
                                     response_data_text.strip().split("\n"))
                                 finish_reason = log_ollama_finish(response_data, thinking_chars=accumulated_thinking_chars,
                                                                   thinking_text=accumulated_thinking_text)
                             else:
                                 finish_reason = log_ollama_finish(response_data)
                             note_output_rate(f"{self.base_url}|{model}", response_data)  # Round 3f
                             finish_event = finish_info_event(response_data, finish_reason,
                                                              num_ctx=valid_options.get("num_ctx"),
                                                              num_predict=valid_options.get("num_predict"))
                             if finish_event:
                                 yield finish_event
                             for reply_event in complete_reply_events(response_data):  # Round 3u: shared
                                 yield reply_event
                        except json.JSONDecodeError:
                             logger.error(f"Failed non-streaming JSON decode. Raw: {response_data_text[:500]}...")
                             stream_error_obj = ValueError("Failed non-streaming decode.")
                             yield {"type": "error", "content": "[Ollama Error]: Failed non-streaming decode.", "_exception_obj": stream_error_obj}
                        except Exception as e:
                             logger.error(f"Error processing non-streaming: {e}", exc_info=True)
                             stream_error_obj = e
                             yield {"type": "error", "content": f"[Ollama Error]: Non-streaming processing error - {type(e).__name__}", "_exception_obj": e}
                except aiohttp.ClientPayloadError as payload_err: 
                    logger.error(f"Ollama processing failed with ClientPayloadError: {payload_err}", exc_info=True)
                    stream_error_obj = payload_err 
                    yield {"type": "error", "content": f"[Ollama Error]: Connection closed unexpectedly during stream - {payload_err}", "_exception_obj": payload_err}
                    stream_error_occurred = True
                except aiohttp.ClientConnectionError as conn_err: 
                     logger.error(f"Ollama processing failed with ClientConnectionError: {conn_err}", exc_info=True)
                     stream_error_obj = conn_err
                     yield {"type": "error", "content": f"[Ollama Error]: Network error during stream - {conn_err}", "_exception_obj": conn_err}
                     stream_error_occurred = True
                except asyncio.TimeoutError as timeout_err: 
                    read_timeout = getattr(session.timeout, 'sock_read', 'N/A')
                    logger.error(f"Ollama timeout during stream read (read={read_timeout}s): {timeout_err}", exc_info=False)
                    stream_error_obj = timeout_err
                    yield {"type": "error", "content": f"[Ollama Error]: Timeout waiting for stream data (read={read_timeout}s)", "_exception_obj": timeout_err}
                    stream_error_occurred = True
                except Exception as e:
                    logger.exception(f"Unexpected Error processing Ollama response stream: {type(e).__name__} - {e}")
                    stream_error_obj = e
                    yield {"type": "error", "content": f"[Ollama Error]: Unexpected stream processing error - {type(e).__name__}", "_exception_obj": e}
                    stream_error_occurred = True
                finally:
                    if response and not response.closed:
                        response.release()
                if not stream_error_occurred:
                    logger.info(f"OllamaProvider: stream_completion finished cleanly for model {model}.")
                else:
                    logger.warning(f"OllamaProvider: stream_completion finished for model {model}, but error encountered during stream.")
            finally:
                if session and not session.closed:
                    await session.close()
                    logger.debug("OllamaProvider: Closed per-request aiohttp ClientSession.")

    async def _read_response_safe(self, response: aiohttp.ClientResponse) -> str:
        try:
            return await response.text()
        except Exception as read_err:
            logger.warning(f"Could not read response body for status {response.status}: {read_err}")
            return f"(Read err: {read_err})"

    def __repr__(self) -> str:
        mode = "streaming" 
        return f"<{self.__class__.__name__}(base_url='{self.base_url}', mode='{mode}')>"

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass
