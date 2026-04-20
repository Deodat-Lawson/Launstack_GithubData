-- ============================================================
-- Code Data Enrichment Engine - queries.sql
-- 15 representative SQL queries for Phase III.
-- Timothy Lin, 601.315, tlin56@jh.edu
--
-- Each query is preceded by a comment stating the English
-- question, and is separated by a delimiter line.
-- Run on db.cs.jhu.edu after setup.sql + load.sql.
-- ============================================================


-- ------------------------------------------------------------
-- Q1. What are the 10 most-starred repositories, together with
--     their license (SPDX id) and primary language?
-- ------------------------------------------------------------
SELECT  r.name                AS repo_name,
        r.stars,
        r.fork_count,
        COALESCE(l.spdx_identifier, 'UNLICENSED') AS license,
        lang.name             AS primary_language
FROM    Repository r
LEFT JOIN License  l    ON r.license_id = l.license_id
LEFT JOIN RepoLanguage rl
       ON  rl.repo_id    = r.repo_id
       AND rl.is_primary = TRUE
LEFT JOIN Language lang ON lang.language_id = rl.language_id
ORDER BY r.stars DESC
LIMIT 10;


-- ------------------------------------------------------------
-- Q2. Across every repository in the database, how are total
--     bytes of code distributed across programming languages?
--     (Top 10 languages by total byte count.)
-- ------------------------------------------------------------
SELECT  lang.name           AS language,
        SUM(rl.byte_count)  AS total_bytes,
        SUM(rl.file_count)  AS total_files,
        COUNT(DISTINCT rl.repo_id) AS num_repos
FROM    RepoLanguage rl
JOIN    Language     lang ON lang.language_id = rl.language_id
GROUP BY lang.language_id, lang.name
ORDER BY total_bytes DESC
LIMIT 10;


-- ------------------------------------------------------------
-- Q3. What is the distribution of licenses across repositories?
--     (How many repositories use each license?)
-- ------------------------------------------------------------
SELECT  COALESCE(l.spdx_identifier, 'UNLICENSED') AS license,
        COALESCE(l.name, 'No license declared')   AS license_name,
        COUNT(*)        AS repo_count,
        ROUND(100.0 * COUNT(*) /
              (SELECT COUNT(*) FROM Repository), 2) AS pct_of_repos
FROM    Repository r
LEFT JOIN License l ON l.license_id = r.license_id
GROUP BY l.license_id, l.spdx_identifier, l.name
ORDER BY repo_count DESC;


-- ------------------------------------------------------------
-- Q4. Who are the top 10 contributors across all repositories
--     ranked by total commits?  Also report the number of
--     distinct repositories they have contributed to.
-- ------------------------------------------------------------
SELECT  c.username,
        c.followers,
        SUM(co.commit_count)         AS total_commits,
        SUM(co.lines_added)          AS total_lines_added,
        SUM(co.lines_deleted)        AS total_lines_deleted,
        COUNT(DISTINCT co.repo_id)   AS repos_contributed_to
FROM    Contributor  c
JOIN    Contribution co ON co.user_id = c.user_id
GROUP BY c.user_id, c.username, c.followers
ORDER BY total_commits DESC
LIMIT 10;


-- ------------------------------------------------------------
-- Q5. What are the 20 most imported libraries, broken down by
--     ecosystem (pypi / npm / go / maven ...)?
-- ------------------------------------------------------------
SELECT  lib.ecosystem,
        lib.name                     AS library,
        COUNT(*)                     AS import_count,
        COUNT(DISTINCT fd.file_id)   AS files_using_it,
        COUNT(DISTINCT f.repo_id)    AS repos_using_it
FROM    FileDependency fd
JOIN    Library        lib ON lib.library_id = fd.library_id
JOIN    File           f   ON f.file_id      = fd.file_id
GROUP BY lib.library_id, lib.ecosystem, lib.name
ORDER BY import_count DESC
LIMIT 20;


-- ------------------------------------------------------------
-- Q6. Find all repositories tagged with a user-supplied topic,
--     e.g. 'llm', 'machine-learning', or 'research'.  (The
--     interface passes :tag as a parameter.)
-- ------------------------------------------------------------
SELECT  r.name,
        r.url,
        r.stars,
        r.description,
        GROUP_CONCAT(t2.name ORDER BY t2.name SEPARATOR ', ')
                             AS all_tags
FROM    Repository r
JOIN    RepoTag    rt  ON rt.repo_id = r.repo_id
JOIN    Tag        t   ON t.tag_id    = rt.tag_id
JOIN    RepoTag    rt2 ON rt2.repo_id = r.repo_id
JOIN    Tag        t2  ON t2.tag_id   = rt2.tag_id
WHERE   LOWER(t.name) IN ('llm', 'machine-learning', 'research')
GROUP BY r.repo_id, r.name, r.url, r.stars, r.description
ORDER BY r.stars DESC;


-- ------------------------------------------------------------
-- Q7. Which repositories are the largest in terms of source
--     files and total lines of code?
-- ------------------------------------------------------------
SELECT  r.name,
        COUNT(f.file_id)         AS num_files,
        SUM(f.line_count)        AS total_lines,
        SUM(f.code_line_count)   AS total_code_lines,
        SUM(f.comment_line_count) AS total_comment_lines,
        ROUND(AVG(f.line_count), 1) AS avg_lines_per_file
FROM    Repository r
JOIN    File       f ON f.repo_id = r.repo_id
GROUP BY r.repo_id, r.name
ORDER BY total_lines DESC
LIMIT 15;


-- ------------------------------------------------------------
-- Q8. Full profile for a single repository (parameter :repo_id):
--     top contributors, language breakdown, and tags.  Returned
--     as three result sets joined by the interface.
-- ------------------------------------------------------------
-- Q8a -- top contributors for the chosen repo
SELECT  c.username,
        co.commit_count,
        co.lines_added,
        co.lines_deleted
FROM    Contribution co
JOIN    Contributor  c ON c.user_id = co.user_id
WHERE   co.repo_id = :repo_id
ORDER BY co.commit_count DESC
LIMIT 10;

-- Q8b -- language byte breakdown for the chosen repo
SELECT  lang.name           AS language,
        rl.byte_count,
        rl.file_count,
        rl.is_primary
FROM    RepoLanguage rl
JOIN    Language     lang ON lang.language_id = rl.language_id
WHERE   rl.repo_id = :repo_id
ORDER BY rl.byte_count DESC;

-- Q8c -- topic tags for the chosen repo
SELECT  t.name AS tag
FROM    RepoTag rt
JOIN    Tag     t ON t.tag_id = rt.tag_id
WHERE   rt.repo_id = :repo_id
ORDER BY t.name;


-- ------------------------------------------------------------
-- Q9. Which files depend on the most distinct libraries?
--     (Top 20 "heaviest" files by dependency count.)
-- ------------------------------------------------------------
SELECT  r.name                   AS repo,
        f.file_path,
        f.line_count,
        COUNT(fd.library_id)     AS num_dependencies
FROM    File           f
JOIN    FileDependency fd ON fd.file_id = f.file_id
JOIN    Repository     r  ON r.repo_id   = f.repo_id
GROUP BY f.file_id, r.name, f.file_path, f.line_count
ORDER BY num_dependencies DESC
LIMIT 20;


-- ------------------------------------------------------------
-- Q10. Who are the most "polyglot" contributors -- that is,
--      proficient in the most distinct programming languages?
-- ------------------------------------------------------------
SELECT  c.username,
        COUNT(DISTINCT cl.language_id) AS num_languages,
        SUM(cl.repo_count)             AS repo_language_pairs,
        GROUP_CONCAT(lang.name ORDER BY lang.name SEPARATOR ', ')
                                       AS languages
FROM    Contributor         c
JOIN    ContributorLanguage cl   ON cl.user_id = c.user_id
JOIN    Language            lang ON lang.language_id = cl.language_id
GROUP BY c.user_id, c.username
HAVING  num_languages >= 2
ORDER BY num_languages DESC, repo_language_pairs DESC
LIMIT 15;


-- ------------------------------------------------------------
-- Q11. How many repositories were created per calendar year?
--      (Feeds the line chart on the Timeline page.)
-- ------------------------------------------------------------
SELECT  YEAR(created_date) AS year,
        COUNT(*)           AS repos_created,
        ROUND(AVG(stars))  AS avg_stars,
        SUM(stars)         AS total_stars
FROM    Repository
WHERE   created_date IS NOT NULL
GROUP BY YEAR(created_date)
ORDER BY year;


-- ------------------------------------------------------------
-- Q12. For each language, what is the average comment-to-code
--      ratio across all source files written in that language?
--      (Measures how heavily commented code tends to be.)
-- ------------------------------------------------------------
SELECT  lang.name            AS language,
        COUNT(f.file_id)     AS num_files,
        ROUND(AVG( CASE WHEN f.code_line_count > 0
                        THEN f.comment_line_count / f.code_line_count
                        ELSE 0 END ), 4) AS avg_comment_ratio,
        ROUND(SUM(f.comment_line_count) /
              NULLIF(SUM(f.code_line_count), 0), 4) AS overall_ratio
FROM    File     f
JOIN    Language lang ON lang.language_id = f.language_id
WHERE   f.code_line_count > 0
GROUP BY lang.language_id, lang.name
HAVING  num_files >= 5
ORDER BY avg_comment_ratio DESC;


-- ------------------------------------------------------------
-- Q13. Which pairs of libraries are most frequently imported
--      together in the same source file?  (Library co-occurrence
--      -- a simple knowledge-discovery query.)
-- ------------------------------------------------------------
SELECT  lib_a.name AS library_a,
        lib_b.name AS library_b,
        lib_a.ecosystem,
        COUNT(*)   AS co_occurrences
FROM    FileDependency fd_a
JOIN    FileDependency fd_b
       ON  fd_a.file_id    = fd_b.file_id
       AND fd_a.library_id < fd_b.library_id
JOIN    Library        lib_a ON lib_a.library_id = fd_a.library_id
JOIN    Library        lib_b ON lib_b.library_id = fd_b.library_id
WHERE   lib_a.ecosystem = lib_b.ecosystem
GROUP BY lib_a.library_id, lib_b.library_id,
         lib_a.name, lib_b.name, lib_a.ecosystem
HAVING  co_occurrences >= 3
ORDER BY co_occurrences DESC
LIMIT 25;


-- ------------------------------------------------------------
-- Q14. Which folders are the largest -- containing the most
--      direct files -- and how deep are they in their repo?
-- ------------------------------------------------------------
SELECT  r.name                AS repo,
        fo.folder_path,
        fo.depth,
        COUNT(f.file_id)      AS num_files_in_folder,
        SUM(f.size_bytes)     AS total_bytes
FROM    Folder      fo
JOIN    Repository  r ON r.repo_id = fo.repo_id
LEFT JOIN File      f ON f.folder_id = fo.folder_id
GROUP BY fo.folder_id, r.name, fo.folder_path, fo.depth
HAVING  num_files_in_folder > 0
ORDER BY num_files_in_folder DESC
LIMIT 20;


-- ------------------------------------------------------------
-- Q15. Compare OSI-approved vs non-OSI (and unlicensed) repos:
--      how many repos, average stars, average forks, and average
--      contributor count fall in each bucket?
-- ------------------------------------------------------------
SELECT  CASE
          WHEN l.license_id IS NULL THEN 'Unlicensed'
          WHEN l.is_osi_approved    THEN 'OSI-approved'
          ELSE 'Not OSI-approved'
        END                           AS license_bucket,
        COUNT(*)                      AS num_repos,
        ROUND(AVG(r.stars))           AS avg_stars,
        ROUND(AVG(r.fork_count))      AS avg_forks,
        ROUND(AVG(contribs.n_contribs), 1) AS avg_contributors
FROM    Repository r
LEFT JOIN License  l ON l.license_id = r.license_id
LEFT JOIN (
    SELECT repo_id, COUNT(*) AS n_contribs
    FROM   Contribution
    GROUP BY repo_id
) contribs ON contribs.repo_id = r.repo_id
GROUP BY license_bucket
ORDER BY num_repos DESC;
