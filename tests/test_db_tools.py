"""用假的 MySQL 连接测试数据库工具：防护是否在执行前生效、结果是否被截断。"""
import pytest

import app.tools.db_tools as db


class FakeCursor:
    def __init__(self, log, rows):
        self.log, self.rows, self.description = log, rows, None

    def execute(self, sql):
        self.log.append(sql)
        if sql == "SHOW TABLES":
            self.description, self._out = [("t",)], [("drugs",), ("sales_records",)]
        elif sql.startswith("SET SESSION"):
            self.description, self._out = None, []
        else:
            self.description, self._out = [("id",), ("name",)], self.rows

    def fetchall(self):
        return self._out

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self, log, rows):
        self.log, self.rows = log, rows

    def cursor(self):
        return FakeCursor(self.log, self.rows)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture
def fake_db(monkeypatch):
    state = {"log": [], "rows": [(1, "布洛芬")]}
    monkeypatch.setattr(db, "connect", lambda **kw: FakeConn(state["log"], state["rows"]))
    monkeypatch.setattr(db.monitor, "report_tool", lambda **kw: None)
    return state


def test_delete_is_blocked_before_reaching_database(fake_db):
    out = db.execute_sql_query.invoke({"query": "DELETE FROM drugs"})
    assert "只读防护拒绝" in out
    assert not any("DELETE" in s.upper() for s in fake_db["log"])


def test_select_runs_with_limit_and_timeout(fake_db):
    out = db.execute_sql_query.invoke({"query": "SELECT * FROM drugs"})
    assert out.startswith("id,name\n1,布洛芬")
    assert any(s.startswith("SET SESSION MAX_EXECUTION_TIME") for s in fake_db["log"])
    assert any(s.endswith("LIMIT 200") for s in fake_db["log"])


def test_large_results_are_truncated_with_hint(fake_db):
    fake_db["rows"] = [(i, "x" * 50) for i in range(1000)]
    out = db.execute_sql_query.invoke({"query": "SELECT * FROM drugs LIMIT 1000"})
    assert "[提示]" in out and "仅返回前 200 行" in out
    assert len(out) < db.MAX_RESULT_CHARS + 200


def test_get_table_data_rejects_injected_table_name(fake_db):
    out = db.get_table_data.invoke({"table_name": "drugs; DROP TABLE drugs"})
    assert "查询被拒绝" in out
    assert not any("DROP" in s.upper() for s in fake_db["log"])


def test_get_table_data_quotes_whitelisted_name(fake_db):
    db.get_table_data.invoke({"table_name": "DRUGS"})
    assert "SELECT * FROM `drugs` LIMIT 100" in fake_db["log"]


def test_autocommit_disabled():
    assert db.get_db_config()["autocommit"] is False
