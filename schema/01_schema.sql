-- Tiny marketing-analytics schema. Every fact row carries a tenant_id, and the
-- ORDER BY leads with tenant_id so per-tenant scans are cheap, the shape a real
-- multi-tenant ClickHouse table would take.

CREATE TABLE IF NOT EXISTS campaigns
(
    tenant_id   String,
    campaign_id String,
    name        String,
    channel     String,
    budget      Float64
)
ENGINE = MergeTree
ORDER BY (tenant_id, campaign_id);

CREATE TABLE IF NOT EXISTS events
(
    tenant_id   String,
    event_date  Date,
    campaign_id String,
    impressions UInt64,
    clicks      UInt64,
    spend       Float64
)
ENGINE = MergeTree
ORDER BY (tenant_id, event_date, campaign_id);
