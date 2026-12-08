from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from poe2_overlay.public_stash import PublicRow, from_tab, load_public_csv


class PublicTests(unittest.TestCase):
    def test_only_chosen_tab_and_no_cash(self):
        rows = [PublicRow("Sell", "Divine Orb", 5), PublicRow("Sell", "divine-orb", 2),
                PublicRow("Buy", "Divine Orb", 88), PublicRow("Sell", "exalted-orb", 30),
                PublicRow("Sell", "No price", 5), PublicRow("Sell", "Support Gem", None)]
        stash, skip = from_tab(rows, "Sell", "L", "exalted-orb",
                               ["divine-orb", "exalted-orb", "support-gem"])
        self.assertEqual(stash.items, {"divine-orb": (7, 0)})
        self.assertEqual(skip, ["No price", "Support Gem"])

    def test_ambiguous_is_not_guessed(self):
        stash, skip = from_tab([PublicRow("Sell", "Divine Orb", 2)],
                               "Sell", "L", "coin", ["divine-orb", "divineorb"])
        self.assertFalse(stash.items)
        self.assertEqual(skip, ["Divine Orb"])

    def test_csv_header_aliases_and_unknown_quantity(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "snapshot.csv"
            p.write_text('\ufeffStash Tab,Item Name,Quantity,Unit Price\n'
                         'Sell,Divine Orb,"1,250",12\nSell,Example,unknown,5\n',
                         encoding="utf-8")
            self.assertEqual(load_public_csv(p), [PublicRow("Sell", "Divine Orb", 1250),
                                                   PublicRow("Sell", "Example", None)])

    def test_missing_tab_is_rejected(self):
        with TemporaryDirectory() as d:
            p = Path(d) / "snapshot.csv"
            p.write_text("Item,Quantity\nExample,1\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_public_csv(p)
