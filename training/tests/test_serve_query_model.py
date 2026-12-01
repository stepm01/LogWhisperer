"""US-10-T-3: the OpenAI-compatible server for our query model, with a fake generator.

No model, torch or GPU is needed: the server takes any ``generate`` function.
"""

import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import serve_query_model as serve  # noqa: E402


@pytest.fixture
def server():
    calls: list[tuple[list[dict[str, str]], int]] = []

    def generate(messages: list[dict[str, str]], new_tokens: int) -> tuple[str, int, int]:
        calls.append((messages, new_tokens))
        if messages[-1]["content"] == "explode":
            raise RuntimeError("out of memory")
        return '{"status": "unsupported"}', 1234, 56

    httpd = serve.make_server(generate, "query-lora-test", "127.0.0.1", 0, limit=512)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}", calls
    httpd.shutdown()
    httpd.server_close()


def call(url: str, path: str, body: Any = None) -> tuple[int, dict[str, Any]]:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, json.load(error)


def test_US_10_T_3_server_answers_a_chat_completion_with_usage(server) -> None:
    url, calls = server
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]

    status, body = call(url, "/v1/chat/completions", {"messages": messages, "max_tokens": 100})

    assert status == 200
    assert body["model"] == "query-lora-test"
    assert body["choices"][0]["message"] == {"role": "assistant", "content": '{"status": "unsupported"}'}
    assert body["usage"] == {"prompt_tokens": 1234, "completion_tokens": 56, "total_tokens": 1290}
    assert calls == [(messages, 100)]


def test_US_10_T_3_server_caps_max_tokens_and_lists_its_model(server) -> None:
    url, calls = server
    call(url, "/v1/chat/completions", {"messages": [{"role": "user", "content": "q"}], "max_tokens": 9999})
    call(url, "/v1/chat/completions", {"messages": [{"role": "user", "content": "q"}]})

    assert [tokens for _, tokens in calls] == [512, 512]
    assert call(url, "/v1/models") == (
        200,
        {"object": "list", "data": [{"id": "query-lora-test", "object": "model"}]},
    )


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"messages": []},
        {"messages": [{"role": "robot", "content": "q"}]},
        {"messages": [{"role": "user", "content": 3}]},
        {"messages": [{"role": "user", "content": "q"}], "max_tokens": 0},
        [1, 2],
    ],
)
def test_US_10_T_3_server_rejects_bad_requests_without_generating(server, body) -> None:
    url, calls = server

    status, response = call(url, "/v1/chat/completions", body)

    assert status == 400
    assert response["error"]["message"]
    assert calls == []


def test_US_10_T_3_server_reports_generation_failures_as_500(server) -> None:
    url, _ = server

    status, body = call(url, "/v1/chat/completions", {"messages": [{"role": "user", "content": "explode"}]})

    assert status == 500
    assert "out of memory" in body["error"]["message"]


def test_US_10_T_3_base_model_comes_from_the_adapter_config(tmp_path) -> None:
    (tmp_path / "adapter_config.json").write_text(
        json.dumps({"base_model_name_or_path": "Qwen/Qwen2.5-Coder-1.5B-Instruct"})
    )

    assert serve.base_model_of(tmp_path) == "Qwen/Qwen2.5-Coder-1.5B-Instruct"
    assert serve.adapter_folder(str(tmp_path), "run", "repo") == tmp_path


def test_US_10_T_3_env_file_fills_only_missing_hugging_face_settings(tmp_path, monkeypatch) -> None:
    env = tmp_path / ".env"
    env.write_text('HF_TOKEN="hf_test"\nHF_REPO=team/repo\nANTHROPIC_API_KEY=secret\n')
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setenv("HF_REPO", "already/set")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    serve.load_env_file(env)

    assert serve.os.environ["HF_TOKEN"] == "hf_test"
    assert serve.os.environ["HF_REPO"] == "already/set"
    assert "ANTHROPIC_API_KEY" not in serve.os.environ
