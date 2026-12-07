from elens_ml.charset import CHARSET, is_supported, normalize


def test_normalize_replaces_typographic_punctuation() -> None:
    assert normalize("“It’s” — done…") == '"It\'s" - done...'


def test_normalize_collapses_whitespace() -> None:
    assert normalize("  two\n  lines\t here ") == "two lines here"


def test_is_supported() -> None:
    assert is_supported("Room 204, $9.99 (a.m.)")
    assert not is_supported("café")
    assert not is_supported("tab\there")


def test_charset_has_no_duplicates() -> None:
    assert len(set(CHARSET)) == len(CHARSET)
