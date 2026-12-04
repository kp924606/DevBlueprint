from tools.policy import authority_decision


def test_clear_change_request_does_not_need_repeat_confirmation():
    assert authority_decision("fix", "local_write")["decision"] == "allow"
    assert authority_decision("build", "local_test")["decision"] == "allow"


def test_review_does_not_expand_to_implementation():
    assert authority_decision("review", "local_write")["decision"] == "deny"


def test_consequential_actions_need_explicit_authority():
    for action in ("destructive", "external_write", "git_write", "purchase"):
        assert authority_decision("fix", action)["decision"] == "ask"

