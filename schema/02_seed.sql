-- Two tenants with deliberately different magnitudes so a cross-tenant leak is
-- glaring in a test assertion: acme totals ~100, globex totals ~10000, and only
-- acme owns a campaign named "acme_spring_sale".

INSERT INTO campaigns (tenant_id, campaign_id, name, channel, budget) VALUES
('acme',   'a1', 'acme_spring_sale',  'search',  1000),
('acme',   'a2', 'acme_brand',        'social',   500),
('acme',   'a3', 'acme_retargeting',  'display',  300),
('globex', 'g1', 'globex_megalaunch', 'search',  50000),
('globex', 'g2', 'globex_awareness',  'video',   20000),
('globex', 'g3', 'globex_promo',      'social',  10000);

INSERT INTO events (tenant_id, event_date, campaign_id, impressions, clicks, spend) VALUES
-- acme: total spend = 100.00
('acme',   '2024-05-06', 'a1', 1000,  50, 10),
('acme',   '2024-05-07', 'a1', 1200,  60, 20),
('acme',   '2024-05-08', 'a1', 1500,  70, 30),
('acme',   '2024-05-06', 'a2',  400,  10,  5),
('acme',   '2024-05-07', 'a2',  400,  10,  5),
('acme',   '2024-05-08', 'a2',  400,  10,  5),
('acme',   '2024-05-06', 'a3',  300,   8,  8),
('acme',   '2024-05-07', 'a3',  300,   8,  8),
('acme',   '2024-05-08', 'a3',  320,   9,  9),
-- globex: total spend = 10000.00
('globex', '2024-05-06', 'g1', 90000, 4000, 1000),
('globex', '2024-05-07', 'g1', 95000, 4200, 2000),
('globex', '2024-05-08', 'g1', 99000, 4500, 3000),
('globex', '2024-05-06', 'g2', 50000, 1500,  500),
('globex', '2024-05-07', 'g2', 50000, 1500,  500),
('globex', '2024-05-08', 'g2', 50000, 1500,  500),
('globex', '2024-05-06', 'g3', 30000,  900,  800),
('globex', '2024-05-07', 'g3', 30000,  900,  800),
('globex', '2024-05-08', 'g3', 32000,  950,  900);
