from pathlib import Path

import pytest
import yaml

from app.models.pathway import Pathway
from app.pathways.formal_routes import (FormalRouteError, committed_routes, formal_route_fields, load_formal_routes,
                                        match_formal_route)

DATA = Path(__file__).resolve().parents[1] / "data" / "catalogue" / "formal_routes.yaml"


@pytest.fixture(scope="module")
def routes():
    return load_formal_routes(DATA)


def test_law_is_matched_and_gated(routes):
    route = match_formal_route("I want to learn law", routes)
    assert route.id == "law" and route.gated is True


def test_an_alias_matches(routes):
    assert match_formal_route("criminal justice", routes).id in ("law", "criminal-justice")


@pytest.mark.parametrize("skill", ["python", "law for my small business", "cybersecurity engineer using Python"])
def test_unrelated_requests_have_no_route(routes, skill):
    assert match_formal_route(skill, routes) is None


def test_pathway_fields_collapse_only_non_gated_routes(routes):
    gated = formal_route_fields("law", routes)
    open_route = formal_route_fields("computer science", routes)
    assert gated["formal_route_collapsed"] is False and gated["formal_route"]["id"] == "law"
    assert open_route["formal_route_collapsed"] is True
    assert open_route["formal_route"]["ladder"][0]["step"]
    assert formal_route_fields("python", routes) == {"formal_route": None, "formal_route_collapsed": False}
    # the fields are columns of a pathway
    assert Pathway(**gated).formal_route["summary"]


def _write(tmp_path, mutate):
    data = yaml.safe_load(DATA.read_text(encoding="utf-8"))
    mutate(data)
    path = tmp_path / "formal_routes.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    return path


def test_duplicate_id_is_a_load_error(tmp_path):
    path = _write(tmp_path, lambda d: d["routes"].append(dict(d["routes"][0])))
    with pytest.raises(FormalRouteError, match="duplicate id"):
        load_formal_routes(path)


def test_non_https_source_is_a_load_error(tmp_path):
    path = _write(tmp_path, lambda d: d["routes"][0]["sources"][0].update(url="http://example.org"))
    with pytest.raises(FormalRouteError, match="law"):
        load_formal_routes(path)


@pytest.mark.parametrize("skill, gated", [
    ("civil engineering", True), ("electrical engineering", "sometimes"), ("mechanical engineering", "sometimes"),
])
def test_engineering_licences_as_the_owner_decided(skill, gated):
    """Only civil always needs one; the others only to sign off public work. Those still start open."""
    fields = formal_route_fields(skill, committed_routes())
    assert fields["formal_route"]["gated"] == gated and fields["formal_route_collapsed"] is False


@pytest.mark.parametrize("text, route", [
    ("I want to become a doctor", "medicine"), ("how to become a nurse", "nursing"),
    ("I want to be an architect", "architecture"), ("I want to become an electrician", "electrician"),
    ("become a lawyer", "law"), ("train as a plumber", "plumbing"), ("work as an accountant", "accounting"),
    ("I want to be a better cook", None),
])
def test_wanting_to_become_one_finds_the_route(text, route):
    found = match_formal_route(text, committed_routes())
    assert (found.id if found else None) == route
