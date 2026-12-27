"""The match journal and the practice journal of the scouts (session 5)."""

import threading

import pytest
from test_hosted import args as match_args

from kinneret_arena import host, journal
from kinneret_arena.remote import Remote


def fill(folder, answers):
    report = folder / "report.md"
    text = report.read_text(encoding="utf-8")
    for key, value in answers.items():
        text = text.replace(f"{key}: \n", f"{key}: {value}\n")
    report.write_text(text, encoding="utf-8")


@pytest.mark.parametrize("seed", range(40))
def test_every_practice_week_has_one_clear_answer_to_each_question(seed):
    wins, messages, deals, right = journal.practice(seed)
    paid = {}
    for w in wins:
        paid.setdefault(w["room_id"], []).append(w["credits"])
    averages = sorted(sum(v) / len(v) for v in paid.values())
    assert averages[1] - averages[0] > 0.3                                 # no near tie
    broke = [d["who"] for d in deals if d["kind"] == "promise_broken"]
    counts = sorted((broke.count(p) for p in set(broke)), reverse=True)
    assert counts[0] > counts[1] and broke.count(right["breaker"]) == counts[0]
    assert len(messages) > 200 and len(deals) > 100


def test_the_report_is_checked_and_the_answer_is_never_told(tmp_path, capsys):
    folder = tmp_path / "week"
    assert journal.main(["practice", str(folder), "--week", "7"]) == 0
    right = journal.practice(7)[3]
    assert journal.main(["check", str(folder)]) == 1
    out = capsys.readouterr().out
    assert "no answer yet" in out and "MEDAL" not in out
    fill(folder, {**right, "breaker": "nobody"})
    assert journal.main(["check", str(folder)]) == 1
    out = capsys.readouterr().out
    assert "1 still to do" in out and right["breaker"] not in out
    assert journal.main(["practice", str(folder)]) == 1                    # never writes over a report
    fill_text = (folder / "report.md").read_text(encoding="utf-8").replace("nobody", f"**{right['breaker']}**")
    (folder / "report.md").write_text(fill_text, encoding="utf-8")
    assert journal.main(["check", str(folder)]) == 0


def test_a_live_journal_holds_what_the_player_saw_and_no_secret_of_others(tmp_path):
    m = host.Match(match_args(tmp_path, house="naive,greedy", rounds=2))
    server = host.make_server(0, host.Hall(m))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        players = {}
        for name in ("maya", "omer"):
            players[name] = Remote(f"http://127.0.0.1:{server.server_port}")
            players[name].join(m.code, name, "bot")
        m.start()
        maya, omer = players["maya"], players["omer"]
        book = journal.Journal("maya", tmp_path / "j")

        def look():
            book.see(me=maya.tool("my_status"), market=maya.tool("see_market"), view=maya.view(), log=maya.tool("my_log"))

        while m.state.phase != "done":
            look()
            if m.state.phase == "bids":
                omer.tool("send_message", to_agent="maya", text="hello\n# a heading\nof mine")
                maya.tool("place_bid", room_id="R101", start=f"{host.engine.today(m.state)}T10:00",
                          end=f"{host.engine.today(m.state)}T11:00", credits=5)
            look()
            m.deadline = 0
            m.tick()
        look()
        folder = book.write()
        texts = {f: (folder / f).read_text(encoding="utf-8") for f in journal.FILES}
        assert "omer to maya: \"hello # a heading of mine\"" in texts["messages.md"]
        assert texts["messages.md"].count("a heading") >= 1 and "\n# a heading" not in texts["messages.md"]
        assert "| maya | 5 |" in texts["market.md"] and "place_bid" in texts["my-moves.md"]
        for need in m.state.agents["omer"].needs:
            assert need.describe() not in "".join(texts.values())
    finally:
        server.shutdown()


def test_play_works_without_the_journal_module(monkeypatch):
    import sys

    from kinneret_arena import play

    monkeypatch.setitem(sys.modules, "kinneret_arena.journal", None)       # a copy from session 4
    assert play._journal("maya") is None
    play._look(None, None)


def test_the_journal_is_on_disk_before_the_match_ends(tmp_path, capsys):
    from kinneret_arena import play

    class Gone:
        """The host closed: every answer is an error."""
        def tool(self, name, **kw):
            return {"ok": False, "error": "NO_CONNECTION"}

        def view(self):
            return {"ok": False, "error": "NO_CONNECTION"}

    book = journal.Journal("maya", tmp_path / "j")
    book.see(me={"messages": [{"round": 1, "from": "omer", "text": "hello"}]})
    play._look(book, Gone())
    assert "omer to maya" in (tmp_path / "j" / "messages.md").read_text(encoding="utf-8")
    play._say_journal(book)
    assert str(tmp_path / "j") in capsys.readouterr().out
