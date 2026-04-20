-- ============================================================
-- Code Data Enrichment Engine - setup.sql
-- Creates all tables for the database schema.
-- Run on db.cs.jhu.edu to set up the database.
-- Timothy Lin, 601.315, tlin56@jh.edu
-- ============================================================

-- Independent entity tables first (no FK dependencies)

CREATE TABLE License (
    license_id      INT AUTO_INCREMENT PRIMARY KEY,
    name            VARCHAR(100) NOT NULL,
    spdx_identifier VARCHAR(50)  NOT NULL UNIQUE,
    is_osi_approved BOOLEAN      NOT NULL DEFAULT FALSE,
    url             VARCHAR(255)
) ENGINE=InnoDB;

CREATE TABLE Language (
    language_id INT AUTO_INCREMENT PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    paradigm    VARCHAR(100),
    type_system VARCHAR(50)
) ENGINE=InnoDB;

CREATE TABLE Tag (
    tag_id INT AUTO_INCREMENT PRIMARY KEY,
    name   VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE Contributor (
    user_id      INT AUTO_INCREMENT PRIMARY KEY,
    username     VARCHAR(100) NOT NULL UNIQUE,
    github_url   VARCHAR(255) NOT NULL,
    email        VARCHAR(255),
    followers    INT NOT NULL DEFAULT 0 CHECK (followers >= 0),
    public_repos INT NOT NULL DEFAULT 0 CHECK (public_repos >= 0)
) ENGINE=InnoDB;

-- Repository depends on License

CREATE TABLE Repository (
    repo_id        INT AUTO_INCREMENT PRIMARY KEY,
    name           VARCHAR(255) NOT NULL,
    description    TEXT,
    url            VARCHAR(255) NOT NULL UNIQUE,
    stars          INT NOT NULL DEFAULT 0 CHECK (stars >= 0),
    fork_count     INT NOT NULL DEFAULT 0 CHECK (fork_count >= 0),
    license_id     INT,
    created_date   DATE,
    default_branch VARCHAR(100) DEFAULT 'main',
    FOREIGN KEY (license_id) REFERENCES License(license_id)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB;

-- Folder depends on Repository and self-references

CREATE TABLE Folder (
    folder_id        INT AUTO_INCREMENT PRIMARY KEY,
    parent_folder_id INT,
    repo_id          INT NOT NULL,
    folder_path      VARCHAR(1000) NOT NULL,
    name             VARCHAR(255) NOT NULL,
    depth            INT NOT NULL DEFAULT 0 CHECK (depth >= 0),
    FOREIGN KEY (parent_folder_id) REFERENCES Folder(folder_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (repo_id) REFERENCES Repository(repo_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    UNIQUE (repo_id, folder_path)
) ENGINE=InnoDB;

-- File depends on Folder, Repository, and Language

CREATE TABLE File (
    file_id            INT AUTO_INCREMENT PRIMARY KEY,
    folder_id          INT NOT NULL,
    repo_id            INT NOT NULL,
    language_id        INT,
    file_path          VARCHAR(1000) NOT NULL,
    file_name          VARCHAR(255) NOT NULL,
    size_bytes         INT NOT NULL DEFAULT 0 CHECK (size_bytes >= 0),
    line_count         INT NOT NULL DEFAULT 0 CHECK (line_count >= 0),
    comment_line_count INT NOT NULL DEFAULT 0 CHECK (comment_line_count >= 0),
    code_line_count    INT NOT NULL DEFAULT 0 CHECK (code_line_count >= 0),
    FOREIGN KEY (folder_id) REFERENCES Folder(folder_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (repo_id) REFERENCES Repository(repo_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (language_id) REFERENCES Language(language_id)
        ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB;

-- Library depends on License

CREATE TABLE Library (
    library_id INT AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(255) NOT NULL,
    version    VARCHAR(100),
    ecosystem  VARCHAR(100),
    license_id INT,
    FOREIGN KEY (license_id) REFERENCES License(license_id)
        ON DELETE SET NULL ON UPDATE CASCADE,
    UNIQUE (name, version, ecosystem)
) ENGINE=InnoDB;

-- Junction tables

CREATE TABLE Contribution (
    repo_id       INT NOT NULL,
    user_id       INT NOT NULL,
    commit_count  INT NOT NULL DEFAULT 0 CHECK (commit_count >= 0),
    lines_added   INT NOT NULL DEFAULT 0 CHECK (lines_added >= 0),
    lines_deleted INT NOT NULL DEFAULT 0 CHECK (lines_deleted >= 0),
    PRIMARY KEY (repo_id, user_id),
    FOREIGN KEY (repo_id) REFERENCES Repository(repo_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (user_id) REFERENCES Contributor(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE FileDependency (
    file_id          INT NOT NULL,
    library_id       INT NOT NULL,
    import_statement VARCHAR(500) NOT NULL,
    PRIMARY KEY (file_id, library_id),
    FOREIGN KEY (file_id) REFERENCES File(file_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (library_id) REFERENCES Library(library_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE RepoTag (
    repo_id INT NOT NULL,
    tag_id  INT NOT NULL,
    PRIMARY KEY (repo_id, tag_id),
    FOREIGN KEY (repo_id) REFERENCES Repository(repo_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES Tag(tag_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE RepoLanguage (
    repo_id     INT NOT NULL,
    language_id INT NOT NULL,
    byte_count  BIGINT NOT NULL DEFAULT 0 CHECK (byte_count >= 0),
    file_count  INT NOT NULL DEFAULT 0 CHECK (file_count >= 0),
    is_primary  BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (repo_id, language_id),
    FOREIGN KEY (repo_id) REFERENCES Repository(repo_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (language_id) REFERENCES Language(language_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE ContributorLanguage (
    user_id     INT NOT NULL,
    language_id INT NOT NULL,
    repo_count  INT NOT NULL DEFAULT 0 CHECK (repo_count >= 0),
    PRIMARY KEY (user_id, language_id),
    FOREIGN KEY (user_id) REFERENCES Contributor(user_id)
        ON DELETE CASCADE ON UPDATE CASCADE,
    FOREIGN KEY (language_id) REFERENCES Language(language_id)
        ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

-- Indexes for common query patterns
CREATE INDEX idx_file_repo ON File(repo_id);
CREATE INDEX idx_file_language ON File(language_id);
CREATE INDEX idx_folder_repo ON Folder(repo_id);
CREATE INDEX idx_folder_parent ON Folder(parent_folder_id);
CREATE INDEX idx_repo_stars ON Repository(stars);
CREATE INDEX idx_repo_license ON Repository(license_id);
CREATE INDEX idx_library_license ON Library(license_id);
CREATE INDEX idx_contributor_followers ON Contributor(followers);
