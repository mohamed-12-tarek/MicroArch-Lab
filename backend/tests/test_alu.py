import pytest

from app.core.alu import ALU


@pytest.fixture
def alu():
    return ALU()


def test_add(alu):
    assert alu.execute("ADD", 10, 20) == 30


def test_sub(alu):
    assert alu.execute("SUB", 20, 10) == 10


def test_and(alu):
    assert alu.execute("AND", 0b1010, 0b1100) == 0b1000


def test_or(alu):
    assert alu.execute("OR", 0b1010, 0b1100) == 0b1110


def test_xor(alu):
    assert alu.execute("XOR", 0b1010, 0b1100) == 0b0110


def test_xor_with_negative_values(alu):
    assert alu.execute("XOR", -1, 0) == -1
    assert alu.execute("XOR", -1, -1) == 0


def test_shift_left(alu):
    assert alu.execute("SLL", 0b1011, 2) == 0b101100
    assert alu.execute("SLL", 0x40000000, 1) == -2147483648


def test_shift_right_logical_treats_the_value_as_unsigned(alu):
    assert alu.execute("SRL", -1, 1) == 2147483647
    assert alu.execute("SRL", -8, 28) == 15
    assert alu.execute("SRL", 8, 2) == 2


def test_shift_right_arithmetic_keeps_the_sign(alu):
    assert alu.execute("SRA", -8, 1) == -4
    assert alu.execute("SRA", -1, 31) == -1
    assert alu.execute("SRA", 8, 2) == 2


def test_shift_amount_zero_is_a_no_op(alu):
    for op in ("SLL", "SRL", "SRA"):
        assert alu.execute(op, -123, 0) == -123


@pytest.mark.parametrize("amount", [-1, 32, 100])
def test_invalid_shift_amount(alu, amount):
    for op in ("SLL", "SRL", "SRA"):
        with pytest.raises(ValueError):
            alu.execute(op, 1, amount)


def test_negative_numbers(alu):
    assert alu.execute("ADD", -10, 5) == -5


def test_32_bit_overflow(alu):
    assert alu.execute("ADD", 2147483647, 1) == -2147483648


def test_32_bit_underflow(alu):
    assert alu.execute("SUB", -2147483648, 1) == 2147483647


def test_unsupported_operation(alu):
    with pytest.raises(ValueError):
        alu.execute("MUL", 10, 20)


def test_lowercase_operation(alu):
    assert alu.execute("add", 10, 20) == 30
