// Package handlers contains the HTTP handlers for each of the
// 11 menu options of the Phase III interface.  Each handler
// runs one or more SQL queries (cross-referenced to queries.sql)
// and renders a template under templates/.
package handlers

import (
	"database/sql"
	"encoding/json"
	"fmt"
	"html/template"
	"log"
	"net/http"
	"path/filepath"
	"strconv"
	"strings"
)

// Handler owns the *sql.DB and the parsed templates.
type Handler struct {
	db   *sql.DB
	tmpl *template.Template
}

// New parses every .html template under templates/ so they share
// a single template cache and may reference each other via the
// named "head"/"foot" blocks defined in layout.html.
//
// The templates/ directory is resolved relative to the current
// working directory, so the server should be started from the
// phase3/ project root (`go run ./cmd/server`).
func New(db *sql.DB) *Handler {
	pattern := filepath.Join("templates", "*.html")
	t, err := template.New("").Funcs(funcs).ParseGlob(pattern)
	if err != nil {
		log.Fatalf("parsing templates at %q: %v "+
			"(run the server from the phase3/ project root)",
			pattern, err)
	}
	return &Handler{db: db, tmpl: t}
}

// funcs is a small set of helpers usable inside html/template.
var funcs = template.FuncMap{
	"add1":   func(i int) int { return i + 1 },
	"toJSON": func(v any) (template.JS, error) {
		b, err := json.Marshal(v)
		return template.JS(b), err
	},
	"commaSep": func(ss []string) string { return strings.Join(ss, ", ") },
}

// render executes the named base template with the given data.
func (h *Handler) render(w http.ResponseWriter, name string, data any) {
	w.Header().Set("Content-Type", "text/html; charset=utf-8")
	if err := h.tmpl.ExecuteTemplate(w, name, data); err != nil {
		log.Printf("template %s: %v", name, err)
		http.Error(w, "template error", http.StatusInternalServerError)
	}
}

// fail writes a 500 with the sql error and logs it.
func (h *Handler) fail(w http.ResponseWriter, err error) {
	log.Printf("query error: %v", err)
	http.Error(w, "database error: "+err.Error(), http.StatusInternalServerError)
}

// ------------------------------------------------------------
// Page: "/" -- the landing menu.
// ------------------------------------------------------------

type menuItem struct {
	Title, Desc, Href string
	Queries           string // e.g. "Q1, Q7"
}

var menu = []menuItem{
	{"Top Repositories", "Most-starred repos and largest repos by LOC.",
		"/top-repos", "Q1 + Q7"},
	{"Language Analytics", "Byte distribution across languages and avg comment/code ratio.",
		"/languages", "Q2 + Q12"},
	{"License Analytics", "License distribution and OSI-approved comparison.",
		"/licenses", "Q3 + Q15"},
	{"Top Contributors", "Most active contributors ranked by commits.",
		"/top-contributors", "Q4"},
	{"Library Analytics", "Most-imported libraries + library co-occurrence.",
		"/libraries", "Q5 + Q13"},
	{"Browse by Tag", "Filter repositories by topic tag (e.g. llm, research).",
		"/browse-by-tag", "Q6"},
	{"Repository Deep-Dive", "Pick a repo; see its contributors, languages, tags.",
		"/repo", "Q8"},
	{"File Complexity", "Files with the most library dependencies.",
		"/file-complexity", "Q9"},
	{"Polyglot Contributors", "Contributors proficient in the most languages.",
		"/polyglot", "Q10"},
	{"Timeline", "Repositories created per year.",
		"/timeline", "Q11"},
	{"Folder Structure", "Folders that hold the most files (with depth).",
		"/folders", "Q14"},
}

func (h *Handler) Index(w http.ResponseWriter, r *http.Request) {
	if r.URL.Path != "/" {
		http.NotFound(w, r)
		return
	}
	h.render(w, "index.html", map[string]any{"Menu": menu})
}

// ------------------------------------------------------------
// /top-repos -- Q1 + Q7
// ------------------------------------------------------------

type topRepo struct {
	Name, License, Language string
	Stars, Forks            int
}
type biggestRepo struct {
	Name                                                  string
	NumFiles, TotalLines, CodeLines, CommentLines         int
	AvgLinesPerFile                                       float64
}

func (h *Handler) TopRepos(w http.ResponseWriter, r *http.Request) {
	// Q1
	rows, err := h.db.Query(`
		SELECT  r.name, r.stars, r.fork_count,
		        COALESCE(l.spdx_identifier,'UNLICENSED'),
		        COALESCE(lang.name,'(unknown)')
		FROM    Repository r
		LEFT JOIN License  l   ON r.license_id = l.license_id
		LEFT JOIN RepoLanguage rl
		       ON rl.repo_id = r.repo_id AND rl.is_primary = TRUE
		LEFT JOIN Language lang ON lang.language_id = rl.language_id
		ORDER BY r.stars DESC
		LIMIT 10`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var top []topRepo
	for rows.Next() {
		var t topRepo
		if err := rows.Scan(&t.Name, &t.Stars, &t.Forks, &t.License, &t.Language); err != nil {
			h.fail(w, err); return
		}
		top = append(top, t)
	}

	// Q7
	rows2, err := h.db.Query(`
		SELECT  r.name,
		        COUNT(f.file_id),
		        COALESCE(SUM(f.line_count),0),
		        COALESCE(SUM(f.code_line_count),0),
		        COALESCE(SUM(f.comment_line_count),0),
		        ROUND(AVG(f.line_count),1)
		FROM    Repository r
		JOIN    File       f ON f.repo_id = r.repo_id
		GROUP BY r.repo_id, r.name
		ORDER BY SUM(f.line_count) DESC
		LIMIT 15`)
	if err != nil { h.fail(w, err); return }
	defer rows2.Close()
	var big []biggestRepo
	for rows2.Next() {
		var b biggestRepo
		if err := rows2.Scan(&b.Name, &b.NumFiles, &b.TotalLines, &b.CodeLines, &b.CommentLines, &b.AvgLinesPerFile); err != nil {
			h.fail(w, err); return
		}
		big = append(big, b)
	}

	// Build chart payload (top 10 by stars).
	labels, stars := make([]string, 0, len(top)), make([]int, 0, len(top))
	for _, t := range top {
		labels = append(labels, t.Name)
		stars = append(stars, t.Stars)
	}

	h.render(w, "top_repos.html", map[string]any{
		"Top":    top,
		"Big":    big,
		"Labels": labels,
		"Stars":  stars,
	})
}

// ------------------------------------------------------------
// /languages -- Q2 + Q12
// ------------------------------------------------------------

type langRow struct {
	Language                        string
	TotalBytes, TotalFiles, NumRepos int64
}
type commentRatioRow struct {
	Language                        string
	NumFiles                        int
	AvgCommentRatio, OverallRatio   float64
}

func (h *Handler) Languages(w http.ResponseWriter, r *http.Request) {
	// Q2
	rows, err := h.db.Query(`
		SELECT  lang.name,
		        SUM(rl.byte_count), SUM(rl.file_count),
		        COUNT(DISTINCT rl.repo_id)
		FROM    RepoLanguage rl
		JOIN    Language lang ON lang.language_id = rl.language_id
		GROUP BY lang.language_id, lang.name
		ORDER BY SUM(rl.byte_count) DESC
		LIMIT 10`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var langs []langRow
	for rows.Next() {
		var l langRow
		if err := rows.Scan(&l.Language, &l.TotalBytes, &l.TotalFiles, &l.NumRepos); err != nil {
			h.fail(w, err); return
		}
		langs = append(langs, l)
	}

	// Q12
	rows2, err := h.db.Query(`
		SELECT  lang.name, COUNT(f.file_id),
		        ROUND(AVG(CASE WHEN f.code_line_count>0
		                       THEN f.comment_line_count/f.code_line_count
		                       ELSE 0 END), 4),
		        ROUND(SUM(f.comment_line_count)/NULLIF(SUM(f.code_line_count),0), 4)
		FROM    File f
		JOIN    Language lang ON lang.language_id = f.language_id
		WHERE   f.code_line_count > 0
		GROUP BY lang.language_id, lang.name
		HAVING  COUNT(f.file_id) >= 5
		ORDER BY 3 DESC`)
	if err != nil { h.fail(w, err); return }
	defer rows2.Close()
	var ratios []commentRatioRow
	for rows2.Next() {
		var c commentRatioRow
		var overall sql.NullFloat64
		if err := rows2.Scan(&c.Language, &c.NumFiles, &c.AvgCommentRatio, &overall); err != nil {
			h.fail(w, err); return
		}
		if overall.Valid { c.OverallRatio = overall.Float64 }
		ratios = append(ratios, c)
	}

	// Chart payload for bytes-per-language bar chart.
	labels, bytes := make([]string, 0, len(langs)), make([]int64, 0, len(langs))
	for _, l := range langs {
		labels = append(labels, l.Language)
		bytes = append(bytes, l.TotalBytes)
	}
	// Chart payload for comment-ratio bar chart.
	rLabels, rVals := make([]string, 0, len(ratios)), make([]float64, 0, len(ratios))
	for _, c := range ratios {
		rLabels = append(rLabels, c.Language)
		rVals = append(rVals, c.AvgCommentRatio)
	}

	h.render(w, "languages.html", map[string]any{
		"Langs":          langs,
		"Ratios":         ratios,
		"ByteLabels":     labels,
		"ByteValues":     bytes,
		"RatioLabels":    rLabels,
		"RatioValues":    rVals,
	})
}

// ------------------------------------------------------------
// /licenses -- Q3 + Q15
// ------------------------------------------------------------

type licenseDist struct {
	License, Name string
	RepoCount     int
	Pct           float64
}
type osiBucket struct {
	Bucket                          string
	NumRepos                        int
	AvgStars, AvgForks              float64
	AvgContribs                     sql.NullFloat64
}

func (h *Handler) Licenses(w http.ResponseWriter, r *http.Request) {
	// Q3
	rows, err := h.db.Query(`
		SELECT  COALESCE(l.spdx_identifier,'UNLICENSED'),
		        COALESCE(l.name,'No license declared'),
		        COUNT(*),
		        ROUND(100.0*COUNT(*)/(SELECT COUNT(*) FROM Repository), 2)
		FROM    Repository r
		LEFT JOIN License l ON l.license_id = r.license_id
		GROUP BY l.license_id, l.spdx_identifier, l.name
		ORDER BY 3 DESC`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var dist []licenseDist
	for rows.Next() {
		var d licenseDist
		if err := rows.Scan(&d.License, &d.Name, &d.RepoCount, &d.Pct); err != nil {
			h.fail(w, err); return
		}
		dist = append(dist, d)
	}

	// Q15
	rows2, err := h.db.Query(`
		SELECT
		    CASE
		      WHEN l.license_id IS NULL THEN 'Unlicensed'
		      WHEN l.is_osi_approved    THEN 'OSI-approved'
		      ELSE 'Not OSI-approved'
		    END,
		    COUNT(*), ROUND(AVG(r.stars),1), ROUND(AVG(r.fork_count),1),
		    ROUND(AVG(contribs.n_contribs),1)
		FROM Repository r
		LEFT JOIN License l ON l.license_id = r.license_id
		LEFT JOIN (
		    SELECT repo_id, COUNT(*) AS n_contribs
		    FROM   Contribution GROUP BY repo_id
		) contribs ON contribs.repo_id = r.repo_id
		GROUP BY 1
		ORDER BY 2 DESC`)
	if err != nil { h.fail(w, err); return }
	defer rows2.Close()
	var buckets []osiBucket
	for rows2.Next() {
		var b osiBucket
		if err := rows2.Scan(&b.Bucket, &b.NumRepos, &b.AvgStars, &b.AvgForks, &b.AvgContribs); err != nil {
			h.fail(w, err); return
		}
		buckets = append(buckets, b)
	}

	// Pie-chart payload.
	pieLabels, pieValues := make([]string, 0), make([]int, 0)
	for _, d := range dist {
		pieLabels = append(pieLabels, d.License)
		pieValues = append(pieValues, d.RepoCount)
	}

	h.render(w, "licenses.html", map[string]any{
		"Dist":      dist,
		"Buckets":   buckets,
		"PieLabels": pieLabels,
		"PieValues": pieValues,
	})
}

// ------------------------------------------------------------
// /top-contributors -- Q4
// ------------------------------------------------------------

type topContrib struct {
	Username                               string
	Followers, Commits, Added, Deleted     int
	ReposContributed                       int
}

func (h *Handler) TopContributors(w http.ResponseWriter, r *http.Request) {
	rows, err := h.db.Query(`
		SELECT  c.username, c.followers,
		        SUM(co.commit_count), SUM(co.lines_added),
		        SUM(co.lines_deleted), COUNT(DISTINCT co.repo_id)
		FROM    Contributor c
		JOIN    Contribution co ON co.user_id = c.user_id
		GROUP BY c.user_id, c.username, c.followers
		ORDER BY SUM(co.commit_count) DESC
		LIMIT 10`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var tc []topContrib
	for rows.Next() {
		var t topContrib
		if err := rows.Scan(&t.Username, &t.Followers, &t.Commits,
			&t.Added, &t.Deleted, &t.ReposContributed); err != nil {
			h.fail(w, err); return
		}
		tc = append(tc, t)
	}
	labels, vals := make([]string, 0, len(tc)), make([]int, 0, len(tc))
	for _, t := range tc {
		labels = append(labels, t.Username)
		vals = append(vals, t.Commits)
	}
	h.render(w, "top_contributors.html", map[string]any{
		"Contribs": tc,
		"Labels":   labels,
		"Values":   vals,
	})
}

// ------------------------------------------------------------
// /libraries -- Q5 + Q13
// ------------------------------------------------------------

type topLib struct {
	Ecosystem, Library                string
	ImportCount, FilesUsingIt, ReposUsingIt int
}
type libPair struct {
	LibA, LibB, Ecosystem string
	Cooc                  int
}

func (h *Handler) Libraries(w http.ResponseWriter, r *http.Request) {
	// Q5
	rows, err := h.db.Query(`
		SELECT  lib.ecosystem, lib.name, COUNT(*),
		        COUNT(DISTINCT fd.file_id), COUNT(DISTINCT f.repo_id)
		FROM    FileDependency fd
		JOIN    Library lib ON lib.library_id = fd.library_id
		JOIN    File    f   ON f.file_id = fd.file_id
		GROUP BY lib.library_id, lib.ecosystem, lib.name
		ORDER BY COUNT(*) DESC
		LIMIT 20`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var libs []topLib
	for rows.Next() {
		var l topLib
		if err := rows.Scan(&l.Ecosystem, &l.Library, &l.ImportCount,
			&l.FilesUsingIt, &l.ReposUsingIt); err != nil {
			h.fail(w, err); return
		}
		libs = append(libs, l)
	}

	// Q13
	rows2, err := h.db.Query(`
		SELECT  la.name, lb.name, la.ecosystem, COUNT(*)
		FROM    FileDependency fda
		JOIN    FileDependency fdb
		       ON fda.file_id = fdb.file_id
		      AND fda.library_id < fdb.library_id
		JOIN    Library la ON la.library_id = fda.library_id
		JOIN    Library lb ON lb.library_id = fdb.library_id
		WHERE   la.ecosystem = lb.ecosystem
		GROUP BY la.library_id, lb.library_id, la.name, lb.name, la.ecosystem
		HAVING  COUNT(*) >= 3
		ORDER BY COUNT(*) DESC
		LIMIT 25`)
	if err != nil { h.fail(w, err); return }
	defer rows2.Close()
	var pairs []libPair
	for rows2.Next() {
		var p libPair
		if err := rows2.Scan(&p.LibA, &p.LibB, &p.Ecosystem, &p.Cooc); err != nil {
			h.fail(w, err); return
		}
		pairs = append(pairs, p)
	}

	labels, vals := make([]string, 0, len(libs)), make([]int, 0, len(libs))
	for _, l := range libs {
		labels = append(labels, fmt.Sprintf("%s (%s)", l.Library, l.Ecosystem))
		vals = append(vals, l.ImportCount)
	}

	h.render(w, "libraries.html", map[string]any{
		"Libs":   libs,
		"Pairs":  pairs,
		"Labels": labels,
		"Values": vals,
	})
}

// ------------------------------------------------------------
// /browse-by-tag -- Q6
// ------------------------------------------------------------

type repoTagHit struct {
	Name, URL, Description, AllTags string
	Stars                           int
}

func (h *Handler) BrowseByTag(w http.ResponseWriter, r *http.Request) {
	tag := strings.ToLower(strings.TrimSpace(r.URL.Query().Get("tag")))

	// Build the tag picker list.
	tagRows, err := h.db.Query(`
		SELECT t.name, COUNT(rt.repo_id)
		FROM   Tag t LEFT JOIN RepoTag rt ON rt.tag_id = t.tag_id
		GROUP BY t.tag_id, t.name
		ORDER BY 2 DESC LIMIT 30`)
	if err != nil { h.fail(w, err); return }
	defer tagRows.Close()
	type tagCount struct{ Name string; N int }
	var allTags []tagCount
	for tagRows.Next() {
		var tc tagCount
		if err := tagRows.Scan(&tc.Name, &tc.N); err != nil { h.fail(w, err); return }
		allTags = append(allTags, tc)
	}

	var hits []repoTagHit
	if tag != "" {
		rows, err := h.db.Query(`
			SELECT  r.name, r.url, r.stars, COALESCE(r.description,''),
			        GROUP_CONCAT(DISTINCT t2.name ORDER BY t2.name SEPARATOR ', ')
			FROM    Repository r
			JOIN    RepoTag rt  ON rt.repo_id  = r.repo_id
			JOIN    Tag     t   ON t.tag_id    = rt.tag_id
			JOIN    RepoTag rt2 ON rt2.repo_id = r.repo_id
			JOIN    Tag     t2  ON t2.tag_id   = rt2.tag_id
			WHERE   LOWER(t.name) = ?
			GROUP BY r.repo_id, r.name, r.url, r.stars, r.description
			ORDER BY r.stars DESC`, tag)
		if err != nil { h.fail(w, err); return }
		defer rows.Close()
		for rows.Next() {
			var h2 repoTagHit
			if err := rows.Scan(&h2.Name, &h2.URL, &h2.Stars, &h2.Description, &h2.AllTags); err != nil {
				h.fail(w, err); return
			}
			hits = append(hits, h2)
		}
	}

	h.render(w, "browse_by_tag.html", map[string]any{
		"Tag":     tag,
		"AllTags": allTags,
		"Hits":    hits,
	})
}

// ------------------------------------------------------------
// /repo -- Q8 (repository deep-dive; three sub-queries)
// ------------------------------------------------------------

type repoInfo struct {
	ID                               int
	Name, URL, Description, License  string
	Stars, Forks                     int
}
type repoContrib struct {
	Username                  string
	Commits, Added, Deleted   int
}
type repoLang struct {
	Language          string
	ByteCount, Files  int64
	IsPrimary         bool
}

func (h *Handler) RepoDetail(w http.ResponseWriter, r *http.Request) {
	idStr := r.URL.Query().Get("id")

	// Build a select-list of repos for the picker.
	pickRows, err := h.db.Query(`SELECT repo_id, name, stars FROM Repository ORDER BY stars DESC`)
	if err != nil { h.fail(w, err); return }
	defer pickRows.Close()
	type option struct{ ID int; Name string; Stars int }
	var options []option
	for pickRows.Next() {
		var o option
		if err := pickRows.Scan(&o.ID, &o.Name, &o.Stars); err != nil { h.fail(w, err); return }
		options = append(options, o)
	}

	if idStr == "" {
		h.render(w, "repo.html", map[string]any{"Options": options})
		return
	}
	id, err := strconv.Atoi(idStr)
	if err != nil { http.Error(w, "bad id", http.StatusBadRequest); return }

	// Repo metadata
	var info repoInfo
	info.ID = id
	err = h.db.QueryRow(`
		SELECT r.name, r.url, COALESCE(r.description,''), r.stars, r.fork_count,
		       COALESCE(l.spdx_identifier,'UNLICENSED')
		FROM   Repository r
		LEFT JOIN License l ON l.license_id = r.license_id
		WHERE  r.repo_id = ?`, id).Scan(
		&info.Name, &info.URL, &info.Description, &info.Stars, &info.Forks, &info.License)
	if err != nil { h.fail(w, err); return }

	// Q8a
	rows, err := h.db.Query(`
		SELECT c.username, co.commit_count, co.lines_added, co.lines_deleted
		FROM   Contribution co
		JOIN   Contributor  c ON c.user_id = co.user_id
		WHERE  co.repo_id = ?
		ORDER BY co.commit_count DESC
		LIMIT 10`, id)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var contribs []repoContrib
	for rows.Next() {
		var rc repoContrib
		if err := rows.Scan(&rc.Username, &rc.Commits, &rc.Added, &rc.Deleted); err != nil {
			h.fail(w, err); return
		}
		contribs = append(contribs, rc)
	}

	// Q8b
	rows2, err := h.db.Query(`
		SELECT lang.name, rl.byte_count, rl.file_count, rl.is_primary
		FROM   RepoLanguage rl
		JOIN   Language lang ON lang.language_id = rl.language_id
		WHERE  rl.repo_id = ?
		ORDER BY rl.byte_count DESC`, id)
	if err != nil { h.fail(w, err); return }
	defer rows2.Close()
	var langs []repoLang
	for rows2.Next() {
		var rl repoLang
		if err := rows2.Scan(&rl.Language, &rl.ByteCount, &rl.Files, &rl.IsPrimary); err != nil {
			h.fail(w, err); return
		}
		langs = append(langs, rl)
	}

	// Q8c
	rows3, err := h.db.Query(`
		SELECT t.name FROM RepoTag rt
		JOIN Tag t ON t.tag_id = rt.tag_id
		WHERE rt.repo_id = ? ORDER BY t.name`, id)
	if err != nil { h.fail(w, err); return }
	defer rows3.Close()
	var tags []string
	for rows3.Next() {
		var s string
		if err := rows3.Scan(&s); err != nil { h.fail(w, err); return }
		tags = append(tags, s)
	}

	// Chart data for language pie.
	labels, vals := make([]string, 0, len(langs)), make([]int64, 0, len(langs))
	for _, l := range langs {
		labels = append(labels, l.Language)
		vals = append(vals, l.ByteCount)
	}

	h.render(w, "repo.html", map[string]any{
		"Options":  options,
		"Selected": true,
		"Info":     info,
		"Contribs": contribs,
		"Langs":    langs,
		"Tags":     tags,
		"Labels":   labels,
		"Values":   vals,
	})
}

// ------------------------------------------------------------
// /file-complexity -- Q9
// ------------------------------------------------------------

type fileHeavy struct {
	Repo, FilePath  string
	LineCount, Deps int
}

func (h *Handler) FileComplexity(w http.ResponseWriter, r *http.Request) {
	rows, err := h.db.Query(`
		SELECT r.name, f.file_path, f.line_count, COUNT(fd.library_id)
		FROM   File f
		JOIN   FileDependency fd ON fd.file_id = f.file_id
		JOIN   Repository r      ON r.repo_id  = f.repo_id
		GROUP BY f.file_id, r.name, f.file_path, f.line_count
		ORDER BY 4 DESC
		LIMIT 20`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var files []fileHeavy
	for rows.Next() {
		var f fileHeavy
		if err := rows.Scan(&f.Repo, &f.FilePath, &f.LineCount, &f.Deps); err != nil {
			h.fail(w, err); return
		}
		files = append(files, f)
	}
	h.render(w, "file_complexity.html", map[string]any{"Files": files})
}

// ------------------------------------------------------------
// /polyglot -- Q10
// ------------------------------------------------------------

type polyglotRow struct {
	Username                  string
	NumLanguages, RepoLangPairs int
	Languages                 string
}

func (h *Handler) Polyglot(w http.ResponseWriter, r *http.Request) {
	rows, err := h.db.Query(`
		SELECT c.username, COUNT(DISTINCT cl.language_id),
		       SUM(cl.repo_count),
		       GROUP_CONCAT(lang.name ORDER BY lang.name SEPARATOR ', ')
		FROM   Contributor c
		JOIN   ContributorLanguage cl  ON cl.user_id = c.user_id
		JOIN   Language            lang ON lang.language_id = cl.language_id
		GROUP BY c.user_id, c.username
		HAVING COUNT(DISTINCT cl.language_id) >= 2
		ORDER BY 2 DESC, 3 DESC
		LIMIT 15`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var pg []polyglotRow
	for rows.Next() {
		var p polyglotRow
		if err := rows.Scan(&p.Username, &p.NumLanguages, &p.RepoLangPairs, &p.Languages); err != nil {
			h.fail(w, err); return
		}
		pg = append(pg, p)
	}
	labels, vals := make([]string, 0, len(pg)), make([]int, 0, len(pg))
	for _, p := range pg {
		labels = append(labels, p.Username)
		vals = append(vals, p.NumLanguages)
	}
	h.render(w, "polyglot.html", map[string]any{
		"Rows": pg, "Labels": labels, "Values": vals,
	})
}

// ------------------------------------------------------------
// /timeline -- Q11
// ------------------------------------------------------------

type yearRow struct {
	Year, ReposCreated int
	AvgStars, TotalStars int
}

func (h *Handler) Timeline(w http.ResponseWriter, r *http.Request) {
	rows, err := h.db.Query(`
		SELECT YEAR(created_date), COUNT(*),
		       ROUND(AVG(stars)), SUM(stars)
		FROM   Repository
		WHERE  created_date IS NOT NULL
		GROUP BY YEAR(created_date)
		ORDER BY 1`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var years []yearRow
	for rows.Next() {
		var y yearRow
		if err := rows.Scan(&y.Year, &y.ReposCreated, &y.AvgStars, &y.TotalStars); err != nil {
			h.fail(w, err); return
		}
		years = append(years, y)
	}
	labels, created, totalStars := make([]int, 0, len(years)), make([]int, 0, len(years)), make([]int, 0, len(years))
	for _, y := range years {
		labels = append(labels, y.Year)
		created = append(created, y.ReposCreated)
		totalStars = append(totalStars, y.TotalStars)
	}
	h.render(w, "timeline.html", map[string]any{
		"Years":      years,
		"Labels":     labels,
		"Created":    created,
		"TotalStars": totalStars,
	})
}

// ------------------------------------------------------------
// /folders -- Q14
// ------------------------------------------------------------

type folderRow struct {
	Repo, FolderPath string
	Depth, NumFiles  int
	TotalBytes       int64
}

func (h *Handler) Folders(w http.ResponseWriter, r *http.Request) {
	rows, err := h.db.Query(`
		SELECT r.name, fo.folder_path, fo.depth,
		       COUNT(f.file_id), COALESCE(SUM(f.size_bytes),0)
		FROM   Folder fo
		JOIN   Repository r ON r.repo_id = fo.repo_id
		LEFT JOIN File   f  ON f.folder_id = fo.folder_id
		GROUP BY fo.folder_id, r.name, fo.folder_path, fo.depth
		HAVING COUNT(f.file_id) > 0
		ORDER BY 4 DESC
		LIMIT 20`)
	if err != nil { h.fail(w, err); return }
	defer rows.Close()
	var folders []folderRow
	for rows.Next() {
		var f folderRow
		if err := rows.Scan(&f.Repo, &f.FolderPath, &f.Depth, &f.NumFiles, &f.TotalBytes); err != nil {
			h.fail(w, err); return
		}
		folders = append(folders, f)
	}
	h.render(w, "folders.html", map[string]any{"Folders": folders})
}
