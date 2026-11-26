import json
import os
from functools import lru_cache

import httpx
from groq import AsyncGroq
from groq.types.chat import (
    ChatCompletionAssistantMessageParam,
    ChatCompletionMessageParam,
    ChatCompletionToolParam,
)

from agents.prompts import build_system_prompt

BACKEND_URL = os.getenv("BACKEND_API_URL", "http://127.0.0.1:8000").rstrip("/")
MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

TOOLS: list[ChatCompletionToolParam] = [
    {
        "type": "function",
        "function": {
            "name": "check_availability",
            "description": "Check the clinic's open appointment slots for a local calendar date.",
            "parameters": {
                "type": "object",
                "properties": {"date": {"type": "string", "format": "date"}},
                "required": ["date"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "book_appointment",
            "description": "Book a slot only after the caller has chosen and explicitly confirmed it.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_name": {"type": "string"},
                    "service_type": {"type": "string"},
                    "slot_time": {"type": "string", "format": "date-time"},
                    "sms_consent": {
                        "type": "boolean",
                        "description": "True only if the caller explicitly agreed to SMS confirmations and reminders.",
                    },
                    "reminder_call_consent": {
                        "type": "boolean",
                        "description": "True only if the caller explicitly agreed to automated reminder calls.",
                    },
                },
                "required": [
                    "customer_name",
                    "service_type",
                    "slot_time",
                    "sms_consent",
                    "reminder_call_consent",
                ],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_my_appointments",
            "description": "Find active future appointments associated with this caller's phone number.",
            "parameters": {
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_appointment",
            "description": "Cancel one of the caller's appointments after they explicitly confirm cancellation.",
            "parameters": {
                "type": "object",
                "properties": {"appointment_id": {"type": "integer"}},
                "required": ["appointment_id"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "reschedule_appointment",
            "description": "Move one of the caller's appointments after they choose and confirm a returned slot.",
            "parameters": {
                "type": "object",
                "properties": {
                    "appointment_id": {"type": "integer"},
                    "slot_time": {"type": "string", "format": "date-time"},
                },
                "required": ["appointment_id", "slot_time"],
                "additionalProperties": False,
            },
        },
    },
]


@lru_cache(maxsize=1)
def _client() -> AsyncGroq:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is required to answer a live call.")
    return AsyncGroq(api_key=api_key)


async def _call_tool(http: httpx.AsyncClient, name: str, arguments: dict, caller_phone: str):
    headers = {}
    api_token = os.getenv("API_ACCESS_TOKEN")
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"
    if name == "check_availability":
        response = await http.get(
            f"{BACKEND_URL}/appointments/slots",
            params={"date": arguments["date"]},
            headers=headers,
        )
    elif name == "book_appointment":
        response = await http.post(
            f"{BACKEND_URL}/appointments/book",
            json={
                "customer_name": arguments["customer_name"],
                "customer_phone": caller_phone,
                "service_type": arguments["service_type"],
                "slot_time": arguments["slot_time"],
                "sms_consent": arguments["sms_consent"],
                "reminder_call_consent": arguments["reminder_call_consent"],
            },
            headers=headers,
        )
    elif name == "find_my_appointments":
        response = await http.get(
            f"{BACKEND_URL}/appointments/mine",
            params={"phone": caller_phone},
            headers=headers,
        )
    elif name == "cancel_appointment":
        response = await http.post(
            f"{BACKEND_URL}/appointments/{arguments['appointment_id']}/cancel",
            json={"caller_phone": caller_phone},
            headers=headers,
        )
    elif name == "reschedule_appointment":
        response = await http.post(
            f"{BACKEND_URL}/appointments/{arguments['appointment_id']}/reschedule",
            json={
                "caller_phone": caller_phone,
                "slot_time": arguments["slot_time"],
            },
            headers=headers,
        )
    else:
        return json.dumps({"error": f"Unsupported tool: {name}"})

    try:
        body = response.json()
    except ValueError:
        body = {"detail": response.text}
    if response.is_error:
        return json.dumps({"error": body.get("detail", response.reason_phrase)})
    return json.dumps(body)


async def run_llm_turn(
    conversation_history: list[ChatCompletionMessageParam],
    caller_phone: str,
) -> str:
    client = _client()
    messages: list[ChatCompletionMessageParam] = [
        {"role": "system", "content": build_system_prompt()},
        *conversation_history,
    ]
    response = await client.chat.completions.create(
        model=MODEL,
        messages=messages,
        tools=TOOLS,
        tool_choice="auto",
        max_tokens=180,
        temperature=0.3,
    )
    assistant_message = response.choices[0].message

    if assistant_message.tool_calls:
        tool_call_message: ChatCompletionAssistantMessageParam = {
            "role": "assistant",
            "content": assistant_message.content,
            "tool_calls": [
                {
                    "id": tool_call.id,
                    "type": "function",
                    "function": {
                        "name": tool_call.function.name,
                        "arguments": tool_call.function.arguments,
                    },
                }
                for tool_call in assistant_message.tool_calls
            ],
        }
        conversation_history.append(tool_call_message)
        async with httpx.AsyncClient(timeout=10.0) as http:
            for tool_call in assistant_message.tool_calls:
                try:
                    arguments = json.loads(tool_call.function.arguments)
                    result = await _call_tool(
                        http,
                        tool_call.function.name,
                        arguments,
                        caller_phone,
                    )
                except (KeyError, json.JSONDecodeError) as exc:
                    result = json.dumps({"error": f"Invalid tool arguments: {exc}"})
                conversation_history.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                })

        follow_up = await client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": build_system_prompt()},
                *conversation_history,
            ],
            max_tokens=180,
            temperature=0.3,
        )
        reply = follow_up.choices[0].message.content
    else:
        reply = assistant_message.content

    if not reply:
        raise RuntimeError("The language model returned an empty response.")
    conversation_history.append({"role": "assistant", "content": reply})
    return reply
