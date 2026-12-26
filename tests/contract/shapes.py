"""A very small JSON shape checker.

A shape is a type, a tuple of allowed types, a one-item list (every element has
that shape) or a dict. Dict keys must match exactly: an added key fails as well
as a missing one, because either is a change that API consumers can see.
"""

NoneType = type(None)


def assert_shape(value, shape, where="response"):
    if isinstance(shape, dict):
        assert isinstance(value, dict), f"{where}: expected an object, got {value!r}"
        missing, extra = shape.keys() - value.keys(), value.keys() - shape.keys()
        assert not missing and not extra, (
            f"{where}: missing keys {sorted(missing)}, unexpected keys {sorted(extra)}"
        )
        for key, inner in shape.items():
            assert_shape(value[key], inner, f"{where}.{key}")
    elif isinstance(shape, list):
        assert isinstance(value, list), f"{where}: expected a list, got {value!r}"
        assert value, f"{where}: list is empty, so its items were not checked"
        for index, inner in enumerate(value):
            assert_shape(inner, shape[0], f"{where}[{index}]")
    else:
        allowed = shape if isinstance(shape, tuple) else (shape,)
        # type() rather than isinstance(): True is an int in Python, not in JSON.
        assert type(value) in allowed, f"{where}: expected {allowed}, got {value!r}"
