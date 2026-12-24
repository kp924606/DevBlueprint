from contextlib import contextmanager
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.request import ProxyHandler, build_opener

import pytest

from tools.shared_read import LiveRun, read_existing


def test_readers_use_the_existing_server_and_do_not_repeat_a_started_read():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"run-a")

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        endpoint = "http://127.0.0.1:%d/" % server.server_port
        visits = []
        held = set()
        run = LiveRun(endpoint, "run-a", revision="v1", healthy=True)

        @contextmanager
        def lease(name):
            held.add(name)
            try:
                yield name != "busy"
            finally:
                held.remove(name)

        def inspect(name):
            assert held == {name}
            if name == "stale":
                return LiveRun(name, "old", revision="v0", healthy=True)
            with build_opener(ProxyHandler({})).open(name, timeout=5) as response:
                return replace(run, run_id=response.read().decode())

        def read(site):
            assert held == {endpoint}
            visits.append(site.run_id)
            return "report"

        try:
            targets = ["busy", "stale", endpoint]
            assert read_existing(targets, lease=lease, inspect=inspect, revision="v1", read=read) == "report"
            assert visits == ["run-a"] and not held

            def changed(site):
                nonlocal run
                read(site)
                run = replace(run, revision="v2")

            with pytest.raises(RuntimeError):
                read_existing([endpoint, "stale"], lease=lease, inspect=inspect, revision="v1", read=changed)
            assert visits == ["run-a", "run-a"] and not held
        finally:
            server.shutdown()
            thread.join(timeout=5)


def test_health_probes_never_lend_a_dirty_run_for_product_work():
    from contextlib import nullcontext
    dirty = LiveRun("local", "abc", revision=None, healthy=True)
    adapter = dict(lease=lambda _: nullcontext(True), inspect=lambda _: dirty)
    assert read_existing(["local"], **adapter) == "abc"
    with pytest.raises(ValueError):
        read_existing(["local"], read=lambda _: None, **adapter)
    with pytest.raises(LookupError):
        read_existing(["local"], revision="v1", read=lambda _: pytest.fail(), **adapter)
    adapter["inspect"] = lambda _: replace(dirty, healthy=False)
    with pytest.raises(LookupError):
        read_existing(["local"], **adapter)


def test_a_lease_that_suppresses_errors_cannot_cause_replay():
    @contextmanager
    def lease(_):
        try:
            yield True
        except RuntimeError:
            pass

    calls = []

    def read(run):
        calls.append(run.run_id)
        raise RuntimeError("started")

    with pytest.raises(RuntimeError):
        read_existing(["a", "b"], lease=lease, revision="v1", read=read,
                      inspect=lambda key: LiveRun(key, key, "v1", True))
    assert calls == ["a"]
