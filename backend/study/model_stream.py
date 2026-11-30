"""Assemble OpenAI-compatible SSE chunks and preview the structured answer."""
from itertools import chain
import json
import re

from pydantic_core import from_json


_JSON_FENCE = re.compile(r"^\s*```(?:json)?[ \t]*\r?\n", re.I)


def answer_json(content, *, partial=False):
    opening = _JSON_FENCE.match(content)
    if opening:
        body = content[opening.end():]
        if partial:
            content = body
        else:
            document, newline, closing = body.rstrip().rpartition("\n")
            if newline and closing.strip() == "```":
                content = document
    return from_json(content, allow_partial="trailing-strings") if partial else json.loads(content)


def _events(chunks):
    pending = b""
    data = []
    for chunk in chain(chunks, (b"\n\n",)):
        lines = (pending + chunk).split(b"\n")
        pending = lines.pop()
        for line in lines:
            line = line.removesuffix(b"\r")
            if line.startswith(b"data:"):
                data.append(line[5:].removeprefix(b" "))
            elif not line and data:
                yield b"\n".join(data)
                data.clear()


def _append_tools(calls, fragments):
    for fragment in fragments:
        index = fragment["index"]
        if type(index) is not int or not 0 <= index < 8:
            raise ValueError("Invalid tool index")
        call = calls.setdefault(index, {"id": "", "type": "", "function": {"name": "", "arguments": ""}})
        call["id"] += fragment.get("id") or ""
        if fragment.get("type"):
            call["type"] = fragment["type"]
        function = fragment.get("function") or {}
        for field in ("name", "arguments"):
            call["function"][field] += function.get(field) or ""


def read_streamed_completion(chunks, on_text, preview_field="answer"):
    content, preview, finish = "", "", None
    calls, usage = {}, {}
    for event in _events(chunks):
        if event.strip() == b"[DONE]":
            break
        packet = json.loads(event)
        if packet.get("error"):
            raise ValueError("Incomplete completion")
        usage = packet.get("usage") or usage
        choices = packet["choices"]
        if choices == []:  # Some providers put usage in a separate trailing event.
            continue
        choice = choices[0]
        finish = choice.get("finish_reason") or finish
        delta = choice["delta"]
        _append_tools(calls, delta.get("tool_calls") or [])
        content += delta.get("content") or ""
        if calls:
            if preview:
                preview = ""
                on_text("")
            continue
        if preview_field and delta.get("content"):
            # Parse a partial JSON string, including split escapes and surrogate pairs.
            # Quiz stems are shown after their response schema has been checked.
            try:
                partial = answer_json(content, partial=True)
            except ValueError:
                continue
            answer = partial.get(preview_field) if isinstance(partial, dict) else None
            if isinstance(answer, str) and 0 < len(answer) <= 20_000 and answer != preview:
                preview = answer
                on_text(answer)
    message = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = [calls[index] for index in sorted(calls)]
    return {"choices": [{"message": message, "finish_reason": finish}], "usage": usage}
