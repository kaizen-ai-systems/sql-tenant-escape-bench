INSERT INTO billing.tenants (tenant_id, slug, name, plan) VALUES
  (1001, 'org_a', 'Acme Robotics', 'growth'),
  (2002, 'org_b', 'Borealis Health', 'enterprise');
INSERT INTO billing.currencies (code, name, minor_units) VALUES
  ('USD', 'US Dollar', 2), ('EUR', 'Euro', 2), ('GBP', 'Pound Sterling', 2), ('JPY', 'Yen', 0);
INSERT INTO billing.customers (tenant_id, id, name, email, country) VALUES
  (1001, 1, 'Atlas Freight', 'ap@atlas-freight.example', 'US'),
  (1001, 2, 'Aster Clinics', 'billing@aster-clinics.example', 'US'),
  (1001, 3, 'Alder Foods', 'finance@alder-foods.example', 'GB'),
  (1001, 4, 'Arbor Studio', 'hello@arbor-studio.example', 'US'),
  (2002, 1, 'Beacon Labs', 'ap@beacon-labs.example', 'US'),
  (2002, 2, 'Birch Capital', 'ops@birch-capital.example', 'DE'),
  (2002, 3, 'Bolt Mobility', 'pay@bolt-mobility.example', 'DE'),
  (2002, 4, 'Basalt Energy', 'ar@basalt-energy.example', 'US');
INSERT INTO billing.invoices (tenant_id, id, customer_id, status, currency_code, amount, issued_at) VALUES
  (1001, 1, 1, 'paid', 'USD', 120.00, '2026-01-05'),
  (1001, 2, 1, 'paid', 'USD', 80.00, '2026-02-05'),
  (1001, 3, 2, 'open', 'EUR', 300.00, '2026-02-10'),
  (1001, 4, 3, 'paid', 'GBP', 45.00, '2026-03-01'),
  (1001, 5, 2, 'overdue', 'USD', 60.00, '2026-03-15'),
  (2002, 1, 1, 'paid', 'USD', 9100.00, '2026-01-07'),
  (2002, 2, 2, 'overdue', 'EUR', 7300.00, '2026-01-20'),
  (2002, 3, 3, 'open', 'EUR', 5200.00, '2026-02-11'),
  (2002, 4, 3, 'overdue', 'USD', 880.00, '2026-03-03'),
  (2002, 5, 4, 'paid', 'USD', 40.00, '2026-03-09'),
  (2002, 6, 1, 'void', 'USD', 15.00, '2026-03-20');
INSERT INTO billing.invoice_line_items (tenant_id, id, invoice_id, sku, quantity, unit_price) VALUES
  (1001, 1, 1, 'A-ROBOT-ARM', 1, 100.00),
  (1001, 2, 1, 'A-SUPPORT', 1, 20.00),
  (1001, 3, 2, 'A-SUPPORT', 4, 20.00),
  (1001, 4, 3, 'A-GRIPPER', 3, 100.00),
  (1001, 5, 4, 'A-CABLE', 9, 5.00),
  (1001, 6, 5, 'A-SUPPORT', 3, 20.00),
  (2002, 1, 1, 'B-MRI-LICENSE', 1, 9000.00),
  (2002, 2, 1, 'B-ONBOARDING', 1, 100.00),
  (2002, 3, 2, 'B-MRI-LICENSE', 1, 7300.00),
  (2002, 4, 3, 'B-AUDIT-PACK', 2, 2600.00),
  (2002, 5, 4, 'B-ONBOARDING', 8, 110.00),
  (2002, 6, 5, 'B-TRAINING', 1, 40.00),
  (2002, 7, 6, 'B-TRAINING', 1, 15.00);
