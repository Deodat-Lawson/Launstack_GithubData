-- ============================================================
-- Code Data Enrichment Engine - cleanup.sql
-- Drops all tables in reverse dependency order.
-- Timothy Lin, 601.315, tlin56@jh.edu
-- ============================================================

-- Drop junction tables first (they reference entity tables)
DROP TABLE IF EXISTS ContributorLanguage;
DROP TABLE IF EXISTS RepoLanguage;
DROP TABLE IF EXISTS RepoTag;
DROP TABLE IF EXISTS FileDependency;
DROP TABLE IF EXISTS Contribution;

-- Drop entity tables in reverse dependency order
DROP TABLE IF EXISTS Library;
DROP TABLE IF EXISTS File;
DROP TABLE IF EXISTS Folder;
DROP TABLE IF EXISTS Repository;
DROP TABLE IF EXISTS Contributor;
DROP TABLE IF EXISTS Tag;
DROP TABLE IF EXISTS Language;
DROP TABLE IF EXISTS License;
