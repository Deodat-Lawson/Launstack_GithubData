## Note: This project was developed with the help of AI assistants
# Code Data Enrichment Engine — Phase III interface

Small Go web app that serves an HTML launch page against the
Phase II database on `db.cs.jhu.edu`.

Author: Timothy Lin (tlin56@jh.edu) · 601.315 Databases, Spring 2026

---

## Prerequisites

* Go 1.21+ (`go version`)
* The Phase II schema + data already loaded on db.cs.jhu.edu
  (`setup.sql` + `load.sql`)

```sh

ssh -L 3306:dbase.cs.jhu.edu:3306 <yourjhed>@ugrad.cs.jhu.edu
```

Then use `DB_HOST=127.0.0.1` in the `.env`.

---

## 1. Configure credentials

Copy the template and fill it in:

```sh
cp .env.example .env
$EDITOR .env 
```

## 2. Build & run

```sh
cd phase3
go mod tidy        
go run ./cmd/server
```

Open <http://localhost:8080>.

To change the port: `PORT=9000 go run ./cmd/server`.

To build a single binary:

```sh
go build -o server ./cmd/server
./server
```

## 3. What you should see

* Landing page with 11 menu cards (one per menu option).
* Each page runs 1–3 of the 15 SQL queries from `queries.sql`.
* Pages with charts use Chart.js loaded from the cdn.jsdelivr.net
  CDN (no build step, no local copy needed).
* `/browse-by-tag` and `/repo` are interactive (text filter / dropdown).

## 4. Menu → query mapping

| # | Menu option            | URL path            | Queries   |
|---|------------------------|---------------------|-----------|
| 1 | Top Repositories       | `/top-repos`        | Q1, Q7    |
| 2 | Language Analytics     | `/languages`        | Q2, Q12   |
| 3 | License Analytics      | `/licenses`         | Q3, Q15   |
| 4 | Top Contributors       | `/top-contributors` | Q4        |
| 5 | Library Analytics      | `/libraries`        | Q5, Q13   |
| 6 | Browse by Tag          | `/browse-by-tag`    | Q6        |
| 7 | Repository Deep-Dive   | `/repo`             | Q8        |
| 8 | File Complexity        | `/file-complexity`  | Q9        |
| 9 | Polyglot Contributors  | `/polyglot`         | Q10       |
|10 | Timeline               | `/timeline`         | Q11       |
|11 | Folder Structure       | `/folders`          | Q14       |

## 5. Directory layout

```
phase3/
├── README.md           (this file)
├── phase3.pdf          (written answers for parts 1-3)
├── queries.sql         (15 SQL queries)
├── setup.sql, cleanup.sql, load.sql, process.txt   (from Phase II)
├── extract_data.py     (from Phase II)
├── go.mod
├── .env.example
├── cmd/server/main.go
├── internal/db/db.go
├── internal/handlers/handlers.go
├── templates/          (layout.html + 11 page templates)
└── static/style.css
```
