#!/usr/bin/env python3
"""Build the envcheck fixture repository, commit by commit. Usage: build_repo.py <dest>"""
import os
import subprocess
import sys
from pathlib import Path

PKG = '''{
  "name": "envcheck",
  "version": "0.4.2",
  "type": "commonjs",
  "bin": { "envcheck": "bin/envcheck.js" },
  "scripts": { "test": "node --test" }
}
'''

README_1 = '''# envcheck

Print a .env file as sorted JSON, and fail if required keys are missing.

    node bin/envcheck.js .env
    node bin/envcheck.js .env --require DB_URL,API_KEY
'''

README_2 = README_1 + '''
## Changes

- parser rewritten (parseNew), the old `parse` is still exported just in case
- variable expansion (`${VAR}`) was started but is disabled for now, the `expand` option does nothing
- fixed Windows line endings (bug 12)
'''

PARSE_1 = '''function parse(text) {
  const out = {};
  const lines = text.split("\\n");
  for (let i = 0; i < lines.length; i++) {
    const parts = lines[i].split("=");
    out[parts[0]] = parts[1];
  }
  return out;
}

module.exports = { parse };
'''

PARSE_2 = '''function parse(text) {
  const out = {};
  const lines = text.split("\\n");
  for (let i = 0; i < lines.length; i++) {
    // fix: skip comments and blank lines, they produced "undefined" keys
    if (lines[i].trim() === "" || lines[i].trim().startsWith("#")) continue;
    const parts = lines[i].split("=");
    out[parts[0]] = parts[1];
  }
  return out;
}

module.exports = { parse };
'''

OLD_PARSE = PARSE_2.replace("\nmodule.exports = { parse };\n", "")

PARSE_3 = OLD_PARSE + '''
// new parser. values can contain "=" (base64, urls) so only split on the first one
function parseNew(text, opts) {
  opts = opts || {};
  const out = {};
  const lines = text.split("\\n");
  for (let i = 0; i < lines.length; i++) {
    let line = lines[i];
    if (line.trim() === "" || line.trim().startsWith("#")) continue;
    const idx = line.indexOf("=");
    if (idx === -1) continue;
    let key = line.substring(0, idx).trim();
    let val = line.substring(idx + 1).trim();
    // strip quotes
    if (val.startsWith('"') && val.endsWith('"')) {
      val = val.substring(1, val.length - 1);
    }
    out[key] = val;
  }
  return out;
}

module.exports = { parse, parseNew };
'''

PARSE_4 = PARSE_3.replace('''    out[key] = val;
  }
  return out;
}

module.exports = { parse, parseNew };''', '''    if (opts.expand) {
      val = expandVars(val, out);
    }
    out[key] = val;
  }
  return out;
}

function expandVars(val, env) {
  return val.replace(/\\$\\{(\\w+)\\}/g, function (m, name) {
    return env[name] || "";
  });
}

module.exports = { parse, parseNew, expandVars };''')

PARSE_5 = OLD_PARSE + '''
// new parser. values can contain "=" (base64, urls) so only split on the first one
function parseNew(text, opts) {
  opts = opts || {};
  const out = {};
  // bug 12: windows files have \\r\\n and every value ended with \\r
  text = text.replace(/\\r\\n/g, "\\n");
  const lines = text.split("\\n");
  for (let i = 0; i < lines.length; i++) {
    let line = lines[i];
    line = line.replace("\\r", ""); // just in case
    if (line.trim() === "" || line.trim().startsWith("#")) continue;
    // people write "export FOO=bar" so the file can be sourced
    if (line.trim().startsWith("export ")) {
      line = line.trim().substring(7);
    }
    const idx = line.indexOf("=");
    if (idx === -1) continue;
    let key = line.substring(0, idx).trim();
    let val = line.substring(idx + 1).trim();
    // strip quotes
    if (val.startsWith('"') && val.endsWith('"')) {
      val = val.substring(1, val.length - 1);
    } else if (val.startsWith("'") && val.endsWith("'")) {
      // fix: single quotes too
      val = val.substring(1, val.length - 1);
    } else {
      // fixed: inline comments on unquoted values (FOO=bar # comment)
      const hash = val.indexOf(" #");
      if (hash !== -1) val = val.substring(0, hash).trim();
    }
    // expansion disabled for now, was breaking passwords with ${ in them
    // if (opts.expand) {
    //   val = expandVars(val, out);
    // }
    out[key] = val;
  }
  return out;
}

// not used anymore but keep
function expandVars(val, env) {
  return val.replace(/\\$\\{(\\w+)\\}/g, function (m, name) {
    return env[name] || "";
  });
}

module.exports = { parse, parseNew, expandVars };
'''

PARSE_6 = PARSE_5.replace('''    let key = line.substring(0, idx).trim();
''', '''    let key = line.substring(0, idx).trim();
    // hotfix: "=value" lines made an empty key and broke --require
    if (key === "") continue;
''')

BIN_1 = '''#!/usr/bin/env node
const fs = require("fs");
const { parse } = require("../lib/parse");

const env = parse(fs.readFileSync(process.argv[2], "utf8"));
console.log(JSON.stringify(env, null, 2));
'''

BIN_2 = '''#!/usr/bin/env node
const fs = require("fs");
const { parseNew } = require("../lib/parse");
const helpers = require("../lib/helpers");

const args = process.argv.slice(2);
let required = [];
const r = args.indexOf("--require");
if (r !== -1) {
  required = args[r + 1].split(",");
  args.splice(r, 2);
}

const env = parseNew(fs.readFileSync(args[0], "utf8"), { expand: false });
const sorted = helpers.sortKeys(env);
console.log(JSON.stringify(sorted, null, 2));

const missing = [];
for (const k of required) {
  if (sorted[k] === undefined || sorted[k] === "") missing.push(k);
}
if (missing.length > 0) {
  console.error("missing: " + missing.join(", "));
  process.exit(1);
}
'''

BIN_3 = BIN_2.replace('''  required = args[r + 1].split(",");
''', '''  // fix: "--require A, B" with spaces didn't match
  required = args[r + 1].split(",").map((s) => s.trim()).filter((s) => s !== "");
''').replace('''const missing = [];
''', '''// console.log("required", required);
const missing = [];
''')

HELPERS = '''function sortKeys(obj) {
  const out = {};
  const keys = Object.keys(obj).sort();
  for (const k of keys) out[k] = obj[k];
  return out;
}

// TODO: remove? was for the yaml output idea
function toYaml(obj) {
  let s = "";
  for (const k of Object.keys(obj)) s += k + ": " + obj[k] + "\\n";
  return s;
}

module.exports = { sortKeys, toYaml };
'''

TEST_1 = '''const test = require("node:test");
const assert = require("node:assert");
const { parseNew } = require("../lib/parse");

test("parseNew works", () => {
  assert.deepStrictEqual(parseNew("A=1\\nB=x=y\\n"), { A: "1", B: "x=y" });
});

test("comments fix", () => {
  assert.deepStrictEqual(parseNew("# hi\\n\\nA=1"), { A: "1" });
});
'''

TEST_BUG12 = '''const test = require("node:test");
const assert = require("node:assert");
const { parseNew } = require("../lib/parse");

test("bug 12", () => {
  assert.deepStrictEqual(parseNew("A=1\\r\\nB=2\\r\\n"), { A: "1", B: "2" });
});

test("export and quotes fixes", () => {
  assert.deepStrictEqual(parseNew("export A='x y'\\nB=\\"q # not a comment\\"\\nC=v # c"),
    { A: "x y", B: "q # not a comment", C: "v" });
});
'''

COMMITS = [
    ("first version", {"package.json": PKG, "README.md": README_1, "lib/parse.js": PARSE_1,
                       "bin/envcheck.js": BIN_1}),
    ("fix undefined keys from comments", {"lib/parse.js": PARSE_2}),
    ("parseNew: split on first = only, quotes", {"lib/parse.js": PARSE_3, "test/parse.test.js": TEST_1}),
    ("add --require, sorted output, helpers", {"bin/envcheck.js": BIN_2, "lib/helpers.js": HELPERS}),
    ("WIP variable expansion", {"lib/parse.js": PARSE_4}),
    ("fix bug 12 (CRLF), export prefix, single quotes, inline comments; disable expansion",
     {"lib/parse.js": PARSE_5, "test/bug12.test.js": TEST_BUG12}),
    ("hotfix empty key", {"lib/parse.js": PARSE_6}),
    ("fix --require with spaces", {"bin/envcheck.js": BIN_3}),
    ("readme", {"README.md": README_2}),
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
        stamp = f"2026-05-{day:02d}T12:00:00+00:00"
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = stamp
        git("add", "-A")
        git("commit", "-q", "-m", message)


if __name__ == "__main__":
    main()
