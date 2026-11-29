import pytest

from app.tools.sql_guard import SqlGuardError, check_readonly_sql, check_table_name

TABLES = {"drugs", "inventory", "sales_records"}


@pytest.mark.parametrize("sql", [
    "SELECT * FROM drugs",
    "select d.generic_name, sum(s.total_amount) from drugs d join sales_records s on d.drug_id = s.drug_id group by 1",
    "WITH t AS (SELECT * FROM drugs) SELECT * FROM t",
    "SELECT * FROM drugs UNION SELECT * FROM drugs",
])
def test_allows_readonly_queries(sql):
    out = check_readonly_sql(sql, TABLES)
    assert out.upper().startswith(("SELECT", "WITH"))


def test_adds_limit_when_missing_and_keeps_existing():
    assert check_readonly_sql("SELECT * FROM drugs", TABLES).endswith("LIMIT 200")
    assert check_readonly_sql("SELECT * FROM drugs LIMIT 5", TABLES).endswith("LIMIT 5")


@pytest.mark.parametrize("sql,reason", [
    ("DELETE FROM drugs", "SELECT"),
    ("UPDATE drugs SET brand_name = 'x'", "SELECT"),
    ("DROP TABLE drugs", "SELECT"),
    ("INSERT INTO drugs (generic_name) VALUES ('x')", "SELECT"),
    ("SELECT 1; DROP TABLE drugs", "单条"),
    ("SELECT SLEEP(10)", "SLEEP"),
    ("SELECT BENCHMARK(1000000, MD5('a'))", "BENCHMARK"),
    ("SELECT * FROM mysql.user", "未授权"),
    ("SELECT * FROM users", "未授权"),
    ("SELECT * FROM drugs INTO OUTFILE '/tmp/x'", ""),
    ("", "为空"),
    ("this is not sql at all ((", ""),
])
def test_rejects_dangerous_or_unknown(sql, reason):
    with pytest.raises(SqlGuardError) as e:
        check_readonly_sql(sql, TABLES)
    assert reason in str(e.value)


def test_table_name_whitelist_blocks_injection():
    assert check_table_name("Drugs", TABLES) == "drugs"
    assert check_table_name("`inventory`", TABLES) == "inventory"
    for bad in ["drugs; DROP TABLE drugs", "drugs WHERE 1=1", "../etc", ""]:
        with pytest.raises(SqlGuardError):
            check_table_name(bad, TABLES)
