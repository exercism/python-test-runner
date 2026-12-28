import pytest
from game_of_life import tick


class EmptyMatrixCases:

    def test_empty_matrix(self):
        assert tick([]) == []


class TestGameOfLife(EmptyMatrixCases):

    @pytest.fixture
    def lonely_cell(self):
        return [[0, 0, 0], [0, 1, 0], [0, 0, 0]]

    def test_live_cells_with_zero_live_neighbors_die(self, lonely_cell):
        assert tick(lonely_cell) == [[0, 0, 0], [0, 0, 0], [0, 0, 0]]

    def test_live_cells_with_only_one_live_neighbor_die(self):
        assert tick([[0, 0, 0], [0, 1, 0], [0, 1, 0]]) == [
            [0, 0, 0],
            [0, 0, 0],
            [0, 0, 0],
        ]

    def test_live_cells_with_two_live_neighbors_stay_alive(self):
        assert tick([[1, 0, 1], [1, 0, 1], [1, 0, 1]]) == [
            [0, 0, 0],
            [1, 0, 1],
            [0, 0, 0],
        ]

    def test_live_cells_with_three_live_neighbors_stay_alive(self):
        assert tick([[0, 1, 0], [1, 0, 0], [1, 1, 0]]) == [
            [0, 0, 0],
            [1, 0, 0],
            [1, 1, 0],
        ]

    def test_dead_cells_with_three_live_neighbors_become_alive(self):
        assert tick([[1, 1, 0], [0, 0, 0], [1, 0, 0]]) == [
            [0, 0, 0],
            [1, 1, 0],
            [0, 0, 0],
        ]

    def test_live_cells_with_four_or_more_neighbors_die(self):
        assert tick([[1, 1, 1], [1, 1, 1], [1, 1, 1]]) == [
            [1, 0, 1],
            [0, 0, 0],
            [1, 0, 1],
        ]

    def test_bigger_matrix(self):
        assert tick(
            [
                [1, 1, 0, 1, 1, 0, 0, 0],
                [1, 0, 1, 1, 0, 0, 0, 0],
                [1, 1, 1, 0, 0, 1, 1, 1],
                [0, 0, 0, 0, 0, 1, 1, 0],
                [1, 0, 0, 0, 1, 1, 0, 0],
                [1, 1, 0, 0, 0, 1, 1, 1],
                [0, 0, 1, 0, 1, 0, 0, 1],
                [1, 0, 0, 0, 0, 0, 1, 1],
            ]
        ) == [
            [1, 1, 0, 1, 1, 0, 0, 0],
            [0, 0, 0, 0, 0, 1, 1, 0],
            [1, 0, 1, 1, 1, 1, 0, 1],
            [1, 0, 0, 0, 0, 0, 0, 1],
            [1, 1, 0, 0, 1, 0, 0, 1],
            [1, 1, 0, 1, 0, 0, 0, 1],
            [1, 0, 0, 0, 0, 0, 0, 0],
            [0, 0, 0, 0, 0, 0, 1, 1],
        ]
