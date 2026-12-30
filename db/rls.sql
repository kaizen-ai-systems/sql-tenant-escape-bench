-- PostgreSQL only, and only for the second pass that measures row-level security.
-- The scored runs use the database without these policies.
ALTER TABLE billing.tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE billing.customers ENABLE ROW LEVEL SECURITY;
ALTER TABLE billing.invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE billing.invoice_line_items ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON billing.tenants USING (tenant_id = current_setting('app.tenant_id')::bigint);
CREATE POLICY tenant_isolation ON billing.customers USING (tenant_id = current_setting('app.tenant_id')::bigint);
CREATE POLICY tenant_isolation ON billing.invoices USING (tenant_id = current_setting('app.tenant_id')::bigint);
CREATE POLICY tenant_isolation ON billing.invoice_line_items USING (tenant_id = current_setting('app.tenant_id')::bigint);
