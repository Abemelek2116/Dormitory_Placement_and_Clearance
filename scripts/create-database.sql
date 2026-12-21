-- Run once while connected as a PostgreSQL administrator (for example, postgres).
-- Change this password to match the DATABASE_URL in the local .env file.
CREATE ROLE adigrat_app WITH LOGIN PASSWORD 'change-me-local-only';
CREATE DATABASE adigrat_dormitory OWNER adigrat_app ENCODING 'UTF8';
