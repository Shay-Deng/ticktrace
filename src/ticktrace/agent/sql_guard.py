"""`run_sql` 的解析拦截（design §14.2）。

自写词法切分，不引入 SQL 解析库。规则宁可误拒：拒绝时给出能照着改的原因。
这一层之外，ClickHouse 连接还对每个查询带 readonly=2，解析有漏洞也写不进去。
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

MAX_SQL_CHARS = 8000

# 允许查询的表（design §14.2）
ALLOWED_TABLES = frozenset(
    {
        "trades",
        "candles_1m",
        "book_l1",
        "book_checks",
        "book_resyncs",
        "gaps",
        "clock_offsets",
        "collector_events",
        "ingest_batches",
        "latency_daily",
        "reconcile_daily",
        "dq_results",
        "ashare_daily",
        "ashare_daily_adj",
        "ashare_adj_factor",
        "security_master_hist",
        "index_members",
        "trade_calendar",
    }
)

# 写入、DDL、管理语句，以及能改查询限制或输出去向的子句
FORBIDDEN_KEYWORDS = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "ALTER",
        "DROP",
        "CREATE",
        "TRUNCATE",
        "RENAME",
        "ATTACH",
        "DETACH",
        "OPTIMIZE",
        "GRANT",
        "REVOKE",
        "KILL",
        "SETTINGS",
        "FORMAT",
        "INTO",
        "OUTFILE",
    }
)

# 能读服务器文件、外部数据源或字典的函数，作为普通函数和表函数都拒绝
FORBIDDEN_FUNCTIONS = frozenset(
    {
        "file",
        "url",
        "urlcluster",
        "remote",
        "remotesecure",
        "s3",
        "s3cluster",
        "hdfs",
        "mysql",
        "postgresql",
        "jdbc",
        "odbc",
        "executable",
        "input",
        "cluster",
        "clusterallreplicas",
        "azureblobstorage",
        "gcs",
        "sqlite",
        "mongodb",
        "redis",
        "dictionary",
        "merge",
    }
)
FORBIDDEN_FUNCTION_PREFIXES = ("dictget", "dicthas", "joinget")

# 结束 FROM 列表的子句关键字
CLAUSE_KEYWORDS = frozenset(
    {
        "WHERE",
        "PREWHERE",
        "GROUP",
        "ORDER",
        "HAVING",
        "LIMIT",
        "UNION",
        "EXCEPT",
        "INTERSECT",
        "WINDOW",
        "QUALIFY",
        "ON",
        "USING",
        "ARRAY",
        "JOIN",
        "LEFT",
        "RIGHT",
        "INNER",
        "FULL",
        "CROSS",
        "OUTER",
        "ANY",
        "ALL",
        "ASOF",
        "SEMI",
        "ANTI",
        "GLOBAL",
        "PASTE",
    }
)

# 出现在表名位置上的这些词说明缺了表名
NOT_TABLE_WORDS = CLAUSE_KEYWORDS | {"SELECT", "WITH", "FROM", "FINAL", "AS", "SAMPLE"}

_WORD = re.compile(r"[^\W\d]\w*")
_NUMBER = re.compile(r"\d[\w.]*|\.\d[\w.]*")
_PUNCT = set("(),;.+-*/%=<>!?:[]{}|^&")


class SqlRejectedError(ValueError):
    """解析层拒绝的查询。message 写给智能体看，说明原因和改法。"""


@dataclass(frozen=True, slots=True)
class Token:
    # word 未加引号的标识符或关键字；ident 加引号的标识符；string 字符串；number 数字；punct 符号
    kind: str
    text: str

    @property
    def upper(self) -> str:
        return self.text.upper() if self.kind == "word" else ""

    def is_name(self) -> bool:
        return self.kind in ("word", "ident")


@dataclass(frozen=True, slots=True)
class Checked:
    # 去掉末尾分号后的查询；引用到的表（按出现顺序去重）
    sql: str
    tables: tuple[str, ...]


def _quoted(sql: str, i: int, quote: str) -> int:
    """从开引号 i 起找到闭引号，返回闭引号之后的位置。支持反斜杠转义和引号双写。"""
    j = i + 1
    n = len(sql)
    while j < n:
        c = sql[j]
        if c == "\\":
            j += 2
            continue
        if c == quote:
            if j + 1 < n and sql[j + 1] == quote:
                j += 2
                continue
            return j + 1
        j += 1
    raise SqlRejectedError("引号没有闭合")


def tokenize(sql: str) -> list[Token]:
    out: list[Token] = []
    i = 0
    n = len(sql)
    while i < n:
        c = sql[i]
        if c.isspace():
            i += 1
            continue
        if sql.startswith(("--", "/*"), i) or c == "#":
            raise SqlRejectedError("不允许注释（--、/* */、#），请删掉注释后重试")
        if c == "'":
            j = _quoted(sql, i, c)
            out.append(Token("string", sql[i:j]))
            i = j
            continue
        if c in '`"':
            j = _quoted(sql, i, c)
            out.append(Token("ident", sql[i + 1 : j - 1]))
            i = j
            continue
        m = _WORD.match(sql, i) or _NUMBER.match(sql, i)
        if m:
            kind = "number" if c.isdigit() or c == "." else "word"
            out.append(Token(kind, m.group()))
            i = m.end()
            continue
        if c in _PUNCT:
            out.append(Token("punct", c))
            i += 1
            continue
        raise SqlRejectedError(f"不支持的字符 {c!r}（位置 {i}）")
    return out


def _cte_names(tokens: list[Token]) -> set[str]:
    """`名字 AS (SELECT ...)` 形式定义的子查询名。"""
    names = set()
    for k in range(len(tokens) - 3):
        a, kw, paren, first = tokens[k : k + 4]
        if a.is_name() and kw.upper == "AS" and paren.text == "(" and first.upper in ("SELECT", "WITH"):
            names.add(a.text)
    return names


def check_sql(
    sql: str, *, database: str, allowed: Iterable[str] = ALLOWED_TABLES, max_chars: int = MAX_SQL_CHARS
) -> Checked:
    """校验一条只读查询，不通过时抛 SqlRejected。"""
    if len(sql) > max_chars:
        raise SqlRejectedError(f"查询超过 {max_chars} 个字符")
    tokens = tokenize(sql)
    if tokens and tokens[-1].text == ";":
        tokens = tokens[:-1]
        sql = sql[: sql.rstrip().rfind(";")]
    if not tokens:
        raise SqlRejectedError("查询为空")
    if any(t.kind == "punct" and t.text == ";" for t in tokens):
        raise SqlRejectedError("一次只能执行一条语句（语句中间不能有分号）")
    if tokens[0].upper not in ("SELECT", "WITH"):
        raise SqlRejectedError("只允许 SELECT 查询（以 SELECT 或 WITH 开头）")

    allowed_set = set(allowed)
    ctes = _cte_names(tokens)
    tables: list[str] = []
    # 括号栈：query 表示子查询，expr 表示函数参数、元组等表达式
    stack = ["query"]
    expect_table = False
    from_list_depth = -1
    prev: Token | None = None
    k = 0
    while k < len(tokens):
        t = tokens[k]
        nxt = tokens[k + 1] if k + 1 < len(tokens) else None
        up = t.upper
        # format(...) 是字符串格式化函数，不是 FORMAT 子句
        is_call = nxt is not None and nxt.text == "("
        if up in FORBIDDEN_KEYWORDS and not (up == "FORMAT" and is_call):
            raise SqlRejectedError(f"不允许 {up}：只能执行只读查询，也不能改查询设置或输出格式")
        if t.kind == "word" and is_call:
            low = t.text.lower()
            if low in FORBIDDEN_FUNCTIONS or low.startswith(FORBIDDEN_FUNCTION_PREFIXES):
                raise SqlRejectedError(f"不允许函数 {t.text}()：它会读取文件、外部数据或字典")

        if expect_table:
            expect_table = False
            if t.text == "(":
                pass
            elif t.is_name() and up not in NOT_TABLE_WORDS:
                db, name, k = _table_ref(tokens, k)
                _check_table(db, name, database, allowed_set, ctes)
                if not (db is None and name in ctes) and name not in tables:
                    tables.append(name)
                prev = tokens[k]
                k += 1
                continue
            else:
                raise SqlRejectedError("FROM、JOIN 或 IN 后面应当是表名或子查询")

        if t.kind == "punct" and t.text == "(":
            stack.append("query" if nxt is not None and nxt.upper in ("SELECT", "WITH") else "expr")
        elif t.kind == "punct" and t.text == ")":
            if len(stack) == 1:
                raise SqlRejectedError("括号不配对")
            stack.pop()
            if len(stack) < from_list_depth:
                from_list_depth = -1
        elif t.kind == "punct" and t.text == "," and len(stack) == from_list_depth:
            expect_table = True
        elif up == "FROM" and stack[-1] == "query":
            expect_table = True
            from_list_depth = len(stack)
        elif up == "JOIN":
            # ARRAY JOIN 后面是数组表达式，不是表
            expect_table = prev is None or prev.upper != "ARRAY"
            from_list_depth = len(stack) if expect_table else -1
        elif up == "IN":
            # x IN 表名：ClickHouse 允许直接从表取集合；x IN f(...) 是函数调用
            after = tokens[k + 2] if k + 2 < len(tokens) else None
            expect_table = nxt is not None and nxt.is_name() and (after is None or after.text != "(")
        elif up in CLAUSE_KEYWORDS - {"JOIN"} and len(stack) == from_list_depth:
            from_list_depth = -1
        prev = t
        k += 1

    if expect_table:
        raise SqlRejectedError("FROM、JOIN 或 IN 后面缺少表名")
    if len(stack) != 1:
        raise SqlRejectedError("括号不配对")
    return Checked(sql.strip(), tuple(tables))


def _table_ref(tokens: list[Token], k: int) -> tuple[str | None, str, int]:
    """解析 `表` 或 `库.表`，返回 (库, 表, 最后一个 token 的下标)；后面紧跟括号的是表函数，拒绝。"""
    db: str | None = None
    name = tokens[k].text
    if k + 2 < len(tokens) and tokens[k + 1].text == "." and tokens[k + 2].is_name():
        db, name, k = name, tokens[k + 2].text, k + 2
    if k + 1 < len(tokens) and tokens[k + 1].text == "(":
        raise SqlRejectedError(f"不允许表函数 {name}()：只能查询白名单里的表")
    return db, name, k


def _check_table(db: str | None, name: str, database: str, allowed: set[str], ctes: set[str]) -> None:
    full = name if db is None else f"{db}.{name}"
    if db is None and name in ctes:
        return
    if (db is None or db == database) and name in allowed:
        return
    raise SqlRejectedError(f"表 {full} 不在白名单里。可查询的表：{', '.join(sorted(allowed))}")


def wrap_limit(sql: str, limit: int) -> str:
    """外层强制 LIMIT：不论原语句有没有 LIMIT，最多返回 limit 行。"""
    return f"SELECT * FROM (\n{sql}\n) LIMIT {int(limit)}"
