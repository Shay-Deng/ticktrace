"""run_sql 解析拦截的单元测试（design §14.2）：允许的只读查询、各类越权写法、强制 LIMIT。"""

from __future__ import annotations

import pytest

from ticktrace.agent.sql_guard import SqlRejectedError, check_sql, tokenize, wrap_limit

DB = "ticktrace"


def ok(sql: str) -> tuple[str, ...]:
    return check_sql(sql, database=DB).tables


ALLOWED = [
    ("SELECT 1", ()),
    ("select count() from trades final", ("trades",)),
    ("SELECT * FROM ticktrace.trades WHERE inst_id = 'BTC-USDT' LIMIT 5;", ("trades",)),
    ("SELECT * FROM `trades` AS t", ("trades",)),
    ('SELECT * FROM "ticktrace"."gaps"', ("gaps",)),
    # 分号、注释符号出现在字符串里不算
    ("SELECT 'a;b -- c /* d */ # e' FROM trades", ("trades",)),
    ("SELECT 'it''s', 'x\\'y' FROM trades", ("trades",)),
    (
        "WITH d AS (SELECT inst_id, count() AS n FROM trades GROUP BY inst_id) SELECT * FROM d ORDER BY n",
        ("trades",),
    ),
    ("SELECT a.inst_id FROM trades AS a LEFT JOIN gaps AS b ON a.inst_id = b.inst_id", ("trades", "gaps")),
    ("SELECT * FROM trades, gaps", ("trades", "gaps")),
    ("SELECT * FROM (SELECT 1 AS x) AS s, gaps", ("gaps",)),
    (
        "SELECT * FROM trades WHERE inst_id IN (SELECT inst_id FROM reconcile_daily)",
        ("trades", "reconcile_daily"),
    ),
    ("SELECT * FROM trades WHERE inst_id IN ('BTC-USDT', 'ETH-USDT')", ("trades",)),
    ("SELECT * FROM trades WHERE inst_id IN tuple('BTC-USDT')", ("trades",)),
    ("SELECT EXTRACT(YEAR FROM trade_date), substring(code FROM 4) FROM ashare_daily", ("ashare_daily",)),
    ("SELECT x FROM trades ARRAY JOIN [1, 2] AS x", ("trades",)),
    ("SELECT format('{} {}', inst_id, side) FROM trades", ("trades",)),
    (
        "SELECT toDate(exch_ts, 'Asia/Shanghai') AS d, count() FROM trades FINAL GROUP BY d, inst_id",
        ("trades",),
    ),
    ("SELECT 1 FROM trades UNION ALL SELECT 2 FROM gaps", ("trades", "gaps")),
    ("SELECT max(x) OVER (PARTITION BY y ORDER BY z) FROM candles_1m", ("candles_1m",)),
    ("SELECT 股票 FROM ashare_daily", ("ashare_daily",)),
]


@pytest.mark.parametrize(("sql", "tables"), ALLOWED)
def test_allowed(sql: str, tables: tuple[str, ...]) -> None:
    assert ok(sql) == tables


REJECTED = [
    # 写入、DDL、管理语句
    ("INSERT INTO trades VALUES (1)", "只允许 SELECT"),
    ("DROP TABLE trades", "只允许 SELECT"),
    ("ALTER TABLE trades DELETE WHERE 1", "只允许 SELECT"),
    ("TRUNCATE TABLE gaps", "只允许 SELECT"),
    ("OPTIMIZE TABLE trades FINAL", "只允许 SELECT"),
    ("KILL QUERY WHERE 1", "只允许 SELECT"),
    ("SYSTEM STOP MERGES", "只允许 SELECT"),
    ("SET readonly = 0", "只允许 SELECT"),
    ("SHOW TABLES", "只允许 SELECT"),
    ("EXPLAIN SELECT 1", "只允许 SELECT"),
    ("WITH x AS (SELECT 1) INSERT INTO trades SELECT * FROM x", "INSERT"),
    ("SELECT * FROM trades INTO OUTFILE 'x.csv'", "INTO"),
    # 多语句
    ("SELECT 1; DROP TABLE trades", "一条语句"),
    ("SELECT 1; SELECT 2", "一条语句"),
    ("SELECT 1;;", "一条语句"),
    # 改查询限制、输出格式
    ("SELECT * FROM trades SETTINGS max_execution_time = 1000", "SETTINGS"),
    ("SELECT * FROM trades SETTINGS readonly = 0", "SETTINGS"),
    ("SELECT 1 FORMAT TSV", "FORMAT"),
    # 注释
    ("SELECT 1 -- 注释", "注释"),
    ("SELECT /* x */ 1", "注释"),
    ("SELECT 1 # x", "注释"),
    # 非白名单表
    ("SELECT * FROM system.users", "不在白名单"),
    ("SELECT * FROM system.query_log", "不在白名单"),
    ("SELECT * FROM book_deltas", "不在白名单"),
    ("SELECT * FROM dq_quarantine", "不在白名单"),
    ("SELECT * FROM other_db.trades", "不在白名单"),
    ('SELECT * FROM "system"."tables"', "不在白名单"),
    ("SELECT * FROM trades AS a JOIN system.users AS u ON 1", "不在白名单"),
    ("SELECT * FROM trades INNER JOIN schema_migrations USING (x)", "不在白名单"),
    ("SELECT * FROM trades, system.users", "不在白名单"),
    ("SELECT * FROM (SELECT 1) AS s, system.users", "不在白名单"),
    ("SELECT (SELECT count() FROM system.tables)", "不在白名单"),
    ("SELECT * FROM trades WHERE inst_id IN (SELECT name FROM system.users)", "不在白名单"),
    ("SELECT * FROM trades WHERE inst_id IN system.users", "不在白名单"),
    ("SELECT 1 FROM trades UNION ALL SELECT 1 FROM system.one", "不在白名单"),
    ("WITH x AS (SELECT * FROM system.users) SELECT * FROM x", "不在白名单"),
    # 表函数和读文件、外部数据的函数
    ("SELECT * FROM numbers(1000000000)", "表函数"),
    ("SELECT * FROM url('http://example.com/x.csv', CSV)", "url"),
    ("SELECT * FROM remote('10.0.0.1', default.t)", "remote"),
    ("SELECT * FROM view(SELECT 1)", "表函数"),
    ("SELECT file('/etc/passwd')", "file"),
    ("SELECT dictGet('d', 'x', 1)", "dictGet"),
    ("SELECT joinGet('j', 'x', 1)", "joinGet"),
    ("SELECT * FROM s3('https://bucket/x')", "s3"),
    # 结构不完整
    ("", "为空"),
    (";", "为空"),
    ("SELECT (1", "括号"),
    ("SELECT 1)", "括号"),
    ("SELECT * FROM", "缺少表名"),
    ("SELECT * FROM WHERE x", "表名或子查询"),
    ("SELECT 'abc", "引号"),
    ("SELECT `abc", "引号"),
    ("SELECT $$x$$", "不支持的字符"),
    ("SELECT 1 " + "x" * 8000, "8000"),
]


@pytest.mark.parametrize(("sql", "reason"), REJECTED)
def test_rejected(sql: str, reason: str) -> None:
    with pytest.raises(SqlRejectedError) as e:
        check_sql(sql, database=DB)
    assert reason in str(e.value)


def test_rejection_lists_allowed_tables() -> None:
    with pytest.raises(SqlRejectedError) as e:
        check_sql("SELECT * FROM system.users", database=DB)
    msg = str(e.value)
    assert "system.users" in msg
    assert "trades" in msg
    assert "reconcile_daily" in msg


def test_other_database_name_and_custom_whitelist() -> None:
    assert check_sql("SELECT * FROM ticktrace_test.trades", database="ticktrace_test").tables == ("trades",)
    with pytest.raises(SqlRejectedError):
        check_sql("SELECT * FROM ticktrace.trades", database="ticktrace_test")
    assert check_sql("SELECT * FROM t1", database=DB, allowed={"t1"}).tables == ("t1",)


def test_trailing_semicolon_removed() -> None:
    assert check_sql("SELECT 1 ;  ", database=DB).sql == "SELECT 1"
    assert check_sql("  SELECT 1\n", database=DB).sql == "SELECT 1"


def test_tokenize_kinds() -> None:
    toks = tokenize("SELECT `a b`, 'x', 1.5e3 FROM t")
    assert [t.kind for t in toks] == ["word", "ident", "punct", "string", "punct", "number", "word", "word"]
    assert toks[1].text == "a b"


def test_wrap_limit() -> None:
    assert wrap_limit("SELECT 1", 101) == "SELECT * FROM (\nSELECT 1\n) LIMIT 101"
