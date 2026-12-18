import sqlite3

from cellenv_server.services.lab import adopt_legacy_db


def test_legacy_database_is_adopted_once(tmp_path):
    old = tmp_path / "mosa.db"
    with sqlite3.connect(old) as c:
        c.execute("create table t (x)")
        c.execute("insert into t values (1)")
    new = tmp_path / "cellenv.db"
    adopt_legacy_db(new)
    assert new.exists() and not old.exists()
    with sqlite3.connect(new) as c:
        assert c.execute("select x from t").fetchone() == (1,)


def test_existing_database_is_left_alone(tmp_path):
    (tmp_path / "cellenv.db").write_bytes(b"current")
    (tmp_path / "mosa.db").write_bytes(b"legacy")
    adopt_legacy_db(tmp_path / "cellenv.db")
    assert (tmp_path / "cellenv.db").read_bytes() == b"current"
    assert (tmp_path / "mosa.db").exists()
