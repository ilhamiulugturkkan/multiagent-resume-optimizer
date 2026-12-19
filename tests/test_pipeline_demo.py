"""The demo script runs the graph, pauses for confirmation, and renders a redacted report."""
import io
import json

from docx import Document

from backend.agents.critic import MAX_PASSES
from scripts import pipeline_demo
from test_graph import JOB_TEXT, _pdf, bad, fake_llm, rev


def test_demo_streams_the_graph_asks_once_and_renders(sample_resume, sample_job, tmp_path, capsys):
    llm = fake_llm(sample_resume, sample_job, critic=[bad("rw0", "SQL")] * MAX_PASSES,
                   revise=[rev("Wrote SQL reports now"), rev("Wrote SQL reports for the team")])
    llm.tokens_by_agent = {}
    pdf, job = tmp_path / "r.pdf", tmp_path / "j.txt"
    pdf.write_bytes(_pdf("Test User\nPython, SQL"))
    job.write_text(JOB_TEXT)
    asked = []

    data = pipeline_demo.run(pdf, job, llm, ask=lambda q: asked.append(q) or {"rw0": True})

    assert [i["rewrite_id"] for i in asked[0]["pending"]] == ["rw0"] and len(asked) == 1
    printed = capsys.readouterr().out
    assert "critic gave: pass 3: 1 flagged" in printed and "confirm gave: approved ['rw0']" in printed
    assert "assemble gave: final resume reordered" in printed
    assert [s["node"] for s in data["loop"]] == ["critic", "revise"] * 2 + ["critic"]
    assert data["decisions"] == {"rw0": True}
    assert data["final"]["rewritten_bullets"][0]["new_text"] == "Wrote SQL reports for the team"

    data = json.loads(json.dumps(data))  # what --from-cache reads back
    report = pipeline_demo.render(data)
    hide = pipeline_demo.sensitive_strings(pipeline_demo.Resume.model_validate(data["resume"]))
    report = pipeline_demo.redact(report, hide)
    assert "## 5. Critic loop" in report and "**`rw0`**: approved" in report
    assert "## Final resume" in report and "`skill1` SQL · `skill0` Python" in report  # reordered
    assert "Test User" not in report and "t@example.com" not in report

    assembled = pipeline_demo.AssembledResume.model_validate(data["assembled"])
    docx = Document(io.BytesIO(pipeline_demo.render_docx(assembled)))
    assert "Wrote SQL reports for the team" in [p.text for p in docx.paragraphs]

    old = {k: v for k, v in data.items() if k != "assembled"} | {"version": 2}  # cached before assembly
    assert pipeline_demo.assemble_from_cache(old) == assembled
