import pytest

from workbench.units import UnitError, parse_quantity


@pytest.mark.parametrize("text,unit,value", [
    ("1k", "Ω", 1e3), ("1kΩ", "Ω", 1e3), ("1 kohm", "Ω", 1e3), ("100n", "F", 100e-9), ("100 nF", "F", 100e-9),
    ("4.7µF", "F", 4.7e-6), ("4.7uF", "F", 4.7e-6), ("1meg", "Hz", 1e6), ("1M", "Hz", 1e6), ("2.5e-3", "V", 2.5e-3),
    ("10 mH", "H", 10e-3), ("1 MHz", "Hz", 1e6), ("100 µs", "s", 100e-6), ("10um", "m", 10e-6), ("-5", "V", -5),
])
def test_parse(text, unit, value):
    q = parse_quantity(text, unit)
    assert q.value == pytest.approx(value)
    assert q.unit == unit


def test_spice_emission_is_unambiguous():
    assert parse_quantity("1M", "Ω").spice() == "1000000"
    assert parse_quantity("1m", "Ω").spice() == "0.001"
    assert parse_quantity("100n", "F").spice() == "1e-07"


@pytest.mark.parametrize("text,unit", [("1kF", "Ω"), ("abc", "Ω"), ("1 parsec", "Ω"), ("", "V"), ("1e999", "V")])
def test_errors(text, unit):
    with pytest.raises(UnitError):
        parse_quantity(text, unit)
