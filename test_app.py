"""Checks that the page loads and every input has a readable label."""
from streamlit.testing.v1 import AppTest


def load():
    return AppTest.from_file("app.py").run(timeout=40)


def test_app_loads_with_disclaimer():
    app = load()
    assert not app.exception
    assert "Not investment advice" in app.warning[0].value


def test_inputs_have_labels():
    app = load()
    widgets = list(app.text_input) + list(app.selectbox) + list(app.number_input)
    assert widgets and all(w.label for w in widgets)


def test_run_without_key_explains_what_to_do():
    app = load()
    app.sidebar.button[0].click().run(timeout=40)
    assert app.error or app.status
