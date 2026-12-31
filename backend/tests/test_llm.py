"""Contract tests: what we send to each provider, and how its answers are read."""

import json

import httpx
import pytest
import respx
from pydantic import BaseModel, SecretStr
from zubda.config import Settings
from zubda.errors import LLMError
from zubda.llm.base import strict_schema
from zubda.llm.claude import Claude
from zubda.llm.openai_compat import PRESETS, OpenAICompatible
from zubda.summarize import Draft

GROQ = PRESETS["groq"].url + "/chat/completions"


class Answer(BaseModel):
    value: int


def completion(text, finish="stop"):
    return {
        "choices": [{"message": {"content": text}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }


@pytest.fixture
async def groq():
    async with httpx.AsyncClient() as http:
        yield OpenAICompatible(Settings(_env_file=None, groq_api_key=SecretStr("test-value")), http)


def test_nothing_configured_says_so():
    llm = OpenAICompatible(Settings(_env_file=None), None)
    assert llm.ready() == "no API key"


def test_local_server_needs_no_key_but_a_model_name():
    s = Settings(_env_file=None, openai_base_url="http://localhost:11434/v1/")
    assert OpenAICompatible(s, None).ready() == "ZUBDA_OPENAI_MODEL is not set"
    s = Settings(_env_file=None, openai_base_url="http://localhost:11434/v1", openai_model="m")
    assert OpenAICompatible(s, None).ready() is None


def test_a_small_model_gets_short_texts_and_no_translation_into_arabic():
    def custom(**kw):
        server = {"openai_base_url": "http://127.0.0.1:8090/v1", "openai_model": "any"}
        return OpenAICompatible(Settings(_env_file=None, **server, **kw), None)

    assert custom().into == ("en", "ar")
    small = custom(openai_small=True)
    assert small.into == ("en",)
    assert small.context_chars < custom().context_chars


def test_schema_is_closed_and_inlined():
    shape = strict_schema(Draft)
    assert "$defs" not in json.dumps(shape)
    point = shape["properties"]["points"]["items"]
    assert point["additionalProperties"] is False
    assert point["required"] == ["passage", "quote", "title", "detail"]
    # The order is the order of writing: a paragraph that follows the points covers them all.
    assert shape["required"] == ["points", "paragraph"]


@respx.mock
async def test_compatible_request_and_answer(groq):
    route = respx.post(GROQ).respond(json=completion('```json\n{"value": 7}\n```'))
    reply = await groq.ask("summary", "sys", "user", Answer)
    assert reply.data.value == 7
    assert (reply.usage.input, reply.usage.output) == (10, 5)
    sent = json.loads(route.calls[0].request.content)
    assert sent["response_format"]["json_schema"]["strict"] is True


@respx.mock
async def test_server_without_json_schema_gets_the_schema_in_the_prompt(groq):
    route = respx.post(GROQ).mock(
        side_effect=[httpx.Response(400), httpx.Response(200, json=completion('{"value": 1}'))]
    )
    await groq.ask("summary", "sys", "user", Answer)
    sent = json.loads(route.calls[1].request.content)
    assert sent["response_format"] == {"type": "json_object"}
    assert '"value"' in sent["messages"][0]["content"]


@respx.mock
async def test_answer_that_breaks_the_schema_is_asked_again(groq):
    route = respx.post(GROQ).mock(
        side_effect=[
            httpx.Response(200, json=completion('{"value": "many"}')),
            httpx.Response(200, json=completion('{"value": 2}')),
        ]
    )
    reply = await groq.ask("summary", "sys", "user", Answer)
    assert reply.data.value == 2
    assert reply.usage.input == 20  # both tries are paid for, so both are counted
    assert "value" in json.loads(route.calls[1].request.content)["messages"][1]["content"]


@respx.mock
@pytest.mark.parametrize(("status", "code"), [(401, "AUTH"), (402, "QUOTA"), (404, "UPSTREAM")])
async def test_compatible_errors(groq, status, code):
    respx.post(GROQ).respond(status)
    with pytest.raises(LLMError) as e:
        await groq.ask("summary", "sys", "user", Answer)
    assert e.value.code == code


@respx.mock
async def test_googles_way_of_refusing_a_key(groq):
    """Seen live: 400, which elsewhere means that the server can't take a JSON schema."""
    no = [{"error": {"code": 400, "message": "Please pass a valid API key"}}]
    route = respx.post(GROQ).respond(400, json=no)
    with pytest.raises(LLMError) as e:
        await groq.ask("summary", "sys", "user", Answer)
    assert (e.value.code, route.call_count) == ("AUTH", 1)


@respx.mock
async def test_a_limit_per_minute_is_waited_out(groq, naps):
    gemini = {"error": {"code": 429, "details": [{"retryDelay": "34s"}]}}
    respx.post(GROQ).mock(
        side_effect=[
            httpx.Response(429, headers={"retry-after": "41.5"}),
            httpx.Response(429, json=gemini),
            httpx.Response(429),
            httpx.Response(200, json=completion('{"value": 1}')),
        ]
    )
    assert (await groq.ask("summary", "sys", "user", Answer)).data.value == 1
    assert naps == [41.5, 34.0, 12.0]


@respx.mock
async def test_a_hint_that_is_too_short_does_not_make_us_hammer(groq, naps):
    spent = {"error": {"code": 429, "details": [{"retryDelay": "1s"}]}}
    route = respx.post(GROQ).respond(429, json=spent)
    with pytest.raises(LLMError):
        await groq.ask("summary", "sys", "user", Answer)
    assert naps == [3.0, 6.0, 12.0, 24.0, 48.0]
    assert route.call_count == 6


@respx.mock
async def test_waiting_ends_when_patience_does(groq, naps):
    respx.post(GROQ).respond(429, headers={"retry-after": "60"})
    with pytest.raises(LLMError) as e:
        await groq.ask("summary", "sys", "user", Answer)
    assert e.value.code == "QUOTA"
    assert sum(naps) == 180


@respx.mock
async def test_a_self_hosted_model_is_told_what_hosted_ones_know(groq):
    route = respx.post(GROQ).respond(json=completion('{"value": 1}'))
    await groq.ask("summary", "sys", "user", Answer)
    sent = json.loads(route.calls[0].request.content)
    assert "max_tokens" not in sent
    assert sent["messages"][0]["content"] == "sys"

    url = "http://localhost:11434/v1"
    route = respx.post(f"{url}/chat/completions").respond(json=completion('{"value": 1}'))
    s = Settings(_env_file=None, openai_base_url=url, openai_model="m")
    async with httpx.AsyncClient() as http:
        await OpenAICompatible(s, http).ask("summary", "sys", "user", Answer)
    sent = json.loads(route.calls[0].request.content)
    assert sent["max_tokens"] == 6000
    # Local servers hold a model to the schema without showing it: one answered with no lines.
    assert sent["response_format"]["type"] == "json_schema"
    assert '"value"' in sent["messages"][0]["content"]


@respx.mock
async def test_long_rate_limit_moves_on_instead_of_waiting(groq):
    route = respx.post(GROQ).respond(429, headers={"retry-after": "3600"})
    with pytest.raises(LLMError) as e:
        await groq.ask("summary", "sys", "user", Answer)
    assert e.value.code == "QUOTA"
    assert route.call_count == 1


@respx.mock
async def test_a_web_page_instead_of_an_answer_is_an_error(groq):
    respx.post(GROQ).respond(200, text="<html>Sign in to the network</html>")
    with pytest.raises(LLMError) as e:
        await groq.ask("summary", "sys", "user", Answer)
    assert e.value.code == "UPSTREAM"


@respx.mock
async def test_cut_off_answer_is_an_error(groq):
    respx.post(GROQ).respond(json=completion('{"value"', finish="length"))
    with pytest.raises(LLMError) as e:
        await groq.ask("summary", "sys", "user", Answer)
    assert e.value.code == "BAD_OUTPUT"


# --- Claude ---------------------------------------------------------------------------------


def message(text, stop="end_turn"):
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop,
        "stop_sequence": None,
        "usage": {
            "input_tokens": 100,
            "output_tokens": 40,
            "cache_creation_input_tokens": 10,
            "cache_read_input_tokens": 5,
        },
    }


@pytest.fixture
def claude():
    """The real SDK over a fake wire. It bundles its own HTTP library, so respx can't help."""
    import anthropic
    import httpx2

    llm = Claude(Settings(_env_file=None, anthropic_api_key=SecretStr("test-value")))
    llm.answers, llm.sent = [], []

    def wire(request):
        llm.sent.append(request)
        status, body, *headers = llm.answers.pop(0)
        return httpx2.Response(status, json=body, headers=headers[0] if headers else None)

    llm._client = anthropic.AsyncAnthropic(
        api_key="test-value",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(wire)),
    )
    return llm


def test_claude_without_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path / "none"))
    assert Claude(Settings(_env_file=None)).ready() == "no API key or sign-in"


async def test_claude_request_and_answer(claude):
    claude.answers = [(200, message('{"value": 3}'))]
    reply = await claude.ask("translation", "sys", "user", Answer)
    assert reply.data.value == 3
    assert (reply.usage.input, reply.usage.output, reply.usage.cached) == (110, 40, 5)
    sent = json.loads(claude.sent[0].content)
    assert sent["model"] == "claude-opus-5-6"
    assert sent["output_config"]["effort"] == "low"
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in claude.sent[0].headers["anthropic-beta"]
    # These are rejected by current models.
    assert not {"temperature", "top_p", "thinking", "tool_choice"} & set(sent)


async def test_claude_refusal_is_an_error_not_a_summary(claude):
    claude.answers = [(200, message("", stop="refusal"))]
    with pytest.raises(LLMError) as e:
        await claude.ask("summary", "sys", "user", Answer)
    assert "refusal" in e.value.detail
    assert len(claude.sent) == 1


async def test_claude_answer_after_a_fallback_is_read_from_the_last_text(claude):
    body = message('{"value": 5}') | {"model": "claude-opus-4-8"}
    hop = {
        "type": "fallback",
        "from": {"model": "claude-opus-5-6"},
        "to": {"model": "claude-opus-4-8"},
        "trigger": {"type": "refusal", "category": "cyber"},
    }
    body["content"] = [{"type": "text", "text": '{"val'}, hop, *body["content"]]
    claude.answers = [(200, body)]
    first = {
        "type": "message",
        "model": "claude-opus-5-6",
        "input_tokens": 90,
        "output_tokens": 7,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
    }
    last = first | {"type": "fallback_message", "model": "claude-opus-4-8", "output_tokens": 40}
    body["usage"]["iterations"] = [first, last]
    claude.answers = [(200, body)]
    reply = await claude.ask("summary", "sys", "user", Answer)
    assert (reply.data.value, reply.model) == (5, "claude-opus-4-8")
    assert (reply.usage.input, reply.usage.output) == (180, 47)  # both attempts are billed


async def test_claude_answer_that_breaks_the_schema_is_asked_again(claude):
    claude.answers = [
        (200, message('{"value": ', stop="schema_enforcement_failed")),
        (200, message('{"value": 4}')),
    ]
    assert (await claude.ask("summary", "sys", "user", Answer)).data.value == 4


async def test_claude_does_not_wait_for_hours(claude, monkeypatch):
    monkeypatch.setattr("zubda.llm.claude.PATIENCE", 0.05)
    full = {"type": "error", "error": {"type": "rate_limit_error", "message": "later"}}
    claude.answers = [(429, full, {"retry-after": "7200"})]
    claude._client = claude._client.with_options(max_retries=2)
    with pytest.raises(LLMError) as e:
        await claude.ask("summary", "sys", "user", Answer)
    assert e.value.detail == "Claude took too long"
    assert len(claude.sent) == 1


OWN_LIMIT = (
    "You have reached your specified API usage limits. You will regain access on 2027-01-01."
)


@pytest.mark.parametrize(
    ("status", "says", "code"),
    [
        (400, "messages: field required", "UPSTREAM"),
        (400, OWN_LIMIT, "QUOTA"),
        (401, "no", "AUTH"),
        (429, "no", "QUOTA"),
        (529, "no", "UPSTREAM"),
    ],
)
async def test_claude_errors(claude, status, says, code):
    claude.answers = [(status, {"type": "error", "error": {"type": "x", "message": says}})]
    with pytest.raises(LLMError) as e:
        await claude.ask("summary", "sys", "user", Answer)
    assert e.value.code == code
