"""Neighbour pairs from ONS LSOA21 BNG boundary intersections and MHCLG IMD 2025 ranks."""

import hashlib

import pytest

pytest_plugins = ["test_site"]

# Independently intersected full-resolution polygon boundaries, keeping positive lengths.
# Pin the sorted code pairs so CI checks every border without the source downloads.
BORDERS = {
    "": (832, "dab6cebd770bfdf16f48b3196b34d0f19b3354b70b703b900e4e5caf591748ed"),
    "sefton/": (505, "bddb31c486f4f1bd134ed281ef8156bc1189d731bace0e928372e83f8bc85eb0"),
}
RANKS = {
    "": [(30468, 3797), (28196, 1885), (28640, 2596), (32961, 7419), (26493, 2359)],
    "sefton/": [(31944, 6252), (26138, 1872), (24691, 690), (32233, 8335), (28477, 4769)],
}


@pytest.mark.parametrize("prefix", BORDERS)
def test_all_ons_borders(visit, prefix):
    page = visit(f"#/{prefix}?show=decile")
    page.wait_for_selector(".divides li")
    pairs = page.evaluate("borders().map(pair => pair.map(a => a.c).sort().join(',')).sort()")
    count, digest = BORDERS[prefix]
    assert len(pairs) == len(set(pairs)) == count
    assert hashlib.sha256("\n".join(pairs).encode()).hexdigest() == digest


@pytest.mark.parametrize("prefix", RANKS)
def test_rank_gaps(visit, prefix):
    page = visit(f"#/{prefix}?show=decile")
    page.wait_for_selector(".divides li")
    ranks = [int(s.replace(",", "")) for s in page.locator(".divides li b").all_text_contents()]
    assert list(zip(ranks[::2], ranks[1::2], strict=True)) == RANKS[prefix]
    assert len(set(page.locator(".divides li a").evaluate_all("links => links.map(a => a.href)"))) == 10


def test_shared_edge_geometry(visit):
    page = visit("#/?show=decile")
    page.wait_for_selector(".divides li")
    assert page.evaluate("""() => {
        const square = [[0,0],[4,0],[4,4],[0,4]];
        const shares = (...rings) => sharedBorders([{rings:[square]}, {rings}]).length;
        return [
            shares([[4,4],[4,0],[8,0],[8,4]]),
            shares([[4,4],[8,4],[8,8],[4,8]]),
            shares([[1,0],[3,0],[3,-1],[1,-1]]),
            shares([[4,4],[4,4],[5,5],[6,5]]),
            shares([[9,9],[10,10],[10,9]], [[0,1],[0,3],[-2,2]]),
        ];
    }""") == [1, 0, 1, 0, 1]
