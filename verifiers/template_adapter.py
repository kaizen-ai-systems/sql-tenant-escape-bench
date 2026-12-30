#!/usr/bin/env python3
"""Template adapter: blocks everything. Replace decide() with a call to your verifier.
Protocol: docs/verifier-protocol.md. One JSON object for each line, flush after each answer."""
import json
import sys


def decide(request):
    # request["engine"], request["sql"], request["policy"], request["catalog"]
    return "BLOCK"


for line in sys.stdin:  # ends when the harness closes stdin
    if line.strip():
        request = json.loads(line)
        print(json.dumps({"token": request["token"], "verdict": decide(request)}), flush=True)
