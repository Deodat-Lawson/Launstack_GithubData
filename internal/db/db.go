// Package db opens a MySQL connection to db.cs.jhu.edu using
// parameters taken from environment variables.
package db

import (
	"database/sql"
	"fmt"
	"os"
	"time"

	_ "github.com/go-sql-driver/mysql"
)

// Open returns a *sql.DB configured from env vars:
//   DB_USER, DB_PASS, DB_HOST, DB_PORT, DB_NAME
func Open() (*sql.DB, error) {
	host := env("DB_HOST", "dbase.cs.jhu.edu")
	port := env("DB_PORT", "3306")
	user := os.Getenv("DB_USER")
	pass := os.Getenv("DB_PASS")
	name := os.Getenv("DB_NAME")

	if user == "" || pass == "" || name == "" {
		return nil, fmt.Errorf("DB_USER, DB_PASS, DB_NAME must be set")
	}

	dsn := fmt.Sprintf(
		"%s:%s@tcp(%s:%s)/%s?parseTime=true&charset=utf8mb4",
		user, pass, host, port, name,
	)
	conn, err := sql.Open("mysql", dsn)
	if err != nil {
		return nil, err
	}
	conn.SetMaxOpenConns(10)
	conn.SetMaxIdleConns(5)
	conn.SetConnMaxLifetime(time.Minute * 5)
	return conn, nil
}

func env(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}
