import pytest
from linked_list import LinkedList


def test_pop_gets_element_from_the_list():
    lst = LinkedList()
    lst.push(7)
    assert lst.pop() == 7


def test_push_pop_respectively_add_remove_at_the_end_of_the_list():
    lst = LinkedList()
    lst.push(11)
    lst.push(13)
    assert lst.pop() == 13
    assert lst.pop() == 11


def test_shift_gets_an_element_from_the_list():
    lst = LinkedList()
    lst.push(17)
    assert lst.shift() == 17


def test_shift_gets_first_element_from_the_list():
    lst = LinkedList()
    lst.push(23)
    lst.push(5)
    assert lst.shift() == 23
    assert lst.shift() == 5


def test_unshift_adds_element_at_start_of_the_list():
    lst = LinkedList()
    lst.unshift(23)
    lst.unshift(5)
    assert lst.shift() == 5
    assert lst.shift() == 23


def test_pop_push_shift_and_unshift_can_be_used_in_any_order():
    lst = LinkedList()
    lst.push(1)
    lst.push(2)
    assert lst.pop() == 2
    lst.push(3)
    assert lst.shift() == 1
    lst.unshift(4)
    lst.push(5)
    assert lst.shift() == 4
    assert lst.pop() == 5
    assert lst.shift() == 3


def test_count_an_empty_list():
    lst = LinkedList()
    assert len(lst) == 0


def test_count_a_list_with_items():
    lst = LinkedList()
    lst.push(37)
    lst.push(1)
    assert len(lst) == 2


def test_count_is_correct_after_mutation():
    lst = LinkedList()
    lst.push(31)
    assert len(lst) == 1
    lst.unshift(43)
    assert len(lst) == 2
    lst.shift()
    assert len(lst) == 1
    lst.pop()
    assert len(lst) == 0


def test_popping_to_empty_doesn_t_break_the_list():
    lst = LinkedList()
    lst.push(41)
    lst.push(59)
    lst.pop()
    lst.pop()
    lst.push(47)
    assert len(lst) == 1
    assert lst.pop() == 47


def test_shifting_to_empty_doesn_t_break_the_list():
    lst = LinkedList()
    lst.push(41)
    lst.push(59)
    lst.shift()
    lst.shift()
    lst.push(47)
    assert len(lst) == 1
    assert lst.shift() == 47


def test_deletes_the_only_element():
    lst = LinkedList()
    lst.push(61)
    lst.delete(61)
    assert len(lst) == 0


def test_deletes_the_element_with_the_specified_value_from_the_list():
    lst = LinkedList()
    lst.push(71)
    lst.push(83)
    lst.push(79)
    lst.delete(83)
    assert len(lst) == 2
    assert lst.pop() == 79
    assert lst.shift() == 71


def test_deletes_the_element_with_the_specified_value_from_the_list_re_assigns_tail():
    lst = LinkedList()
    lst.push(71)
    lst.push(83)
    lst.push(79)
    lst.delete(83)
    assert len(lst) == 2
    assert lst.pop() == 79
    assert lst.pop() == 71


def test_deletes_the_element_with_the_specified_value_from_the_list_re_assigns_head():
    lst = LinkedList()
    lst.push(71)
    lst.push(83)
    lst.push(79)
    lst.delete(83)
    assert len(lst) == 2
    assert lst.shift() == 71
    assert lst.shift() == 79


def test_deletes_the_first_of_two_elements():
    lst = LinkedList()
    lst.push(97)
    lst.push(101)
    lst.delete(97)
    assert len(lst) == 1
    assert lst.pop() == 101


def test_deletes_the_second_of_two_elements():
    lst = LinkedList()
    lst.push(97)
    lst.push(101)
    lst.delete(101)
    assert len(lst) == 1
    assert lst.pop() == 97


def test_deletes_only_the_first_occurrence():
    lst = LinkedList()
    lst.push(73)
    lst.push(9)
    lst.push(9)
    lst.push(107)
    lst.delete(9)
    assert len(lst) == 3
    assert lst.pop() == 107
    assert lst.pop() == 9
    assert lst.pop() == 73


def test_using_pop_raises_an_error_if_the_list_is_empty():
    lst = LinkedList()
    with pytest.raises(IndexError) as err:
        lst.pop()
    assert type(err.value) == IndexError
    assert err.value.args[0] == "List is empty"


def test_can_return_with_pop_and_then_raise_an_error_if_empty():
    lst = LinkedList()
    lst.push(1)
    lst.unshift(5)
    assert lst.pop() == 1
    assert lst.pop() == 5
    with pytest.raises(IndexError) as err:
        lst.pop()
    assert type(err.value) == IndexError
    assert err.value.args[0] == "List is empty"


def test_using_shift_raises_an_error_if_the_list_is_empty():
    lst = LinkedList()
    with pytest.raises(IndexError) as err:
        lst.shift()
    assert type(err.value) == IndexError
    assert err.value.args[0] == "List is empty"


def test_can_return_with_shift_and_then_raise_an_error_if_empty():
    lst = LinkedList()
    lst.push(1)
    lst.unshift(5)
    assert lst.pop() == 1
    assert lst.shift() == 5
    with pytest.raises(IndexError) as err:
        lst.shift()
    assert type(err.value) == IndexError
    assert err.value.args[0] == "List is empty"


def test_using_delete_raises_an_error_if_the_list_is_empty():
    lst = LinkedList()
    with pytest.raises(ValueError) as err:
        lst.delete(0)
    assert type(err.value) == ValueError
    assert err.value.args[0] == "Value not found"


def test_using_delete_raises_an_error_if_the_value_is_not_found():
    lst = LinkedList()
    lst.push(5)
    lst.push(7)
    assert lst.pop() == 7
    with pytest.raises(ValueError) as err:
        lst.delete(7)
    assert type(err.value) == ValueError
    assert err.value.args[0] == "Value not found"
