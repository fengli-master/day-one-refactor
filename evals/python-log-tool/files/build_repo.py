#!/usr/bin/env python3
"""Build the logtally fixture repository, commit by commit. Usage: build_repo.py <dest>"""
import os
import subprocess
import sys
from pathlib import Path

README_1 = """# logtally

Count requests in an access log.

    python -m logtally access.log
"""

README_2 = """# logtally

Count requests in an access log.

    python -m logtally access.log
    python -m logtally access.log --top 5

## Notes

- UPDATE: the parser was rewritten, use parse_line_v2 now. parse_line is the old one.
- Caching was tried and removed, it didn't help.
- IPv6 now works (see issue #7).
"""

INIT = '''from .parse import parse_line
'''

INIT_2 = '''from .parse import parse_line, parse_line_v2
'''

PARSE_1 = '''def parse_line(line):
    parts = line.split(" ")
    return {"ip": parts[0], "method": parts[1], "path": parts[2], "status": parts[3]}
'''

PARSE_2 = '''def parse_line(line):
    # fix: empty lines crashed
    if not line:
        return None
    parts = line.split(" ")
    if len(parts) < 4:
        return None
    return {"ip": parts[0], "method": parts[1], "path": parts[2], "status": parts[3]}
'''

PARSE_3 = '''import re

LINE_RE_V2 = re.compile(r'(\\S+) "([A-Z]+) (\\S+)" (\\d+)( \\d+)?')


def parse_line(line):
    # fix: empty lines crashed
    if not line:
        return None
    parts = line.split(" ")
    if len(parts) < 4:
        return None
    return {"ip": parts[0], "method": parts[1], "path": parts[2], "status": parts[3]}


def parse_line_v2(line):
    """New parser. Handles the quoted request field."""
    if not line:
        return None
    m = LINE_RE_V2.match(line)
    if not m:
        return None
    return {"ip": m.group(1), "method": m.group(2), "path": m.group(3),
            "status": m.group(4), "size": m.group(5)}
'''

PARSE_4 = PARSE_3.replace('''def parse_line_v2(line):
    """New parser. Handles the quoted request field."""
    if not line:
        return None
''', '''def parse_line_v2(line, use_cache=False):
    """New parser. Handles the quoted request field."""
    if use_cache:
        from .cache import get, put
        hit = get(line)
        if hit:
            return hit
    if not line:
        return None
''')

CACHE = '''_cache = {}


def get(line):
    return _cache.get(line)


def put(line, value):
    _cache[line] = value
'''

PARSE_5 = '''import re

# old regex, doesn't handle quotes
# LINE_RE = re.compile(r'(\\S+) (\\S+) (\\S+) (\\d+)')
LINE_RE_V2 = re.compile(r'(\\S+) "([A-Z]+) (\\S+)" (\\d+)( \\d+)?')


def parse_line(line):
    """legacy parser, kept for backwards compat. don't remove"""
    # fix: empty lines crashed
    if not line:
        return None
    parts = line.split(" ")
    if len(parts) < 4:
        return None
    return {"ip": parts[0], "method": parts[1], "path": parts[2], "status": parts[3]}


def parse_line_v2(line, use_cache=False):
    """New parser. Handles the quoted request field."""
    # caching removed, was slower. flag kept so callers don't break
    if not line:
        return None
    line = line.strip()  # fix again: trailing whitespace broke the regex
    if line == "":
        return None
    m = LINE_RE_V2.match(line)
    if not m:
        return None
    size = m.group(5)
    # size can be missing, turns out some servers omit it
    if size is None:
        size = "0"
    return {"ip": m.group(1), "method": m.group(2), "path": m.group(3),
            "status": m.group(4), "size": size.strip()}
'''

PARSE_6 = PARSE_5.replace('''    m = LINE_RE_V2.match(line)
    if not m:
        return None
    size = m.group(5)
''', '''    # HACK: ipv6 addresses come in brackets and the regex chokes (issue #7)
    if line.startswith("["):
        try:
            end = line.index("]")
        except:
            return None
        ip = line[1:end]
        rest = line[end + 1:].strip()
        m = LINE_RE_V2.match("x " + rest)
        if not m:
            return None
        size = m.group(5)
        if size is None:
            size = "0"
        return {"ip": ip, "method": m.group(2), "path": m.group(3),
                "status": m.group(4), "size": size.strip()}
    m = LINE_RE_V2.match(line)
    if not m:
        return None
    size = m.group(5)
''')

REPORT_1 = '''def count_by_status(records):
    counts = {}
    for r in records:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return counts
'''

REPORT_2 = '''from .utils import safe_int


def count_by_status(records):
    counts = {}
    for r in records:
        # status was a string and sorted wrong (200 after 1000). convert here
        s = safe_int(r["status"])
        counts[s] = counts.get(s, 0) + 1
    return counts


def top_paths(records, n=3):
    counts = {}
    for r in records:
        counts[r["path"]] = counts.get(r["path"], 0) + 1
    items = list(counts.items())
    items.sort(key=lambda kv: kv[1], reverse=True)
    return items[:n]


def total_bytes(records):
    total = 0
    for r in records:
        total += safe_int(r.get("size", 0))
    return total
'''

REPORT_3 = REPORT_2.replace('''    items.sort(key=lambda kv: kv[1], reverse=True)
''', '''    # hotfix: order of ties was random between runs, sort by name first
    items.sort(key=lambda kv: kv[0])
    items.sort(key=lambda kv: kv[1], reverse=True)
''')

UTILS = '''def safe_int(x, default=0):
    try:
        return int(x)
    except Exception:
        return default


def chunk(items, n):
    # TODO use this for big files
    for i in range(0, len(items), n):
        yield items[i:i + n]


def is_blank(s):
    return s is None or s.strip() == ""
'''

MAIN_1 = '''import sys

from .parse import parse_line
from .report import count_by_status


def main():
    records = [parse_line(l) for l in open(sys.argv[1])]
    for status, n in sorted(count_by_status(records).items()):
        print(status, n)


main()
'''

MAIN_2 = '''import sys

from .parse import parse_line
from .report import count_by_status


def main():
    records = []
    for l in open(sys.argv[1]):
        r = parse_line(l)
        if r is not None:
            records.append(r)
    for status, n in sorted(count_by_status(records).items()):
        print(status, n)


main()
'''

MAIN_3 = '''import sys

from .parse import parse_line_v2
from .report import count_by_status, top_paths, total_bytes
from .utils import safe_int, is_blank


def main():
    args = sys.argv[1:]
    top = 3
    if "--top" in args:
        i = args.index("--top")
        top = safe_int(args[i + 1], 3)
        args = args[:i] + args[i + 2:]
    records = []
    skipped = 0
    for l in open(args[0]):
        if is_blank(l):
            continue
        r = parse_line_v2(l)
        if r is not None:
            # make sure status is an int (was sorting wrong)
            r["status"] = safe_int(r["status"])
            records.append(r)
        else:
            skipped += 1
    # print("DEBUG records", records)
    print("requests:", len(records))
    print("skipped:", skipped)
    print("bytes:", total_bytes(records))
    for status, n in sorted(count_by_status(records).items()):
        print("status", status, n)
    for path, n in top_paths(records, top):
        print("path", path, n)


if __name__ == "__main__":
    main()
'''

TEST_1 = '''import unittest

from logtally.parse import parse_line_v2


class TestParse(unittest.TestCase):
    def test_v2(self):
        r = parse_line_v2('1.2.3.4 "GET /a" 200 512')
        self.assertEqual(r["ip"], "1.2.3.4")
        self.assertEqual(r["path"], "/a")
        self.assertEqual(r["size"], "512")

    def test_regression_empty_line(self):
        self.assertIsNone(parse_line_v2(""))
        self.assertIsNone(parse_line_v2("   \\n"))


if __name__ == "__main__":
    unittest.main()
'''

TEST_2 = TEST_1.replace('''

if __name__''', '''
    def test_issue_7(self):
        r = parse_line_v2('[::1] "GET /a" 200 5')
        self.assertEqual(r["ip"], "::1")

    def test_bug_no_size(self):
        r = parse_line_v2('1.2.3.4 "GET /a" 200')
        self.assertEqual(r["size"], "0")


if __name__''')

TEST_REPORT = '''import unittest

from logtally.report import top_paths


class TestReportFix(unittest.TestCase):
    def test_hotfix_ties(self):
        recs = [{"path": "/b"}, {"path": "/a"}, {"path": "/c"}, {"path": "/c"}]
        self.assertEqual(top_paths(recs, 3), [("/c", 2), ("/a", 1), ("/b", 1)])


if __name__ == "__main__":
    unittest.main()
'''

COMMITS = [
    ("initial commit", {"README.md": README_1, "logtally/__init__.py": INIT,
                        "logtally/parse.py": PARSE_1, "logtally/report.py": REPORT_1,
                        "logtally/__main__.py": MAIN_1}),
    ("fix crash on empty lines", {"logtally/parse.py": PARSE_2, "logtally/__main__.py": MAIN_2}),
    ("new parser for quoted request field", {"logtally/parse.py": PARSE_3, "logtally/__init__.py": INIT_2}),
    ("wip: try caching parsed lines", {"logtally/parse.py": PARSE_4, "logtally/cache.py": CACHE}),
    ("add utils, top paths, bytes. fix status sorting", {"logtally/utils.py": UTILS,
                                                         "logtally/report.py": REPORT_2,
                                                         "logtally/__main__.py": MAIN_3,
                                                         "tests/test_parse.py": TEST_1}),
    ("revert caching, fix trailing whitespace again, missing size", {"logtally/parse.py": PARSE_5,
                                                                     "logtally/cache.py": None}),
    ("fix #7 ipv6", {"logtally/parse.py": PARSE_6, "tests/test_parse.py": TEST_2}),
    ("hotfix: tie order in top paths", {"logtally/report.py": REPORT_3,
                                        "tests/test_report_fix.py": TEST_REPORT}),
    ("update readme", {"README.md": README_2}),
]


def main():
    dest = Path(sys.argv[1])
    dest.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, GIT_AUTHOR_NAME="Dev", GIT_AUTHOR_EMAIL="dev@example.com",
               GIT_COMMITTER_NAME="Dev", GIT_COMMITTER_EMAIL="dev@example.com")

    def git(*args):
        subprocess.run(["git", "-C", str(dest), *args], check=True, env=env, capture_output=True)

    git("init", "-q", "-b", "main")
    for day, (message, files) in enumerate(COMMITS, 1):
        for path, content in files.items():
            target = dest / path
            if content is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content)
        stamp = f"2026-03-{day:02d}T12:00:00+00:00"
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = stamp
        git("add", "-A")
        git("commit", "-q", "-m", message)


if __name__ == "__main__":
    main()
