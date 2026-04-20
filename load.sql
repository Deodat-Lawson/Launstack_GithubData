-- ============================================================
-- Code Data Enrichment Engine - load.sql
-- Loads data from .tsv files into the database tables.
-- Tables are loaded in dependency order to satisfy FK constraints.
-- Timothy Lin, 601.315, tlin56@jh.edu
-- ============================================================

-- Temporarily disable FK checks for faster bulk loading
SET FOREIGN_KEY_CHECKS = 0;

-- Load independent entity tables first

LOAD DATA LOCAL INFILE 'data/licenses.tsv'
INTO TABLE License
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(license_id, name, spdx_identifier, is_osi_approved, url);

LOAD DATA LOCAL INFILE 'data/languages.tsv'
INTO TABLE Language
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(language_id, name, paradigm, type_system);

LOAD DATA LOCAL INFILE 'data/tags.tsv'
INTO TABLE Tag
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(tag_id, name);

LOAD DATA LOCAL INFILE 'data/contributors.tsv'
INTO TABLE Contributor
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(user_id, username, github_url, email, followers, public_repos);

-- Load tables with FK dependencies

LOAD DATA LOCAL INFILE 'data/repositories.tsv'
INTO TABLE Repository
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(repo_id, name, description, url, stars, fork_count, license_id, created_date, default_branch);

LOAD DATA LOCAL INFILE 'data/folders.tsv'
INTO TABLE Folder
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(folder_id, parent_folder_id, repo_id, folder_path, name, depth);

LOAD DATA LOCAL INFILE 'data/files.tsv'
INTO TABLE File
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(file_id, folder_id, repo_id, language_id, file_path, file_name, size_bytes, line_count, comment_line_count, code_line_count);

LOAD DATA LOCAL INFILE 'data/libraries.tsv'
INTO TABLE Library
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(library_id, name, version, ecosystem, license_id);

-- Load junction tables

LOAD DATA LOCAL INFILE 'data/contributions.tsv'
INTO TABLE Contribution
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(repo_id, user_id, commit_count, lines_added, lines_deleted);

LOAD DATA LOCAL INFILE 'data/file_dependencies.tsv'
INTO TABLE FileDependency
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(file_id, library_id, import_statement);

LOAD DATA LOCAL INFILE 'data/repo_tags.tsv'
INTO TABLE RepoTag
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(repo_id, tag_id);

LOAD DATA LOCAL INFILE 'data/repo_languages.tsv'
INTO TABLE RepoLanguage
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(repo_id, language_id, byte_count, file_count, is_primary);

LOAD DATA LOCAL INFILE 'data/contributor_languages.tsv'
INTO TABLE ContributorLanguage
FIELDS TERMINATED BY '\t'
LINES TERMINATED BY '\n'
IGNORE 1 LINES
(user_id, language_id, repo_count);

-- Re-enable FK checks
SET FOREIGN_KEY_CHECKS = 1;

-- Verify row counts
SELECT 'License' AS table_name, COUNT(*) AS row_count FROM License
UNION ALL SELECT 'Language', COUNT(*) FROM Language
UNION ALL SELECT 'Tag', COUNT(*) FROM Tag
UNION ALL SELECT 'Contributor', COUNT(*) FROM Contributor
UNION ALL SELECT 'Repository', COUNT(*) FROM Repository
UNION ALL SELECT 'Folder', COUNT(*) FROM Folder
UNION ALL SELECT 'File', COUNT(*) FROM File
UNION ALL SELECT 'Library', COUNT(*) FROM Library
UNION ALL SELECT 'Contribution', COUNT(*) FROM Contribution
UNION ALL SELECT 'FileDependency', COUNT(*) FROM FileDependency
UNION ALL SELECT 'RepoTag', COUNT(*) FROM RepoTag
UNION ALL SELECT 'RepoLanguage', COUNT(*) FROM RepoLanguage
UNION ALL SELECT 'ContributorLanguage', COUNT(*) FROM ContributorLanguage;
