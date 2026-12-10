import json
from types import SimpleNamespace

import anthropic

from analyzer import ai_summary
from analyzer.analysis import add_period_column, analyze
from analyzer.clean import clean
from analyzer.query import run_query


def _analysis(cfg):
    c = clean(run_query(cfg.database_url, cfg.sql), cfg.cleaning)
    c.data = add_period_column(c.data, cfg.analysis)
    return analyze(c, cfg.analysis)


class FakeClient:
    def __init__(self, reply, stop="end_turn"):
        self.calls = []
        create = lambda **kw: (self.calls.append(kw) or SimpleNamespace(
            stop_reason=stop, content=[SimpleNamespace(type="text", text=reply)]))
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))


def test_claude_text_replaces_rule_based_text(sample_cfg, monkeypatch):
    a = _analysis(sample_cfg)
    fake = FakeClient(json.dumps({"executive_summary": ["Revenue grew."], "recommendations": ["Do more."]}))
    monkeypatch.setattr(anthropic, "Anthropic", lambda: fake)
    msg = ai_summary.enhance_with_claude(a, "Test")
    assert "written with Claude" in msg
    assert a.executive_summary == ["Revenue grew."] and a.narrative_source == "claude"
    sent = fake.calls[0]["messages"][0]["content"]
    assert "KEY FIGURES" in sent
    assert "Customer 0" not in sent  # only aggregates are sent, never row-level data


def test_refusal_keeps_rule_based_text(sample_cfg, monkeypatch):
    a = _analysis(sample_cfg)
    before = list(a.recommendations)
    monkeypatch.setattr(anthropic, "Anthropic", lambda: FakeClient("", stop="refusal"))
    msg = ai_summary.enhance_with_claude(a, "Test")
    assert "skipped" in msg and a.recommendations == before and a.narrative_source == "rules"
