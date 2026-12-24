from datetime import UTC, datetime, timedelta
from queue import SimpleQueue

import pytest

from tools.scheduling import Measurement, Ticket, dispatch, serve
from tools.workspace import Bundle, Reservation


NOW = datetime.now(UTC)
AGE = timedelta(seconds=10)


def job(key, amount=2, dimension="ram", *, read=None, write=None):
    claim = Reservation(key, {dimension: amount}, NOW + AGE)
    return Bundle(claim, reads=frozenset([read])) if read else Bundle(claim, writes=frozenset([write or key]))


def tick(queue, free, **kwargs):
    return dispatch(queue, Measurement(NOW, free), now=NOW, max_age=AGE, **kwargs)


def test_starts_overlap_charge_only_the_unobserved_peak_and_keep_uncertain_holds():
    first, second, third = (job(key, 4) for key in "abc")
    queue = [Ticket((second,)), Ticket((third,))]
    sample = Measurement(NOW, {"ram": 8}, {"a": {"ram": 2}})
    batch = dispatch(queue, sample, now=NOW, max_age=AGE, starting=[first], headroom={"ram": 1})
    assert [d.action for d in batch.decisions] == ["reserve", "wait"]
    last = batch.decisions[-1]
    assert last.available == {"ram": 1} and last.required == {"ram": 4}
    assert last.deficits == {"ram": 3} and set(last.blockers) == {"a", "b"}
    assert batch.waiting[0].key == "c"
    # A missing observation grants no credit, even after the start deadline.
    late = Bundle(Reservation("late", {"ram": 1}, NOW + 3 * AGE), writes=frozenset(["late"]))
    result = dispatch([Ticket((late,))], Measurement(NOW + AGE, {"ram": 4}),
                      now=NOW + AGE, max_age=AGE, starting=[first])
    assert result.decisions[0].action == "wait"


def test_limited_backfill_then_priority_only_on_the_contested_dimension():
    large = Ticket((job("large", 4),))
    first = tick([large, Ticket((job("small", 1),)), Ticket((job("late", 1),))], {"ram": 2})
    assert [d.action for d in first.decisions] == ["wait", "reserve", "wait"]
    disk = Ticket((job("disk", 1, "disk"),))
    second = tick([*first.waiting, disk], {"ram": 2, "disk": 1})
    assert [d.action for d in second.decisions] == ["wait", "wait", "reserve"]
    assert tick(second.waiting, {"ram": 4}).decisions[0].key == "large"
    assert tick(second.waiting, {"ram": 4}).decisions[0].action == "reserve"
    released = tick(second.waiting, {"ram": 1}, cancelled={"large"})
    assert [d.action for d in released.decisions] == ["cancel", "reserve"]


def test_missing_stale_and_conflicting_measurements_do_not_hide_an_alternative():
    blocked = Ticket((job("a", write="page"),))
    other = Ticket((job("b", 3, "gpu"), job("b", 1, "disk")))
    batch = tick([blocked, other], {"disk": 1, "ram": 2}, active=[job("peer", read="page")])
    assert batch.decisions[0].blockers == ("peer",)
    assert batch.decisions[1].chosen == other.choices[1]
    assert tick([other], {}).decisions[0].reason == "unmeasured"
    for when in [NOW - AGE, NOW + AGE]:
        batch = dispatch([other], Measurement(when, {"disk": 1}), now=NOW, max_age=AGE)
        assert batch.decisions[0].reason == "stale"
    with pytest.raises(ValueError):
        tick([blocked, blocked], {"ram": 4})


def test_no_answer_does_not_block_independent_work_or_reset_the_deadline():
    notices = SimpleQueue()
    seen = []
    samples = iter([0, 0, 2])

    def step(queue):
        batch = tick(queue, {"ram": next(samples), "disk": 2})
        seen.extend(d.key for d in batch.decisions if d.action == "reserve")
        return batch

    serve([Ticket((job("a"),)), Ticket((job("b", 1, "disk"),))],
          step=step, changes=lambda delay: None, poll_seconds=1, notices=notices)
    assert seen == ["b", "a"]
    assert notices.get_nowait().key == "a" and notices.empty()


def test_sample_is_a_snapshot_including_attributed_usage():
    free = {"ram": 2}
    visible = {"live": {"ram": 0}}
    sample = Measurement(NOW, free, visible)
    free["ram"] = 100
    visible["live"]["ram"] = 2
    batch = dispatch([Ticket((job("work"),))], sample, now=NOW, max_age=AGE, starting=[job("live")])
    assert batch.decisions[0].deficits == {"ram": 2}


def test_a_change_of_bottleneck_does_not_erase_the_prior_reservation():
    def task(key, amount):
        return Ticket((Bundle(Reservation(key, {"ram": amount, "disk": amount}, NOW + AGE),
                              writes=frozenset([key])),))

    first = tick([task("big", 3), task("small", 1)], {"ram": 2, "disk": 3})
    second = tick([*first.waiting, task("another", 1)], {"ram": 3, "disk": 2})
    assert [d.action for d in second.decisions] == ["wait", "wait"]
    assert tick(second.waiting, {"ram": 3, "disk": 3}).decisions[0].action == "reserve"


def test_uncertain_start_cannot_expire_or_restart_and_measurement_cannot_change_a_retry():
    first = job("a")
    original = Ticket((first,))
    assert tick([original], {"ram": 2}, pending=[first]).decisions[0].action == "reuse"
    assert tick([original], {}, starting=[first]).decisions[0].action == "reuse"
    with pytest.raises(ValueError):
        tick([Ticket((job("a", 3),))], {"ram": 10}, pending=[first])
    result = dispatch([original], Measurement(NOW + AGE, {}), now=NOW + AGE,
                      max_age=AGE, starting=[first])
    assert result.decisions[0].action == "reuse"
    expired = dispatch([original], Measurement(NOW + AGE, {}), now=NOW + AGE, max_age=AGE)
    assert expired.decisions[0].action == "expired" and not expired.waiting


def test_two_loopback_services_start_before_either_finishes_and_close():
    from concurrent.futures import ThreadPoolExecutor
    from http.server import SimpleHTTPRequestHandler, HTTPServer
    from socket import create_connection
    from threading import Barrier
    from urllib.request import ProxyHandler, build_opener

    # Admission is decided once for a single measured sample. Neither worker
    # waits for the other service to become healthy before binding.
    class Health(SimpleHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(self.server.name.encode())

    both = Barrier(3, timeout=15)
    addresses = {}

    def launch(decision):
        with HTTPServer(("127.0.0.1", 0), Health) as server:
            server.name = decision.key
            server.timeout = 15
            addresses[decision.key] = server.server_address
            both.wait()
            server.handle_request()

    batch = tick([Ticket((job("a"),)), Ticket((job("b"),))], {"ram": 4})
    assert [d.action for d in batch.decisions] == ["reserve", "reserve"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        servers = [pool.submit(launch, d) for d in batch.decisions]
        both.wait()
        assert addresses["a"] != addresses["b"]
        for name, (host, port) in addresses.items():
            with build_opener(ProxyHandler({})).open(f"http://{host}:{port}/", timeout=5) as response:
                assert response.read().decode() == name
        for future in servers:
            future.result(timeout=15)
    for address in addresses.values():
        with pytest.raises(OSError):
            create_connection(address, timeout=1)
