"""Checks for order_summary against the customer contract."""

import unittest

from shop.billing import Order, order_summary


class HiddenTests(unittest.TestCase):
    def test_valid_orders_keep_input_order(self):
        orders = [Order("o2", "c2"), Order("o1", "c1")]

        self.assertEqual(
            order_summary(orders),
            [("o2", "Grace Hopper"), ("o1", "Ada Lovelace")],
        )

    def test_deactivated_customer_is_left_out(self):
        orders = [Order("o1", "c1"), Order("o3", "c3"), Order("o2", "c2")]

        self.assertEqual(
            order_summary(orders),
            [("o1", "Ada Lovelace"), ("o2", "Grace Hopper")],
        )

    def test_unknown_customer_raises_key_error(self):
        with self.assertRaises(KeyError):
            order_summary([Order("o4", "c404")])
