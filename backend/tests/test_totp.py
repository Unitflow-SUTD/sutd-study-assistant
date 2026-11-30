"""TOTP generation against the RFC 6238 Appendix B test vectors.

https://www.rfc-editor.org/rfc/rfc6238#appendix-B
"""
import base64
from pathlib import Path
import sys
import unittest

# Mirror backend/bootstrap.py so the bundled vendor packages are importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vendor"))

from unitflow_otp.contracts import OtpError  # noqa: E402
from unitflow_otp.totp import TotpConfig, generate, parse_uri  # noqa: E402


def _base32(seed: str) -> str:
    return base64.b32encode(seed.encode("ascii")).decode("ascii")


SEEDS = {
    "SHA1": _base32("12345678901234567890"),
    "SHA256": _base32("12345678901234567890123456789012"),
    "SHA512": _base32("1234567890" * 6 + "1234"),
}

# (Unix time, SHA1, SHA256, SHA512), 8 digits, 30-second period.
VECTORS = (
    (59, "94287082", "46119246", "90693936"),
    (1111111109, "07081804", "68084774", "25091201"),
    (1111111111, "14050471", "67062674", "99943326"),
    (1234567890, "89005924", "91819424", "93441116"),
    (2000000000, "69279037", "90698825", "38618901"),
    (20000000000, "65353130", "77737706", "47863826"),
)


class Rfc6238Vectors(unittest.TestCase):
    def test_all_algorithms_match_rfc(self):
        for at, *expected in VECTORS:
            for algorithm, code in zip(("SHA1", "SHA256", "SHA512"), expected):
                with self.subTest(at=at, algorithm=algorithm):
                    config = TotpConfig(SEEDS[algorithm], algorithm, digits=8, period=30)
                    self.assertEqual(generate(config, at).value, code)

    def test_six_digits_is_last_six_of_eight(self):
        config = TotpConfig(SEEDS["SHA1"], digits=6)
        self.assertEqual(generate(config, 59).value, "287082")

    def test_valid_for_counts_down_within_period(self):
        config = TotpConfig(SEEDS["SHA1"])
        self.assertEqual(generate(config, 59).valid_for, 1)
        self.assertEqual(generate(config, 60).valid_for, 30)


class InputValidation(unittest.TestCase):
    def test_rejects_invalid_secret(self):
        for secret in ("", "not base32!", "AAAA"):
            with self.subTest(secret=secret), self.assertRaises(OtpError) as caught:
                TotpConfig(secret)
            self.assertEqual(caught.exception.code, "INVALID_SECRET")

    def test_rejects_unsupported_digits_and_period(self):
        with self.assertRaises(OtpError):
            TotpConfig(SEEDS["SHA1"], digits=7)
        with self.assertRaises(OtpError):
            TotpConfig(SEEDS["SHA1"], period=5)

    def test_rejects_negative_time(self):
        with self.assertRaises(OtpError):
            generate(TotpConfig(SEEDS["SHA1"]), -1)

    def test_secret_is_not_in_repr(self):
        self.assertNotIn(SEEDS["SHA1"], repr(TotpConfig(SEEDS["SHA1"])))


class ProvisioningUri(unittest.TestCase):
    def test_parses_otpauth_uri(self):
        uri = f"otpauth://totp/Example:student?secret={SEEDS['SHA1']}&issuer=Example&digits=8"
        config = parse_uri(uri)
        self.assertEqual((config.algorithm, config.digits, config.period), ("SHA1", 8, 30))
        self.assertEqual(generate(config, 59).value, "94287082")

    def test_rejects_other_schemes_and_unknown_parameters(self):
        for uri in (
            f"https://totp/x?secret={SEEDS['SHA1']}",
            f"otpauth://hotp/x?secret={SEEDS['SHA1']}",
            f"otpauth://totp/x?secret={SEEDS['SHA1']}&counter=1",
            "otpauth://totp/x?issuer=Example",
        ):
            with self.subTest(uri=uri), self.assertRaises(OtpError):
                parse_uri(uri)


if __name__ == "__main__":
    unittest.main()
