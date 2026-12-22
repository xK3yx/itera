import importlib.util


def test_no_chroma_import():
    assert importlib.util.find_spec("app.services.chroma_service") is None
