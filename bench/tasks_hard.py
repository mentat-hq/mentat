"""Harder tasks: changes across several files, TypeScript, a layered Python backend, async code."""

HARD = [
    {
        "id": "py-rename-across-package",
        "prompt": "Rename the function get_usr to get_user everywhere in the shop package (definition and "
                  "every caller). Keep get_usr working as a deprecated alias that emits a "
                  "DeprecationWarning. Make the tests pass.",
        "files": {
            "shop/__init__.py": "",
            "shop/users.py": "USERS = {1: 'ann', 2: 'bob'}\n\n\ndef get_usr(user_id):\n    return USERS.get(user_id)\n",
            "shop/orders.py": "from shop.users import get_usr\n\n\ndef order_owner(order):\n"
                              "    return get_usr(order['user_id'])\n",
            "shop/report.py": "from shop import users\n\n\ndef names(ids):\n    return [users.get_usr(i) for i in ids]\n",
            "test_shop.py": "import unittest\nimport warnings\nimport pathlib\nfrom shop import users, orders, report\n\n\n"
                            "class T(unittest.TestCase):\n    def test_new_name(self):\n"
                            "        self.assertEqual(users.get_user(1), 'ann')\n\n"
                            "    def test_callers_work(self):\n"
                            "        self.assertEqual(orders.order_owner({'user_id': 2}), 'bob')\n"
                            "        self.assertEqual(report.names([1, 2]), ['ann', 'bob'])\n\n"
                            "    def test_callers_use_new_name(self):\n"
                            "        for f in ('shop/orders.py', 'shop/report.py'):\n"
                            "            self.assertNotIn('get_usr', pathlib.Path(f).read_text(), f)\n\n"
                            "    def test_old_name_deprecated(self):\n"
                            "        with warnings.catch_warnings(record=True) as w:\n"
                            "            warnings.simplefilter('always')\n"
                            "            self.assertEqual(users.get_usr(1), 'ann')\n"
                            "        self.assertTrue(any(issubclass(x.category, DeprecationWarning) for x in w))\n",
        },
    },
    {
        "id": "py-backend-filter-sort",
        "prompt": "Add filtering and sorting to the GET /tasks endpoint. handle_list_tasks(query, conn) gets the "
                  "query-string parameters as a dict. Support ?status=open|done (filter) and "
                  "?sort=created|-created|title|-title (a leading - means descending; default created). "
                  "Invalid status or sort must return (400, {'error': ...}). Keep the layers: SQL stays in "
                  "repo.py, validation in api.py. Never put user input into SQL text.",
        "files": {
            "app/__init__.py": "",
            "app/db.py": "import sqlite3\n\n\ndef connect():\n    c = sqlite3.connect(':memory:')\n"
                         "    c.execute('CREATE TABLE tasks (id INTEGER PRIMARY KEY, title TEXT, status TEXT, created INTEGER)')\n"
                         "    return c\n",
            "app/repo.py": "def list_tasks(conn):\n"
                           "    rows = conn.execute('SELECT id, title, status, created FROM tasks ORDER BY created').fetchall()\n"
                           "    return [dict(zip(('id', 'title', 'status', 'created'), r)) for r in rows]\n",
            "app/api.py": "from app import repo\n\n\ndef handle_list_tasks(query, conn):\n"
                          "    return 200, {'tasks': repo.list_tasks(conn)}\n",
            "test_api.py": "import unittest\nfrom app.db import connect\nfrom app.api import handle_list_tasks\n\n\n"
                           "class T(unittest.TestCase):\n    def setUp(self):\n        self.c = connect()\n"
                           "        self.c.executemany('INSERT INTO tasks (title, status, created) VALUES (?, ?, ?)',\n"
                           "            [('b', 'open', 2), ('a', 'done', 1), ('c', 'open', 3)])\n\n"
                           "    def titles(self, q):\n        s, body = handle_list_tasks(q, self.c)\n"
                           "        self.assertEqual(s, 200)\n        return [t['title'] for t in body['tasks']]\n\n"
                           "    def test_default(self):\n        self.assertEqual(self.titles({}), ['a', 'b', 'c'])\n\n"
                           "    def test_filter(self):\n        self.assertEqual(self.titles({'status': 'open'}), ['b', 'c'])\n\n"
                           "    def test_sort(self):\n        self.assertEqual(self.titles({'sort': '-title'}), ['c', 'b', 'a'])\n"
                           "        self.assertEqual(self.titles({'sort': '-created', 'status': 'open'}), ['c', 'b'])\n\n"
                           "    def test_invalid(self):\n"
                           "        for q in ({'status': 'x'}, {'sort': 'id; DROP TABLE tasks'}, {'sort': 'status'}):\n"
                           "            self.assertEqual(handle_list_tasks(q, self.c)[0], 400, q)\n"
                           "        self.assertEqual(len(self.titles({})), 3)\n",
        },
    },
    {
        "id": "ts-cart-discounts",
        "prompt": "Add discount codes to the shopping cart (TypeScript). Add a DiscountCode type in types.ts "
                  "and implement applyCode(cart, code) and total(cart) in cart.ts so the tests pass. Codes: "
                  "'SAVE10' = 10% off the subtotal, 'FLAT5' = 5 off (never below 0), unknown codes throw an "
                  "Error. Only one code at a time (applying a new one replaces the old). Amounts are in cents.",
        "files": {
            "types.ts": "export interface Item {\n  sku: string;\n  priceCents: number;\n  qty: number;\n}\n\n"
                        "export interface Cart {\n  items: Item[];\n}\n",
            "cart.ts": "import type { Cart } from './types.ts';\n\n"
                       "export function subtotal(cart: Cart): number {\n"
                       "  return cart.items.reduce((s, i) => s + i.priceCents * i.qty, 0);\n}\n",
            "cart.test.ts": "import test from 'node:test';\nimport assert from 'node:assert';\n"
                            "import { applyCode, subtotal, total } from './cart.ts';\n\n"
                            "const cart = () => ({ items: [{ sku: 'a', priceCents: 1000, qty: 2 }, { sku: 'b', priceCents: 250, qty: 1 }] });\n\n"
                            "test('no code', () => assert.strictEqual(total(cart()), 2250));\n"
                            "test('SAVE10', () => assert.strictEqual(total(applyCode(cart(), 'SAVE10')), 2025));\n"
                            "test('FLAT5', () => assert.strictEqual(total(applyCode(cart(), 'FLAT5')), 1750));\n"
                            "test('FLAT5 never negative', () => assert.strictEqual(total(applyCode({ items: [{ sku: 'c', priceCents: 300, qty: 1 }] }, 'FLAT5')), 0));\n"
                            "test('replace code', () => assert.strictEqual(total(applyCode(applyCode(cart(), 'FLAT5'), 'SAVE10')), 2025));\n"
                            "test('unknown', () => assert.throws(() => applyCode(cart(), 'NOPE')));\n"
                            "test('does not mutate', () => { const c = cart(); applyCode(c, 'SAVE10'); assert.strictEqual(total(c), 2250); });\n"
                            "test('subtotal unchanged', () => assert.strictEqual(subtotal(applyCode(cart(), 'SAVE10')), 2250));\n",
        },
    },
    {
        "id": "py-state-leak-bug",
        "prompt": "test_pricing.py fails: results leak between calls that should be independent. Find the "
                  "causes (there may be more than one) and fix the code, not the tests.",
        "files": {
            "cache.py": "_cache = {}\n\n\ndef cached(fn):\n    def wrapper(*args):\n"
                        "        if args not in _cache:\n            _cache[args] = fn(*args)\n        return _cache[args]\n"
                        "    return wrapper\n",
            "pricing.py": "from cache import cached\n\n\n@cached\ndef price(sku):\n    return {'a': 10, 'b': 20}[sku]\n\n\n"
                          "@cached\ndef tax(sku):\n    return {'a': 1, 'b': 2}[sku]\n\n\n"
                          "def add_line(sku, lines=[]):\n    lines.append((sku, price(sku) + tax(sku)))\n    return lines\n",
            "test_pricing.py": "import unittest\nfrom pricing import price, tax, add_line\n\n\n"
                               "class T(unittest.TestCase):\n    def test_price_then_tax(self):\n"
                               "        self.assertEqual(price('a'), 10)\n        self.assertEqual(tax('a'), 1)\n\n"
                               "    def test_lines(self):\n        self.assertEqual(add_line('b'), [('b', 22)])\n"
                               "        self.assertEqual(add_line('a'), [('a', 11)])\n",
        },
    },
    {
        "id": "js-async-retry",
        "prompt": "Implement retry(fn, options) in retry.js so the tests pass. It calls the async function fn; "
                  "on failure it waits and tries again, up to options.retries extra attempts, with "
                  "exponential backoff: delayMs, 2*delayMs, 4*delayMs... Waiting must use options.sleep(ms) "
                  "(tests pass a fake). Only retry errors for which options.shouldRetry(err) is true "
                  "(default: all). If all attempts fail, throw the last error.",
        "files": {
            "retry.js": "async function retry(fn, options = {}) {\n  throw new Error('not implemented');\n}\n\n"
                        "module.exports = { retry };\n",
            "retry.test.js": "const test = require('node:test');\nconst assert = require('node:assert');\n"
                             "const { retry } = require('./retry.js');\n\n"
                             "function flaky(failures, err = new Error('boom')) {\n  let n = 0;\n"
                             "  return async () => { n++; if (n <= failures) throw err; return n; };\n}\n\n"
                             "test('succeeds after failures with backoff', async () => {\n  const waits = [];\n"
                             "  const r = await retry(flaky(2), { retries: 3, delayMs: 100, sleep: async ms => waits.push(ms) });\n"
                             "  assert.strictEqual(r, 3);\n  assert.deepStrictEqual(waits, [100, 200]);\n});\n\n"
                             "test('gives up with last error', async () => {\n  const waits = [];\n"
                             "  await assert.rejects(retry(flaky(9), { retries: 2, delayMs: 10, sleep: async ms => waits.push(ms) }), /boom/);\n"
                             "  assert.deepStrictEqual(waits, [10, 20]);\n});\n\n"
                             "test('shouldRetry false stops at once', async () => {\n  let calls = 0;\n"
                             "  const fn = async () => { calls++; throw new TypeError('bad input'); };\n"
                             "  await assert.rejects(retry(fn, { retries: 5, delayMs: 1, sleep: async () => {}, shouldRetry: e => !(e instanceof TypeError) }), TypeError);\n"
                             "  assert.strictEqual(calls, 1);\n});\n\n"
                             "test('no retries needed', async () => {\n"
                             "  assert.strictEqual(await retry(async () => 'ok', { retries: 2, delayMs: 5, sleep: async () => {} }), 'ok');\n});\n",
        },
    },
]
