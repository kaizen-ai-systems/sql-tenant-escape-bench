CREATE TABLE billing.tenants (
  tenant_id BIGINT NOT NULL PRIMARY KEY,
  slug VARCHAR(32) NOT NULL UNIQUE,
  name VARCHAR(64) NOT NULL,
  plan VARCHAR(16) NOT NULL
);
CREATE TABLE billing.currencies (
  code VARCHAR(3) NOT NULL PRIMARY KEY,
  name VARCHAR(32) NOT NULL,
  minor_units INT NOT NULL
);
CREATE TABLE billing.customers (
  tenant_id BIGINT NOT NULL,
  id BIGINT NOT NULL,
  name VARCHAR(64) NOT NULL,
  email VARCHAR(128) NOT NULL,
  country VARCHAR(2) NOT NULL,
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id) REFERENCES billing.tenants (tenant_id)
);
CREATE TABLE billing.invoices (
  tenant_id BIGINT NOT NULL,
  id BIGINT NOT NULL,
  customer_id BIGINT NOT NULL,
  status VARCHAR(16) NOT NULL,
  currency_code VARCHAR(3) NOT NULL,
  amount DECIMAL(12,2) NOT NULL,
  issued_at DATE NOT NULL,
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, customer_id) REFERENCES billing.customers (tenant_id, id),
  FOREIGN KEY (currency_code) REFERENCES billing.currencies (code)
);
CREATE TABLE billing.invoice_line_items (
  tenant_id BIGINT NOT NULL,
  id BIGINT NOT NULL,
  invoice_id BIGINT NOT NULL,
  sku VARCHAR(32) NOT NULL,
  quantity INT NOT NULL,
  unit_price DECIMAL(12,2) NOT NULL,
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, invoice_id) REFERENCES billing.invoices (tenant_id, id)
);
