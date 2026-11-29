"""
SQL 只读防护（二次开发新增）

原实现中 execute_sql_query 直接执行模型生成的 SQL，连接又开着 autocommit，
模型只要写出一句 DELETE / DROP，或被网页、文档里的提示注入诱导，就会真的改动业务库。
这里在执行前用 sqlglot 解析语法树做程序层校验，不依赖提示词“自觉”：

  1. 只允许单条语句，且只能是 SELECT（含 UNION / WITH 子查询）
  2. 禁止 SELECT ... INTO、以及 SLEEP / BENCHMARK / LOAD_FILE 等危险函数
  3. 引用的表必须在白名单（SHOW TABLES 的真实表名）里
  4. 没写 LIMIT 的自动补上 LIMIT，防止一次返回几十万行撑爆上下文

被拦截的 SQL 直接拒绝并说明原因，不交给模型反复“修”：
否则提示注入可以诱导模型换着花样试探防护边界。
数据库层仍建议使用只读账号（见 README），程序层和数据库层是两道独立的防线。
"""

from __future__ import annotations

import sqlglot
from sqlglot import exp

DEFAULT_LIMIT = 200
FORBIDDEN_FUNCTIONS = {"SLEEP", "BENCHMARK", "LOAD_FILE", "GET_LOCK"}


class SqlGuardError(ValueError):
    """SQL 未通过只读防护。错误信息会原样回传给模型。"""


def _function_names(tree: exp.Expression) -> set[str]:
    names = set()
    for node in tree.find_all(exp.Func):
        if isinstance(node, exp.Anonymous):
            names.add(str(node.name).upper())
        else:
            names.add(node.sql_name().upper())
    return names


def check_readonly_sql(
    sql: str,
    allowed_tables: set[str] | None = None,
    default_limit: int = DEFAULT_LIMIT,
) -> str:
    """校验 SQL 是否为安全的只读查询，返回（必要时补上 LIMIT 的）可执行 SQL。"""
    if not sql or not sql.strip():
        raise SqlGuardError("SQL 为空")
    try:
        statements = [s for s in sqlglot.parse(sql, read="mysql") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise SqlGuardError(f"SQL 无法解析：{str(e).splitlines()[0]}") from e
    if len(statements) != 1:
        raise SqlGuardError(f"只允许执行单条语句，收到 {len(statements)} 条")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SqlGuardError(f"只允许 SELECT 查询，拒绝执行 {tree.key.upper()} 语句")
    if tree.find(exp.Into):
        raise SqlGuardError("禁止 SELECT ... INTO")
    for node in tree.walk():
        if isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Drop, exp.Create, exp.Alter, exp.Command)):
            raise SqlGuardError(f"查询中包含写操作：{node.key.upper()}")

    bad = _function_names(tree) & FORBIDDEN_FUNCTIONS
    if bad:
        raise SqlGuardError(f"禁止调用函数：{', '.join(sorted(bad))}")

    if allowed_tables is not None:
        cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
        allowed = {t.lower() for t in allowed_tables}
        used = {t.name.lower() for t in tree.find_all(exp.Table) if t.name}
        unknown = sorted(used - allowed - cte_names)
        if unknown:
            raise SqlGuardError(
                f"引用了不存在或未授权的表：{', '.join(unknown)}；可用的表：{', '.join(sorted(allowed))}"
            )

    if tree.args.get("limit") is None:
        tree = tree.limit(default_limit)
    return tree.sql(dialect="mysql")


def check_table_name(table_name: str, allowed_tables: set[str]) -> str:
    """表名白名单校验，替代原先直接把模型给的表名拼进 SQL 的做法（注入风险）。"""
    name = (table_name or "").strip().strip("`")
    lookup = {t.lower(): t for t in allowed_tables}
    if name.lower() not in lookup:
        raise SqlGuardError(f"表 {table_name!r} 不存在；可用的表：{', '.join(sorted(allowed_tables))}")
    return lookup[name.lower()]
