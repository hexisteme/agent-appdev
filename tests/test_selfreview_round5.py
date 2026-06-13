"""Self-review (2026-06-07) Round-5 regression guard (replay flatten collision).

D12: replay_typecheck flattened artifact paths with rel.replace(os.sep,'_'); two
paths colliding under that map ('a/b.swift' vs 'a_b.swift') silently overwrote one
file, so swiftc would typecheck fewer files than supplied — a quiet weakening of the
evidence. _unique_flat_names de-duplicates deterministically (no hash/clock).
"""

import os

from agent_appdev.replay import _unique_flat_names


def test_d12_colliding_paths_get_distinct_names():
    rels = [f"a{os.sep}b.swift", "a_b.swift"]
    m = _unique_flat_names(rels)
    assert len(set(m.values())) == 2, m  # both survive, no silent overwrite


def test_d12_deterministic_across_input_order():
    a = _unique_flat_names([f"a{os.sep}b.swift", "a_b.swift"])
    b = _unique_flat_names(["a_b.swift", f"a{os.sep}b.swift"])
    assert a == b  # sorted -> order-independent (deterministic, no hash())


def test_d12_no_collision_keeps_readable_names():
    m = _unique_flat_names([f"src{os.sep}Foo.swift", f"src{os.sep}Bar.swift"])
    assert set(m.values()) == {"src_Foo.swift", "src_Bar.swift"}  # no numeric prefix
