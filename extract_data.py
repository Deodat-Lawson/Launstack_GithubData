#!/usr/bin/env python3
"""
extract_data.py — Code Data Enrichment Engine
Extracts repository, file, folder, contributor, library, and language data
from the GitHub REST API and writes .tsv files for MySQL bulk loading.

Usage:
    export GITHUB_TOKEN="ghp_your_token_here"
    python extract_data.py

Output:
    data/*.tsv  (one file per database table)

Timothy Lin, 601.315, tlin56@jh.edu
"""

import os
import re
import sys
import csv
import time
import json
import logging
import requests
from pathlib import Path
from collections import defaultdict

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "")
if not GITHUB_TOKEN:
    print("ERROR: Set the GITHUB_TOKEN environment variable first.")
    print("  export GITHUB_TOKEN='ghp_...'")
    sys.exit(1)

HEADERS = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json",
}

# Repos to scrape (owner/name)
SEED_REPOS = [
    "langchain-ai/langchain",
    "nocodb/nocodb",
    "seaweedfs/seaweedfs",
]

# Additional repos via GitHub search queries
SEARCH_QUERIES = [
    "stars:>1000 language:python topic:llm",
    "stars:>1000 language:go",
    "stars:>1000 language:typescript",
]
SEARCH_RESULTS_PER_QUERY = 3  # how many repos per search query

# File extensions we treat as source code (others are skipped)
CODE_EXTENSIONS = {
    ".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".java", ".c", ".h",
    ".cpp", ".hpp", ".cs", ".rb", ".rs", ".swift", ".kt", ".scala",
    ".php", ".lua", ".r", ".R", ".m", ".sql", ".sh", ".bash", ".zsh",
    ".pl", ".pm", ".hs", ".ex", ".exs", ".erl", ".clj", ".ml", ".mli",
    ".dart", ".v", ".sv", ".vhd", ".zig", ".nim", ".jl",
    ".html", ".css", ".scss", ".less", ".yaml", ".yml", ".toml", ".json",
    ".xml", ".md", ".rst", ".txt", ".cfg", ".ini", ".env", ".dockerfile",
    ".makefile", ".cmake",
}

# Binary extensions to skip entirely
BINARY_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".bmp", ".svg", ".webp",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar",
    ".exe", ".dll", ".so", ".dylib", ".o", ".a", ".class", ".jar",
    ".pyc", ".pyo", ".wasm", ".bin", ".dat",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".mkv",
}

# Extension -> language name mapping
EXT_TO_LANGUAGE = {
    ".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
    ".tsx": "TypeScript", ".jsx": "JavaScript", ".go": "Go",
    ".java": "Java", ".c": "C", ".h": "C", ".cpp": "C++", ".hpp": "C++",
    ".cs": "C#", ".rb": "Ruby", ".rs": "Rust", ".swift": "Swift",
    ".kt": "Kotlin", ".scala": "Scala", ".php": "PHP", ".lua": "Lua",
    ".r": "R", ".R": "R", ".m": "Objective-C", ".sql": "SQL",
    ".sh": "Shell", ".bash": "Shell", ".zsh": "Shell",
    ".pl": "Perl", ".pm": "Perl", ".hs": "Haskell",
    ".ex": "Elixir", ".exs": "Elixir", ".erl": "Erlang",
    ".clj": "Clojure", ".ml": "OCaml", ".mli": "OCaml",
    ".dart": "Dart", ".zig": "Zig", ".nim": "Nim", ".jl": "Julia",
    ".html": "HTML", ".css": "CSS", ".scss": "SCSS", ".less": "Less",
    ".yaml": "YAML", ".yml": "YAML", ".toml": "TOML",
    ".json": "JSON", ".xml": "XML", ".md": "Markdown",
    ".rst": "reStructuredText", ".dockerfile": "Dockerfile",
}

# Language paradigm + type system metadata
LANGUAGE_META = {
    "Python":       ("multi-paradigm",  "dynamic"),
    "JavaScript":   ("multi-paradigm",  "dynamic"),
    "TypeScript":   ("multi-paradigm",  "static"),
    "Go":           ("procedural",      "static"),
    "Java":         ("object-oriented", "static"),
    "C":            ("procedural",      "static"),
    "C++":          ("multi-paradigm",  "static"),
    "C#":           ("multi-paradigm",  "static"),
    "Ruby":         ("multi-paradigm",  "dynamic"),
    "Rust":         ("multi-paradigm",  "static"),
    "Swift":        ("multi-paradigm",  "static"),
    "Kotlin":       ("multi-paradigm",  "static"),
    "Scala":        ("multi-paradigm",  "static"),
    "PHP":          ("multi-paradigm",  "dynamic"),
    "Lua":          ("multi-paradigm",  "dynamic"),
    "R":            ("multi-paradigm",  "dynamic"),
    "Shell":        ("procedural",      "untyped"),
    "Perl":         ("multi-paradigm",  "dynamic"),
    "Haskell":      ("functional",      "static"),
    "Elixir":       ("functional",      "dynamic"),
    "Erlang":       ("functional",      "dynamic"),
    "Clojure":      ("functional",      "dynamic"),
    "OCaml":        ("functional",      "static"),
    "Dart":         ("object-oriented", "static"),
    "Zig":          ("procedural",      "static"),
    "Nim":          ("multi-paradigm",  "static"),
    "Julia":        ("multi-paradigm",  "dynamic"),
    "HTML":         ("markup",          "none"),
    "CSS":          ("stylesheet",      "none"),
    "SCSS":         ("stylesheet",      "none"),
    "Less":         ("stylesheet",      "none"),
    "YAML":         ("data",            "none"),
    "TOML":         ("data",            "none"),
    "JSON":         ("data",            "none"),
    "XML":          ("markup",          "none"),
    "Markdown":     ("markup",          "none"),
    "SQL":          ("declarative",     "static"),
    "Objective-C":  ("object-oriented", "static"),
    "Dockerfile":   ("config",          "none"),
    "reStructuredText": ("markup",      "none"),
}

# Import regex patterns per language
IMPORT_PATTERNS = {
    "Python": [
        re.compile(r"^\s*import\s+([\w.]+)", re.MULTILINE),
        re.compile(r"^\s*from\s+([\w.]+)\s+import", re.MULTILINE),
    ],
    "JavaScript": [
        re.compile(r"""require\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
        re.compile(r"""import\s+.*?\s+from\s+['"]([^'"]+)['"]"""),
        re.compile(r"""import\s+['"]([^'"]+)['"]"""),
    ],
    "TypeScript": [
        re.compile(r"""import\s+.*?\s+from\s+['"]([^'"]+)['"]"""),
        re.compile(r"""import\s+['"]([^'"]+)['"]"""),
        re.compile(r"""require\s*\(\s*['"]([^'"]+)['"]\s*\)"""),
    ],
    "Go": [
        re.compile(r'"([^"]+)"'),  # used inside import blocks
    ],
    "Java": [
        re.compile(r"^\s*import\s+([\w.]+);", re.MULTILINE),
    ],
    "Rust": [
        re.compile(r"^\s*use\s+([\w:]+)", re.MULTILINE),
        re.compile(r'^\s*extern\s+crate\s+(\w+)', re.MULTILINE),
    ],
    "C": [
        re.compile(r'^\s*#include\s+[<"]([^>"]+)[>"]', re.MULTILINE),
    ],
    "C++": [
        re.compile(r'^\s*#include\s+[<"]([^>"]+)[>"]', re.MULTILINE),
    ],
    "Ruby": [
        re.compile(r"^\s*require\s+['\"]([^'\"]+)['\"]", re.MULTILINE),
        re.compile(r"^\s*require_relative\s+['\"]([^'\"]+)['\"]", re.MULTILINE),
    ],
    "PHP": [
        re.compile(r"^\s*(?:require|include)(?:_once)?\s+['\"]([^'\"]+)['\"]", re.MULTILINE),
        re.compile(r"^\s*use\s+([\w\\]+)", re.MULTILINE),
    ],
}

# Known SPDX license mappings from GitHub API license.spdx_id values
LICENSE_METADATA = {
    "MIT":          ("MIT License",                      True, "https://opensource.org/licenses/MIT"),
    "Apache-2.0":   ("Apache License 2.0",               True, "https://opensource.org/licenses/Apache-2.0"),
    "GPL-2.0":      ("GNU General Public License v2.0",  True, "https://opensource.org/licenses/GPL-2.0"),
    "GPL-3.0":      ("GNU General Public License v3.0",  True, "https://opensource.org/licenses/GPL-3.0"),
    "LGPL-2.1":     ("GNU Lesser General Public License v2.1", True, "https://opensource.org/licenses/LGPL-2.1"),
    "LGPL-3.0":     ("GNU Lesser General Public License v3.0", True, "https://opensource.org/licenses/LGPL-3.0"),
    "BSD-2-Clause": ("BSD 2-Clause License",             True, "https://opensource.org/licenses/BSD-2-Clause"),
    "BSD-3-Clause": ("BSD 3-Clause License",             True, "https://opensource.org/licenses/BSD-3-Clause"),
    "ISC":          ("ISC License",                      True, "https://opensource.org/licenses/ISC"),
    "MPL-2.0":      ("Mozilla Public License 2.0",       True, "https://opensource.org/licenses/MPL-2.0"),
    "AGPL-3.0":     ("GNU Affero General Public License v3.0", True, "https://opensource.org/licenses/AGPL-3.0"),
    "Unlicense":    ("The Unlicense",                    True, "https://opensource.org/licenses/Unlicense"),
    "CC0-1.0":      ("Creative Commons Zero v1.0",       False, "https://creativecommons.org/publicdomain/zero/1.0/"),
    "BSL-1.0":      ("Boost Software License 1.0",       True, "https://opensource.org/licenses/BSL-1.0"),
    "Artistic-2.0": ("Artistic License 2.0",             True, "https://opensource.org/licenses/Artistic-2.0"),
    "Zlib":         ("zlib License",                     True, "https://opensource.org/licenses/Zlib"),
    "NOASSERTION":  ("No license specified",             False, ""),
}

# Max file size (bytes) to fetch content for import parsing
MAX_FILE_SIZE_FOR_CONTENT = 500_000  # 500 KB

# Rate limiting: pause between API calls
API_DELAY = 0.3  # seconds between requests to stay under 5000/hr

# Output directory
OUTPUT_DIR = Path("data")

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Global ID counters and lookup dicts
# ---------------------------------------------------------------------------

next_id = defaultdict(lambda: 1)  # table_name -> next auto-inc id

licenses = {}       # spdx_id -> license_id
languages = {}      # language_name -> language_id
tags = {}           # tag_name -> tag_id
contributors = {}   # github_username -> user_id
libraries = {}      # (name, version, ecosystem) -> library_id
repos = {}          # full_name (owner/repo) -> repo_id
folders = {}        # (repo_id, folder_path) -> folder_id

# Rows to write (list of dicts per table)
rows = defaultdict(list)

# ---------------------------------------------------------------------------
# Helper: rate-limited API call
# ---------------------------------------------------------------------------

def api_get(url, params=None, accept=None):
    """GET from GitHub API with auth, rate-limit handling, and retries."""
    hdrs = dict(HEADERS)
    if accept:
        hdrs["Accept"] = accept

    for attempt in range(5):
        time.sleep(API_DELAY)
        try:
            resp = requests.get(url, headers=hdrs, params=params, timeout=30)
        except requests.RequestException as e:
            log.warning(f"Request error ({attempt+1}/5): {e}")
            time.sleep(5)
            continue

        if resp.status_code == 200:
            return resp.json()
        elif resp.status_code == 403:
            # Rate limit hit — check reset time
            reset_ts = int(resp.headers.get("X-RateLimit-Reset", 0))
            wait = max(reset_ts - int(time.time()), 10)
            log.warning(f"Rate limited. Sleeping {wait}s...")
            time.sleep(wait)
            continue
        elif resp.status_code == 404:
            log.warning(f"404 Not Found: {url}")
            return None
        elif resp.status_code == 422:
            log.warning(f"422 Unprocessable: {url}")
            return None
        else:
            log.warning(f"HTTP {resp.status_code} for {url} (attempt {attempt+1}/5)")
            time.sleep(3)

    log.error(f"Failed after 5 attempts: {url}")
    return None


def api_get_text(url):
    """GET raw text content from a URL."""
    time.sleep(API_DELAY)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        if resp.status_code == 200:
            return resp.text
    except requests.RequestException:
        pass
    return None

# ---------------------------------------------------------------------------
# ID allocation helpers
# ---------------------------------------------------------------------------

def get_license_id(spdx_id):
    """Return license_id for a given SPDX identifier, creating if needed."""
    if not spdx_id or spdx_id == "NOASSERTION":
        return "\\N"  # MySQL NULL
    if spdx_id in licenses:
        return licenses[spdx_id]
    lid = next_id["license"]
    next_id["license"] += 1
    licenses[spdx_id] = lid
    meta = LICENSE_METADATA.get(spdx_id, (spdx_id, False, ""))
    rows["licenses"].append({
        "license_id": lid,
        "name": meta[0],
        "spdx_identifier": spdx_id,
        "is_osi_approved": 1 if meta[1] else 0,
        "url": meta[2] if meta[2] else "\\N",
    })
    return lid


def get_language_id(lang_name):
    """Return language_id for a language name, creating if needed."""
    if not lang_name:
        return "\\N"
    if lang_name in languages:
        return languages[lang_name]
    lid = next_id["language"]
    next_id["language"] += 1
    languages[lang_name] = lid
    paradigm, type_sys = LANGUAGE_META.get(lang_name, ("other", "other"))
    rows["languages"].append({
        "language_id": lid,
        "name": lang_name,
        "paradigm": paradigm,
        "type_system": type_sys,
    })
    return lid


def get_tag_id(tag_name):
    """Return tag_id for a tag name, creating if needed."""
    tag_name = tag_name.strip().lower()
    if not tag_name:
        return None
    if tag_name in tags:
        return tags[tag_name]
    tid = next_id["tag"]
    next_id["tag"] += 1
    tags[tag_name] = tid
    rows["tags"].append({"tag_id": tid, "name": tag_name})
    return tid


def get_contributor_id(user_data):
    """Return user_id for a contributor, creating if needed. user_data is from API."""
    username = user_data.get("login", "")
    if not username:
        return None
    if username in contributors:
        return contributors[username]

    # Fetch full profile for follower/repo counts
    profile = api_get(f"https://api.github.com/users/{username}")
    if not profile:
        profile = user_data  # fallback to partial data

    uid = next_id["contributor"]
    next_id["contributor"] += 1
    contributors[username] = uid
    rows["contributors"].append({
        "user_id": uid,
        "username": username,
        "github_url": profile.get("html_url", f"https://github.com/{username}"),
        "email": profile.get("email") or "\\N",
        "followers": profile.get("followers", 0),
        "public_repos": profile.get("public_repos", 0),
    })
    return uid


def get_library_id(name, version="\\N", ecosystem="\\N"):
    """Return library_id, creating if needed."""
    key = (name, version, ecosystem)
    if key in libraries:
        return libraries[key]
    lid = next_id["library"]
    next_id["library"] += 1
    libraries[key] = lid
    rows["libraries"].append({
        "library_id": lid,
        "name": name,
        "version": version,
        "ecosystem": ecosystem,
        "license_id": "\\N",  # we don't know library licenses from imports
    })
    return lid

# ---------------------------------------------------------------------------
# Repo discovery
# ---------------------------------------------------------------------------

def discover_repos():
    """Return a list of unique owner/repo strings to process."""
    repo_set = set(SEED_REPOS)

    for query in SEARCH_QUERIES:
        log.info(f"Searching GitHub: {query}")
        data = api_get(
            "https://api.github.com/search/repositories",
            params={"q": query, "sort": "stars", "order": "desc",
                    "per_page": SEARCH_RESULTS_PER_QUERY},
        )
        if data and "items" in data:
            for item in data["items"]:
                repo_set.add(item["full_name"])
                if len(repo_set) >= len(SEED_REPOS) + SEARCH_RESULTS_PER_QUERY * len(SEARCH_QUERIES):
                    break

    log.info(f"Total repos to process: {len(repo_set)}")
    return sorted(repo_set)

# ---------------------------------------------------------------------------
# Process a single repository
# ---------------------------------------------------------------------------

def process_repo(full_name):
    """Fetch all data for one repository and populate the row dicts."""
    log.info(f"Processing repo: {full_name}")

    # 1) Repo metadata
    repo_data = api_get(f"https://api.github.com/repos/{full_name}")
    if not repo_data:
        log.warning(f"Skipping {full_name}: could not fetch metadata")
        return

    repo_id = next_id["repository"]
    next_id["repository"] += 1
    repos[full_name] = repo_id

    # License
    license_spdx = None
    if repo_data.get("license") and repo_data["license"].get("spdx_id"):
        license_spdx = repo_data["license"]["spdx_id"]
    license_id = get_license_id(license_spdx)

    created_date = repo_data.get("created_at", "")[:10]  # YYYY-MM-DD
    default_branch = repo_data.get("default_branch", "main")

    rows["repositories"].append({
        "repo_id": repo_id,
        "name": repo_data.get("name", ""),
        "description": (repo_data.get("description") or "").replace("\t", " ").replace("\n", " ")[:500],
        "url": repo_data.get("html_url", ""),
        "stars": repo_data.get("stargazers_count", 0),
        "fork_count": repo_data.get("forks_count", 0),
        "license_id": license_id,
        "created_date": created_date or "\\N",
        "default_branch": default_branch,
    })

    # 2) Topics / tags
    topics_data = api_get(
        f"https://api.github.com/repos/{full_name}/topics",
        accept="application/vnd.github.mercy-preview+json",
    )
    if topics_data and "names" in topics_data:
        for topic in topics_data["names"]:
            tag_id = get_tag_id(topic)
            if tag_id:
                rows["repo_tags"].append({"repo_id": repo_id, "tag_id": tag_id})

    # 3) Languages (GitHub gives lang -> bytes)
    lang_data = api_get(f"https://api.github.com/repos/{full_name}/languages")
    if lang_data:
        total_bytes = sum(lang_data.values()) or 1
        primary_lang = max(lang_data, key=lang_data.get) if lang_data else None
        for lang_name, byte_count in lang_data.items():
            lang_id = get_language_id(lang_name)
            rows["repo_languages"].append({
                "repo_id": repo_id,
                "language_id": lang_id,
                "byte_count": byte_count,
                "file_count": 0,  # will be updated when we process files
                "is_primary": 1 if lang_name == primary_lang else 0,
            })

    # 4) Contributors (top 100)
    page = 1
    contributor_count = 0
    while contributor_count < 100:
        contribs = api_get(
            f"https://api.github.com/repos/{full_name}/contributors",
            params={"per_page": 30, "page": page},
        )
        if not contribs or len(contribs) == 0:
            break
        for c in contribs:
            if c.get("type") != "User":
                continue
            uid = get_contributor_id(c)
            if uid is None:
                continue
            rows["contributions"].append({
                "repo_id": repo_id,
                "user_id": uid,
                "commit_count": c.get("contributions", 0),
                "lines_added": 0,   # GitHub contributors API doesn't give lines
                "lines_deleted": 0,  # would need commits API for this
            })
            contributor_count += 1
            if contributor_count >= 100:
                break
        page += 1

    # 5) File tree via git/trees recursive
    tree_data = api_get(
        f"https://api.github.com/repos/{full_name}/git/trees/{default_branch}",
        params={"recursive": "1"},
    )
    if not tree_data or "tree" not in tree_data:
        log.warning(f"Could not fetch tree for {full_name}")
        return

    if tree_data.get("truncated"):
        log.warning(f"Tree truncated for {full_name} (very large repo)")

    # Create root folder
    root_folder_id = next_id["folder"]
    next_id["folder"] += 1
    folders[(repo_id, "/")] = root_folder_id
    rows["folders"].append({
        "folder_id": root_folder_id,
        "parent_folder_id": "\\N",
        "repo_id": repo_id,
        "folder_path": "/",
        "name": repo_data.get("name", full_name.split("/")[-1]),
        "depth": 0,
    })

    # Track language file counts for RepoLanguage update
    lang_file_counts = defaultdict(int)

    # First pass: create all folders
    for item in tree_data["tree"]:
        if item["type"] == "tree":
            path = "/" + item["path"]
            parts = item["path"].split("/")
            depth = len(parts)
            name = parts[-1]

            # Find or create parent
            parent_path = "/" + "/".join(parts[:-1]) if len(parts) > 1 else "/"
            parent_id = folders.get((repo_id, parent_path), root_folder_id)

            fid = next_id["folder"]
            next_id["folder"] += 1
            folders[(repo_id, path)] = fid
            rows["folders"].append({
                "folder_id": fid,
                "parent_folder_id": parent_id,
                "repo_id": repo_id,
                "folder_path": path,
                "name": name,
                "depth": depth,
            })

    # Second pass: create files
    files_to_parse = []  # (file_id, language_name, download_url)

    for item in tree_data["tree"]:
        if item["type"] != "blob":
            continue

        path = item["path"]
        ext = os.path.splitext(path)[1].lower()

        # Skip binary files
        if ext in BINARY_EXTENSIONS:
            continue

        # Determine folder
        parts = path.split("/")
        file_name = parts[-1]
        if len(parts) > 1:
            folder_path = "/" + "/".join(parts[:-1])
        else:
            folder_path = "/"
        folder_id = folders.get((repo_id, folder_path), root_folder_id)

        # Language
        lang_name = EXT_TO_LANGUAGE.get(ext)
        # Also check GitHub's language data for this extension
        if not lang_name and ext in CODE_EXTENSIONS:
            lang_name = ext.lstrip(".").capitalize()
        lang_id = get_language_id(lang_name) if lang_name else "\\N"

        if lang_name:
            lang_file_counts[lang_name] += 1

        size = item.get("size", 0)

        file_id = next_id["file"]
        next_id["file"] += 1

        rows["files"].append({
            "file_id": file_id,
            "folder_id": folder_id,
            "repo_id": repo_id,
            "language_id": lang_id,
            "file_path": "/" + path,
            "file_name": file_name,
            "size_bytes": size,
            "line_count": 0,           # updated if we fetch content
            "comment_line_count": 0,   # updated if we fetch content
            "code_line_count": 0,      # updated if we fetch content
        })

        # Queue for content fetch if it's a code file and small enough
        if (lang_name and lang_name in IMPORT_PATTERNS
                and size <= MAX_FILE_SIZE_FOR_CONTENT
                and ext in CODE_EXTENSIONS):
            raw_url = f"https://raw.githubusercontent.com/{full_name}/{default_branch}/{path}"
            files_to_parse.append((file_id, lang_name, raw_url, len(rows["files"]) - 1))

    # Update RepoLanguage file_count
    for rl_row in rows["repo_languages"]:
        if rl_row["repo_id"] == repo_id:
            lang_name_for_id = None
            for lname, lid in languages.items():
                if lid == rl_row["language_id"]:
                    lang_name_for_id = lname
                    break
            if lang_name_for_id and lang_name_for_id in lang_file_counts:
                rl_row["file_count"] = lang_file_counts[lang_name_for_id]

    # 6) Fetch file content for import parsing (sample up to 200 files per repo)
    sample_size = min(len(files_to_parse), 50)
    # Prioritize: take every Nth file to get a spread
    if len(files_to_parse) > sample_size:
        step = len(files_to_parse) / sample_size
        sampled = [files_to_parse[int(i * step)] for i in range(sample_size)]
    else:
        sampled = files_to_parse

    log.info(f"  Fetching content for {len(sampled)}/{len(files_to_parse)} files...")

    for file_id, lang_name, raw_url, row_idx in sampled:
        content = api_get_text(raw_url)
        if not content:
            continue

        # Strip null bytes
        content = content.replace("\x00", "")

        # Count lines
        lines = content.split("\n")
        total_lines = len(lines)
        comment_lines = 0
        code_lines = 0

        # Simple comment detection
        single_comment_chars = {"Python": "#", "Ruby": "#", "Shell": "#",
                                "Perl": "#", "R": "#", "Julia": "#"}
        double_slash_langs = {"JavaScript", "TypeScript", "Go", "Java", "C", "C++",
                              "C#", "Rust", "Swift", "Kotlin", "Scala", "PHP", "Dart", "Zig"}

        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            is_comment = False
            if lang_name in single_comment_chars:
                if stripped.startswith(single_comment_chars[lang_name]):
                    is_comment = True
            if lang_name in double_slash_langs:
                if stripped.startswith("//") or stripped.startswith("/*") or stripped.startswith("*"):
                    is_comment = True
            if is_comment:
                comment_lines += 1
            else:
                code_lines += 1

        # Update the file row
        rows["files"][row_idx]["line_count"] = total_lines
        rows["files"][row_idx]["comment_line_count"] = comment_lines
        rows["files"][row_idx]["code_line_count"] = code_lines

        # Parse imports
        patterns = IMPORT_PATTERNS.get(lang_name, [])
        seen_imports = set()
        for pattern in patterns:
            for match in pattern.finditer(content):
                raw_import = match.group(1).strip()
                if not raw_import:
                    continue
                # Normalize: take the top-level package name
                lib_name = raw_import.split(".")[0].split("/")[0].split("\\")[0]
                # Skip relative imports and standard lib-looking single words
                if lib_name.startswith(".") or lib_name.startswith("_"):
                    continue
                if not lib_name or len(lib_name) < 2:
                    continue

                import_stmt = match.group(0).strip()[:200]  # cap length

                # Determine ecosystem from language
                ecosystem_map = {
                    "Python": "PyPI", "JavaScript": "npm", "TypeScript": "npm",
                    "Go": "Go Modules", "Java": "Maven", "Ruby": "RubyGems",
                    "Rust": "crates.io", "PHP": "Packagist",
                }
                ecosystem = ecosystem_map.get(lang_name, "\\N")

                lib_id = get_library_id(lib_name, "\\N", ecosystem)

                dep_key = (file_id, lib_id)
                if dep_key not in seen_imports:
                    seen_imports.add(dep_key)
                    rows["file_dependencies"].append({
                        "file_id": file_id,
                        "library_id": lib_id,
                        "import_statement": import_stmt.replace("\t", " ").replace("\n", " "),
                    })

    log.info(f"  Done with {full_name}: {len([r for r in rows['files'] if r['repo_id'] == repo_id])} files")

# ---------------------------------------------------------------------------
# Build ContributorLanguage from the data we've collected
# ---------------------------------------------------------------------------

def build_contributor_languages():
    """
    For each contributor, figure out which languages they've worked with
    by looking at the repos they contributed to and those repos' languages.
    """
    log.info("Building ContributorLanguage junction table...")

    # Map user_id -> set of repo_ids they contributed to
    user_repos = defaultdict(set)
    for c in rows["contributions"]:
        user_repos[c["user_id"]].add(c["repo_id"])

    # Map repo_id -> set of language_ids
    repo_langs = defaultdict(set)
    for rl in rows["repo_languages"]:
        repo_langs[rl["repo_id"]].add(rl["language_id"])

    # Build: user_id -> language_id -> count of repos
    user_lang_count = defaultdict(lambda: defaultdict(int))
    for uid, rids in user_repos.items():
        for rid in rids:
            for lid in repo_langs.get(rid, set()):
                user_lang_count[uid][lid] += 1

    for uid, lang_counts in user_lang_count.items():
        for lid, count in lang_counts.items():
            rows["contributor_languages"].append({
                "user_id": uid,
                "language_id": lid,
                "repo_count": count,
            })

    log.info(f"  Created {len(rows['contributor_languages'])} ContributorLanguage rows")

# ---------------------------------------------------------------------------
# Write TSV files
# ---------------------------------------------------------------------------

def write_tsv(filename, columns, data_rows):
    """Write rows to a TSV file. \\N represents NULL."""
    filepath = OUTPUT_DIR / filename
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter="\t", lineterminator="\n",
                            quoting=csv.QUOTE_NONE, escapechar="\\")
        writer.writerow(columns)
        for row in data_rows:
            writer.writerow([row.get(col, "\\N") for col in columns])
    log.info(f"  Wrote {len(data_rows)} rows to {filepath}")


def write_all_tsvs():
    """Write all collected data to TSV files."""
    log.info(f"Writing TSV files to {OUTPUT_DIR}/")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    write_tsv("licenses.tsv",
              ["license_id", "name", "spdx_identifier", "is_osi_approved", "url"],
              rows["licenses"])

    write_tsv("languages.tsv",
              ["language_id", "name", "paradigm", "type_system"],
              rows["languages"])

    write_tsv("tags.tsv",
              ["tag_id", "name"],
              rows["tags"])

    write_tsv("contributors.tsv",
              ["user_id", "username", "github_url", "email", "followers", "public_repos"],
              rows["contributors"])

    write_tsv("repositories.tsv",
              ["repo_id", "name", "description", "url", "stars", "fork_count",
               "license_id", "created_date", "default_branch"],
              rows["repositories"])

    write_tsv("folders.tsv",
              ["folder_id", "parent_folder_id", "repo_id", "folder_path", "name", "depth"],
              rows["folders"])

    write_tsv("files.tsv",
              ["file_id", "folder_id", "repo_id", "language_id", "file_path",
               "file_name", "size_bytes", "line_count", "comment_line_count", "code_line_count"],
              rows["files"])

    write_tsv("libraries.tsv",
              ["library_id", "name", "version", "ecosystem", "license_id"],
              rows["libraries"])

    write_tsv("contributions.tsv",
              ["repo_id", "user_id", "commit_count", "lines_added", "lines_deleted"],
              rows["contributions"])

    write_tsv("file_dependencies.tsv",
              ["file_id", "library_id", "import_statement"],
              rows["file_dependencies"])

    write_tsv("repo_tags.tsv",
              ["repo_id", "tag_id"],
              rows["repo_tags"])

    write_tsv("repo_languages.tsv",
              ["repo_id", "language_id", "byte_count", "file_count", "is_primary"],
              rows["repo_languages"])

    write_tsv("contributor_languages.tsv",
              ["user_id", "language_id", "repo_count"],
              rows["contributor_languages"])

# ---------------------------------------------------------------------------
# Summary statistics
# ---------------------------------------------------------------------------

def print_summary():
    """Print a summary of what was extracted."""
    print("\n" + "=" * 60)
    print("EXTRACTION SUMMARY")
    print("=" * 60)
    table_names = [
        ("licenses", "License"),
        ("languages", "Language"),
        ("tags", "Tag"),
        ("repositories", "Repository"),
        ("folders", "Folder"),
        ("files", "File"),
        ("contributors", "Contributor"),
        ("libraries", "Library"),
        ("contributions", "Contribution"),
        ("file_dependencies", "FileDependency"),
        ("repo_tags", "RepoTag"),
        ("repo_languages", "RepoLanguage"),
        ("contributor_languages", "ContributorLanguage"),
    ]
    total = 0
    for key, display in table_names:
        count = len(rows[key])
        total += count
        print(f"  {display:.<30s} {count:>8,} rows")
    print(f"  {'TOTAL':.<30s} {total:>8,} rows")
    print("=" * 60)
    print(f"Output directory: {OUTPUT_DIR.resolve()}")
    print("Next step: mysql < load.sql")
    print()

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    log.info("Code Data Enrichment Engine — extract_data.py")
    log.info("=" * 50)

    # Step 1: Discover repos
    repo_list = discover_repos()

    # Step 2: Process each repo
    for i, full_name in enumerate(repo_list, 1):
        log.info(f"[{i}/{len(repo_list)}] {full_name}")
        try:
            process_repo(full_name)
        except Exception as e:
            log.error(f"Error processing {full_name}: {e}")
            continue

    # Step 3: Build derived junction tables
    build_contributor_languages()

    # Step 4: Write TSV files
    write_all_tsvs()

    # Step 5: Summary
    print_summary()

    log.info("Done!")


if __name__ == "__main__":
    main()
