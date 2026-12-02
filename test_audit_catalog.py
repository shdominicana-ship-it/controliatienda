import copy
import tempfile
import unittest
from pathlib import Path
from audit_catalog import audit, read_catalog, BRANDS
import json

class CatalogAuditTest(unittest.TestCase):
    def setUp(self):
        self.p = dict(id=1, sku="TEST-1", brand="MOES", name="Prueba", desc="Prueba", cat="Domótica", price=100, sale=0, stock=1, active=True, image="", verified="true")

    def test_pending_is_warning(self):
        p = dict(self.p, price=0)
        result = audit([p])
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["stats"]["MOES"]["missing"], 1)
        self.assertEqual(result["stats"]["MOES"]["zero_price"], 1)

    def test_duplicate_identity(self):
        result = audit([self.p, dict(self.p, sku="test-1")])
        self.assertEqual(len(result["errors"]), 2)

    def test_invalid_commercial_fields(self):
        result = audit([dict(self.p, price=-1, stock=-1, sale=50, proPrice=-2)])
        self.assertEqual(len(result["errors"]), 4)

    def test_duplicate_variant(self):
        p = dict(self.p, variant_group="g", variant_options={"Color":"Blanco", "Botones":"2"})
        q = dict(p, id=2, sku="TEST-2", variant_options={"Botones":"2", "Color":"blanco"})
        self.assertTrue(any("variante duplicada" in e for e in audit([p,q])["errors"]))

    def test_local_files(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "images").mkdir()
            p = dict(self.p, image="./images/test.jpg")
            self.assertTrue(audit([p], root)["errors"])
            (root / "images/test.jpg").write_bytes(b"test")
            self.assertFalse(audit([p], root)["errors"])
            (root / "images/test.jpg").write_bytes(b"")
            self.assertTrue(audit([p], root)["errors"])

    def test_external_and_unsafe_paths(self):
        self.assertFalse(audit([dict(self.p, image="https://example.org/image.jpg")])["errors"])
        self.assertTrue(audit([dict(self.p, image="javascript:alert(1)")])["errors"])

    def test_parser_and_readonly(self):
        html = "\n".join("const "+var+"="+json.dumps([dict(self.p, brand=brand, id=i, sku=str(i))])+";" for i,(var,brand) in enumerate(BRANDS.items(),1))
        rows = read_catalog(html)
        old = copy.deepcopy(rows)
        self.assertEqual(len(rows),3)
        self.assertFalse(audit(rows)["errors"])
        self.assertEqual(rows,old)
        with self.assertRaises(ValueError):
            read_catalog("")

if __name__ == "__main__":
    unittest.main()
