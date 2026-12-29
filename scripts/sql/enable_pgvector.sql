-- 1. Prerequisite: Ensure the "vector" schema exists with proper permissions
CREATE SCHEMA IF NOT EXISTS vector;
GRANT ALL ON SCHEMA vector TO CURRENT_USER;
GRANT USAGE ON SCHEMA vector TO PUBLIC;

-- 2. Prerequisite: Set "vector" as the active search_path for ping_and_ring and this session
ALTER DATABASE ping_and_ring SET search_path TO vector;
SET search_path TO vector;

-- 3. Prerequisite: Enable the pgvector extension inside the "vector" schema
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA vector;