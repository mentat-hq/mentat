"""Coding tasks for the agent benchmark. Each task is a tiny project: source files, unittest tests
that fail at the start, and the instruction a person would give an agent like Cline."""

TASKS = [
    {
        "id": "fix-calc",
        "prompt": "The tests in this project fail. Run them, find the bugs in calc.py and fix them "
                  "so all tests pass. Don't change the tests.",
        "files": {
            "calc.py": "def add(a, b):\n    return a - b\n\n\ndef average(numbers):\n"
                       "    return sum(numbers) / len(numbers)\n\n\ndef is_even(n):\n    return n % 2 == 1\n",
            "test_calc.py": "import unittest\nfrom calc import add, average, is_even\n\n\n"
                            "class T(unittest.TestCase):\n"
                            "    def test_add(self):\n        self.assertEqual(add(2, 3), 5)\n\n"
                            "    def test_average(self):\n        self.assertEqual(average([1, 2, 3, 4]), 2.5)\n\n"
                            "    def test_average_empty(self):\n        self.assertEqual(average([]), 0)\n\n"
                            "    def test_is_even(self):\n        self.assertTrue(is_even(4))\n"
                            "        self.assertFalse(is_even(7))\n",
        },
    },
    {
        "id": "implement-slugify",
        "prompt": "Implement slugify() in text_utils.py as its docstring describes, so the tests pass.",
        "files": {
            "text_utils.py": 'def slugify(text):\n    """Turn text into a URL slug: lowercase, words joined by single\n'
                             '    hyphens, only a-z and 0-9 kept, no leading or trailing hyphens.\n'
                             '    "  Hello, World! 2024 " -> "hello-world-2024"\n    """\n'
                             '    raise NotImplementedError\n',
            "test_text_utils.py": "import unittest\nfrom text_utils import slugify\n\n\n"
                                  "class T(unittest.TestCase):\n    def test_basic(self):\n"
                                  "        self.assertEqual(slugify('  Hello, World! 2024 '), 'hello-world-2024')\n\n"
                                  "    def test_symbols(self):\n"
                                  "        self.assertEqual(slugify('C++ & Python -- Tips'), 'c-python-tips')\n\n"
                                  "    def test_empty(self):\n        self.assertEqual(slugify('!!!'), '')\n",
        },
    },
    {
        "id": "two-file-bug",
        "prompt": "cart_total() in cart.py gives wrong results for prices like '$1,234.50'. The tests show "
                  "it. Find the cause (it may be in another file) and fix it so all tests pass.",
        "files": {
            "prices.py": "def parse_price(text):\n    \"\"\"'$1,234.50' -> 1234.5\"\"\"\n"
                         "    return float(text.replace('$', ''))\n",
            "cart.py": "from prices import parse_price\n\n\ndef cart_total(items):\n"
                       "    \"\"\"items: list of (price_text, quantity).\"\"\"\n"
                       "    return round(sum(parse_price(p) * q for p, q in items), 2)\n",
            "test_cart.py": "import unittest\nfrom cart import cart_total\n\n\nclass T(unittest.TestCase):\n"
                            "    def test_simple(self):\n        self.assertEqual(cart_total([('$2.50', 2)]), 5.0)\n\n"
                            "    def test_thousands(self):\n"
                            "        self.assertEqual(cart_total([('$1,234.50', 1), ('$10', 3)]), 1264.5)\n",
        },
    },
    {
        "id": "add-methods",
        "prompt": "Add peek() and is_empty() to the Stack class in stack.py. peek() returns the top item "
                  "without removing it and raises IndexError on an empty stack. Make the tests pass.",
        "files": {
            "stack.py": "class Stack:\n    def __init__(self):\n        self._items = []\n\n"
                        "    def push(self, item):\n        self._items.append(item)\n\n"
                        "    def pop(self):\n        return self._items.pop()\n",
            "test_stack.py": "import unittest\nfrom stack import Stack\n\n\nclass T(unittest.TestCase):\n"
                             "    def test_peek(self):\n        s = Stack(); s.push(1); s.push(2)\n"
                             "        self.assertEqual(s.peek(), 2)\n        self.assertEqual(s.pop(), 2)\n\n"
                             "    def test_empty(self):\n        s = Stack()\n        self.assertTrue(s.is_empty())\n"
                             "        s.push(1)\n        self.assertFalse(s.is_empty())\n\n"
                             "    def test_peek_empty(self):\n"
                             "        with self.assertRaises(IndexError):\n            Stack().peek()\n",
        },
    },
    {
        "id": "pagination",
        "prompt": "Users report that paging through results skips or repeats items. Run the tests, find the "
                  "bug in pagination.py and fix it.",
        "files": {
            "pagination.py": "import math\n\n\ndef page_count(total, per_page):\n"
                             "    return total // per_page\n\n\ndef get_page(items, page, per_page):\n"
                             "    \"\"\"page is 1-based.\"\"\"\n    start = page * per_page\n"
                             "    return items[start:start + per_page]\n",
            "test_pagination.py": "import unittest\nfrom pagination import get_page, page_count\n\n\n"
                                  "class T(unittest.TestCase):\n    def test_first_page(self):\n"
                                  "        self.assertEqual(get_page(list(range(10)), 1, 3), [0, 1, 2])\n\n"
                                  "    def test_last_page(self):\n"
                                  "        self.assertEqual(get_page(list(range(10)), 4, 3), [9])\n\n"
                                  "    def test_count(self):\n        self.assertEqual(page_count(10, 3), 4)\n"
                                  "        self.assertEqual(page_count(9, 3), 3)\n        self.assertEqual(page_count(0, 3), 0)\n",
        },
    },
    {
        "id": "spec-top-words",
        "prompt": "Create words.py with a function top_words(text, n) that returns the n most common words "
                  "as (word, count) pairs, as the tests describe. Run the tests to check.",
        "files": {
            "test_words.py": "import unittest\nfrom words import top_words\n\n\nclass T(unittest.TestCase):\n"
                             "    def test_counts(self):\n"
                             "        self.assertEqual(top_words('b a b c a b', 2), [('b', 3), ('a', 2)])\n\n"
                             "    def test_case_and_punctuation(self):\n"
                             "        self.assertEqual(top_words('The cat. the CAT, the dog!', 2), [('the', 3), ('cat', 2)])\n\n"
                             "    def test_ties_alphabetical(self):\n"
                             "        self.assertEqual(top_words('pear apple fig', 3), [('apple', 1), ('fig', 1), ('pear', 1)])\n",
        },
    },
]

# Web app and Python backend tasks.
TASKS += [
    {
        "id": "js-currency",
        "prompt": "formatPrice in format.js is wrong for large numbers and negative amounts. Run the tests "
                  "and fix it. Don't change the tests.",
        "files": {
            "format.js": "// formatPrice(1234.5) -> '$1,234.50'; formatPrice(-3) -> '-$3.00'\n"
                         "function formatPrice(amount) {\n  return '$' + amount.toFixed(2);\n}\n\n"
                         "module.exports = { formatPrice };\n",
            "format.test.js": "const test = require('node:test');\nconst assert = require('node:assert');\n"
                              "const { formatPrice } = require('./format.js');\n\n"
                              "test('small', () => assert.strictEqual(formatPrice(3), '$3.00'));\n"
                              "test('thousands', () => assert.strictEqual(formatPrice(1234.5), '$1,234.50'));\n"
                              "test('millions', () => assert.strictEqual(formatPrice(1234567.891), '$1,234,567.89'));\n"
                              "test('negative', () => assert.strictEqual(formatPrice(-3), '-$3.00'));\n",
        },
    },
    {
        "id": "js-todo-reducer",
        "prompt": "Implement the todos reducer in todos.js (used by our React front end) so the tests pass. "
                  "It must not mutate the state it is given.",
        "files": {
            "todos.js": "// state: array of {id, text, done}\n"
                        "// actions: {type: 'add', id, text} | {type: 'toggle', id} | {type: 'remove', id}\n"
                        "function todos(state = [], action) {\n  throw new Error('not implemented');\n}\n\n"
                        "module.exports = { todos };\n",
            "todos.test.js": "const test = require('node:test');\nconst assert = require('node:assert');\n"
                             "const { todos } = require('./todos.js');\n\n"
                             "test('add', () => assert.deepStrictEqual(todos([], {type: 'add', id: 1, text: 'a'}),\n"
                             "  [{id: 1, text: 'a', done: false}]));\n"
                             "test('toggle', () => {\n  const s = Object.freeze([Object.freeze({id: 1, text: 'a', done: false})]);\n"
                             "  assert.deepStrictEqual(todos(s, {type: 'toggle', id: 1}), [{id: 1, text: 'a', done: true}]);\n});\n"
                             "test('remove', () => assert.deepStrictEqual(\n"
                             "  todos([{id: 1, text: 'a', done: false}, {id: 2, text: 'b', done: false}], {type: 'remove', id: 1}),\n"
                             "  [{id: 2, text: 'b', done: false}]));\n"
                             "test('unknown action returns same state', () => {\n  const s = [];\n"
                             "  assert.strictEqual(todos(s, {type: 'other'}), s);\n});\n",
        },
    },
    {
        "id": "py-sql-injection",
        "prompt": "find_users() in users.py breaks on names with quotes and is open to SQL injection. "
                  "Fix it to use a parameterized query. The tests show the problem.",
        "files": {
            "users.py": "import sqlite3\n\n\ndef find_users(conn, name):\n"
                        "    rows = conn.execute(f\"SELECT id, name FROM users WHERE name = '{name}'\").fetchall()\n"
                        "    return [{'id': r[0], 'name': r[1]} for r in rows]\n",
            "test_users.py": "import sqlite3\nimport unittest\nfrom users import find_users\n\n\n"
                             "class T(unittest.TestCase):\n    def setUp(self):\n"
                             "        self.c = sqlite3.connect(':memory:')\n"
                             "        self.c.execute('CREATE TABLE users (id INTEGER, name TEXT)')\n"
                             "        self.c.executemany('INSERT INTO users VALUES (?, ?)', [(1, 'ann'), (2, \"o'brien\")])\n\n"
                             "    def test_plain(self):\n"
                             "        self.assertEqual(find_users(self.c, 'ann'), [{'id': 1, 'name': 'ann'}])\n\n"
                             "    def test_quote(self):\n"
                             "        self.assertEqual(find_users(self.c, \"o'brien\"), [{'id': 2, 'name': \"o'brien\"}])\n\n"
                             "    def test_injection(self):\n"
                             "        self.assertEqual(find_users(self.c, \"x' OR '1'='1\"), [])\n",
        },
    },
    {
        "id": "py-api-handler",
        "prompt": "Implement create_user(payload, conn) in api.py as described in its docstring, so the "
                  "tests pass. It's the handler behind our POST /users endpoint.",
        "files": {
            "api.py": 'import sqlite3\n\n\ndef create_user(payload, conn):\n    """Validate and insert a user.\n\n'
                      '    payload: dict from the JSON body with "email" and "age".\n'
                      '    Returns (status, body):\n'
                      '      (201, {"id": <new id>, "email": <email lowercased>}) on success\n'
                      '      (400, {"error": "<message>"}) if email has no "@" or age is not an int 13..120\n'
                      '      (409, {"error": "email exists"}) if the email (case-insensitive) is taken\n'
                      '    Table: users(id INTEGER PRIMARY KEY, email TEXT UNIQUE, age INTEGER)\n    """\n'
                      '    raise NotImplementedError\n',
            "test_api.py": "import sqlite3\nimport unittest\nfrom api import create_user\n\n\n"
                           "class T(unittest.TestCase):\n    def setUp(self):\n"
                           "        self.c = sqlite3.connect(':memory:')\n"
                           "        self.c.execute('CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT UNIQUE, age INTEGER)')\n\n"
                           "    def test_ok(self):\n        status, body = create_user({'email': 'A@x.io', 'age': 30}, self.c)\n"
                           "        self.assertEqual(status, 201)\n        self.assertEqual(body['email'], 'a@x.io')\n"
                           "        self.assertIsInstance(body['id'], int)\n\n"
                           "    def test_bad_email(self):\n"
                           "        self.assertEqual(create_user({'email': 'nope', 'age': 30}, self.c)[0], 400)\n\n"
                           "    def test_bad_age(self):\n"
                           "        for age in (12, 121, '30', None):\n"
                           "            self.assertEqual(create_user({'email': 'a@x.io', 'age': age}, self.c)[0], 400)\n\n"
                           "    def test_duplicate(self):\n        create_user({'email': 'a@x.io', 'age': 30}, self.c)\n"
                           "        self.assertEqual(create_user({'email': 'A@X.IO', 'age': 31}, self.c), (409, {'error': 'email exists'}))\n\n"
                           "    def test_missing_field(self):\n"
                           "        self.assertEqual(create_user({'email': 'a@x.io'}, self.c)[0], 400)\n",
        },
    },
]
