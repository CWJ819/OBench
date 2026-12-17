"""Doubao Seed 2.x GUI agent adapter for OSWorld.

The protocol follows Volcano Ark's GUI Agent guide: screenshots are sent as
OpenAI-compatible multimodal messages, actions are emitted in
``<seed:tool_call>`` blocks, and coordinates use a 0-1000 relative space.
"""

from __future__ import annotations

import base64
import html
import io
import json
import os
import re
from dataclasses import dataclass
from typing import Any

from openai import OpenAI
from PIL import Image


THINK_TOKEN = "think_never_used_51bce0c785ca2f68081bfa7d91973934"

TASK_PROMPT = """You are provided with a task description, a history of previous actions, and corresponding screenshots. Your goal is to perform the next action to complete the task. Please note that if performing the same action multiple times results in a static screen with no changes, you should attempt a modified or alternative action."""

FUNCTIONS = """{"name": "click", "description": "Mouse left single click action.", "parameters": {"type": "object", "properties": {"point": {"type": "string", "description": "Click coordinates. The format is: <point>x y</point>"}}, "required": ["point"]}}
{"name": "drag", "description": "Mouse left button drag action.", "parameters": {"type": "object", "properties": {"start_point": {"type": "string", "description": "Drag start point. The format is: <point>x y</point>"}, "end_point": {"type": "string", "description": "Drag end point. The format is: <point>x y</point>"}}, "required": ["start_point", "end_point"]}}
{"name": "hotkey", "description": "Press hotkey.", "parameters": {"type": "object", "properties": {"key": {"type": "string", "description": "Hotkeys separated with spaces, in lowercase."}}, "required": ["key"]}}
{"name": "left_double", "description": "Mouse left double click action.", "parameters": {"type": "object", "properties": {"point": {"type": "string", "description": "Click coordinates. The format is: <point>x y</point>"}}, "required": ["point"]}}
{"name": "right_single", "description": "Mouse right single click action.", "parameters": {"type": "object", "properties": {"point": {"type": "string", "description": "Click coordinates. The format is: <point>x y</point>"}}, "required": ["point"]}}
{"name": "scroll", "description": "Scroll action.", "parameters": {"type": "object", "properties": {"point": {"type": "string", "description": "Optional scroll position. The format is: <point>x y</point>"}, "direction": {"type": "string", "enum": ["up", "down", "left", "right"]}}, "required": ["direction"]}}
{"name": "type", "description": "Type content.", "parameters": {"type": "object", "properties": {"content": {"type": "string", "description": "Text to type. A trailing newline submits the input."}}, "required": ["content"]}}
{"name": "wait", "description": "Wait for a while.", "parameters": {"type": "object", "properties": {"time": {"type": "integer", "description": "Wait time in seconds."}}, "required": []}}"""

FUNCTION_PROMPT = f"""## Function Definition

- You have access to the following functions:
{FUNCTIONS}

- To call a function, use the following structure without any suffix:

<{THINK_TOKEN}> reasoning process </{THINK_TOKEN}>
<seed:tool_call><function name="example_function_name"><parameter name="example_parameter_1" string="true">value</parameter></function></seed:tool_call>

## Important Notes
- All required parameters must be explicitly provided.
- Parameters with string values use string="true". Numbers and booleans use string="false".
- Coordinates are normalized to [0, 1000], relative to the full screenshot.
- When the task is complete, respond with plain text and no <seed:tool_call> block."""

_FUNCTION_RE = re.compile(
    r"<function\s+name=[\"']([^\"']+)[\"']\s*>(.*?)</function>", re.DOTALL
)
_PARAM_RE = re.compile(
    r"<parameter\s+name=[\"']([^\"']+)[\"']([^>]*)>(.*?)</parameter>",
    re.DOTALL,
)
_POINT_RE = re.compile(
    r"<(?:point|start_point|end_point)>\s*(-?\d+(?:\.\d+)?)\s+(-?\d+(?:\.\d+)?)\s*</(?:point|start_point|end_point)>"
)


@dataclass
class Seed2Reply:
    content: str
    reasoning: str
    encrypted_content: str | None
    actions: list[dict[str, Any]]
    executable_actions: list[str]
    usage: dict[str, Any] | None

    @property
    def trajectory_response(self) -> str:
        return f"<think>{self.reasoning}</think>{self.content}"


def _image_data_url(screenshot: bytes) -> tuple[str, tuple[int, int]]:
    image = Image.open(io.BytesIO(screenshot)).convert("RGB")
    size = image.size
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}", size


def parse_seed_actions(content: str) -> list[dict[str, Any]]:
    """Parse the current Ark XML action format without accepting arbitrary code."""
    actions: list[dict[str, Any]] = []
    for function_match in _FUNCTION_RE.finditer(content):
        name = function_match.group(1)
        params: dict[str, Any] = {}
        for parameter_match in _PARAM_RE.finditer(function_match.group(2)):
            param_name, attributes, raw_value = parameter_match.groups()
            value = html.unescape(raw_value.strip())
            is_string = re.search(r"string=[\"']true[\"']", attributes) is not None
            if not is_string:
                try:
                    value = json.loads(value)
                except (TypeError, json.JSONDecodeError):
                    pass
            params[param_name] = value
        actions.append({"function": name, "parameters": params})
    return actions


def _point(value: Any, width: int, height: int) -> tuple[int, int]:
    match = _POINT_RE.search(str(value))
    if not match:
        raise ValueError(f"Invalid point value: {value!r}")
    x = min(1000.0, max(0.0, float(match.group(1))))
    y = min(1000.0, max(0.0, float(match.group(2))))
    return round(x / 1000.0 * width), round(y / 1000.0 * height)


def action_to_pyautogui(action: dict[str, Any], size: tuple[int, int]) -> str:
    """Convert one allow-listed Seed action into OSWorld pyautogui code."""
    name = action["function"]
    params = action.get("parameters", {})
    width, height = size

    if name in {"click", "left_double", "right_single"}:
        x, y = _point(params.get("point"), width, height)
        method = {
            "click": "click",
            "left_double": "doubleClick",
            "right_single": "rightClick",
        }[name]
        return f"import pyautogui\npyautogui.{method}({x}, {y})"

    if name == "drag":
        sx, sy = _point(params.get("start_point"), width, height)
        ex, ey = _point(params.get("end_point"), width, height)
        return (
            "import pyautogui\n"
            f"pyautogui.moveTo({sx}, {sy}, duration=0.2)\n"
            f"pyautogui.dragTo({ex}, {ey}, duration=0.8, button='left')"
        )

    if name == "hotkey":
        keys = str(params.get("key", "")).lower().split()
        if not keys or any(not re.fullmatch(r"[a-z0-9_+\-]+", key) for key in keys):
            raise ValueError(f"Invalid hotkey: {params.get('key')!r}")
        return "import pyautogui\npyautogui.hotkey(" + ", ".join(repr(k) for k in keys) + ")"

    if name == "type":
        content = str(params.get("content", ""))
        submit = content.endswith("\n") or content.endswith("\\n")
        if content.endswith("\\n"):
            content = content[:-2]
        elif content.endswith("\n"):
            content = content[:-1]
        if content.isascii():
            # pyperclip needs an external clipboard backend on Linux. The
            # OSWorld guest does not always provide one, and a failed copy used
            # to make every type action a silent no-op. Direct key injection is
            # deterministic for ASCII and is the right path for benchmark text.
            code = (
                "import pyautogui, time\n"
                f"pyautogui.write({content!r}, interval=0.03)\n"
                "time.sleep(0.2)"
            )
        else:
            # PyAutoGUI cannot type arbitrary Unicode. Keep clipboard input for
            # Unicode, but turn a missing Linux clipboard backend into an
            # explicit command failure that the runner records and reports.
            code = (
                "import pyautogui, time\n"
                "try:\n"
                "    import pyperclip\n"
                f"    pyperclip.copy({content!r})\n"
                "except Exception as exc:\n"
                "    raise RuntimeError('Unicode typing requires a working clipboard backend') from exc\n"
                "pyautogui.hotkey('ctrl', 'v')\n"
                "time.sleep(0.5)"
            )
        if submit:
            code += "\npyautogui.press('enter')"
        return code

    if name == "scroll":
        direction = str(params.get("direction", "down")).lower()
        amount = {"up": 5, "down": -5, "left": 5, "right": -5}.get(direction)
        if amount is None:
            raise ValueError(f"Invalid scroll direction: {direction!r}")
        point_value = params.get("point")
        if point_value:
            x, y = _point(point_value, width, height)
            axis = "hscroll" if direction in {"left", "right"} else "scroll"
            return f"import pyautogui\npyautogui.{axis}({amount}, x={x}, y={y})"
        axis = "hscroll" if direction in {"left", "right"} else "scroll"
        return f"import pyautogui\npyautogui.{axis}({amount})"

    if name == "wait":
        seconds = min(30, max(1, int(params.get("time", 2))))
        return f"import time\ntime.sleep({seconds})"

    raise ValueError(f"Unsupported GUI action: {name!r}")


class DoubaoSeed2Agent:
    def __init__(
        self,
        model: str = "doubao-seed-2-0-lite-260428",
        base_url: str = "https://ark.cn-beijing.volces.com/api/v3",
        api_key: str | None = None,
        max_tokens: int = 4096,
        temperature: float = 0.0,
        reasoning_effort: str = "high",
        history_n: int = 5,
        timeout: float = 300.0,
    ) -> None:
        api_key = api_key or os.environ.get("ARK_API_KEY")
        if not api_key:
            raise RuntimeError("ARK_API_KEY is not set")
        self.client = OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)
        self.model = model
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort
        self.history_n = history_n
        self.history: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.history.clear()

    def _messages(self, task: str, screenshot: bytes) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": TASK_PROMPT},
            {"role": "system", "content": FUNCTION_PROMPT},
        ]
        for item in self.history[-self.history_n :]:
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": item["user_text"]},
                        {"type": "image_url", "image_url": {"url": item["image_url"], "detail": "high"}},
                    ],
                }
            )
            assistant: dict[str, Any] = {"role": "assistant", "content": item["content"]}
            if item.get("encrypted_content"):
                assistant["encrypted_content"] = item["encrypted_content"]
            elif item.get("reasoning"):
                assistant["reasoning_content"] = item["reasoning"]
            messages.append(assistant)

        data_url, _ = _image_data_url(screenshot)
        user_text = f"## User Instruction\n{task}"
        if self.history:
            user_text += "\n\nContinue the task from the current screenshot."
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_text},
                    {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
                ],
            }
        )
        return messages

    def predict(self, task: str, screenshot: bytes) -> Seed2Reply:
        data_url, size = _image_data_url(screenshot)
        user_text = f"## User Instruction\n{task}"
        if self.history:
            user_text += "\n\nContinue the task from the current screenshot."

        response = self.client.chat.completions.create(
            model=self.model,
            messages=self._messages(task, screenshot),
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            reasoning_effort=self.reasoning_effort,
        )
        message = response.choices[0].message
        content = message.content or ""
        reasoning = getattr(message, "reasoning_content", None) or ""
        encrypted_content = getattr(message, "encrypted_content", None)
        actions = parse_seed_actions(content)
        executable = [action_to_pyautogui(action, size) for action in actions]
        usage = response.usage.model_dump() if response.usage else None

        self.history.append(
            {
                "user_text": user_text,
                "image_url": data_url,
                "content": content,
                "reasoning": reasoning,
                "encrypted_content": encrypted_content,
            }
        )
        return Seed2Reply(
            content=content,
            reasoning=reasoning,
            encrypted_content=encrypted_content,
            actions=actions,
            executable_actions=executable,
            usage=usage,
        )
