from vtmak.scnx.ids import IdAllocator


def test_same_seed_same_key_is_stable():
    a, b = IdAllocator("s1"), IdAllocator("s1")
    assert a.alloc("entity", "OBJ_X") == b.alloc("entity", "OBJ_X")


def test_different_seed_diverges():
    a, b = IdAllocator("s1"), IdAllocator("s2")
    assert a.alloc("entity", "OBJ_X") != b.alloc("entity", "OBJ_X")


def test_kind_namespaces_are_disjoint():
    a = IdAllocator("s1")
    assert a.alloc("entity", "K") != a.alloc("control_object", "K")


def test_output_is_uuid_shaped():
    u = IdAllocator("s").alloc("entity", "OBJ_X")
    assert len(u) == 36 and u.count("-") == 4
