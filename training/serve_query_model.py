"""Serve our fine-tuned query model over an OpenAI-compatible HTTP API (US-10-T-3, #152).

The backend's ``"model": "ours"`` (``backend/app/ask/our_model.py``) sends the
query step here instead of to the Claude API. This loads the base model plus the
LoRA adapter from #151 and answers ``POST /v1/chat/completions`` with greedy
decoding, exactly as the validation predictions were made. ``GET /v1/models``
says which model is loaded. One request is generated at a time.

    pip install -r training/requirements-serve.txt
    python training/serve_query_model.py                     # adapter from Hugging Face (HF_TOKEN from .env)
    python training/serve_query_model.py --adapter PATH      # or a local run folder

It uses the Apple GPU (MPS), CUDA or the CPU, whichever is available. Listen on
``--host 0.0.0.0`` if a backend in Docker can't reach it on 127.0.0.1. The first
start downloads about 3 GB (the base model); later starts read the local cache.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from collections.abc import Callable, Sequence
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

DEFAULT_RUN = "query-lora-qwen25-coder-1p5b-v1"
DEFAULT_HF_REPO = "logwhisperer-models/logwhisperer"
DEFAULT_PORT = 8001
DEFAULT_MAX_NEW_TOKENS = 512

# messages -> (reply text, prompt tokens, completion tokens)
Generate = Callable[[list[dict[str, str]], int], tuple[str, int, int]]


class BadRequest(ValueError):
    """The request body isn't a chat-completions request we can answer."""


def read_messages(body: dict[str, Any]) -> list[dict[str, str]]:
    """The request's chat messages, checked: a non-empty list of role/content strings."""
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise BadRequest("messages must be a non-empty list")
    checked = []
    for message in messages:
        if not (
            isinstance(message, dict)
            and message.get("role") in {"system", "user", "assistant"}
            and isinstance(message.get("content"), str)
        ):
            raise BadRequest("each message needs a role and string content")
        checked.append({"role": message["role"], "content": message["content"]})
    return checked


def max_new_tokens(body: dict[str, Any], limit: int) -> int:
    """``max_tokens`` from the request, capped at the server's limit."""
    requested = body.get("max_tokens", limit)
    if isinstance(requested, bool) or not isinstance(requested, int) or requested < 1:
        raise BadRequest("max_tokens must be a positive integer")
    return min(requested, limit)


def completion(text: str, prompt_tokens: int, completion_tokens: int, model: str) -> dict[str, Any]:
    """An OpenAI chat-completions response body."""
    return {
        "id": f"chatcmpl-{int(time.time() * 1000)}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": text},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def make_server(
    generate: Generate, model: str, host: str, port: int, limit: int = DEFAULT_MAX_NEW_TOKENS
) -> ThreadingHTTPServer:
    """An HTTP server that answers with ``generate``, one request at a time."""
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, body: dict[str, Any]) -> None:
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802 - http.server's method name
            if self.path.rstrip("/") == "/v1/models":
                self._send(200, {"object": "list", "data": [{"id": model, "object": "model"}]})
            else:
                self._send(404, {"error": {"message": "not found"}})

        def do_POST(self) -> None:  # noqa: N802 - http.server's method name
            if self.path.rstrip("/") != "/v1/chat/completions":
                self._send(404, {"error": {"message": "not found"}})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise BadRequest("the body must be a JSON object")
                messages = read_messages(body)
                tokens = max_new_tokens(body, limit)
            except (BadRequest, ValueError) as error:
                self._send(400, {"error": {"message": str(error)}})
                return
            try:
                with lock:
                    text, prompt_tokens, completion_tokens = generate(messages, tokens)
            except Exception as error:  # noqa: BLE001 - report, don't kill the server
                self._send(500, {"error": {"message": f"{type(error).__name__}: {error}"}})
                return
            self._send(200, completion(text, prompt_tokens, completion_tokens, model))

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            sys.stderr.write(f"[serve_query_model] {format % args}\n")

    return ThreadingHTTPServer((host, port), Handler)


def load_env_file(path: Path, names: Sequence[str] = ("HF_TOKEN", "HF_REPO")) -> None:
    """Read ``names`` from a .env file into the environment, unless already set."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        name, sep, value = line.partition("=")
        name = name.strip()
        if sep and name in names and not os.environ.get(name):
            value = value.strip().strip('"').strip("'")
            if value:
                os.environ[name] = value


def adapter_folder(adapter: str | None, run: str, repo: str) -> Path:
    """A local folder with the LoRA adapter: ``--adapter`` or the run from Hugging Face."""
    if adapter:
        return Path(adapter)
    from huggingface_hub import snapshot_download

    root = snapshot_download(
        repo, allow_patterns=[f"{run}/*"], token=os.environ.get("HF_TOKEN") or None
    )
    return Path(root) / run


def base_model_of(folder: Path) -> str:
    """The base model the adapter was trained on, from its adapter_config.json."""
    config = json.loads((folder / "adapter_config.json").read_text())
    return str(config["base_model_name_or_path"])


def load_generator(folder: Path, base: str | None = None) -> tuple[Generate, str]:  # pragma: no cover
    """Load the base model plus adapter and return a greedy generator and the device name."""
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if torch.backends.mps.is_available():
        device, dtype = "mps", torch.float16
    elif torch.cuda.is_available():
        device, dtype = "cuda", torch.float16
    else:
        device, dtype = "cpu", torch.float32
    base = base or base_model_of(folder)
    tokenizer = AutoTokenizer.from_pretrained(base)
    model = AutoModelForCausalLM.from_pretrained(base, dtype=dtype)
    model = PeftModel.from_pretrained(model, str(folder)).merge_and_unload()
    model.to(device).eval()

    def generate(messages: list[dict[str, str]], new_tokens: int) -> tuple[str, int, int]:
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, return_tensors="pt", add_special_tokens=False).to(device)
        with torch.no_grad():
            output = model.generate(
                **inputs,
                max_new_tokens=new_tokens,
                do_sample=False,
                use_cache=True,
                pad_token_id=tokenizer.pad_token_id or tokenizer.eos_token_id,
            )
        new = output[0, inputs["input_ids"].shape[1] :]
        text = tokenizer.decode(new, skip_special_tokens=True)
        return text, int(inputs["input_ids"].shape[1]), int(new.shape[0])

    return generate, device


def main(argv: Sequence[str] | None = None) -> int:  # pragma: no cover - needs the model
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--run", default=DEFAULT_RUN, help="run folder in the Hugging Face repo")
    parser.add_argument("--adapter", help="local adapter folder instead of downloading the run")
    parser.add_argument("--repo", default=None, help="Hugging Face repo (default: HF_REPO or the team's)")
    parser.add_argument("--base", help="base model (default: the adapter's own)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--max-new-tokens", type=int, default=DEFAULT_MAX_NEW_TOKENS)
    args = parser.parse_args(argv)

    load_env_file(Path(__file__).resolve().parents[1] / ".env")
    repo = args.repo or os.environ.get("HF_REPO") or DEFAULT_HF_REPO
    folder = adapter_folder(args.adapter, args.run, repo)
    print(f"Loading {args.run} from {folder} ...", file=sys.stderr)
    generate, device = load_generator(folder, args.base)
    server = make_server(generate, args.run, args.host, args.port, args.max_new_tokens)
    print(
        f"Serving {args.run} on http://{args.host}:{args.port}/v1 ({device}). Ctrl+C stops it.",
        file=sys.stderr,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
