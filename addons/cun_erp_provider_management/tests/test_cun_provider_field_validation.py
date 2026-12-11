"""Pruebas puras: `python -m unittest ...` sin dependencia Odoo."""
import unittest
from ..services.provider_field_validation import validate_field


class TestCunProviderFieldValidation(unittest.TestCase):
    def test_legitimate_business_name(self):
        self.assertFalse(validate_field("provider_name", "3M Diseño & Soluciones S.A.S."))
        self.assertFalse(validate_field("provider_name", "Ángela María Pérez"))

    def test_quotation_candidate_contact_errors_are_field_specific(self):
        # QA regression: CUN quotation candidate, not the NIT checker.
        self.assertIn("Correo", validate_field("email", "Juan_millan.com"))
        phone_issue = validate_field("phone", "3214312131212121")
        self.assertIn("15 dígitos", phone_issue)
        self.assertFalse(validate_field("email", "juan_millan@empresa.com"))
        self.assertFalse(validate_field("phone", "3214312131"))

    def test_basic_form_rejects_invalid(self):
        self.assertTrue(validate_field("email", "sin-arroba.example.com"))
        self.assertTrue(validate_field("phone", "abc"))
        self.assertTrue(validate_field("zip", "12A456"))
        self.assertTrue(validate_field("street", "A"))

    def test_provider_name_maximum_and_excess(self):
        valid_name = "Esta es una prueba de validación para comprobar que el campo permite usar exactamente ciento sesenta y un caracteres, incluyendo espacios y signos de puntuación"
        self.assertEqual(len(valid_name), 160)
        self.assertFalse(validate_field("provider_name", valid_name))
        error = validate_field("provider_name", valid_name + "X")
        self.assertIn("161", error)
        self.assertIn("160", error)

    def test_email_domain_typo_and_limits(self):
        for value in (
            "compras@empresa.com", "proveedor@cun.edu.co", "usuario+ventas@empresa.technology",
            "usuario@mi-empresa.co", "a@b.co",
        ):
            with self.subTest(email=value):
                self.assertFalse(validate_field("email", value))
        for value in (
            "agsgh@gmail.comaaaaaaaaaaaaaaaaaa", "agsgh@gmail.comaaaaa",
            "usuario@empresa..co", "usuario@-empresa.com", "usuario@empresa-.co",
            "usuario@empresa.c", "usuario@empresa.123", "usuarioempresa.co",
            "usuario@empresa.com@extra.com", ".usuario@empresa.com", "usuario..x@empresa.com",
            "x" * 65 + "@empresa.com", "a@" + "b" * 64 + ".com", "a" * 250 + "@b.co",
        ):
            with self.subTest(email=value):
                self.assertTrue(validate_field("email", value))

    def test_bank_account_numeric_and_zero_prefix(self):
        self.assertFalse(validate_field("bank_account_number", "0000000123"))
        self.assertTrue(validate_field("bank_account_number", "1234-5678"))
        self.assertFalse(validate_field("bank_account_name", "SOLUCIONES & CÍA S.A.S."))

    def test_long_fields(self):
        self.assertTrue(validate_field("provider_name", "Z" * 161))
        self.assertTrue(validate_field("street2", "Z" * 121))

    def test_urban_and_rural_addresses(self):
        for value in (
            "Calle 80 # 102-15",
            "Carrera 7 # 32-16",
            "Vereda El Carmen",
            "Km 4 vía Chía, Finca El Roble",
            "Manzana A Casa 8",
            "Cl. 5 # 1-2",
            "Av. Boyacá Nº 80-10",
            "Diagonal 45B # 12-30",
        ):
            with self.subTest(address=value):
                self.assertFalse(validate_field("street", value))

    def test_gibberish_and_incomplete_addresses_are_rejected(self):
        for value in (
            "6$%$%%%%555555$$$$$$",
            "8&//))()(())",
            "ABC",
            "123456789",
            "AAAAAAA 123",
            "Calle ######## 12",
            "Dirección 🚀 12",
            "Calle 7 <script>alert(1)</script>",
            "Calle_70 # 10-20",
            "C" * 161,
        ):
            with self.subTest(address=value):
                self.assertTrue(validate_field("street", value))

    def test_optional_address_complement(self):
        for value in ("", "Apto 301", "Torre B", "Interior 2", "401"):
            with self.subTest(complement=value):
                self.assertFalse(validate_field("street2", value))
        for value in ("&/))(()", "$$$$$", "A", "x" * 101):
            with self.subTest(complement=value):
                self.assertTrue(validate_field("street2", value))
