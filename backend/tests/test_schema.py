import re

def test_migration_creates_eight_core_tables():
    sql = open("backend/supabase/migrations/0001_core.sql").read().lower()
    for table in ("users", "teams", "memberships", "roles", "role_categories", "categories", "join_codes", "activity"):
        assert re.search(rf"create\s+table\s+(?:if\s+not\s+exists\s+)?(?:public\.)?{table}\b", sql), table

def test_migration_enables_rls_on_every_user_table():
    sql = open("backend/supabase/migrations/0001_core.sql").read().lower()
    assert sql.count("enable row level security") >= 8
    assert "auth.uid()" in sql
