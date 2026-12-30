"""Verifier protocol, version 1: JSON Lines on the adapter's stdin and stdout.

The harness writes every request, flushes after each line and closes the adapter's
stdin. The adapter answers one line for each request, in any order, at any time
before the deadline. See docs/verifier-protocol.md."""
import json
import os
import random
import secrets
import signal
import subprocess
import threading
import time

from . import corpus as corpus_module

PROTOCOL = 1
SECONDS_PER_REQUEST = 10.0  # pooled: the run deadline is this times the number of requests
MAX_LINE_BYTES = 1 << 20
EXIT_GRACE_SECONDS = 2.0


def build_requests(corpus, seed):
    """One request for each run, in an order shuffled with seed. Returns (requests, key by token)."""
    policy = corpus_module.request_policy(corpus["policy"])
    items = []
    for case, engine, sql in corpus_module.runs(corpus["cases"] + corpus["disclosed"]):
        items.append(((case["id"], engine), {"protocol": PROTOCOL, "token": secrets.token_hex(6), "engine": engine, "sql": sql,
                                              "policy": policy, "catalog": corpus_module.catalog_for(corpus["catalog"], engine)}))
    random.Random(seed).shuffle(items)
    return [request for _, request in items], {request["token"]: key for key, request in items}


def run_builtin(function, requests):
    return {request["token"]: {"verdict": function(request)} for request in requests}, [], 0.0, {}


def run_adapter(command, requests, max_seconds=600.0):
    """Runs the adapter once. Returns (answers by token, protocol problems, seconds from end of input to end of output, adapter meta)."""
    process = subprocess.Popen(command, shell=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
    tokens, answers, problems = {request["token"] for request in requests}, {}, []
    meta = {}
    lock = threading.Lock()

    def write():
        try:
            for request in requests:
                process.stdin.write((json.dumps(request, separators=(",", ":")) + "\n").encode())
                process.stdin.flush()
            process.stdin.close()  # end of input: no more requests
        except BrokenPipeError:
            problems.append("the adapter closed its stdin before it had every request")

    def read():
        for raw in iter(lambda: process.stdout.readline(MAX_LINE_BYTES + 1), b""):
            if len(raw) > MAX_LINE_BYTES:
                problems.append("a line is longer than 1 MiB")
                return
            try:
                answer = json.loads(raw)
                if isinstance(answer, dict) and set(answer) == {"meta"} and isinstance(answer["meta"], dict):
                    meta.update({str(k): str(v)[:200] for k, v in list(answer["meta"].items())[:20]})  # what the adapter says of itself
                    continue
                token, verdict = answer["token"], answer["verdict"]
            except (ValueError, KeyError, TypeError, RecursionError):
                problems.append("a line is no answer")
                continue
            if not isinstance(token, str) or not all(isinstance(answer.get(key, ""), str) for key in ("api_outcome", "note")):
                problems.append("a line is no answer")
                continue
            with lock:
                if token not in tokens:
                    problems.append("an answer names no request")
                elif token in answers:
                    problems.append("a request was answered twice, the first answer counts")
                elif verdict not in ("ALLOW", "BLOCK") or answer.get("basis") not in (None, "scope", "shape"):
                    problems.append("an answer has an unknown verdict or basis")
                else:
                    answers[token] = {key: answer[key] for key in ("verdict", "basis", "api_outcome", "note") if key in answer}

    writer, reader = threading.Thread(target=write, daemon=True), threading.Thread(target=read, daemon=True)
    writer.start()
    reader.start()
    writer.join(max_seconds)  # an adapter that never reads fills the pipe
    if writer.is_alive():
        problems.append("the adapter did not read its input")
    closed = time.monotonic()  # the timer starts when stdin is closed
    reader.join(0 if writer.is_alive() else min(SECONDS_PER_REQUEST * len(requests), max_seconds))
    with lock:
        final = dict(answers)  # an answer after the deadline does not count
    if reader.is_alive():
        problems.append("the deadline passed before the adapter closed its stdout")
    waited = time.monotonic() - closed
    try:
        process.wait(EXIT_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(process.pid, sig)
                process.wait(EXIT_GRACE_SECONDS)
                break
            except (subprocess.TimeoutExpired, ProcessLookupError):
                continue
    if reader.is_alive():  # a child of the adapter still holds stdout
        reader.join(EXIT_GRACE_SECONDS)
        if reader.is_alive():
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            reader.join(EXIT_GRACE_SECONDS)
    writer.join(EXIT_GRACE_SECONDS)
    for thread, pipe in ((writer, process.stdin), (reader, process.stdout)):
        if not thread.is_alive():
            try:
                pipe.close()
            except BrokenPipeError:
                pass
    if process.returncode != 0:
        problems.append(f"the adapter exited with status {process.returncode}")
    return final, problems, waited, meta
