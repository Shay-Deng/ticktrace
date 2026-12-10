"""规则实现（design §7.1）。

- 能用 SQL 表达的规则在 ClickHouse 中执行，直接找出违规行的键、批次号、整行 JSON 和原因：
  missing_column、null_value、duplicate_key、crossed_book、adj_factor_missing、adj_mismatch、precision_loss。
- 需要顺序状态的规则按顺序流式读取需要的列，在 Python 中逐行计算（`detect.py`），
  再按违规行的键回表取整行 JSON：ts_disorder、seq_gap、price_jump、volume_jump。

除 duplicate_key 读物理行外，其余规则都读 `FINAL`（去重后的结果，design §5.4）。
failed_rows 是精确的违规数；写入隔离表的行数最多 max_quarantine 条（超过时在 detail 中注明）。
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from ticktrace.quality.config import TABLES, Rule, Scope, TableSpec
from ticktrace.quality.detect import PriceJump, SeqGap, TsDisorder, VolumeJump
from ticktrace.quality.store import to_json


@dataclass(frozen=True, slots=True)
class Violation:
    row_key: str
    batch_id: str
    row_json: str
    reason: str


@dataclass(slots=True)
class Outcome:
    checked_rows: int
    failed_rows: int
    violations: list[Violation] = field(default_factory=list)
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Context:
    client: Any
    rule: Rule
    scope: Scope
    max_quarantine: int = 10_000

    @property
    def spec(self) -> TableSpec:
        return TABLES[self.rule.table]

    def param(self, name: str, default: Any = None) -> Any:
        return self.rule.params.get(name, default)


def scope_sql(
    spec: TableSpec, scope: Scope, alias: str = "", date_from: date | None = None
) -> tuple[str, dict[str, Any]]:
    """范围条件和参数。alias 非空时列名加表别名前缀。"""
    p = f"{alias}." if alias else ""
    sql = f"{spec.day(alias)} BETWEEN {{d0:Date}} AND {{d1:Date}}"
    params: dict[str, Any] = {"d0": date_from or scope.date_from, "d1": scope.date_to}
    if scope.entities:
        sql += f" AND {p}{spec.entity} IN {{ents:Array(String)}}"
        params["ents"] = list(scope.entities)
    return sql, params


def _key_json(spec: TableSpec, values: Sequence[Any]) -> str:
    return to_json(dict(zip(spec.key, values, strict=True)))


def _batch_expr(spec: TableSpec, alias: str = "") -> str:
    return f"{alias + '.' if alias else ''}{spec.batch_col}" if spec.batch_col else "''"


def _count(ctx: Context, extra: str = "", final: bool = True) -> int:
    spec = ctx.spec
    where, params = scope_sql(spec, ctx.scope)
    sql = f"SELECT count() FROM {spec.name} {'FINAL' if final else ''} WHERE {where} {extra}"
    return int(ctx.client.query(sql, parameters=params).result_rows[0][0])


def _violations_from(spec: TableSpec, rows: Sequence[Sequence[Any]]) -> list[Violation]:
    """行格式：键列..., batch_id, row_json, reason。"""
    n = len(spec.key)
    return [Violation(_key_json(spec, r[:n]), str(r[n]), str(r[n + 1]), str(r[n + 2])) for r in rows]


def _select_violations(
    ctx: Context, cond: str, reason_expr: str, params: dict[str, Any] | None = None
) -> Outcome:
    """通用的 SQL 规则：在 FINAL 上按条件找出违规行。"""
    spec = ctx.spec
    where, p = scope_sql(spec, ctx.scope)
    p.update(params or {})
    keys = ", ".join(spec.key)
    failed = int(
        ctx.client.query(
            f"SELECT count() FROM {spec.name} FINAL WHERE {where} AND ({cond})", parameters=p
        ).result_rows[0][0]
    )
    rows = ctx.client.query(
        f"SELECT {keys}, {_batch_expr(spec)}, formatRowNoNewline('JSONEachRow', *), {reason_expr} "
        f"FROM {spec.name} FINAL WHERE {where} AND ({cond}) ORDER BY {keys} LIMIT {ctx.max_quarantine}",
        parameters=p,
    ).result_rows
    return Outcome(_count(ctx), failed, _violations_from(spec, rows))


def _columns(client: Any, table: str) -> dict[str, str]:
    rows = client.query(
        "SELECT name, type FROM system.columns WHERE database = currentDatabase() AND table = {t:String}",
        parameters={"t": table},
    ).result_rows
    return {str(r[0]): str(r[1]) for r in rows}


# ---------------------------------------------------------------- SQL 规则


def missing_column(ctx: Context) -> Outcome:
    """表结构中缺少应有的列。checked_rows 为应有列数，failed_rows 为缺少的列数。"""
    expected = [str(c) for c in ctx.param("columns")]
    present = _columns(ctx.client, ctx.rule.table)
    missing = [c for c in expected if c not in present]
    vs = [
        Violation(to_json({"table": ctx.rule.table, "column": c}), "", to_json({"column": c}), f"缺少列 {c}")
        for c in missing
    ]
    return Outcome(len(expected), len(missing), vs, {"present": len(present)})


def null_value(ctx: Context) -> Outcome:
    """空值：Nullable 列为 NULL；非 Nullable 列等于类型默认值（0、空串、1970-01-01）。

    ClickHouse 非 Nullable 列不能存 NULL，上游缺值写入时会变成默认值，所以默认值即视为空。
    价格、代码这类列的默认值不可能是合法值；成交量可以合法为 0，不应放进这条规则。
    """
    types = _columns(ctx.client, ctx.rule.table)
    conds: list[tuple[str, str]] = []
    for c in ctx.param("columns"):
        col = str(c)
        if col not in types:
            raise ValueError(f"{ctx.rule.name}: 表 {ctx.rule.table} 没有列 {col}")
        cond = f"isNull({col})" if "Nullable(" in types[col] else f"{col} = defaultValueOfArgumentType({col})"
        conds.append((col, cond))
    any_null = " OR ".join(cond for _, cond in conds)
    labels = ", ".join(f"if({cond}, '{col}', '')" for col, cond in conds)
    reason = f"concat('空值列: ', arrayStringConcat(arrayFilter(x -> x != '', [{labels}]), ','))"
    return _select_violations(ctx, any_null, reason)


def duplicate_key(ctx: Context) -> Outcome:
    """物理重复：未合并时同一业务键的行数减 1 之和，即 count() − uniqExact(key)（design §5.4，监控指标）。

    每个多出的物理副本写一行隔离表（保留版本最大的那份，与 FINAL 的选择一致）。
    """
    spec = ctx.spec
    where, p = scope_sql(spec, ctx.scope)
    keys = ", ".join(spec.key)
    total, uniq = ctx.client.query(
        f"SELECT count(), uniqExact({keys}) FROM {spec.name} WHERE {where}", parameters=p
    ).result_rows[0]
    order = f"{spec.ver_col} DESC" if spec.ver_col else "1"
    rows = ctx.client.query(
        f"SELECT {keys}, b, j, concat('物理副本 ', toString(n), ' 份') FROM ("
        f" SELECT {keys}, {_batch_expr(spec)} AS b, formatRowNoNewline('JSONEachRow', *) AS j,"
        f"  row_number() OVER (PARTITION BY {keys} ORDER BY {order}) AS rn,"
        f"  count() OVER (PARTITION BY {keys}) AS n"
        f" FROM {spec.name} WHERE {where} AND ({keys}) IN ("
        f"  SELECT {keys} FROM {spec.name} WHERE {where} GROUP BY {keys} HAVING count() > 1)"
        f") WHERE rn > 1 ORDER BY {keys} LIMIT {ctx.max_quarantine}",
        parameters=p,
    ).result_rows
    failed = int(total) - int(uniq)
    return Outcome(
        int(total), failed, _violations_from(spec, rows), {"physical_rows": int(total), "keys": int(uniq)}
    )


def crossed_book(ctx: Context) -> Outcome:
    """盘口交叉：买一价 ≥ 卖一价（两侧都有报价时，design §6.3）。"""
    bid, ask = ctx.param("bid", "bid_px"), ctx.param("ask", "ask_px")
    cond = f"{bid} >= {ask} AND {bid} > 0 AND {ask} > 0"
    reason = f"concat('买一 ', toString({bid}), ' ≥ 卖一 ', toString({ask}))"
    return _select_violations(ctx, cond, reason)


def adj_factor_missing(ctx: Context) -> Outcome:
    """复权因子缺失（design §7.1、§7.2），两种情况：

    1. 某日没有任何已生效（除权日 ≤ 当日）的因子；
    2. 除权除息：当日 preclose（交易所给出的除权参考价）不等于上一交易日收盘价，
       但 (上一交易日, 当日] 之间没有任何除权日的因子。
    窗口函数在整个代码历史上计算，再按范围过滤，所以范围首日也能和前一交易日比较。
    """
    spec = ctx.spec
    factor_table = str(ctx.param("factor_table", "ashare_adj_factor"))
    where, p = scope_sql(spec, ctx.scope)
    ent = " WHERE code IN {ents:Array(String)}" if ctx.scope.entities else ""
    base = (
        "SELECT code, trade_date, close, preclose, batch_id,"
        " formatRowNoNewline('JSONEachRow', *) AS j,"
        " lagInFrame(close) OVER w AS prev_close, lagInFrame(trade_date) OVER w AS prev_date,"
        " row_number() OVER w AS rn"
        f" FROM {spec.name} FINAL{ent}"
        " WINDOW w AS (PARTITION BY code ORDER BY trade_date"
        " ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)"
    )
    joined = (
        f"SELECT d.code AS code, d.trade_date AS trade_date, d.batch_id AS b, d.j AS j,"
        " f.ex_date IS NULL AS no_factor,"
        " d.rn > 1 AND d.preclose != d.prev_close"
        " AND (f.ex_date IS NULL OR f.ex_date <= d.prev_date) AS ex_no_factor,"
        " d.preclose AS preclose, d.prev_close AS prev_close"
        f" FROM ({base}) AS d"
        f" ASOF LEFT JOIN (SELECT code, ex_date FROM {factor_table} FINAL) AS f"
        " ON d.code = f.code AND d.trade_date >= f.ex_date"
    )
    ex_reason = (
        "concat('除权（preclose ', toString(preclose), ' ≠ 前收 ', toString(prev_close), '）但无对应因子')"
    )
    sql = (
        "SELECT code, trade_date, b, j, multiIf("
        f" no_factor AND ex_no_factor, concat('当日无可用因子；', {ex_reason}),"
        f" no_factor, '当日无可用因子', {ex_reason})"
        f" FROM ({joined}) WHERE {where} AND (no_factor OR ex_no_factor) ORDER BY code, trade_date"
    )
    rows = ctx.client.query(sql, parameters=p, settings={"join_use_nulls": 1}).result_rows
    vs = _violations_from(spec, rows[: ctx.max_quarantine])
    return Outcome(_count(ctx), len(rows), vs)


def adj_mismatch(ctx: Context) -> Outcome:
    """本系统复权价与厂商复权价相对误差超过阈值（design §7.2）。

    判断用 Decimal 精确比较 |ours − vendor| > threshold × |vendor|；
    最大相对误差另用 Float64 计算后写入 detail。
    厂商价为 NULL 的行不参与比较，计数写入 detail。
    """
    spec = ctx.spec
    base = str(ctx.param("base_table"))
    pairs = [(str(a), str(b)) for a, b in ctx.param("pairs")]
    where, p = scope_sql(spec, ctx.scope, alias="a")
    # 阈值按定点小数字符串传入（toDecimal128 不解析科学计数法）
    p["thr"] = format(Decimal(str(ctx.param("threshold"))), "f")
    thr = "toDecimal128({thr:String}, 12)"
    diffs = [f"abs(toDecimal128(a.{o}, 10) - toDecimal128(d.{v}, 10))" for o, v in pairs]
    bad = [
        f"(d.{v} IS NOT NULL AND {df} > {thr} * abs(toDecimal128(d.{v}, 10)))"
        for (_, v), df in zip(pairs, diffs, strict=True)
    ]
    errs = [
        f"if(d.{v} IS NULL OR d.{v} = 0, 0, toFloat64({df}) / abs(toFloat64(d.{v})))"
        for (_, v), df in zip(pairs, diffs, strict=True)
    ]
    compared = " AND ".join(f"d.{v} IS NOT NULL" for _, v in pairs)
    vcols = ", ".join(sorted({v for _, v in pairs}))
    src = (
        f"FROM {spec.name} AS a FINAL INNER JOIN"
        f" (SELECT code, trade_date, batch_id, {vcols} FROM {base} FINAL) AS d"
        " ON a.code = d.code AND a.trade_date = d.trade_date"
    )
    agg = ctx.client.query(
        f"SELECT count(), countIf({compared}), countIf({' OR '.join(bad)}), "
        + ", ".join(f"max({e})" for e in errs)
        + f" {src} WHERE {where}",
        parameters=p,
    ).result_rows[0]
    json_cols = ", ".join(f"a.{o}, d.{v}" for o, v in pairs)
    reason = "concat('相对误差 ', " + ", ' / ', ".join(f"toString({e})" for e in errs) + ")"
    rows = ctx.client.query(
        "SELECT a.code, a.trade_date, d.batch_id,"
        f" formatRowNoNewline('JSONEachRow', a.code, a.trade_date, {json_cols}),"
        f" {reason} {src} WHERE {where} AND ({' OR '.join(bad)}) ORDER BY a.code, a.trade_date"
        f" LIMIT {ctx.max_quarantine}",
        parameters=p,
    ).result_rows
    detail: dict[str, Any] = {"compared_all": int(agg[1]), "vendor_null": int(agg[0]) - int(agg[1])}
    for (o, _), e in zip(pairs, agg[3:], strict=True):
        # 范围内没有可比的行时 max 返回 NULL，记为 None 而不是报错
        detail[f"max_rel_err_{o}"] = None if e is None else float(e)
    return Outcome(int(agg[0]), int(agg[2]), _violations_from(spec, rows), detail)


def precision_loss(ctx: Context) -> Outcome:
    """存储值与精确乘积不相等（design §4.2）：衍生表的价格 = 基础表价格 × 本表因子，按 Decimal128 精确比较。

    products 的每项是 [本表列, 基础表列, 本表因子列]。
    """
    spec = ctx.spec
    base = str(ctx.param("base_table"))
    products = [(str(a), str(b), str(c)) for a, b, c in ctx.param("products")]
    where, p = scope_sql(spec, ctx.scope, alias="a")
    exact = {o: f"toDecimal128(d.{b}, 8) * toDecimal128(a.{f}, 8)" for o, b, f in products}
    bad = " OR ".join(f"toDecimal128(a.{o}, 10) != {e}" for o, e in exact.items())
    labels = ", ".join(f"if(toDecimal128(a.{o}, 10) != {e}, '{o}', '')" for o, e in exact.items())
    bcols = ", ".join(sorted({b for _, b, _ in products}))
    src = (
        f"FROM {spec.name} AS a FINAL INNER JOIN (SELECT code, trade_date, {bcols} FROM {base} FINAL) AS d"
        " ON a.code = d.code AND a.trade_date = d.trade_date"
    )
    agg = ctx.client.query(f"SELECT count(), countIf({bad}) {src} WHERE {where}", parameters=p).result_rows[0]
    rows = ctx.client.query(
        f"SELECT a.code, a.trade_date, '', formatRowNoNewline('JSONEachRow', a.*),"
        f" concat('存储值与精确乘积不等: ', arrayStringConcat(arrayFilter(x -> x != '', [{labels}]), ','))"
        f" {src} WHERE {where} AND ({bad}) ORDER BY a.code, a.trade_date LIMIT {ctx.max_quarantine}",
        parameters=p,
    ).result_rows
    return Outcome(int(agg[0]), int(agg[1]), _violations_from(spec, rows))


# ---------------------------------------------------------------- 流式规则


def _stream(
    ctx: Context, columns: Sequence[str], order: Sequence[str]
) -> Iterator[tuple[date, Sequence[Any]]]:
    """按顺序流式读取 (交易日, 需要的列)。lookback_days 让检查能看到范围开始之前的若干天作为前序状态。"""
    spec = ctx.spec
    lookback = int(ctx.param("lookback_days", 0))
    where, p = scope_sql(spec, ctx.scope, date_from=ctx.scope.date_from - timedelta(days=lookback))
    cols = ", ".join(columns)
    sql = (
        f"SELECT {spec.day()} AS _d, {cols} FROM {spec.name} FINAL WHERE {where} ORDER BY {', '.join(order)}"
    )
    with ctx.client.query_row_block_stream(sql, parameters=p) as stream:
        for block in stream:
            for row in block:
                yield row[0], row[1:]


# 回表时每次查询最多带的键个数（真实数据上 10,000 个键会超过 ClickHouse HTTP 表单字段的长度上限）
FETCH_CHUNK = 500


def _fetch_rows(ctx: Context, found: Sequence[tuple[tuple[Any, ...], str]]) -> list[Violation]:
    """按键回表取整行 JSON 和批次号。found 为 (键值, 原因)，最多取 max_quarantine 条。"""
    spec = ctx.spec
    picked = list(found[: ctx.max_quarantine])
    if not picked:
        return []
    keys = ", ".join(spec.key)
    where, p = scope_sql(spec, ctx.scope)
    sql = (
        f"SELECT {keys}, {_batch_expr(spec)}, formatRowNoNewline('JSONEachRow', *) FROM {spec.name} FINAL "
        f"WHERE {where} AND ({keys}) IN {{keys:Array(Tuple({', '.join(spec.key_types)}))}}"
    )
    # 键列表作为 HTTP 表单参数传给 ClickHouse，单个字段有长度上限，按块分批回表
    rows: list[Sequence[Any]] = []
    for i in range(0, len(picked), FETCH_CHUNK):
        p["keys"] = [k for k, _ in picked[i : i + FETCH_CHUNK]]
        rows.extend(ctx.client.query(sql, parameters=p).result_rows)
    n = len(spec.key)
    by_key = {_key_json(spec, r[:n]): (str(r[n]), str(r[n + 1])) for r in rows}
    out: list[Violation] = []
    for k, reason in picked:
        kj = _key_json(spec, k)
        batch, js = by_key.get(kj, ("", ""))
        out.append(Violation(kj, batch, js, reason))
    return out


def _run_stream(
    ctx: Context,
    columns: Sequence[str],
    order: Sequence[str],
    check: Callable[[Sequence[Any]], str | None],
) -> Outcome:
    """读取 键列 + columns，逐行调用 check（返回原因或 None）。范围之前的行只用于建立状态。"""
    spec = ctx.spec
    n = len(spec.key)
    checked = 0
    found: list[tuple[tuple[Any, ...], str]] = []
    failed = 0
    for day, row in _stream(ctx, [*spec.key, *columns], order):
        reason = check(row[n:])
        if day < ctx.scope.date_from:
            continue
        checked += 1
        if reason is not None:
            failed += 1
            if len(found) < ctx.max_quarantine:
                found.append((tuple(row[:n]), reason))
    return Outcome(checked, failed, _fetch_rows(ctx, found))


def _group_of(values: Sequence[Any], size: int) -> Hashable:
    return tuple(values[:size])


def ts_disorder(ctx: Context) -> Outcome:
    """同一分组（如同一连接）内，按到达顺序排列时交易所时间倒退。"""
    group = [str(c) for c in ctx.param("group")]
    ts = str(ctx.param("ts"))
    det = TsDisorder()
    g = len(group)

    def check(v: Sequence[Any]) -> str | None:
        prev = det.feed(_group_of(v, g), v[g])
        return None if prev is None else f"{ts} {v[g]} 早于上一行 {prev}"

    return _run_stream(ctx, [*group, ts], [*group, *[str(c) for c in ctx.param("order")]], check)


def seq_gap(ctx: Context) -> Outcome:
    """编号断档：failed_rows 为断档后第一行的行数（断档次数），缺失的编号总数写入 detail。"""
    group = [str(c) for c in ctx.param("group")]
    seq = str(ctx.param("seq"))
    det = SeqGap()
    g = len(group)
    missing = 0

    def check(v: Sequence[Any]) -> str | None:
        nonlocal missing
        gap = det.feed(_group_of(v, g), int(v[g]))
        if gap:
            missing += gap
            return f"前面缺失 {gap} 个编号（{int(v[g]) - gap}..{int(v[g]) - 1}）"
        return None

    out = _run_stream(ctx, [*group, seq], [*group, seq], check)
    out.detail["missing_ids"] = missing
    return out


def price_jump(ctx: Context) -> Outcome:
    """价格跳变：相对参照价（ref 列，或同组上一行价格）涨跌幅绝对值超过 threshold。"""
    group = [str(c) for c in ctx.param("group")]
    price = str(ctx.param("price"))
    ref = ctx.param("ref")
    det = PriceJump(Decimal(str(ctx.param("threshold"))))
    g = len(group)
    cols = [*group, price] + ([str(ref)] if ref else [])

    def check(v: Sequence[Any]) -> str | None:
        r = Decimal(v[g + 1]) if ref else None
        change = det.feed(_group_of(v, g), Decimal(v[g]), r)
        if change is None:
            return None
        return f"{price} {v[g]} 相对{ref or '上一行'}涨跌 {change:.6f}"

    return _run_stream(ctx, cols, [*group, *[str(c) for c in ctx.param("order")]], check)


def volume_jump(ctx: Context) -> Outcome:
    """成交量跳变：超过同组前 window 行中位数的 k 倍。"""
    group = [str(c) for c in ctx.param("group")]
    vol = str(ctx.param("volume"))
    window = int(ctx.param("window"))
    det = VolumeJump(
        window,
        Decimal(str(ctx.param("k"))),
        int(ctx.param("min_periods", window)),
        bool(ctx.param("skip_zero", True)),
    )
    g = len(group)

    def check(v: Sequence[Any]) -> str | None:
        med = det.feed(_group_of(v, g), Decimal(v[g]))
        return None if med is None else f"{vol} {v[g]} 超过前 {window} 行中位数 {med} 的 {det.k} 倍"

    return _run_stream(ctx, [*group, vol], [*group, *[str(c) for c in ctx.param("order")]], check)


KINDS: dict[str, Callable[[Context], Outcome]] = {
    "missing_column": missing_column,
    "null_value": null_value,
    "ts_disorder": ts_disorder,
    "seq_gap": seq_gap,
    "duplicate_key": duplicate_key,
    "price_jump": price_jump,
    "volume_jump": volume_jump,
    "crossed_book": crossed_book,
    "adj_factor_missing": adj_factor_missing,
    "adj_mismatch": adj_mismatch,
    "precision_loss": precision_loss,
}
