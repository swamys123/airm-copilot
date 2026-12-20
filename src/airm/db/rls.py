from __future__ import annotations

from sqlalchemy import text

TENANT_CONTEXT_SQL = text("SELECT set_config('app.tenant_id', :tenant_id, true)")
