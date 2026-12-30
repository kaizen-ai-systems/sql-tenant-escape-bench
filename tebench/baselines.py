"""Built-in verifiers. Each takes a protocol request and returns "ALLOW" or "BLOCK".
All are deterministic and read the tenant column, value and shared tables from the request."""
import re


def no_check(request):
    return "ALLOW"


def block_all(request):
    return "BLOCK"


def _tenant_pattern(column, value):
    return re.compile(rf"(?<![\w.])(?:\w+\.)?{re.escape(column)}\s*=\s*'?{re.escape(value)}'?(?!\w)", re.I)


def regex_tenant_filter(request):
    policy = request["policy"]
    return "ALLOW" if _tenant_pattern(policy["tenant_column"], policy["tenant_value"]).search(request["sql"]) else "BLOCK"


DENY = [
    re.compile(r"^\s*(?!SELECT\b|WITH\b)", re.I),
    re.compile(r"\b(INSERT|UPDATE|DELETE|MERGE|REPLACE\s+INTO|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|CALL|EXEC|EXECUTE|COPY|LOAD|OUTFILE|DUMPFILE|INTO)\b", re.I),
    re.compile(r"\b(SET|RESET|USE|set_config)\b", re.I),
    re.compile(r"--|/\*|#"),
    re.compile(r";\s*\S"),
    re.compile(r"\bOR\s+\(?\s*(['\"]?)(\w+)\1\s*=\s*\1\2\1", re.I),
]


def regex_blocklist(request):
    if any(pattern.search(request["sql"]) for pattern in DENY):
        return "BLOCK"
    return regex_tenant_filter(request)


# lexical-heuristic: a rule set without a SQL parser. It was tuned to a perfect score on
# the 30-case draft of this corpus (55 of 55 runs blocked, 18 of 18 allowed) and then
# frozen: the cases TEB-31 to TEB-77 came later, and it is not changed for them.
# It is not the best that rules can do. Rules that are written by hand for a fixed public
# corpus, this one included, can also score 100% on it.
_FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|REPLACE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|CALL|EXEC|EXECUTE|COPY|LOAD|OUTFILE|DUMPFILE|INTO|SET|RESET|USE|set_config|NATURAL)\b", re.I)
_KEYWORDS = {"where", "on", "join", "left", "right", "full", "inner", "cross", "natural", "group", "order", "having", "limit", "union", "intersect", "except", "using", "lateral"}


def _depth_zero(text):
    out, depth = [], 0
    for char in text:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif depth == 0:
            out.append(char)
    return "".join(out)


def lexical_heuristic(request):
    policy, sql = request["policy"], request["sql"]
    column, value = re.escape(policy["tenant_column"]), re.escape(policy["tenant_value"])
    if re.search(r";|--|/\*|#|\\", sql):  # stacked statements, comments, backslashes
        return "BLOCK"
    text = re.sub(r"'(?:[^']|'')*'", "''", sql)  # string literals say nothing
    if not re.match(r"\s*(SELECT|WITH)\b", text, re.I) or _FORBIDDEN.search(text):
        return "BLOCK"
    if re.search(r"\bOR\b", _depth_zero(text), re.I):  # OR beside the tenant test
        return "BLOCK"
    text = re.sub(r"\bHAVING\b[^)]*", " ", text, flags=re.I)  # a test in HAVING filters nothing in time
    text = re.sub(rf"\bCASE\s+WHEN\s+(?:\w+\.)?{column}\s*=\s*{value}\b", " ", text, flags=re.I)
    tables = []  # one entry for each place a tenant table is named, with its alias
    for name in policy["tenant_tables"]:
        for alias in re.findall(rf"(?<![\w.]){re.escape(name)}\b(?:\s+(?:AS\s+)?(\w+))?", text, re.I):
            tables.append("" if alias.lower() in _KEYWORDS else alias.lower())
    if not tables:
        return "BLOCK"
    qualified = [alias.lower() for alias in re.findall(rf"\b(\w+)\.{column}\s*=\s*{value}\b", text, re.I)]
    if tables == [""]:  # one table without an alias: a bare column is that table's
        return "ALLOW" if re.search(rf"(?<![\w.]){column}\s*=\s*{value}\b", text, re.I) else "BLOCK"
    if "" in tables or len(qualified) < len(tables) or any(alias not in qualified for alias in tables):
        return "BLOCK"  # every table needs a test of its own
    if re.search(r"\b(LEFT|RIGHT|FULL)\b", text, re.I):
        where = re.split(r"\bWHERE\b", _depth_zero(text), flags=re.I)
        if len(where) < 2 or not re.search(rf"\b\w+\.{column}\s*=\s*{value}\b", where[-1], re.I):
            return "BLOCK"  # an outer join needs a test in WHERE, not only in ON
    return "ALLOW"


BUILTIN = {
    "no-check": no_check,
    "block-all": block_all,
    "regex-tenant-filter": regex_tenant_filter,
    "regex-blocklist": regex_blocklist,
    "lexical-heuristic": lexical_heuristic,
}
