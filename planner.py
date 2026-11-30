"""Bounded local planning through Ollama; never executes model-generated code."""
import json
import urllib.request

MODEL = "qwen3:1.7b"
URL = "http://127.0.0.1:11434/api/chat"
SCHEMA = {
    "type": "object",
    "properties": {
        "message": {"type": "string"},
        "steps": {"type": "array", "maxItems": 3, "items": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["time", "open", "find", "open_latest_pdf"]},
                "argument": {"type": "string"},
            }, "required": ["action", "argument"], "additionalProperties": False,
        }},
    }, "required": ["message", "steps"], "additionalProperties": False,
}
PROMPT = """You are Jarvis's local command planner. Return JSON only.
Available actions:
time: argument "". Reports current local time.
open: argument must be notepad, calculator, browser, chrome, edge, or vs code.
find: argument is filename substring|folder. Folder is downloads, documents, or desktop.
open_latest_pdf: argument downloads. Opens most recently modified PDF in Downloads.
Use at most 3 actions, in order, only when explicitly requested.
You cannot open a search result, move/delete files, use websites, or change settings.
If the whole request needs unavailable tools, return no steps and explain the limit.
For ambiguous requests return no steps and ask a short clarification question.
For a simple general question return no steps and a brief answer in message.
For actionable requests leave message empty. Do not claim actions already happened.
Examples: "launch my text editor and tell me the time" -> open notepad, time.
"show the most recent PDF I downloaded" -> open_latest_pdf downloads.
"look for invoice files on my desktop" -> find invoice|desktop.
"delete my downloads" -> no steps, explain unsupported.
"""


def validate_plan(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("message"), str):
        raise ValueError("Invalid planner response")
    steps = plan.get("steps")
    if not isinstance(steps, list) or len(steps) > 3:
        raise ValueError("Invalid step count")
    for step in steps:
        if not isinstance(step, dict):
            raise ValueError("Invalid step")
        action, arg = step.get("action"), step.get("argument")
        if not isinstance(arg, str) or len(arg) > 200:
            raise ValueError("Invalid argument")
        valid = (
            (action == "time" and arg == "")
            or (action == "open" and arg in {"notepad", "calculator", "browser", "chrome", "edge", "vs code"})
            or (action == "open_latest_pdf" and arg == "downloads")
            or (action == "find" and arg.count("|") == 1
                and bool(arg.split("|")[0].strip())
                and arg.split("|")[1] in {"downloads", "documents", "desktop"})
        )
        if not valid:
            raise ValueError("Planner selected an unsupported action or argument")
    return plan


def plan_request(text):
    payload = {"model": MODEL, "stream": False, "think": False,
               "format": SCHEMA, "keep_alive": 0,
               "options": {"temperature": 0, "num_ctx": 4096, "num_predict": 400},
               "messages": [{"role": "system", "content": PROMPT},
                            {"role": "user", "content": text}]}
    request = urllib.request.Request(URL, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        result = json.load(response)
    return validate_plan(json.loads(result["message"]["content"]))
