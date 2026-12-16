from pathlib import Path

import pytest

from app.pathways.practice import PracticeError, load_platforms, practice_for

DATA = Path(__file__).resolve().parents[1] / "data" / "catalogue" / "practice.yaml"
PLATFORMS = [
    {"id": "euler", "name": "Project Euler", "url": "https://projecteuler.net/", "tags": ["maths", "programming"]},
    {"id": "exercism", "name": "Exercism", "url": "https://exercism.org/", "tags": ["python", "programming"]},
    {"id": "wars", "name": "Codewars", "url": "https://www.codewars.com/", "tags": ["programming"]},
    {"id": "music", "name": "musictheory.net", "url": "https://www.musictheory.net/exercises", "tags": ["music theory"]},
]


def test_python_tags_rank_exercism_first_and_cap_at_two():
    picked = practice_for(["Python", "programming"], PLATFORMS)
    assert picked == [
        {"kind": "practice", "title": "Exercism", "url": "https://exercism.org/", "source": "Exercism"},
        {"kind": "practice", "title": "Project Euler", "url": "https://projecteuler.net/", "source": "Project Euler"},
    ]


def test_no_shared_tag_means_no_practice():
    assert practice_for(["watercolour"], PLATFORMS) == []


def test_committed_practice_map_loads():
    assert load_platforms(DATA)


def test_non_https_platform_is_rejected(tmp_path):
    path = tmp_path / "practice.yaml"
    path.write_text("platforms: [{id: a, name: A, url: 'http://a.example', tags: [x]}]", encoding="utf-8")
    with pytest.raises(PracticeError, match="a"):
        load_platforms(path)
