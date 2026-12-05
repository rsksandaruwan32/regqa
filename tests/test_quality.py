from regqa.release import eligible_tasks
from regqa.tasks import first_sentence


def test_first_sentence_keeps_first_only():
    t = "The FAA is adopting a new airworthiness directive for certain engines. It affects engines."
    assert first_sentence(t) == "The FAA is adopting a new airworthiness directive for certain engines."


def test_first_sentence_not_split_at_us():
    t = "The U.S. Department of Commerce is revising the regulations on testimony. More follows."
    assert first_sentence(t).endswith("testimony.")


def test_first_sentence_rejects_too_long():
    assert first_sentence("word " * 300 + "end.") is None


def test_absent_tasks_skip_pass_rate():
    cfg = {"quality": {"min_task_records": 30, "min_pass_rate": 0.5}}
    stats = {"effective_date_absent": {"attempted": 400, "passed": 44},
             "agency": {"attempted": 400, "passed": 44}}
    assert eligible_tasks(cfg, stats) == ["effective_date_absent"]
    

def test_phone_with_extra_space_is_redacted():
    from regqa.text import redact
    out, n = redact("Call 202-622- 2480 or 202-622-2480 today")
    assert "2480" not in out and n == 2
