"""British and American spellings are one word wherever titles, skills and steps are compared."""
import pytest

from app.models.catalogue import Course
from app import spelling
from app.pathways import books, formal_routes, generated, matcher, videos, wikipedia
from app.pathways.drafts import StepDraft
from app.services import resource_search as rs

PAIRS = [
    ("colour", "color"), ("colours", "colors"), ("watercolour", "watercolor"), ("colouring", "coloring"),
    ("behaviour", "behavior"), ("behavioural", "behavioral"), ("flavour", "flavor"), ("humour", "humor"),
    ("labour", "labor"), ("neighbour", "neighbor"), ("neighbourhood", "neighborhood"),
    ("organise", "organize"), ("organised", "organized"), ("organising", "organizing"),
    ("organisation", "organization"), ("analyse", "analyze"), ("analysed", "analyzed"),
    ("analysing", "analyzing"), ("visualise", "visualize"), ("visualisation", "visualization"),
    ("optimise", "optimize"), ("optimising", "optimizing"), ("summarise", "summarize"),
    ("centre", "center"), ("centres", "centers"), ("centred", "centered"), ("centring", "centering"), ("theatre", "theater"), ("fibre", "fiber"),
    ("modelling", "modeling"), ("travelling", "traveling"), ("labelling", "labeling"), ("labelled", "labeled"),
    ("grey", "gray"), ("jewellery", "jewelry"), ("catalogue", "catalog"), ("dialogue", "dialog"),
    ("programme", "program"), ("programmes", "programs"), ("practise", "practice"), ("practising", "practicing"),
    ("defence", "defense"), ("licence", "license"), ("mould", "mold"), ("moulding", "molding"),
    ("aluminium", "aluminum"), ("maths", "math"),
]

# Words that only look like the British ones.
UNCHANGED = [
    "four", "hour", "tour", "your", "pour", "exercise", "exercises", "promise", "promising", "advertise",
    "advertising", "surprise", "precise", "noise", "rise", "rising", "wise", "otherwise", "raise", "raising",
    "revise", "supervise", "enterprise", "franchise", "programming", "programmed", "called", "selling",
]


@pytest.mark.parametrize("british, american", PAIRS)
def test_the_two_spellings_are_one_word(british, american):
    assert spelling.same_spelling(british) == spelling.same_spelling(american)


@pytest.mark.parametrize("word", UNCHANGED)
def test_look_alikes_are_left_alone(word):
    assert spelling.same_spelling(word) == word


def test_keywords_match_across_spellings():
    assert rs.keywords("Watercolour Painting") == rs.keywords("Watercolor Painting")
    assert rs.phrases("Analysing colour theory") == rs.phrases("Analyzing color theory")


def test_an_american_title_is_on_topic_for_a_british_skill():
    assert rs.is_on_topic("Watercolor for Beginners", "", "watercolour painting", None)
    assert rs.is_on_topic("Jewelry for Beginners", "", "jewellery making", None)


def test_what_people_see_is_not_changed():
    picked = rs.select([{"title": "Watercolor for Beginners", "channel": "c", "format": "playlist",
                         "item_count": 9}], "watercolour painting", None, limit=1)
    assert picked[0]["title"] == "Watercolor for Beginners"


def test_a_step_finds_a_video_spelled_the_other_way():
    step = StepDraft("Mixing colours", "g", 1, ["a", "b", "c"])
    pool = {"playlists": [{"id": "PL", "title": "t", "channel": "c"}],
            "videos": [{"id": "v", "title": "Color Mixing", "channel": "c", "playlist": "PL"}]}
    assert videos._match(step, "watercolour painting", pool, lambda title: True)


def test_catalogue_courses_and_formal_routes_match_either_spelling():
    assert matcher.close_match("jewellery", "jewelry")
    course = Course(id="c1", title="Data Visualization", tags=["data visualization"], aliases=[],
                    priority=1, level="beginner", prerequisites=[])
    assert matcher.prerequisite_met(course, "I did data visualisation")
    assert generated._has_words("an introduction to data visualisation", "data visualization")


@pytest.mark.asyncio
async def test_a_course_tag_matches_exactly_in_either_spelling():
    course = Course(id="c1", title="X", tags=["organisational behavior"], aliases=[],
                    priority=1, level="beginner", prerequisites=[])
    found = await matcher.match_course("organizational behaviour", None, [course], None)
    assert (found.course_id, found.method) == ("c1", "exact")


def test_formal_routes_match_either_spelling():
    route = formal_routes.FormalRoute(id="r", tags=["defence lawyer"], gated=True, summary="s", ladder=[], sources=[])
    assert formal_routes.match_formal_route("defense lawyer", [route]) is route


def test_readings_and_books_match_either_spelling():
    assert wikipedia._is_about("Jewelry", "Jewellery", "Making jewellery")
    assert books._words("Watercolour Painting") == books._words("Watercolor Painting")


def test_saved_searches_from_the_old_rule_are_not_reused():
    assert rs.RULES_VERSION == "v5"
