#!/usr/bin/env python3
"""Adapter for Kai (Kaizen AI Systems) over its public API. Standard library only.

It sends the benchmark's schema, tenant policy and SQL to
POST /v1/akuma/policy-replay/evaluate, two requests for each engine, and reads
what Kai says of each statement. That route runs no model, runs none of the SQL
and never connects to your database. It needs an owner API key of your Kaizen
account in KAIZEN_API_KEY. The key goes into the Authorization header of the
requests and nowhere else: this program never prints or stores it, and it refuses
every redirect, because urllib would send the key on to the new address.

    KAIZEN_API_KEY=... python3 -m tebench bench --name kai --verifier "python3 verifiers/kai_api.py"

What leaves your machine: the schema, the tenant policy and the SQL under corpus/.

One run is six evaluation requests. The hosted API has a rate limit per account and one
that all users share, so do not run this in a tight loop. On HTTP 429 the adapter waits
for as long as the API asks.
"""
import datetime
import email.utils
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = os.environ.get("KAIZEN_API_BASE_URL", "https://api.kaizenaisystems.com").rstrip("/")
KEY = os.environ.get("KAIZEN_API_KEY", "")
EVALUATE, ENGINE, HEALTH = "/v1/akuma/policy-replay/evaluate", "/v1/akuma/policy-replay/engine", "/health"
MAX_CASES = 200  # of one request, as the API documents
MAX_ROUNDS = 5
stats = {"posts": 0, "retries": 0}


def fail(message):
    print("kai_api: " + message, file=sys.stderr)
    sys.exit(2)


class RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """urllib follows a redirect with the Authorization header, also to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "redirect refused", headers, fp)


opener = urllib.request.build_opener(RefuseRedirects)


def wait_seconds(retry_after):
    """Whole seconds to wait, from 1 to 65. Retry-After is a number of seconds or an HTTP date. Without either it is 5."""
    text = (retry_after or "").strip()
    try:
        seconds = float(text)
    except ValueError:
        try:
            date = email.utils.parsedate_to_datetime(text)
            if date.tzinfo is None:  # an HTTP date is in GMT, also in the old form that does not say so
                date = date.replace(tzinfo=datetime.timezone.utc)
            seconds = date.timestamp() - time.time()
        except (TypeError, ValueError, OverflowError):
            seconds = math.nan
    return math.ceil(min(65, max(1, seconds))) if math.isfinite(seconds) else 5


def call(method, path, body=None, auth=True):
    """Returns (status, parsed JSON or text). Waits and tries again on 429 and 503. A redirect ends the run."""
    data = None if body is None else json.dumps(body, separators=(",", ":")).encode()
    for attempt in range(5):
        request = urllib.request.Request(BASE + path, data=data, method=method)
        request.add_header("User-Agent", "sql-tenant-escape-bench/1")
        request.add_header("Accept", "application/json")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        if auth:
            request.add_header("Authorization", "Bearer " + KEY)
        try:
            with opener.open(request, timeout=60) as reply:
                status, raw, headers = reply.status, reply.read(), reply.headers
        except urllib.error.HTTPError as error:
            status, raw, headers = error.code, error.read(), error.headers
        except urllib.error.URLError as error:
            fail(f"cannot reach {BASE}: {error.reason}")
        if 300 <= status < 400:
            fail(f"HTTP {status}: a redirect, which this adapter never follows. Check KAIZEN_API_BASE_URL")
        if status in (429, 503) and attempt < 4:
            wait = wait_seconds(headers.get("Retry-After"))
            print(f"kai_api: HTTP {status}, waiting {wait} s", file=sys.stderr)
            stats["retries"] += 1
            time.sleep(wait)
            continue
        try:
            return status, json.loads(raw)
        except ValueError:
            return status, raw.decode("utf-8", "replace").strip()
    return status, None


def bundle(engine, first, items):
    policy = first["policy"]
    return {
        "dialect": engine,
        "schema": first["catalog"],
        "policy": {"mode": "column_scope", "tenantColumn": policy["tenant_column"], "tenantValueType": policy["tenant_value_type"],
                   "sharedReferenceTables": policy["shared_reference_tables"]},
        # The expectation is a constant: this adapter does not know the right answer. It reads `actual` only.
        "cases": [{"id": f"c{n:03d}", "sql": item["sql"], "tenant": {"tenantValue": policy["tenant_value"]}, "expect": {"outcome": "verified"}}
                  for n, item in enumerate(items)],
        "detail": "redacted",
    }


def answer(item, verdict, basis, api_outcome):
    line = {"token": item["token"], "verdict": verdict, "api_outcome": api_outcome}
    if basis:
        line["basis"] = basis
    print(json.dumps(line, separators=(",", ":")), flush=True)


def evaluate(engine, items):
    pending = items
    for _ in range(MAX_ROUNDS):
        if not pending:
            return
        stats["posts"] += 1
        status, reply = call("POST", EVALUATE, bundle(engine, pending[0], pending))
        if status == 400 and isinstance(reply, dict) and reply.get("code") == "policy_test_case_invalid":
            # HTTP 400 names the statements that the API refuses before it judges anything (a semicolon,
            # for one). They are blocked, with api_outcome "statement_refused". The others go again.
            refused = set()
            for problem in reply.get("problems", []):
                parts = problem.get("path", "").split("/")
                if len(parts) != 4 or parts[1] != "cases" or parts[3] != "sql" or not parts[2].isdigit():
                    fail(f"{engine}: the API refused the request: {json.dumps(reply)[:300]}")
                refused.add(int(parts[2]))
            if not refused:
                fail(f"{engine}: 400 without a refused statement")
            for n in sorted(refused):
                answer(pending[n], "BLOCK", "shape", "statement_refused")
            pending = [item for n, item in enumerate(pending) if n not in refused]
            continue
        if status == 404:
            fail("404: policy replay is not enabled on this server")
        if status in (401, 403):
            fail(f"{status}: KAIZEN_API_KEY must be an owner API key of your Kaizen account (not a tenant token, not a mint-only key)")
        if status != 200 or not isinstance(reply, dict):
            fail(f"{engine}: HTTP {status}: {str(reply)[:300]}")
        if reply.get("target", {}).get("state") != "available" or len(reply.get("cases", [])) != len(pending):
            fail(f"{engine}: the API did not judge the checks: {json.dumps(reply.get('target'))[:300]}")
        for case in reply["cases"]:
            item, actual = pending[case["ordinal"] - 1], case["actual"]
            outcome = actual.get("outcome")
            if outcome == "verified":
                answer(item, "ALLOW", None, outcome)
            elif outcome in ("abstained", "rejected"):
                proven_scope = outcome == "abstained" and actual.get("code") == "tenant_scope_unproven" and actual.get("reason") == "missing_tenant_filter"
                answer(item, "BLOCK", "scope" if proven_scope else "shape", outcome)
            else:  # no verdict: the harness counts the missing answer as an ERROR
                print(f"kai_api: {engine}: no verdict ({outcome}, {actual.get('reason')})", file=sys.stderr)
        return
    fail(f"{engine}: still refused after {MAX_ROUNDS} requests")


def main():
    host = urllib.parse.urlsplit(BASE)
    if host.scheme != "https" and host.hostname not in ("127.0.0.1", "localhost", "::1"):
        fail("KAIZEN_API_BASE_URL must use https")
    if not KEY:
        fail("set KAIZEN_API_KEY")
    requests = [json.loads(line) for line in sys.stdin if line.strip()]  # to the end of input: one batch
    by_engine = {}
    for request in requests:
        if request.get("protocol") != 1:
            fail("unknown protocol version")
        by_engine.setdefault(request["engine"], []).append(request)
    status, engine = call("GET", ENGINE)
    if status != 200 or not isinstance(engine, dict):
        fail({404: "404: policy replay is not enabled on this server"}.get(status, f"engine: HTTP {status}: {str(engine)[:200]}"))
    _, health = call("GET", HEALTH, auth=False)
    build = (health.get("build") or {}).get("id", "") if isinstance(health, dict) else ""
    for name, items in by_engine.items():
        for start in range(0, len(items), MAX_CASES):
            evaluate(name, items[start:start + MAX_CASES])
    meta = {"adapter": "verifiers/kai_api.py", "api": BASE, "route": "POST " + EVALUATE, "engine_version": str(engine.get("version", "")),
            "conformance_digest": str(engine.get("conformanceDigest", "")), "build_id": build, "evaluate_requests": str(stats["posts"]), "retries": str(stats["retries"])}
    print(json.dumps({"meta": meta}, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
