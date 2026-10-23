-- ===================================================
-- Mobius oneM2M Database Queries
-- ===================================================
USE mobiusdb;

-- 1. Lihat semua jadual dalam mobiusdb (22 tables)
SHOW TABLES;

-- 2. Rekod Resource Tree Utama (Hierarki satuM2M)
SELECT ri, rn, ty, pi, ct, lt FROM lookup;

-- 3. CSEBase (Root node Mobius)
SELECT * FROM cb;

-- 4. Application Entities (AE)
SELECT * FROM ae;

-- 5. Containers (cnt)
SELECT * FROM cnt;

-- 6. Content Instances (cin - Data Sensor/IoT)
SELECT * FROM cin;

-- 7. Subscriptions (sub - Langganan Notifikasi)
SELECT * FROM sub;
