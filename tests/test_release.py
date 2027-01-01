"""Canonical geography joins in both published boroughs."""

from test_data import data


def test_release_geography():
    for prefix, areas, wards in [("", 302, 64), ("sefton/", 191, 22)]:
        core, facts, about = (data(prefix + name) for name in ("core", "facts", "about"))
        for level, size in [("areas", areas), ("wards", wards)]:
            codes = [row["c"] for row in core[level]]
            assert len(codes) == len(set(codes)) == size
            assert [row["c"] for row in facts[level]] == codes
            if level == "wards":
                assert [row["c"] for row in about[level]] == codes


def test_ons_identifiers():
    import hashlib

    # SHA-256 of newline-separated, sorted LSOA21CD and WD26CD boundary codes.
    for level, digest in [
        ("areas", "caf3986c7d71aa775e89013dfacf962ab5bfc8f22c2ad3e5d7c6827485876b36"),
        ("wards", "7d52fb1a70945f0739c5a0ca105fd4a2e5d746bdddc074c95d3d266807267a88"),
    ]:
        codes = sorted(row["c"] for prefix in ("", "sefton/") for row in data(prefix + "facts")[level])
        assert hashlib.sha256("\n".join(codes).encode()).hexdigest() == digest
