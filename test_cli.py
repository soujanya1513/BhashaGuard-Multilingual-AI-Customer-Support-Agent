import builtins

from bhashadesk import cli


def test_exit_command_quits(monkeypatch, capsys):
    inputs = iter(["Where is my order KM1001?", "exit", "never reached"])
    monkeypatch.setattr(builtins, "input", lambda _="": next(inputs))
    monkeypatch.setattr("sys.argv", ["bhashadesk.cli"])
    cli.main()
    out = capsys.readouterr().out
    assert "shipped" in out and "Type exit to quit" in out
