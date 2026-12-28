import pytest
from micro_blog import truncate


def test_english_language_short():
    assert truncate("Hi") == "Hi"


def test_english_language_long():
    assert truncate("Hello there") == "Hello"


def test_german_language_short_broth():
    assert truncate("brühe") == "brühe"


def test_bulgarian_language_short_good():
    assert truncate("Добър") == "Добър"


def test_greek_language_short_health():
    assert truncate("υγειά") == "υγειά"


def test_maths_short():
    assert truncate("a=πr²") == "a=πr²"


def test_maths_long():
    assert truncate("∅⊊ℕ⊊ℤ⊊ℚ⊊ℝ⊊ℂ") == "∅⊊ℕ⊊ℤ"


def test_emoji_short():
    assert truncate("💇") == "💇"


def test_emoji_long():
    assert truncate("❄🌡🤧🤒🏥🕰😀") == "❄🌡🤧🤒🏥"


def test_royal_flush():
    assert truncate("🃎🂸🃅🃋🃍🃁🃊") == "🃎🂸🃅🃋🃍"


def test_german_language_long_reimplemented():
    assert truncate("Bärteppich") == "Bärte"


def test_kannada_is_the_book_in_the_bag():
    assert truncate("ಪುತಕ ವುರಲ್ಲಿ ಇದೆಯಾ?") == "ಪುತಕ ವು"


def test_hindi_the_milk_vendor_is_strong():
    assert truncate("दुग्धविक्रेता मजबूत है।") == "दुग्धविक्रेता"


def test_i_am_the_king_of_the_chickens():
    assert truncate("I am the king of the chickens.") == "I am"


def test_urdu_my_hovercraft_is_full_of_eels():
    assert truncate("میرا ہوور کرافٹ ایلوں سے بھرا ہوا ہے۔") == "میرا "


def test_hungarian_my_hovercraft_is_full_of_eels():
    assert truncate("A légpárnás hajóm tele van angolnákkal.") == "A lég"


def test_amharic_my_hovercraft_is_full_of_snakes():
    assert truncate("የኔ ማንዣበቢያ መኪና በእባቦች ተሞልቷል") == "የኔ ማን"


def test_burmese_my_airboat_is_full_of_fish():
    assert (
        truncate("ကျွန်တော်ရဲ့ လေစီးယာဉ်မှာ ငါးရှင့်တွေအပြည့်ရှိနေပါတယ်။")
        == "ကျွန်တော်ရဲ့"
    )


def test_cantonese_my_hovercraft_is_completely_filled_with_eels():
    assert truncate("我隻氣墊船裝滿晒鰻") == "我隻氣墊船"


def test_japanese_my_hovercraft_is_full_of_eels():
    assert truncate("私のホバークラフトは鰻でいっぱいです") == "私のホバー"


def test_korean_so_long_and_thanks_for_all_the_fish():
    assert truncate("t안녕히, 그리고 물고기는 고마웠어요") == "t안녕히,"


def test_emoji_hungarian_phrasebook_spaceship_eel():
    assert truncate("😱🇭🇺📒🛸🐍⁉️️") == "😱🇭🇺📒🛸🐍"


def test_kurdish_goodbye_and_thanks_for_all_the_fish():
    assert truncate("خوات لەگەڵ، و سوپاس بۆ هەموو ماسییەکان.") == "خوات "


def test_khmer_i_am_the_king_of_the_chickens():
    assert truncate("ខ្ញុំគឺជាស្តេចនៃសត្វមាន់។") == "ខ្ញុំគឺជាស្តេច"


def test_english_with_ascii_whitespace():
    assert truncate(" I\t ") == " I"


def test_english_with_unicode_whitespace():
    assert truncate("\u2003\u2006I\u200a\u202f") == "\u2003\u2006I"


def test_amharic_with_unicode_whitespace():
    assert truncate("\u205fእኔ\u2004\u2008") == "\u205fእኔ"


def test_urdu_with_unicode_whitespace():
    assert truncate("\u2007میں\u3000") == "میں\u3000"


def test_hebrew_with_ascii_whitespace():
    assert truncate(" אני\t") == "אני\t"
