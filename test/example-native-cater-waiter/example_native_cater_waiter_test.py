import pytest
from sets import (
    clean_ingredients,
    check_drinks,
    categorize_dish,
    tag_special_ingredients,
    compile_ingredients,
    separate_appetizers,
    singleton_ingredients,
)
from sets_categories_data import (
    VEGAN,
    VEGETARIAN,
    KETO,
    PALEO,
    OMNIVORE,
    ALCOHOLS,
    SPECIAL_INGREDIENTS,
    VEGAN_INTERSECTIONS,
    VEGETARIAN_INTERSECTIONS,
    PALEO_INTERSECTIONS,
    KETO_INTERSECTIONS,
    OMNIVORE_INTERSECTIONS,
)
import sets_test_data


@pytest.fixture(scope="module")
def recipe_data():
    return sets_test_data


@pytest.mark.task(taskno=1)
def test_clean_ingredients(subtests, recipe_data):
    test_data = zip(
        recipe_data.recipes_with_duplicates[::3],
        recipe_data.recipes_without_duplicates[::3],
    )
    for variant, (item, result) in enumerate(test_data, start=1):
        with subtests.test(
            f"variation #{variant}",
            inputs="recipes with duplicated ingredients",
            result="recipe ingredients de-duped",
        ):
            error_msg = f"Expected the ingredient list for {item[0]} to be de-duplicated, but the ingredients were not cleaned as expected."
            assert clean_ingredients(item[0], item[1]) == (
                result[1],
                result[2],
            ), error_msg


@pytest.mark.task(taskno=2)
def test_check_drinks(subtests, recipe_data):
    test_data = zip(recipe_data.all_drinks[::2], recipe_data.drink_names[::2])
    for variant, (item, result) in enumerate(test_data, start=1):
        with subtests.test(
            f"variation #{variant}", iputs="all drinks", results="drinks classified"
        ):
            error_msg = f"Expected {result} for {item}, but got something else instead."
            assert check_drinks(item[0], item[1]) == result, error_msg


@pytest.mark.task(taskno=3)
def test_categorize_dish(subtests, recipe_data):
    test_data = zip(
        sorted(recipe_data.recipes_without_duplicates, reverse=True)[::3],
        recipe_data.dishes_categorized[::3],
    )
    for variant, (item, result) in enumerate(test_data, start=1):
        with subtests.test(
            f"variation #{variant}",
            inputs="all recipes list",
            results="categorized dishes",
        ):
            error_message = f"Expected category {result} for {item[0]}, but got a different category instead."
            assert categorize_dish(item[1], item[2]) == result, error_message


@pytest.mark.task(taskno=4)
def test_tag_special_ingredients(subtests, recipe_data):
    test_data = zip(
        recipe_data.dishes_to_special_label[::3], recipe_data.dishes_labeled[::3]
    )
    for variant, (item, result) in enumerate(test_data, start=1):
        with subtests.test(
            f"variation #{variant}",
            inputs="all recipes list",
            results="special ingredients tagged",
        ):
            error_message = (
                f"Expected {result} for {item}, but got something else instead."
            )
            assert tag_special_ingredients(item) == result, error_message


@pytest.mark.task(taskno=5)
def test_compile_ingredients(subtests, recipe_data):
    test_data = zip(
        recipe_data.ingredients_only, [VEGAN, VEGETARIAN, PALEO, KETO, OMNIVORE]
    )
    for variant, (item, result) in enumerate(test_data, start=1):
        with subtests.test(
            f"variation #{variant}",
            inputs="all ingredients for all recipes",
            result="combined list of ingredients for all dishes",
        ):
            error_message = "Expected a proper set of combined ingredients, but something went wrong."
            assert compile_ingredients(item) == result, error_message


@pytest.mark.task(taskno=6)
def test_separate_appetizers(subtests, recipe_data):
    test_data = zip(recipe_data.dishes_and_appetizers, recipe_data.dishes_cleaned)
    for variant, (item, result) in enumerate(test_data, start=1):
        with subtests.test(
            f"variation #{variant}",
            inputs="dishes with appetizers",
            results="appetizers only",
        ):
            error_message = "Expected only appetizers returned, but some dishes remain in the group."
            result_type_error = f"You returned {type(separate_appetizers(item[0], item[1]))}, but a list was expected."
            assert isinstance(
                separate_appetizers(item[0], item[1]), list
            ), result_type_error
            assert sorted(separate_appetizers(item[0], item[1])) == sorted(
                result
            ), error_message


@pytest.mark.task(taskno=7)
def test_singleton_ingredients(subtests, recipe_data):
    test_data = zip(recipe_data.dishes_and_overlap, recipe_data.singletons)
    for variant, (item, result) in enumerate(test_data, start=1):
        with subtests.test(
            f"variation #{variant}",
            inputs="overlapping ingredients",
            results="ingredients in only one dish",
        ):
            error_message = "Expected only ingredients that belong to exactly one dish, but got multi-dish ingredients instead."
            assert singleton_ingredients(item[0], item[1]) == result, error_message
