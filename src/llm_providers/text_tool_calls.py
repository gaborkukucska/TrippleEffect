# START OF FILE src/llm_providers/text_tool_calls.py
"""
Round 5t: tool calls written as TEXT when a proxy cuts the silent native ones.

2026-11-29 10:24-10:34 (qwen3.5:9b-q4_K_M on a remote Ollama behind Cloudflare, 8-17 output tokens/s) W1 was about to write
src/server.py ("Let me create a comprehensive server.py file ..."). With native tool calling Ollama sends a tool call only
when it is COMPLETE: after the short thinking nothing more came for the whole file, and the proxy closed the connection
after ~128 s. The reply "ended before Ollama said it was done and carried nothing" - four times in a row (the same request),
then failover was exhausted and the run stood still. Round 4c's remedy (keep thinking on) does not help when thinking is
already on and short; a 4B model at ~80 tokens/s had finished such writes before the limit.

When the tools are NOT attached to the request, Ollama passes the reply through as plain text, so it streams while it is
written. The tool definitions then go into the prompt in qwen's own format (`<tools>` ... `<function=NAME><parameter=KEY>`)
- for qwen3.5 the same text its chat template renders for native tools - and the framework already runs calls written that
way (tool_call_format.function_tag_tool_calls, Round 5h).

OLLAMA_TEXT_TOOL_CALLS: off (default since Round 5v) = native tool calls only (a silent cut after a minute or more is
returned to the agent as a reply too slow for the connection: OllamaProvider.stream_completion); auto = such a request
is retried at once as text, and later tool requests to that server and model are sent as text for the rest of the run;
on = always text.

Round 5v: the premise above does NOT hold for models Ollama has its own tool parser for (qwen3.5, qwen3-coder and others):
that parser reads a tool call the model writes even when the request sent no tools - ollama/ollama issue #19854: in a
non-streamed reply the call is dropped with the text, in a streamed one it comes as an (undeclared) message.tool_calls,
again only when complete. 2026-11-30 18:16-20:51 (qwen3.5:4b behind Cloudflare): after one silent cut every tool request
to that server went out as text, and the streamed path read only 'content' - 1,883 replies came back with nothing but
thinking or nothing at all, and no task was finished in those 2 h 35 min. The streamed path now takes the tool calls too
(so text mode returns the calls), but the reply still does not stream while a call is written: auto / on only help with
models Ollama has no such parser for. The Round 5u retry of "XML syntax error" replies as text was removed with this: the
agent's own unreadable-reply notice (Round 3w) handles them, as before.
"""
import json
import logging
from typing import Any, Dict, Iterable, List, Optional

logger = logging.getLogger(__name__)

TEXT_TOOL_CALL_MODES = ("auto", "on", "off")
SILENT_CUT_MARKER = "carried nothing"
_TEXT_TOOL_SERVERS: set = set()  # (base_url, model) whose native tool replies were cut while silent


def text_tool_calls_mode() -> str:
    try:
        from src.config.settings import settings
        mode = str(getattr(settings, "OLLAMA_TEXT_TOOL_CALLS", "off") or "off").strip().lower()
    except Exception:
        mode = "off"
    return mode if mode in TEXT_TOOL_CALL_MODES else "off"


def text_tool_calls_wanted(base_url: Any, model: Any) -> bool:
    """True when tool requests to this server and model are sent as text (mode on, or auto after a silent cut)."""
    mode = text_tool_calls_mode()
    if mode == "on":
        return True
    return mode == "auto" and (str(base_url or ""), str(model or "")) in _TEXT_TOOL_SERVERS


def remember_text_tool_calls(base_url: Any, model: Any) -> None:
    key = (str(base_url or ""), str(model or ""))
    if key not in _TEXT_TOOL_SERVERS:
        _TEXT_TOOL_SERVERS.add(key)
        logger.warning(f"Ollama server {key[0]} ('{key[1]}'): a reply with native tool calls was cut by the connection "
                       "before anything arrived (a tool call is sent only when it is complete - a long file write sends "
                       "nothing for minutes, and a proxy closes the silent connection). Tool requests to it are sent as "
                       "TEXT tool calls from now on, so the reply streams while it is written (OLLAMA_TEXT_TOOL_CALLS=auto).")


def forget_text_tool_calls() -> None:
    """For tests."""
    _TEXT_TOOL_SERVERS.clear()


def is_silent_cut(events: Iterable[Dict[str, Any]]) -> bool:
    """True when the events of a reply are only the 'connection ended early ... carried nothing' error (and status /
    finish events): nothing of the reply arrived."""
    seen_cut = False
    for event in events or []:
        kind = event.get("type") if isinstance(event, dict) else None
        if kind == "error":
            if SILENT_CUT_MARKER in str(event.get("content") or ""):
                seen_cut = True
            else:
                return False
        elif kind in ("response_chunk", "native_tool_calls"):
            return False
    return seen_cut


def _function_of(tool: Any) -> Dict[str, Any]:
    if isinstance(tool, dict):
        function = tool.get("function") if isinstance(tool.get("function"), dict) else tool
        if isinstance(function, dict) and function.get("name"):
            return function
    return {}


def tool_definitions_note(tools: Optional[List[Any]]) -> str:
    """The system text that describes the tools and the text call format (qwen's own)."""
    lines = []
    for tool in tools or []:
        function = _function_of(tool)
        if function:
            entry = {"type": "function", "function": {"name": function.get("name"),
                                                      "description": function.get("description", ""),
                                                      "parameters": function.get("parameters", {})}}
            lines.append(json.dumps(entry, ensure_ascii=False))
    return ("# Tools\n\nYou may call one or more functions. The function signatures are within <tools></tools> tags:\n"
            "<tools>\n" + "\n".join(lines) + "\n</tools>\n\n"
            "To call a function, write the call in EXACTLY this format, with nothing after it:\n"
            "<tool_call>\n<function=FUNCTION_NAME>\n<parameter=PARAMETER_NAME>\nvalue\n</parameter>\n</function>\n"
            "</tool_call>\n"
            "Write each value as it is: the content of a file is plain text, NOT escaped and NOT in quotes; a list or an "
            "object parameter is written as JSON. Several calls: one <tool_call> block after the other.")


def render_text_call(name: Any, arguments: Any) -> str:
    """One call in the text format ('<tool_call>\\n<function=NAME>...')."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            arguments = {"arguments": arguments}
    parts = [f"<tool_call>\n<function={name}>"]
    for key, value in (arguments or {}).items() if isinstance(arguments, dict) else []:
        shown = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        parts.append(f"<parameter={key}>\n{shown}\n</parameter>")
    parts.append("</function>\n</tool_call>")
    return "\n".join(parts)


def text_tool_call_messages(messages: Any, tools: Optional[List[Any]]) -> List[Dict[str, Any]]:
    """
    The messages of a text-tool-call request: the tool definitions appended to the FIRST system message (where qwen's own
    template puts them; a later system message becomes a user notification for qwen models), and the assistant's earlier
    native calls written in the text format (the results that answer them stay as they are and become user messages
    without tools). Never raises.
    """
    result: List[Dict[str, Any]] = []
    note_text = tool_definitions_note(tools)
    placed = False
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        item = dict(msg)
        if item.get("role") == "assistant" and item.get("tool_calls"):
            calls = []
            for call in item.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                function = call.get("function") if isinstance(call.get("function"), dict) else {}
                name = call.get("name") or function.get("name")
                if name:
                    calls.append(render_text_call(name, call.get("arguments", function.get("arguments", {}))))
            item.pop("tool_calls", None)
            text = str(item.get("content") or "").strip()
            item["content"] = "\n".join([t for t in [text] + calls if t])
        if not placed and item.get("role") == "system":
            item["content"] = f"{str(item.get('content') or '').rstrip()}\n\n{note_text}"
            placed = True
        result.append(item)
    if not placed:
        result.insert(0, {"role": "system", "content": note_text})
    return result

# END OF FILE src/llm_providers/text_tool_calls.py
