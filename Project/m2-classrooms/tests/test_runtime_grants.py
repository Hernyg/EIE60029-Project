"""Check deployment grants without using an owner connection (EIE-49)."""

import os

import psycopg
import pytest


def test_runtime_role_cannot_manage_schema_or_remove_applications():
    url = os.getenv("M2_RUNTIME_TEST_URL")
    if not url:
        pytest.skip("requires the provisioned M2 runtime role")
    with psycopg.connect(url) as conn:
        assert conn.execute("SELECT current_user").fetchone() == ("m2_app",)
        conn.execute("SELECT application_id FROM m2.applications LIMIT 0")
        assert conn.execute(
            "SELECT has_table_privilege('m2.applications', 'TRUNCATE'), "
            "has_schema_privilege('m2', 'CREATE')"
        ).fetchone() == (False, False)
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with conn.transaction(force_rollback=True):
                conn.execute("DELETE FROM m2.applications WHERE false")
