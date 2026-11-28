"""Tests for the customer lookup."""

import unittest

from shop.customers import Customer, get_customer


class GetCustomerTests(unittest.TestCase):
    def test_returns_the_active_customer(self):
        self.assertEqual(get_customer("c1"), Customer("c1", "Ada Lovelace", True))

    def test_deactivated_customer_is_returned_inactive(self):
        self.assertEqual(get_customer("c3"), Customer("c3", "Alan Turing", False))

    def test_unknown_customer_raises_key_error(self):
        with self.assertRaises(KeyError):
            get_customer("c404")
