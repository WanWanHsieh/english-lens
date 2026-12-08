import random

import pytest

from elens_ml.charset import is_supported
from elens_ml.synth.corpus import TextSampler, load_sentences, load_toeic_examples
from elens_ml.synth.templates import template_sentence


@pytest.fixture(scope="module")
def sentences() -> list[str]:
    return load_sentences()


def test_load_sentences_has_enough_clean_text(sentences: list[str]) -> None:
    assert len(sentences) > 500
    assert all(is_supported(text) for text in sentences)
    assert not any("*" in text for text in sentences)


def test_sample_respects_length_and_charset(sentences: list[str]) -> None:
    sampler = TextSampler(sentences, extra_sentences=load_toeic_examples(), max_len=30)
    rng = random.Random(1)
    for _ in range(300):
        text = sampler.sample(rng)
        assert 0 < len(text) <= 30
        assert is_supported(text)


def test_sample_is_reproducible(sentences: list[str]) -> None:
    sampler = TextSampler(sentences)
    first = [sampler.sample(random.Random(7)) for _ in range(3)]
    second = [sampler.sample(random.Random(7)) for _ in range(3)]
    assert first == second


def test_number_samples_contain_digits(sentences: list[str]) -> None:
    sampler = TextSampler(sentences, number_ratio=1.0, template_ratio=0.0, extra_ratio=0.0)
    rng = random.Random(2)
    assert all(any(c.isdigit() for c in sampler.sample(rng)) for _ in range(50))


def test_invalid_arguments() -> None:
    with pytest.raises(ValueError, match="sentences"):
        TextSampler([])
    with pytest.raises(ValueError, match="min_len"):
        TextSampler(["some text here"], min_len=10, max_len=5)
    with pytest.raises(ValueError, match="比例"):
        TextSampler(["some text here"], number_ratio=0.6, template_ratio=0.6)
    with pytest.raises(ValueError, match="upper_ratio"):
        TextSampler(["some text here"], upper_ratio=0.6, title_ratio=0.6)
    with pytest.raises(ValueError, match="upper_ratio"):
        TextSampler(["some text here"], upper_ratio=1.5, title_ratio=-0.5)


def test_toeic_examples_are_clean() -> None:
    examples = load_toeic_examples()
    assert len(examples) > 100
    assert all(is_supported(text) for text in examples)


def test_templates_are_supported_and_have_capitals() -> None:
    rng = random.Random(3)
    for _ in range(300):
        text = template_sentence(rng)
        assert is_supported(text), text
        assert any(char.isupper() for char in text)


def test_case_changes() -> None:
    upper = TextSampler(
        ["plain lower case words"],
        upper_ratio=1.0,
        title_ratio=0.0,
        number_ratio=0.0,
        template_ratio=0.0,
    )
    title = TextSampler(
        ["plain lower case words"],
        upper_ratio=0.0,
        title_ratio=1.0,
        number_ratio=0.0,
        template_ratio=0.0,
    )
    rng = random.Random(4)
    assert upper.sample(rng).isupper()
    assert all(word[0].isupper() for word in title.sample(rng).split())
