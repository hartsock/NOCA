import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.newt_runner import NewtRunner
from app.config import config


@pytest.fixture
def launch(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "models", {})
    captured = {}

    class _Stream:
        async def read(self, _size):
            return b""

    class _Process:
        def __init__(self):
            self.pid = 321
            self.stdin = self
            self.stdout = _Stream()
            self.stderr = _Stream()

        def write(self, _data):
            return None

        async def drain(self):
            return None

        def close(self):
            return None

    async def _fake_exec(*command, **kwargs):
        captured["command"] = list(command)
        captured["cwd"] = kwargs["cwd"]
        captured["env"] = kwargs["env"]
        return _Process()

    monkeypatch.setattr(asyncio, "create_subprocess_exec", _fake_exec)

    def run():
        runner = NewtRunner(workspace_dir=tmp_path / "workspace" / "task")
        asyncio.run(runner.start(
            [{"role": "system", "content": "system"}, {"role": "user", "content": "user"}],
            tmp_path / "stdout.log", tmp_path / "stderr.log"))
        return captured
    return run


def test_newt_runner_launches_headless_with_instruction_file(tmp_path, monkeypatch, launch):
    monkeypatch.setenv("NOCA_PROVIDER_API_KEY", "test-key")
    captured = launch()
    command = captured["command"]
    assert command[0] == config.newt.binary
    assert command[1:4] == ["headless", "--instruction-file", str(tmp_path / "newt.instruction.md")]
    assert command[4:6] == ["--cwd", str(tmp_path / "workspace" / "task")]
    assert command[6:8] == ["--events", str(tmp_path / "newt.events.jsonl")]
    assert len(command) == 8
    assert not any(arg.startswith("-c") for arg in command)
    assert (tmp_path / "newt.instruction.md").read_text() == "system\n\nuser\n"
    assert captured["cwd"] == str(tmp_path / "workspace" / "task")
    assert captured["env"]["NOCA_PROVIDER_API_KEY"] == "test-key"


def test_newt_runner_requires_provider_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "models", {})
    monkeypatch.delenv("NOCA_PROVIDER_API_KEY", raising=False)
    runner = NewtRunner(workspace_dir=tmp_path / "workspace" / "task")

    with pytest.raises(RuntimeError, match="NOCA_PROVIDER_API_KEY"):
        asyncio.run(
            runner.start(
                [{"role": "system", "content": "system"}, {"role": "user", "content": "user"}],
                tmp_path / "stdout.log",
                tmp_path / "stderr.log",
            )
        )


@pytest.mark.parametrize('failed_stream', ['stdout', 'stderr'])
def test_newt_runner_wait_cleans_up_failed_exporter(tmp_path, monkeypatch, failed_stream):
    async def check():
        runner = NewtRunner(tmp_path / 'workspace')
        runner.audit_env = {}
        descriptor = 1 if failed_stream == 'stdout' else 2
        process = await asyncio.create_subprocess_exec(
            sys.executable, '-c',
            f'import os, time; os.write({descriptor}, b"x" * 1048576); time.sleep(60)',
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            start_new_session=True)
        monkeypatch.setattr(process, 'wait', AsyncMock(wraps=process.wait))
        error = OSError('audit export failed')
        failed = asyncio.Event()

        async def export(stream, path):
            if stream is getattr(process, failed_stream):
                await stream.read(1)
                failed.set()
                raise error
            await runner._stream(stream, path)

        tasks = runner._stream_tasks[process.pid] = [
            asyncio.create_task(export(process.stdout, tmp_path / 'stdout.log')),
            asyncio.create_task(export(process.stderr, tmp_path / 'stderr.log')),
        ]
        try:
            await asyncio.wait_for(failed.wait(), 5)
            # Let the abandoned pipe fill, exercising cleanup of a blocked writer.
            await asyncio.sleep(.1)
            assert process.returncode is None
            with pytest.raises(OSError) as caught:
                await asyncio.wait_for(runner.wait(process), 2)
            assert caught.value is error
            assert process.returncode is not None
            process.wait.assert_awaited()
            assert all(task.done() for task in tasks)
            assert not runner._stream_tasks
            assert not runner._descendants
        finally:
            if process.returncode is None:
                process.kill()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await process.communicate()

    asyncio.run(check())


def test_newt_runner_wait_exports_both_streams_through_eof(tmp_path):
    async def check():
        runner = NewtRunner(tmp_path / 'workspace')
        runner.audit_env = {}
        process = await asyncio.create_subprocess_exec(
            sys.executable, '-c',
            'import os, time; os.write(1, b"stdout tail"); os.close(1); '
            'time.sleep(.2); os.write(2, b"stderr tail")',
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            start_new_session=True)
        paths = [tmp_path / 'stdout.log', tmp_path / 'stderr.log']
        tasks = runner._stream_tasks[process.pid] = [
            asyncio.create_task(runner._stream(stream, path))
            for stream, path in zip((process.stdout, process.stderr), paths)
        ]
        try:
            assert await asyncio.wait_for(runner.wait(process), 5) == 0
            assert [json.loads(path.read_text()) for path in paths] == [
                {'text': 'stdout tail'}, {'text': 'stderr tail'}]
            assert all(task.done() and not task.cancelled() for task in tasks)
            assert not runner._stream_tasks
            assert not runner._descendants
        finally:
            if process.returncode is None:
                process.kill()
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await process.communicate()

    asyncio.run(check())


def test_newt_runner_uses_api_key_from_main_config(monkeypatch, launch):
    from noca_agent.config import ModelSettings
    monkeypatch.setattr(config, "models", {"default": ModelSettings(
        model="configured-model", base_url="https://configured.example/v1", api_key="configured-key")})
    monkeypatch.delenv("NOCA_PROVIDER_API_KEY", raising=False)
    captured = launch()
    assert captured["env"]["NOCA_PROVIDER_API_KEY"] == "configured-key"
    assert "configured-key" not in json.dumps(captured["command"])
    assert captured["command"][1] == "headless"
