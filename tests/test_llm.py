from __future__ import annotations

import contextlib
import json
import socket
import threading
import time
import unittest
from unittest import mock

from hauhau.llm import LlamaClient, LLMError, ToolCall


class FakeResponse:
    """Stands in for urlopen(): iterable of raw SSE lines, usable as a context."""

    def __init__(self, lines: list[bytes]) -> None:
        self.lines = lines

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc) -> bool:
        return False

    def __iter__(self):
        return iter(self.lines)

    def read(self) -> bytes:
        return b"".join(self.lines)


def sse(*events: dict) -> list[bytes]:
    return [f"data: {json.dumps(e)}\n".encode() for e in events] + [b"data: [DONE]\n"]


def chunk(delta: dict, finish: str | None = None) -> dict:
    return {"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}


class StreamParsing(unittest.TestCase):
    def setUp(self) -> None:
        self.client = LlamaClient("http://127.0.0.1:9")

    def parse(self, lines: list[bytes], on_token=None, on_reasoning=None):
        return self.client._parse_stream(FakeResponse(lines), on_token, on_reasoning)

    def test_content_accumulates(self) -> None:
        result = self.parse(sse(chunk({"content": "Hel"}), chunk({"content": "lo"}, "stop")))
        self.assertEqual(result.content, "Hello")
        self.assertEqual(result.finish_reason, "stop")

    def test_tokens_are_forwarded(self) -> None:
        seen: list[str] = []
        self.parse(sse(chunk({"content": "a"}), chunk({"content": "b"})), on_token=seen.append)
        self.assertEqual(seen, ["a", "b"])

    def test_reasoning_is_separate_from_content(self) -> None:
        seen: list[str] = []
        result = self.parse(
            sse(chunk({"reasoning_content": "hmm"}), chunk({"content": "answer"})),
            on_reasoning=seen.append,
        )
        self.assertEqual(result.reasoning, "hmm")
        self.assertEqual(result.content, "answer")
        self.assertEqual(seen, ["hmm"])

    def test_tool_call_fragments_are_assembled(self) -> None:
        result = self.parse(
            sse(
                chunk({"tool_calls": [{"index": 0, "id": "c1", "function": {"name": "shell"}}]}),
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": '{"cmd"'}}]}),
                chunk({"tool_calls": [{"index": 0, "function": {"arguments": ':"ls"}'}}]}, "tool_calls"),
            )
        )
        self.assertEqual(len(result.tool_calls), 1)
        self.assertEqual(result.tool_calls[0].name, "shell")
        self.assertEqual(result.tool_calls[0].parsed(), {"cmd": "ls"})

    def test_parallel_tool_calls_keep_their_index(self) -> None:
        result = self.parse(
            sse(
                chunk({"tool_calls": [{"index": 0, "id": "a", "function": {"name": "shell", "arguments": "{}"}}]}),
                chunk({"tool_calls": [{"index": 1, "id": "b", "function": {"name": "grep", "arguments": "{}"}}]}),
            )
        )
        self.assertEqual([c.name for c in result.tool_calls], ["shell", "grep"])
        self.assertEqual([c.id for c in result.tool_calls], ["a", "b"])

    def test_usage_from_the_final_chunk(self) -> None:
        result = self.parse(
            sse(
                chunk({"content": "hi"}, "stop"),
                {"choices": [], "usage": {"prompt_tokens": 17, "completion_tokens": 8},
                 "timings": {"predicted_per_second": 26.7}},
            )
        )
        self.assertEqual(result.usage.completion_tokens, 8)
        self.assertEqual(result.usage.prompt_tokens, 17)
        self.assertAlmostEqual(result.usage.tok_per_second, 26.7)

    def test_cache_reuse_is_read_from_a_stream(self) -> None:
        # cache_n was only read on the non-streaming path, so every streamed
        # turn reported 0% cache reuse - the number that shows whether editing
        # the head of the prompt cost a full re-prefill.
        result = self.parse(
            sse(
                chunk({"content": "hi"}, "stop"),
                {"choices": [], "usage": {"prompt_tokens": 1000, "completion_tokens": 4},
                 "timings": {"cache_n": 900, "prompt_per_second": 120.0}},
            )
        )
        self.assertEqual(result.usage.cached_tokens, 900)
        self.assertAlmostEqual(result.usage.cache_reuse, 0.9)

    def test_malformed_and_unrelated_lines_are_skipped(self) -> None:
        result = self.parse([b": keep-alive\n", b"data: {broken\n", b"not-sse\n", b"data: [DONE]\n"])
        self.assertEqual(result.content, "")

    def test_done_terminates_reading(self) -> None:
        lines = [*sse(chunk({"content": "x"})), b'data: {"choices":[{"delta":{"content":"never"}}]}\n']
        self.assertEqual(self.parse(lines).content, "x")


class RequestPayload(unittest.TestCase):
    def setUp(self) -> None:
        self.client = LlamaClient("http://127.0.0.1:9")
        self.payloads: list[dict] = []

    def run_chat(self, lines: list[bytes], **kwargs):
        def fake_request(path, payload=None):
            self.payloads.append(payload or {})
            return object()

        with mock.patch.object(self.client, "_request", fake_request), \
                mock.patch.object(self.client, "_open", lambda req: FakeResponse(lines)):
            return self.client.chat([{"role": "user", "content": "hi"}], **kwargs)

    def test_streaming_requests_usage(self) -> None:
        self.run_chat(sse(chunk({"content": "ok"}, "stop")), stream=True)
        self.assertEqual(self.payloads[0]["stream_options"], {"include_usage": True})

    def test_non_streaming_does_not(self) -> None:
        body = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
        with mock.patch.object(self.client, "_request",
                               lambda path, payload=None: self.payloads.append(payload) or object()), \
                mock.patch.object(self.client, "_open", lambda req: FakeResponse([json.dumps(body).encode()])):
            self.client.chat([{"role": "user", "content": "hi"}])
        self.assertNotIn("stream_options", self.payloads[0])

    def test_thinking_flag_is_explicit(self) -> None:
        self.run_chat(sse(chunk({"content": "ok"}, "stop")), stream=True, think=False)
        self.assertEqual(self.payloads[0]["chat_template_kwargs"], {"enable_thinking": False})

    def test_thinking_can_be_enabled(self) -> None:
        self.run_chat(sse(chunk({"content": "ok"}, "stop")), stream=True, think=True)
        self.assertEqual(self.payloads[0]["chat_template_kwargs"], {"enable_thinking": True})

    def test_tools_and_choice_are_sent(self) -> None:
        tools = [{"type": "function", "function": {"name": "shell", "parameters": {}}}]
        self.run_chat(sse(chunk({"content": "ok"}, "stop")), stream=True, tools=tools)
        self.assertEqual(self.payloads[0]["tools"], tools)
        self.assertEqual(self.payloads[0]["tool_choice"], "auto")

    def test_max_tokens_is_forwarded(self) -> None:
        self.run_chat(sse(chunk({"content": "ok"}, "stop")), stream=True, max_tokens=321)
        self.assertEqual(self.payloads[0]["max_tokens"], 321)


class NonStreaming(unittest.TestCase):
    def test_full_response_is_parsed(self) -> None:
        body = {
            "model": "m.gguf",
            "choices": [{
                "message": {
                    "content": "done",
                    "tool_calls": [{"id": "c1", "function": {"name": "shell", "arguments": '{"cmd":"ls"}'}}],
                },
                "finish_reason": "tool_calls",
            }],
            "usage": {"prompt_tokens": 3, "completion_tokens": 4},
            "timings": {"predicted_per_second": 25.0, "prompt_per_second": 90.0},
        }
        client = LlamaClient("http://127.0.0.1:9")
        with mock.patch.object(client, "_request", lambda path, payload=None: object()), \
                mock.patch.object(client, "_open", lambda req: FakeResponse([json.dumps(body).encode()])):
            result = client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(result.content, "done")
        self.assertEqual(result.tool_calls[0].name, "shell")
        self.assertEqual(result.finish_reason, "tool_calls")
        self.assertEqual(result.usage.completion_tokens, 4)
        self.assertAlmostEqual(result.usage.prompt_per_second, 90.0)


class ToolCallArguments(unittest.TestCase):
    def test_parsed_arguments(self) -> None:
        self.assertEqual(ToolCall("1", "shell", '{"cmd":"ls"}').parsed(), {"cmd": "ls"})

    def test_missing_arguments_are_empty(self) -> None:
        self.assertEqual(ToolCall("1", "shell", "").parsed(), {})

    def test_malformed_arguments_raise(self) -> None:
        with self.assertRaises(LLMError):
            ToolCall("1", "shell", "{nope").parsed()

    def test_non_object_arguments_raise(self) -> None:
        with self.assertRaises(LLMError):
            ToolCall("1", "shell", "[1,2]").parsed()

class TestHostileStream(unittest.TestCase):
    """A 200 that is not a stream must fail, not end the turn with no answer."""

    def setUp(self) -> None:
        self.client = LlamaClient("http://127.0.0.1:9")

    def test_an_html_error_page_raises(self) -> None:
        with self.assertRaises(LLMError) as caught:
            self.client._parse_stream(FakeResponse([b"<html>proxy error</html>\n"]), None, None)
        self.assertIn("no stream", str(caught.exception))

    def test_a_json_error_body_raises(self) -> None:
        with self.assertRaises(LLMError):
            self.client._parse_stream(FakeResponse([b'{"error":"nope"}\n']), None, None)

    def test_an_empty_stream_is_not_an_error(self) -> None:
        self.assertEqual(self.client._parse_stream(FakeResponse([b"\n"]), None, None).content, "")

    def test_a_null_usage_does_not_store_none(self) -> None:
        result = self.client._parse_stream(
            FakeResponse(sse({"choices": [], "usage": {"prompt_tokens": None, "completion_tokens": None}})),
            None,
            None,
        )
        self.assertEqual((result.usage.prompt_tokens, result.usage.completion_tokens), (0, 0))
        self.assertIsInstance(result.usage.prompt_tokens, int)


class TestBadServerUrl(unittest.TestCase):
    def test_a_non_numeric_port_raises_llmerror_not_invalidurl(self) -> None:
        client = LlamaClient("http://127.0.0.1:notaport")
        with self.assertRaises(LLMError) as caught:
            client.chat([{"role": "user", "content": "hej"}])
        self.assertIn("server_url", str(caught.exception))
        self.assertFalse(client.health(), "a broken URL is not a healthy backend")



if __name__ == "__main__":
    unittest.main()


class TestHostilePayloads(unittest.TestCase):
    """A proxy error page or another server version must not crash a turn."""

    def setUp(self) -> None:
        self.client = LlamaClient("http://127.0.0.1:9")

    def test_choices_that_are_not_a_list_raise_llm_error(self) -> None:
        with self.assertRaises(LLMError) as ctx:
            self.client._parse_full({"choices": {"message": {"content": "x"}}})
        self.assertIn("choices", str(ctx.exception).lower())

    def test_choice_that_is_not_an_object_raises_llm_error(self) -> None:
        with self.assertRaises(LLMError):
            self.client._parse_full({"choices": ["nope"]})

    def test_message_that_is_not_an_object_raises_llm_error(self) -> None:
        with self.assertRaises(LLMError):
            self.client._parse_full({"choices": [{"message": "nope"}]})

    def test_missing_pieces_are_simply_empty(self) -> None:
        self.assertEqual(self.client._parse_full({}).content, "")
        self.assertEqual(self.client._parse_full({"choices": []}).tool_calls, [])

    def test_none_and_nan_timings_become_zero(self) -> None:
        for value in (None, float("nan"), "fast", float("inf")):
            completion = self.client._parse_full(
                {"choices": [{"message": {"content": "x"}}], "timings": {"predicted_per_second": value}}
            )
            self.assertEqual(completion.usage.tok_per_second, 0.0)

    def test_usage_that_is_not_an_object_is_ignored(self) -> None:
        completion = self.client._parse_full({"choices": [{"message": {"content": "x"}}], "usage": []})
        self.assertEqual(completion.usage.completion_tokens, 0)

    def test_object_arguments_become_json_text(self) -> None:
        payload = {
            "choices": [
                {"message": {"tool_calls": [{"function": {"name": "shell", "arguments": {"cmd": "ls"}}}]}}
            ]
        }
        call = self.client._parse_full(payload).tool_calls[0]
        self.assertEqual(call.arguments, '{"cmd": "ls"}')
        self.assertEqual(call.parsed(), {"cmd": "ls"})

    def test_non_string_arguments_raise_llm_error_from_parsed(self) -> None:
        with self.assertRaises(LLMError):
            ToolCall(id="1", name="shell", arguments={"cmd": "ls"}).parsed()

    def test_stream_ignores_junk_events_but_keeps_the_text(self) -> None:
        chunks = [
            b'data: {"choices": {"not": "a list"}}\n',
            b"data: not json\n",
            b'data: {"choices": ["nope"]}\n',
            b'data: {"choices": [{"delta": {"content": "hi"}}]}\n',
            b"data: [DONE]\n",
        ]
        self.assertEqual(self.client._parse_stream(chunks, None, None).content, "hi")


class TestStreamGuards(unittest.TestCase):
    """A stream that stops early must not look like a finished answer."""

    def setUp(self) -> None:
        self.client = LlamaClient("http://127.0.0.1:9")

    def parse(self, lines, timeout: float = 300.0):
        self.client.timeout = timeout
        return self.client._parse_stream(lines, None, None)

    def test_a_stream_without_done_raises_until_finish_reason(self) -> None:
        # The connection closed mid-answer: a partial answer that looks complete
        # is worse than an error panel.
        lines = [b'data: {"choices":[{"delta":{"content":"half"}}]}\n']
        with self.assertRaises(LLMError) as caught:
            self.parse(lines)
        self.assertIn("[DONE]", str(caught.exception))

    def test_a_finish_reason_without_done_is_accepted(self) -> None:
        lines = [b'data: {"choices":[{"delta":{"content":"all"},"finish_reason":"stop"}]}\n']
        self.assertEqual(self.parse(lines).content, "all")

    def test_a_stalled_stream_is_cut_off(self) -> None:
        import time

        def slow():
            yield b'data: {"choices":[{"delta":{"content":"a"}}]}\n'
            time.sleep(0.6)
            yield b'data: {"choices":[{"delta":{"content":"b"}}]}\n'

        with self.assertRaises(LLMError):
            self.parse(slow(), timeout=0.3)

    def test_a_steady_stream_is_not_cut_off(self) -> None:
        """The deadline is idle time, not a cap on the whole answer.

        1024 tokens at 5 tok/s plus prefill is past 300 s on a CPU box; the old
        total cap killed a healthy answer and threw the partial text away.
        """
        import time

        def steady():
            for index in range(4):
                time.sleep(0.15)
                yield f'data: {{"choices":[{{"delta":{{"content":"{index}"}}}}]}}\n'.encode()
            yield b"data: [DONE]\n"

        result = self.parse(steady(), timeout=0.5)  # 0.6 s total, 0.15 s per chunk
        self.assertEqual(result.content, "0123")


class TestProxyBypass(unittest.TestCase):
    def test_the_opener_ignores_a_system_proxy(self) -> None:
        # The backend is local: a proxy in the environment would break it (and
        # send prompts somewhere else).
        import inspect

        from hauhau.llm import LlamaClient

        source = inspect.getsource(LlamaClient)
        self.assertIn("ProxyHandler({})", source)


class _HungHealth(threading.Thread):
    """Accept connections and never send a byte back."""

    def __init__(self) -> None:
        super().__init__(daemon=True)
        self._srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(4)
        self._srv.settimeout(0.2)
        self.port = self._srv.getsockname()[1]
        self._halt = threading.Event()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def close(self) -> None:
        self._halt.set()
        with contextlib.suppress(OSError):
            self._srv.close()
        self.join(timeout=2)

    def run(self) -> None:
        while not self._halt.is_set():
            try:
                conn, _ = self._srv.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            try:
                conn.settimeout(0.2)
                while not self._halt.is_set():
                    try:
                        data = conn.recv(4096)
                    except TimeoutError:
                        continue
                    except OSError:
                        break
                    if not data:
                        break
            finally:
                with contextlib.suppress(OSError):
                    conn.close()


class TestHealthPoll(unittest.TestCase):
    """/health is a startup probe. It must not borrow the 300s chat timeout."""

    def test_health_uses_a_five_second_timeout(self) -> None:
        client = LlamaClient("http://127.0.0.1:9", timeout=300)
        with mock.patch.object(LlamaClient._OPENER, "open", side_effect=TimeoutError("slow")) as opened:
            self.assertFalse(client.health())
        self.assertEqual(opened.call_args.kwargs["timeout"], 5)
        self.assertEqual(client.timeout, 300)
        self.assertTrue(client._health_timed_out)

    def test_an_explicit_health_timeout_is_what_the_socket_gets(self) -> None:
        hung = _HungHealth()
        hung.start()
        self.addCleanup(hung.close)
        client = LlamaClient(hung.url, timeout=300)
        started = time.monotonic()
        self.assertFalse(client.health(timeout=0.4))
        elapsed = time.monotonic() - started
        self.assertGreater(elapsed, 0.3)
        self.assertLess(elapsed, 2.0)
        self.assertTrue(client._health_timed_out)
        self.assertEqual(client.timeout, 300)

    def test_a_hung_socket_is_not_polled_for_the_chat_timeout(self) -> None:
        # The bug: health() called urlopen with self.timeout (300s), so one
        # stuck /health blew past the 120s startup deadline.
        hung = _HungHealth()
        hung.start()
        self.addCleanup(hung.close)
        client = LlamaClient(hung.url, timeout=300)
        started = time.monotonic()
        self.assertFalse(client.health())
        elapsed = time.monotonic() - started
        self.assertGreater(elapsed, 4.0)
        self.assertLess(elapsed, 12.0)
        self.assertEqual(client.timeout, 300)
        self.assertTrue(client._health_timed_out)

    def test_a_refused_port_is_not_a_timed_out_poll(self) -> None:
        client = LlamaClient("http://127.0.0.1:9", timeout=300)
        started = time.monotonic()
        self.assertFalse(client.health())
        # Port 9 is refused at once on Linux. Windows can spend a couple of
        # seconds on the same refusal. A real /health timeout is 5s and sets
        # the flag, so this bound stays under that.
        self.assertLess(time.monotonic() - started, 4.5)
        self.assertFalse(client._health_timed_out)

    def test_chat_still_uses_the_client_timeout(self) -> None:
        client = LlamaClient("http://127.0.0.1:9", timeout=300)
        with (
            mock.patch.object(LlamaClient._OPENER, "open", side_effect=TimeoutError("slow")) as opened,
            self.assertRaises(LLMError) as caught,
        ):
            client.chat([{"role": "user", "content": "hej"}])
        self.assertEqual(opened.call_args.kwargs["timeout"], 300)
        self.assertIn("300", str(caught.exception))

