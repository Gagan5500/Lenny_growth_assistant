from app.agent.orchestrator import route


def test_routes_essay_keywords_to_ship30():
    assert route("write a ship 30 for 30 essay about onboarding") == "ship30_essay"
    assert route("can you write a blog post on retention") == "ship30_essay"


def test_routes_artifact_keywords_to_artifact():
    assert route("render this as an artifact") == "artifact"
    assert route("make a landing page for this idea") == "artifact"


def test_default_routes_to_grounded_qa():
    assert route("what did guests say about pricing strategy") == "grounded_qa"


def test_explicit_override_wins_regardless_of_keywords():
    assert route("write an essay please", skill_override="grounded_qa") == "grounded_qa"
    assert route("just a normal question", skill_override="artifact") == "artifact"
