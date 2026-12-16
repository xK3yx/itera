import os
import subprocess
import sys
from pathlib import Path

import httpx
import pytest

from app.catalogue import check
from app.catalogue.schema import load_catalogue
from app.pathways.formal_routes import load_formal_routes
from app.pathways.practice import load_platforms

FIXTURE = Path(__file__).parent / "fixtures" / "catalogue_small.yaml"


def _files(tmp_path):
    practice = tmp_path / "practice.yaml"
    practice.write_text("platforms:\n  - {id: a, name: A, url: 'https://p.example/a', tags: [python]}\n")
    routes = tmp_path / "formal_routes.yaml"
    routes.write_text("routes:\n  - {id: law, tags: [law], gated: true, summary: s, ladder: [{step: x}],\n"
                      "     sources: [{title: t, url: 'https://r.example/law'}]}\n")
    return practice, routes


def _run(tmp_path, dead, courses=FIXTURE):
    practice, routes = _files(tmp_path)
    client = httpx.AsyncClient(transport=httpx.MockTransport(
        lambda r: httpx.Response(404 if str(r.url) in dead else 200)))
    return check.main([str(courses), "--practice", str(practice), "--routes", str(routes)], client=client)


def test_it_passes_when_every_link_answers(tmp_path, capsys):
    assert _run(tmp_path, dead=()) == 0
    assert "0 dead" in capsys.readouterr().out


@pytest.mark.parametrize("url", ["https://p.example/a", "https://r.example/law"])
def test_a_dead_link_in_any_file_fails_it(tmp_path, capsys, url):
    assert _run(tmp_path, dead=(url,)) == 1
    assert url in capsys.readouterr().out


def test_a_schema_error_fails_it_without_fetching(tmp_path, capsys):
    broken = tmp_path / "courses.yaml"
    broken.write_text("courses:\n  - {id: x}\n")
    assert _run(tmp_path, dead=(), courses=broken) == 1
    assert "problem" in capsys.readouterr().out


def test_the_committed_catalogue_covers_the_planned_fields():
    """Structure only; links are checked by the CLI, which needs the network."""
    courses = load_catalogue(check.CATALOGUE_PATH).courses
    tags = {tag for course in courses for tag in course.tags}
    assert {"python", "computer science", "web development", "machine learning", "calculus", "linear algebra",
            "probability", "music appreciation", "chinese", "finance", "accounting", "creative writing",
            "physics"} <= tags
    urls = [unit.url for course in courses for unit in course.units]
    assert len(urls) == len(set(urls))  # a repeated unit page would be dropped from a pathway
    routes = load_formal_routes()
    assert len(routes) >= 20 and load_platforms()
    assert not [s for s in (r.sources for r in routes) if not s]


def test_it_runs_without_the_app_being_configured(tmp_path):
    """The owner runs it from a checkout, with no database or secrets."""
    env = {k: v for k, v in os.environ.items() if k not in ("DATABASE_URL", "SECRET_KEY", "ENVIRONMENT")}
    done = subprocess.run([sys.executable, "-m", "app.catalogue.check", "--help"], capture_output=True,
                          text=True, env=env, cwd=Path(__file__).parent.parent)
    assert done.returncode == 0, done.stderr + done.stdout
