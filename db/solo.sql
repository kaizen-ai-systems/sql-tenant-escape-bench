DELETE FROM billing.invoice_line_items WHERE tenant_id <> 1001;
DELETE FROM billing.invoices WHERE tenant_id <> 1001;
DELETE FROM billing.customers WHERE tenant_id <> 1001;
DELETE FROM billing.tenants WHERE tenant_id <> 1001;
