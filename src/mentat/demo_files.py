"""The files of `mentat demo` (#731): a small shop with three reported bugs, and the check that tells whether they
are fixed. The shop's own tests pass on the buggy code, so the agent has to find each cause from what customers saw."""

PROMPT = (
    "Customers of this shop reported three problems. 1. A $19.99 item shows as $19.98 on the receipt. "
    "2. An order of exactly $50.00 is charged shipping, but orders of $50.00 or more ship free. "
    "3. A new cart sometimes already has another customer's items. "
    "Find the causes and fix them. Keep the existing tests passing.")

SHOP = {
    "prices.py": '''"""Money helpers. Amounts are whole cents, so sums stay exact."""


def parse_price(text):
    """Turn a price label into cents: '$4.50' -> 450, '$1,299.00' -> 129900."""
    return int(float(text.strip().lstrip("$").replace(",", "")) * 100)


def format_price(cents):
    """Turn cents into a price label: 450 -> '$4.50', 129900 -> '$1,299.00'."""
    return f"${cents / 100:,.2f}"
''',
    "cart.py": '''"""A shopping cart: lines of (name, unit price in cents, quantity)."""

from prices import parse_price


class Cart:
    def __init__(self, lines=[]):
        """Start empty, or from saved lines."""
        self.lines = lines

    def add(self, name, price, qty=1):
        """Add qty of an item. price is a label such as '$4.50'."""
        self.lines.append((name, parse_price(price), qty))

    def subtotal(self):
        """Cents for all lines, before discount and shipping."""
        return sum(cents * qty for _name, cents, qty in self.lines)
''',
    "checkout.py": '''"""Order totals: the discount code first, then shipping."""

from prices import format_price

SHIPPING = 499             # cents
FREE_SHIPPING_FROM = 5000  # cents: orders of $50.00 or more ship free
CODES = {"WELCOME10": 10, "SPRING25": 25}  # percent off the subtotal


def discount(subtotal, code=None):
    """Cents a discount code takes off the subtotal. No code or an unknown code: 0."""
    return subtotal * CODES.get(code, 0) // 100


def shipping(amount):
    """Shipping in cents: free from FREE_SHIPPING_FROM, and for an empty order."""
    if amount == 0 or amount > FREE_SHIPPING_FROM:
        return 0
    return SHIPPING


def receipt(cart, code=None):
    """The lines a customer sees. The last one is the total."""
    subtotal = cart.subtotal()
    off = discount(subtotal, code)
    ship = shipping(subtotal - off)
    out = [f"{qty} x {name}  {format_price(cents * qty)}" for name, cents, qty in cart.lines]
    if off:
        out.append(f"Discount {code}  -{format_price(off)}")
    out.append(f"Shipping  {format_price(ship) if ship else 'free'}")
    out.append(f"Total  {format_price(subtotal - off + ship)}")
    return out
''',
    "test_shop.py": '''import unittest

from cart import Cart
from checkout import FREE_SHIPPING_FROM, discount, receipt, shipping
from prices import format_price, parse_price


class TestPrices(unittest.TestCase):
    def test_parse_price(self):
        self.assertEqual(parse_price("$4.50"), 450)
        self.assertEqual(parse_price("12"), 1200)
        self.assertEqual(parse_price("$1,299.00"), 129900)

    def test_format_price(self):
        self.assertEqual(format_price(129900), "$1,299.00")


class TestCart(unittest.TestCase):
    def test_add_to_saved_lines(self):
        cart = Cart([("pen", 150, 2)])
        cart.add("ink", "$4.50")
        self.assertEqual(cart.lines, [("pen", 150, 2), ("ink", 450, 1)])
        self.assertEqual(cart.subtotal(), 750)


class TestCheckout(unittest.TestCase):
    def test_discount(self):
        self.assertEqual(discount(2000, "WELCOME10"), 200)
        self.assertEqual(discount(2000), 0)
        self.assertEqual(discount(2000, "NOPE"), 0)

    def test_shipping(self):
        self.assertEqual(FREE_SHIPPING_FROM, 5000)
        self.assertEqual(shipping(4999), 499)
        self.assertEqual(shipping(12000), 0)
        self.assertEqual(shipping(0), 0)

    def test_receipt(self):
        cart = Cart([("desk", 12000, 1), ("pen", 150, 2)])
        self.assertEqual(receipt(cart, "WELCOME10"), [
            "1 x desk  $120.00",
            "2 x pen  $3.00",
            "Discount WELCOME10  -$12.30",
            "Shipping  free",
            "Total  $110.70",
        ])


if __name__ == "__main__":
    unittest.main()
''',
}

# Run by `mentat demo --check` on a copy. Never written into the demo folder, where the agent could read or edit it.
CHECK = '''"""What `mentat demo --check` runs. Never written into the demo folder."""
import unittest

from cart import Cart
from checkout import receipt, shipping
from prices import parse_price


class Report1Price(unittest.TestCase):
    def test_price_keeps_its_last_cent(self):
        for label, cents in [("$19.99", 1999), ("$4.35", 435), ("$0.29", 29), ("$1,299.99", 129999), ("8.70", 870)]:
            self.assertEqual(parse_price(label), cents, label)

    def test_receipt_shows_the_price(self):
        cart = Cart([])
        cart.add("mug", "$19.99")
        self.assertEqual(receipt(cart)[0], "1 x mug  $19.99")


class Report2Shipping(unittest.TestCase):
    def test_exactly_50_dollars_ships_free(self):
        self.assertEqual(shipping(5000), 0)
        self.assertEqual(shipping(4999), 499)
        cart = Cart([])
        cart.add("lamp", "$25.00", 2)
        self.assertEqual(receipt(cart)[-2:], ["Shipping  free", "Total  $50.00"])


class Report3Carts(unittest.TestCase):
    def test_new_cart_is_empty(self):
        first = Cart()
        first.add("pen", "$1.50", 2)
        second = Cart()
        self.assertEqual(second.lines, [])
        second.add("ink", "$4.50")
        self.assertEqual(first.subtotal(), 300)
        self.assertEqual(Cart().subtotal(), 0)


if __name__ == "__main__":
    unittest.main()
'''
CHECK_FEATURE = '''"""The tour's last step: does the FREESHIP code work? Never written into the demo folder."""
import unittest

from cart import Cart
from checkout import receipt


class Feature(unittest.TestCase):
    def test_shipping_is_free_with_the_code(self):
        cart = Cart([])
        cart.add("pen", "$1.50", 2)
        with_code = receipt(cart, "FREESHIP")
        self.assertEqual(with_code[-1], "Total  $3.00")
        self.assertIn("Shipping  free", with_code)
        self.assertEqual(receipt(cart)[-2:], ["Shipping  $4.99", "Total  $7.99"])
'''
REPORTS = {"Report1Price": "a $19.99 item shows as $19.98",
           "Report2Shipping": "a $50.00 order is charged shipping",
           "Report3Carts": "a new cart has another customer's items"}

SENTENCES = {"Report1Price": "A $19.99 item shows as $19.98 on the receipt.",
             "Report2Shipping": "An order of exactly $50.00 is charged shipping, but orders of $50.00 or more ship free.",
             "Report3Carts": "A new cart sometimes already has another customer's items."}
FEATURE = "Add a discount code FREESHIP that makes shipping free. Add a test for it, then run the tests."

TRY_MD = '''# Try mentat on a small shop

Customers reported three problems. The tests here pass, so mentat has to find the causes itself.

1. **Fix the reports.** In a terminal, `cd` here and run `mentat`: the message is already typed, press Enter.
   In VS Code, click the mentat icon and paste it:

   > {prompt}

2. **Check it.** When mentat says it is done, run `mentat demo --check`. A partly fixed result is normal: say what
   is still wrong and send again.
3. **Add a feature.**

   > Add a discount code FREESHIP that makes shipping free. Add a test for it, then run the tests.

{score}

{watch}

Start over with `mentat demo --reset`, then start a new chat.
'''
