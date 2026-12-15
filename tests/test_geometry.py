from geoqa import geometry as g


def test_segments_cross():
    assert g.segments_intersect((0, 0), (10, 10), (0, 10), (10, 0))


def test_segments_parallel_do_not_cross():
    assert not g.segments_intersect((0, 0), (10, 0), (0, 1), (10, 1))


def test_segments_touching_at_end_count():
    assert g.segments_intersect((0, 0), (5, 0), (5, 0), (5, 5))


def test_self_intersection_figure_eight():
    path = [(0, 0), (10, 10), (10, 0), (0, 10)]
    assert g.self_intersection(path) is not None


def test_straight_line_no_self_intersection():
    assert g.self_intersection([(0, 0), (5, 0), (10, 1), (15, 0)]) is None


def test_closed_square_ring_is_valid():
    ring = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    assert g.self_intersection(ring, closed=True) is None


def test_bowtie_ring_is_invalid():
    ring = [(0, 0), (10, 10), (10, 0), (0, 10), (0, 0)]
    assert g.self_intersection(ring, closed=True) is not None


def test_ring_area_open_and_closed_agree():
    sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
    assert g.ring_area(sq) == 100
    assert g.ring_area(sq + [(0, 0)]) == 100


def test_line_length_and_midpoint():
    part = [(0, 0), (3, 4), (3, 14)]
    assert g.line_length([part]) == 15
    assert g.midpoint_along(part) == (3.0, 6.5)  # 5 m on first segment + 2.5 m up


def test_grid_index_within():
    idx = g.GridIndex([("a", (0, 0)), ("b", (5, 0)), ("c", (100, 100))], cell=2)
    hits = {k for k, _, _ in idx.within((4, 0), 1.5)}
    assert hits == {"b"}


def test_empty_geometry():
    assert g.is_empty("point", None)
    assert g.is_empty("line", [])
    assert g.is_empty("line", [[]])
    assert not g.is_empty("point", (1, 2))
