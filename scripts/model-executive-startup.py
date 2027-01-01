#!/usr/bin/env python3
"""Exercise the one-CPU startup and refusal examples for Design #38.

Run python3 -B scripts/model-executive-startup.py. This is a host model of
ordering, authority and accounting. Driver results, timing, verification and
the selected durable checkpoint are inputs. There is no guest or disk I/O.

Co-authored by Mega-DOS contributors and OpenAI Codex. See scripts/LICENSE.
"""
from dataclasses import dataclass, replace
from pathlib import Path
from runpy import run_path
from struct import pack, unpack
import unittest


class Refused(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Refused(reason)


# A6 receive record and illustrative Writable v1 reply. No attachments.
LINE = b"BOOT\r\n"
POISON = b"prior!!!"
COMPLETE, UNCERTAIN, UNSUPPORTED, DENIED, MALFORMED, SHORT = range(6)


def receive(data):
    require(len(data) <= 256, "request capacity")
    return pack("<IIII256s64x", 1, len(data), 8, 0, data)


def dispatch(record, write, *, version=1, allowed=True):
    if len(record) != 336:
        return pack("<II", MALFORMED, 0)
    op, size, capacity, grants = unpack("<IIII", record[:16])
    if version != 1 or op != 1:
        return pack("<II", UNSUPPORTED, 0)
    if not allowed:
        return pack("<II", DENIED, 0)
    if grants or size > 256 or capacity != 8:
        return pack("<II", MALFORMED, 0)
    return write(record[16:16 + size])


def result(data, requested):
    require(len(data) == 8, "reply size")
    code, count = unpack("<II", data)
    require(code <= SHORT and count <= requested, "bad result")
    if code == COMPLETE:
        require(count == requested, "false success")
    elif code == SHORT:
        require(count < requested, "false short write")
    elif code != UNCERTAIN:
        require(count == 0, "refusal with effects")
    return code, count


FIRST = 1 << 32
LAST = (1 << 64) - 1


class Receiver:
    """One endpoint per process in this walk. All workers share its sequence."""

    def __init__(self, workers=1, *, last=FIRST - 1):
        require(workers > 0 and FIRST - 1 <= last <= LAST, "invalid receiver")
        self.workers = tuple(object() for _ in range(workers))
        self.last = last
        self.queued = set()  # one promised number per queued call
        self.busy = {}
        self.live = True

    def stop(self):
        self.live = False
        for call in tuple(self.queued):
            call.cancel()
        for call in self.busy.values():
            call.cancel()
            call.token = None  # teardown has ended worker access
        self.busy.clear()


class Call:
    """K5 with no attachments. Cancellation and worker release are separate."""

    def __init__(self, endpoint, grant, data):
        require(endpoint is grant and endpoint.live, "3 stale handle")
        self.endpoint = endpoint
        self.record = receive(data)
        self.token = None
        self.status = None
        self.output = POISON
        require(len(endpoint.queued) < LAST - endpoint.last, "5 no token capacity")
        endpoint.queued.add(self)

    def deliver(self, worker):
        p = self.endpoint
        require(self in p.queued, "not queued")
        require(worker in p.workers, "invalid receiver")
        require(worker not in p.busy, "worker busy")
        p.queued.remove(self)
        p.last += 1
        p.busy[worker] = self
        self.token = (worker, p.last)
        return self.record, p.last

    def cancel(self):
        if self.status is None:
            self.endpoint.queued.discard(self)
            self.status = (7 if self.token is None else 8, 0, 0)

    def peer_died(self):
        self.endpoint.stop()

    def reply(self, worker, number, data):
        if self.token != (worker, number) or self.endpoint.busy.get(worker) is not self:
            return 3
        if self.status is None:
            if len(data) > 8:
                return 5
            self.status = (0, len(data), 0)
            self.output = data + self.output[len(data):]
            code = 0
        else:
            code = 3  # matching final attempt on a cancelled delivery
        del self.endpoint.busy[worker]
        self.token = None
        return code


def console_write(cut=None):
    """Run one participant at a time. Return the caller state at each hop."""
    console, driver = Receiver(), Receiver()
    c, d = console.workers[0], driver.workers[0]
    outer = Call(console, console, LINE)
    inner = None
    wire = bytearray()
    trace = ["S waits"]

    def hardware(data):
        wire.extend(data)
        return pack("<II", COMPLETE, len(data))

    def forward(data):
        nonlocal inner
        trace.append("C waits")
        inner = Call(driver, driver, data)
        if cut == "queued":
            inner.cancel()
            trace.append("C resumes")
            return pack("<II", SHORT, 0)
        request, token = inner.deliver(d)
        trace.append("D runs")
        if cut == "console-live":
            wire.extend(data[:2])
            require(outer.status is inner.status is None and outer.token and inner.token,
                    "both deliveries outstanding")
            trace.append("C dies")
            outer.peer_died()
            inner.cancel()  # no surviving caller to receive the driver's result
            require(outer.status == (8, 0, 0) and outer.output == POISON, "supervisor result")
            trace.append("S resumes")
            require(inner.reply(d, token, pack("<II", SHORT, 2)) == 3, "late driver reply")
            trace.append("D reply 3")
            return None
        if cut == "driver":
            wire.extend(data[:2])  # real effect, no evidence of count for C
            inner.peer_died()
        else:
            reply = dispatch(request, hardware)
            if cut == "deadline":
                trace.append("S control")
                outer.cancel()  # S may interrupt its own wait. D can still complete.
                trace.append("S resumes")
            require(inner.reply(d, token, reply) == 0, "inner reply")
        trace.append("C resumes")
        if cut != "deadline":
            require(outer.status is None, "inner interrupted outer")
        if inner.status[0]:
            return pack("<II", UNCERTAIN, 0)
        result(inner.output[:inner.status[1]], len(data))
        return inner.output

    record, token = outer.deliver(c)
    answer = dispatch(record, forward)
    if cut == "console-live":
        return outer, inner, bytes(wire), trace
    if cut == "console":
        outer.peer_died()
    elif cut == "deadline":
        require(outer.reply(c, token, answer) == 3, "late reply")
    else:
        require(outer.reply(c, token, answer) == 0, "outer reply")
        if cut == "after":
            outer.cancel()
    if cut != "deadline":
        trace.append("S resumes")
    return outer, inner, bytes(wire), trace


def console_cost():
    # Per-process ordinary and system frames. Guards reserve addresses only.
    images, launch_records, user_stacks = 3 * 2, 3, 3 + 4
    tables, kernel_stacks, controls = 3 * 5, 4 * 4, 4
    templates, plan = 3 * 2, 1
    return (images + launch_records + user_stacks, tables + kernel_stacks + controls,
            templates + plan)


@dataclass(frozen=True, eq=False)
class LaunchGrant:
    """Two grants to the same caller, launcher, job and image remain distinct."""

    caller: object
    launcher: object
    job: object
    image: str = "probe"


@dataclass(frozen=True)
class Child:
    boot: object
    attempt: int = 1
    image: str = "probe"
    grants: tuple = ("completion",)
    exit: int | None = 0
    grant: LaunchGrant | None = None
    identity: object | None = None


class Boot:
    """One installed trial. Process and grant identities are opaque local references."""

    def __init__(self, absent=()):
        self.absent = set(absent)
        self.identity = object()
        self.running = {}
        self._required = {}  # exact instances used in this walk
        self.health_grant = self._authority = None
        self.launch_grant = self._committed = self.probe = None
        self.machine_checked = False
        self.events = []
        self.write_enabled = False
        self.visible = self.confirmed = self.accepted = self.operator = False

    def start(self, name, *dependencies, cancelled=False):
        require(name not in self.absent, name)
        require(set(dependencies) <= self.running.keys(), "dependency")
        require(name not in self.running, "duplicate launch")
        require(not cancelled, "cancelled before commit")
        self.running[name] = object()
        if name == "health":
            self.health_grant = object()
        self.events.append(name)
        return self.running[name]

    def launch_probe(self, grant, attempt):
        # Only one request is admitted in this example. Record its actual commit
        # before the child exits, independently of the reply or status query.
        require(grant is not None and grant is self.launch_grant
                and grant.caller is self.running.get("DOS")
                and grant.launcher is self.running.get("launcher"), "launch grant")
        require(self._committed is None and attempt == 1, "launch attempt")
        identity = self.start(grant.image, "DOS", "launcher", "jobs")
        self._committed = Child(self.identity, attempt, grant.image, grant=grant, identity=identity)
        del self.running[grant.image]
        return self._committed

    def check_child(self):
        expected, seen = self._committed, self.probe
        require(expected is not None and isinstance(seen, Child)
                and seen.boot is expected.boot is self.identity
                and seen.grant is expected.grant is self.launch_grant
                and seen.identity is expected.identity and seen.identity is not None
                and seen == expected, "child evidence")

    def check_live(self, caller):
        require(caller is not None and caller is self._authority and caller is self.health_grant
                and self.running.get("health") is self._required.get("health")
                and "health" in self.running, "health authority")
        require(all(self.running.get(role) is instance for role, instance in self._required.items()),
                "lost prerequisite")
        require(self.visible, "protected prompt")
        require(self.write_enabled, "read-only")
        self.check_child()

    def transition(self, caller, phase):
        self.check_live(caller)
        if phase == "confirm":
            require(not self.confirmed, "already confirmed")
            self.confirmed = True
        else:
            require(phase == "accept" and self.confirmed and not self.accepted
                    and self.machine_checked, "machine")
            self.accepted = True
        self.events.append(phase)

    def handoff(self, caller):
        self.check_live(caller)
        require(self.confirmed and self.accepted and self.machine_checked, "trial")
        self.operator = True
        self.events.append("ready")
        self.health_grant = self._authority = None
        del self.running["health"], self.running["state"]

    def run(self, *, serial=True, video=False, keyboard=False, disk_ok=True,
            writable=True, child=..., machine_ok=True, frames=58):
        def need(role, *dependencies):
            self._required[role] = self.start(role, *dependencies)

        # frames is only the K2 console increment, after all other reservations.
        require(frames >= sum(console_cost()), "console budget")
        need("supervisor")
        self.events.append("control thread")
        require(serial or (video and keyboard), "interactive console")
        need("driver", "supervisor")
        need("console", "driver")
        call, _, wire, _ = console_write()
        require(call.status == (0, 8, 0) and result(call.output, 6) == (COMPLETE, 6)
                and wire == LINE, "console write")
        need("storage", "supervisor")
        need("volume", "storage")
        require(disk_ok, "geometry")
        self.events.append("read view")
        need("SYSTEM", "volume")
        require("objects" not in self.running and not self.write_enabled, "early access")
        self.events.append("verified snapshot")
        need("CONFIG", "volume")
        self.write_enabled = writable
        for service in ("objects", "jobs", "launcher", "health"):
            need(service, "supervisor", "SYSTEM")
        caller = self._authority = self.health_grant
        for app in ("DOS", "commands"):
            need(app, "jobs", "launcher", "objects")
        self.visible = True
        self.launch_grant = LaunchGrant(self._required["DOS"], self._required["launcher"], object())
        actual = self.launch_probe(self.launch_grant, 1)
        if callable(child):  # inject a result derived from this exact launch
            child = child(actual)
        self.probe = actual if child is ... else child
        self.check_child()
        self.events.append("probe verified")
        self.transition(caller, "confirm")
        need("state", "CONFIG")
        require(machine_ok, "machine")
        self.machine_checked = True
        self.events.append("machine checked")
        self.transition(caller, "accept")
        self.handoff(caller)


    def paging(self, verified, interactive):
        require(self.operator and verified and not interactive, "paging")
        self.start("pager", "volume", "storage")


class Recovery:
    """Additional workspace in KiB, above the charged live and recovery baseline."""

    def __init__(self, capacity, object_bytes=0):
        self.capacity = capacity
        self.object_bytes = object_bytes  # separate resident reservation
        self.in_use = {}
        self.spent = set()
        self.objects = {}

    def replace(self, role, phase, cost, *, safe=True, admin=False, overlap=False):
        require(role != "supervisor" and safe, "boot recovery")
        require(phase in ("startup", "running"), "phase")
        key = (role, phase)
        require(key not in self.spent or admin, "restart spent")
        require(role not in self.in_use and 0 < cost <= self.capacity - sum(self.in_use.values()),
                "workspace")
        require(not self.in_use or overlap, "serialize")
        self.in_use[role] = cost
        self.spent.add(key)

    def publish(self, role, data, *, sealed):
        require(sum(map(len, self.objects.values())) + len(data) <= self.object_bytes,
                "retained capacity")
        require(sealed, "incomplete")
        self.objects[role] = bytes(data)


# Reuse the D12 checkpoint model. Its durable choice is an input to a cold reopen.
receipts = run_path(str(Path(__file__).with_name("model-save-receipts.py")))
Store = receipts["Service"]


@dataclass(frozen=True)
class Save:
    filesystem: str
    number: int
    base: object

    def inspect(self, filesystem, service, authorized):
        require(filesystem == self.filesystem, "different filesystem")
        status, proof = service.query(self.number, authorized=authorized)
        if status == "COMMITTED":
            require(proof.save_id == self.number and proof.base == self.base
                    and proof.operation == "commit", "different edit")
        return status


class Session:
    """One independently owned build, one protected file operation."""

    def __init__(self):
        self.shell = object()
        self.build = object()
        self.editor = object()
        self.pending = self.uncertain = None
        self.active = True

    def control(self, job, operation, rights):
        require(self.active and job is self.build and job is not None, "stale job")
        require(operation in {"info", "cancel"} and operation in rights, "authority")
        if operation == "cancel":
            self.build = None
        return operation

    def copy(self, data, disk, *, authorized, space=True):
        # Each invocation is a new explicit decision, never a receipt retry.
        require(self.active and authorized, "copy authority")
        require(self.pending is None and disk.pending is None, "command busy")
        draft = bytearray()
        for offset in range(0, len(data), 3):
            draft.extend(data[offset:offset + 3])
        self.pending = Save("disk", disk.offer(), disk.current.head)
        disk.prepare(self.pending.number, self.pending.base, bytes(draft), "commit", room=space)

    def reconcile(self, attempt, filesystem, service, *, authorized):
        require(self.active and attempt is not None
                and (attempt is self.pending or attempt is self.uncertain), "stale command")
        status = attempt.inspect(filesystem, service, authorized)
        if status in ("COMMITTED", "ABORTED"):
            if attempt is self.pending:
                self.pending = None
            else:
                self.uncertain = None
        elif status == "UNKNOWN" and attempt is self.pending and self.uncertain is None:
            # One separate retained record. If full, keep the command slot too.
            self.uncertain, self.pending = attempt, None
        return status  # PENDING keeps its slot. No result starts another save.

    def end(self):
        self.shell = self.build = self.editor = self.pending = self.uncertain = None
        self.active = False


class Console:
    """Route input from trusted connections. Control actions are separate events."""

    def __init__(self, connections):
        self.modes = dict(connections)
        self.active = None
        self.draft = b""
        self.approval = None
        self.foreground = "DOS"

    def select(self, source):
        require(source in self.modes, "untrusted connection")
        self.active = source
        self.draft = b""
        self.approval = None

    def route(self, source, event):
        require(source is not None and source == self.active, "inactive")
        if event == "return":
            self.foreground = "DOS"
            self.select(source)
            return "prompt"
        require(isinstance(event, bytes), "invalid event")
        require(self.foreground in self.modes[source], "unconfigured binding")
        if self.modes[source][self.foreground] == "raw":
            return event
        return "interrupt request" if event == b"\\x03" else event


class SessionTests(unittest.TestCase):
    def test_return_is_independent_of_interruption(self):
        c = Console({"keyboard": {"DOS": "cooked", "editor": "raw"},
                     "serial": {"DOS": "character"}})
        c.select("keyboard")
        c.foreground = "editor"
        for code in range(256):
            byte = bytes([code])
            self.assertEqual(c.route("keyboard", byte), byte)
        with self.assertRaisesRegex(Refused, "inactive"):
            c.route("serial", "return")
        self.assertEqual(c.foreground, "editor")
        self.assertEqual(c.route("keyboard", "return"), "prompt")
        self.assertEqual(c.route("keyboard", b"\\x03"), "interrupt request")
        c.draft, c.approval = b"del", "old request"
        with self.assertRaisesRegex(Refused, "untrusted"):
            c.select("pipe")
        self.assertEqual(c.draft, b"del")
        c.select("serial")
        self.assertEqual((c.draft, c.approval), (b"", None))
        self.assertEqual(c.route("serial", b"c"), b"c")
        with self.assertRaisesRegex(Refused, "inactive"):
            c.route("keyboard", b"y")

    def test_captured_directory_and_cold_reopen(self):
        # The table holds local references. Grant liveness is checked at use.
        first, second = object(), object()
        directories = {first: {"COPY.C": b"revision A"}, second: {"COPY.C": b"revision B"}}
        live = {"SRC:": first}
        captured = live.copy()
        live["SRC:"] = second

        def resolve(table):
            require(table is not None, "object manager offline")
            root = table.get("SRC:")
            require(root in directories, "revoked")
            return directories[root]

        self.assertEqual(list(resolve(captured)), ["COPY.C"])
        self.assertEqual(resolve(live)["COPY.C"], b"revision B")
        with self.assertRaisesRegex(Refused, "offline"):
            resolve(None)
        disk = Store(receipts["INITIAL"])
        session = Session()
        session.copy(resolve(captured)["COPY.C"], disk, authorized=True)
        proof = session.pending  # tester keeps the identity outside the simulated reset
        disk.publish()
        session.end()
        cold = Store(disk.current)
        self.assertEqual(proof.inspect("disk", cold, True), "COMMITTED")
        self.assertEqual(cold.current.data, b"revision A")
        del directories[first]
        with self.assertRaisesRegex(Refused, "revoked"):
            resolve(captured)

    def test_copy_blocked_during_cancellation(self):
        session = Session()
        disk = Store(receipts["INITIAL"])
        session.copy(b"source content", disk, authorized=True)
        attempt, job, editor = session.pending, session.build, session.editor
        session.shell = object()  # interpreter replaced
        with self.assertRaisesRegex(Refused, "command busy"):
            session.copy(b"new request", disk, authorized=True)
        self.assertEqual(session.control(job, "info", {"info"}), "info")
        with self.assertRaisesRegex(Refused, "authority"):
            session.control(job, "cancel", {"info"})
        session.control(job, "cancel", {"cancel"})
        with self.assertRaisesRegex(Refused, "stale"):
            session.control(job, "cancel", {"cancel"})
        self.assertIs(session.editor, editor)
        session.build = object()  # a reused display number has a distinct live identity
        with self.assertRaisesRegex(Refused, "stale"):
            session.control(job, "cancel", {"cancel"})
        self.assertIs(session.pending, attempt)
        self.assertEqual(attempt.inspect("disk", disk, True), "PENDING")
        self.assertEqual(disk.current.data, b"before")
        disk.publish()  # file-command client lost after acceptance, no reply
        cold = Store(disk.current)
        with self.assertRaises(PermissionError):
            attempt.inspect("disk", cold, False)
        with self.assertRaisesRegex(Refused, "different filesystem"):
            attempt.inspect("other", cold, True)
        with self.assertRaisesRegex(Refused, "different edit"):
            replace(attempt, base=cold.current.head).inspect("disk", cold, True)
        self.assertEqual(attempt.inspect("disk", cold, True), "COMMITTED")
        self.assertEqual(cold.current.data, b"source content")
        self.assertEqual(cold.current.head.revision, 8)
        session.end()  # loss of job control cannot restore session authority
        self.assertIsNone(session.pending)
        self.assertFalse(session.active)

    def test_next_copy_requires_authority_and_a_new_save(self):
        for commit in (True, False):
            with self.subTest(commit=commit):
                s, disk = Session(), Store(receipts["INITIAL"])
                s.copy(b"first", disk, authorized=True, space=commit)
                first = s.pending
                if commit:
                    disk.publish()
                with self.assertRaises(PermissionError):
                    s.reconcile(first, "disk", disk, authorized=False)
                with self.assertRaisesRegex(Refused, "different filesystem"):
                    s.reconcile(first, "other", disk, authorized=True)
                self.assertIs(s.pending, first)
                self.assertEqual(s.reconcile(first, "disk", disk, authorized=True),
                                 "COMMITTED" if commit else "ABORTED")
                self.assertIsNone(s.pending)
                previous = disk.current
                with self.assertRaisesRegex(Refused, "authority"):
                    s.copy(b"denied", disk, authorized=False)
                self.assertIsNone(s.pending)
                self.assertIsNone(disk.pending)
                s.copy(b"second", disk, authorized=True)
                second = s.pending
                self.assertNotEqual(first.number, second.number)
                self.assertEqual(second.base, previous.head)
                with self.assertRaisesRegex(Refused, "stale"):
                    s.reconcile(first, "disk", disk, authorized=True)
                self.assertIs(s.pending, second)
                self.assertIs(disk.current, previous)
                disk.publish()
                self.assertEqual(s.reconcile(second, "disk", disk, authorized=True), "COMMITTED")
                self.assertEqual(disk.current.data, b"second")

    def test_retain_uncertainty_without_replay(self):
        s, disk = Session(), Store(receipts["INITIAL"])
        s.copy(b"first", disk, authorized=True)
        first = s.pending
        self.assertEqual(s.reconcile(first, "disk", disk, authorized=True), "PENDING")
        self.assertIs(s.pending, first)
        with self.assertRaisesRegex(Refused, "command busy"):
            s.copy(b"second", disk, authorized=True)
        disk = Store(disk.current)  # previous checkpoint selected after file service loss
        self.assertEqual(s.reconcile(first, "disk", disk, authorized=True), "UNKNOWN")
        self.assertIs(s.uncertain, first)
        self.assertIsNone(disk.pending)
        self.assertEqual(disk.current.data, b"before")
        s.copy(b"new decision", disk, authorized=True)
        second = s.pending
        self.assertNotEqual(first.number, second.number)
        self.assertEqual(s.reconcile(first, "disk", disk, authorized=True), "UNKNOWN")
        self.assertIs(s.pending, second)
        disk.publish()
        self.assertEqual(s.reconcile(second, "disk", disk, authorized=True), "COMMITTED")
        self.assertIs(s.uncertain, first)
        self.assertEqual(disk.current.data, b"new decision")
        s.end()
        self.assertIsNone(s.uncertain)

    def test_no_receipt_space(self):
        session = Session()
        disk = Store(receipts["INITIAL"])
        previous = disk.current
        session.copy(b"replacement", disk, authorized=True, space=False)
        attempt = session.pending
        self.assertEqual(attempt.inspect("disk", disk, True), "ABORTED")
        self.assertIs(disk.current, previous)
        self.assertEqual(attempt.inspect("disk", Store(previous), True), "UNKNOWN")
        self.assertIsNone(disk.pending)


class ServiceTests(unittest.TestCase):
    def test_first_write(self):
        outer, inner, wire, trace = console_write()
        self.assertEqual(trace, ["S waits", "C waits", "D runs", "C resumes", "S resumes"])
        self.assertEqual(wire, b"BOOT\r\n")
        for call in outer, inner:
            self.assertEqual(call.status, (0, 8, 0))
            self.assertEqual(call.record, bytes.fromhex("01000000 06000000 08000000 00000000")
                             + wire + bytes(314))
            self.assertEqual(call.output, bytes.fromhex("00000000 06000000"))

    def test_visibility_before_rights_before_arguments(self):
        def forbidden(_):
            self.fail("refusal reached driver")

        bad = receive(LINE)[:8] + bytes(328)
        for view, allowed, expected in [(2, False, 2), (1, False, 3), (1, True, 4)]:
            answer = dispatch(bad, forbidden, version=view, allowed=allowed)
            self.assertEqual(result(answer, 6), (expected, 0))
        for data in (pack("<II", 0, 5), pack("<II", 1, 7), pack("<II", 3, 1), b""):
            with self.assertRaises(Refused):
                result(data, 6)

    def test_loss_at_each_hop(self):
        for cut, emitted in (("queued", b""), ("driver", b"BO")):
            outer, inner, wire, _ = console_write(cut)
            self.assertEqual(wire, emitted)
            self.assertEqual(inner.status, (7 if cut == "queued" else 8, 0, 0))
            self.assertEqual(inner.output, POISON)
            self.assertEqual(outer.status, (0, 8, 0))
            self.assertEqual(result(outer.output, 6), (SHORT if cut == "queued" else UNCERTAIN, 0))
        outer, inner, wire, trace = console_write("deadline")
        self.assertEqual(trace[-3:], ["S control", "S resumes", "C resumes"])
        self.assertEqual((wire, inner.status), (LINE, (0, 8, 0)))
        self.assertEqual((outer.status, outer.output, outer.token), ((8, 0, 0), POISON, None))
        lost, inner, wire, _ = console_write("console")
        self.assertEqual((wire, inner.status), (LINE, (0, 8, 0)))
        self.assertEqual((lost.status, lost.output), ((8, 0, 0), POISON))
        self.assertIsNone(lost.token)
        self.assertEqual(console_write("after")[0].status, (0, 8, 0))

    def test_replacement_and_tokens(self):
        old, new = Receiver(), Receiver()
        worker, = new.workers
        with self.assertRaisesRegex(Refused, "3 stale"):
            Call(new, old, LINE)
        call = Call(new, new, LINE)
        self.assertEqual(call.deliver(worker)[1], FIRST)
        answer = pack("<II", 0, 6)
        self.assertEqual(call.reply(old.workers[0], FIRST, answer), 3)
        self.assertEqual(call.reply(worker, FIRST, answer + b"x"), 5)
        self.assertIsNone(call.status)
        self.assertEqual(call.output, POISON)
        self.assertEqual(call.reply(worker, FIRST, answer), 0)
        self.assertEqual(call.reply(worker, FIRST, bytes(8)), 3)
        self.assertEqual(call.output, answer)

    def test_worker_occupied_through_final_attempt(self):
        p = Receiver(workers=2)
        w, other = p.workers
        a, b, c = (Call(p, p, LINE) for _ in range(3))
        _, first = a.deliver(w)
        with self.assertRaisesRegex(Refused, "busy"):
            b.deliver(w)
        _, second = c.deliver(other)
        self.assertEqual((first, second), (FIRST, FIRST + 1))
        a.cancel()
        self.assertEqual(a.reply(other, first, b"late"), 3)
        self.assertEqual(a.reply(w, second, b"late"), 3)
        with self.assertRaisesRegex(Refused, "busy"):
            b.deliver(w)
        self.assertEqual(a.reply(w, first, b"late"), 3)
        self.assertEqual((a.status, a.output, a.token), ((8, 0, 0), POISON, None))
        _, third = b.deliver(w)
        self.assertEqual(third, FIRST + 2)
        self.assertEqual(b.reply(w, first, b"old"), 3)
        self.assertEqual(a.reply(w, first, b"old"), 3)
        self.assertEqual((b.status, b.output), (None, POISON))
        self.assertEqual(b.reply(w, third, b"new"), 0)
        self.assertEqual(c.reply(other, second, b"other"), 0)

    def test_last_two_tokens_and_replay(self):
        last = (1 << 64) - 1
        p = Receiver(last=last - 2)
        w, = p.workers
        queued, a = Call(p, p, LINE), Call(p, p, LINE)
        with self.assertRaisesRegex(Refused, "5"):
            Call(p, p, LINE)
        queued.cancel()
        b = Call(p, p, LINE)
        self.assertEqual(a.deliver(w)[1], last - 1)
        a.cancel()
        self.assertEqual(a.reply(w, last - 1, b"late"), 3)
        self.assertEqual(b.deliver(w)[1], last)
        self.assertEqual(b.reply(w, last - 1, b"old"), 3)
        self.assertEqual(b.reply(w, last, bytes(9)), 5)
        self.assertEqual((b.status, b.output), (None, POISON))
        self.assertEqual(b.reply(w, last, b"new"), 0)
        with self.assertRaisesRegex(Refused, "5"):
            Call(p, p, LINE)

    def test_console_dies_with_both_calls_outstanding(self):
        outer, inner, wire, trace = console_write("console-live")
        self.assertEqual(trace, ["S waits", "C waits", "D runs", "C dies", "S resumes",
                                 "D reply 3"])
        self.assertEqual(wire, b"BO")
        for call in outer, inner:
            self.assertEqual((call.status, call.output, call.token), ((8, 0, 0), POISON, None))

    def test_inventory_and_admission(self):
        self.assertEqual(console_cost(), (16, 35, 7))
        boot = Boot()
        with self.assertRaisesRegex(Refused, "console budget"):
            boot.run(frames=57)
        self.assertFalse(boot.running)
        partial = Boot()
        partial.start("supervisor")
        with self.assertRaisesRegex(Refused, "cancelled"):
            partial.start("driver", "supervisor", cancelled=True)
        self.assertEqual(set(partial.running), {"supervisor"})
        partial.start("driver", "supervisor")
        self.assertEqual(partial.events, ["supervisor", "driver"])
        boot.run(frames=58)
        self.assertEqual(set(boot.running), {"supervisor", "driver", "console", "storage",
                                             "volume", "SYSTEM", "CONFIG", "objects", "jobs",
                                             "launcher", "DOS", "commands"})
        self.assertTrue(boot.confirmed and boot.accepted and boot.operator)
        self.assertLess(boot.events.index("verified snapshot"), boot.events.index("objects"))
        self.assertLess(boot.events.index("confirm"), boot.events.index("state"))
        self.assertLess(boot.events.index("accept"), boot.events.index("ready"))
        with self.assertRaisesRegex(Refused, "paging"):
            boot.paging(True, True)
        with self.assertRaisesRegex(Refused, "paging"):
            boot.paging(False, False)
        self.assertNotIn("pager", boot.running)
        boot.paging(True, False)
        self.assertEqual(len(boot.running), 13)

    def test_missing_or_stale_prerequisites(self):
        video = Boot()
        video.run(serial=False, video=True, keyboard=True)
        for missing in video.running.keys() | {"state", "probe", "health"}:
            boot = Boot({missing})
            with self.assertRaisesRegex(Refused, missing):
                boot.run()
            self.assertFalse(boot.operator or boot.accepted)
        for settings in (dict(serial=False, video=True), dict(disk_ok=False),
                         dict(writable=False), dict(machine_ok=False)):
            boot = Boot()
            with self.assertRaises(Refused):
                boot.run(**settings)
            self.assertEqual(boot.confirmed, "machine_ok" in settings)
            self.assertFalse(boot.operator or boot.accepted)

    def test_visible_prompt_cannot_confirm(self):
        for change in (None, dict(boot=object()), dict(attempt=2), dict(image="other"),
                       dict(grants=("admin",)), dict(exit=1 << 40), dict(exit=None)):
            boot = Boot()
            child = None if change is None else lambda c: replace(c, **change)
            with self.assertRaisesRegex(Refused, "child evidence"):
                boot.run(child=child)
            self.assertTrue(boot.visible)
            with self.assertRaisesRegex(Refused, "health authority"):
                boot.transition("DOS", "confirm")
            with self.assertRaisesRegex(Refused, "paging"):
                boot.paging(True, False)
            self.assertFalse(boot.operator or boot.confirmed or boot.accepted)

    def test_loss_before_each_decision(self):
        class Fault(Boot):
            def change(self):
                if role == "revoke":
                    self.health_grant = None
                elif role == "reissue":
                    self.health_grant = object()
                elif role == "replace":
                    del self.running["health"]
                    self.start("health")
                elif role == "prompt":
                    self.visible = False
                elif role == "write":
                    self.write_enabled = False
                else:
                    del self.running[role]

            def transition(self, caller, phase):
                if phase == cut:
                    self.change()
                super().transition(caller, phase)
                if phase == "accept" and cut == "handoff":
                    self.change()

        required = ("supervisor", "driver", "console", "storage", "volume", "SYSTEM",
                    "CONFIG", "objects", "jobs", "launcher", "health", "DOS", "commands")
        for cut in ("confirm", "accept", "handoff"):
            roles = required + ("revoke", "reissue", "replace", "prompt", "write")
            if cut != "confirm":
                roles += ("state",)
            for role in roles:
                with self.subTest(cut=cut, role=role):
                    b = Fault()
                    with self.assertRaises(Refused):
                        b.run()
                    self.assertEqual((b.confirmed, b.accepted, b.operator),
                                     (cut != "confirm", cut == "handoff", False))
                    self.assertNotIn("ready", b.events)

    def test_probe_requires_the_original_grant_and_child(self):
        for other in (lambda c: Child(c.boot),
                      lambda c: replace(c, grant=replace(c.grant)),
                      lambda c: replace(c, identity=object()),
                      lambda c: replace(c, identity=object(), grant=replace(c.grant))):
            b = Boot()
            with self.assertRaisesRegex(Refused, "child evidence"):
                b.run(child=other)
            self.assertTrue(b.visible)
            self.assertFalse(b.confirmed or b.operator)
            self.assertEqual(b.events.count("probe"), 1)
        # A status query may copy the record of the same committed launch.
        b = Boot()
        b.run(child=lambda c: replace(c))
        self.assertTrue(b.operator)
        self.assertEqual(b.events.count("probe"), 1)

    def test_activation_and_launcher_loss(self):
        boot = Boot({"pipes"})
        boot.run()
        with self.assertRaisesRegex(Refused, "dependency"):
            boot.start("producer", "launcher", "pipes")
        self.assertNotIn("producer", boot.running)
        with self.assertRaisesRegex(Refused, "pipes"):
            boot.start("pipes", "supervisor")
        del boot.running["launcher"]
        with self.assertRaisesRegex(Refused, "dependency"):
            boot.start("compiler", "launcher")
        self.assertTrue({"jobs", "DOS", "console", "commands"} <= boot.running.keys())

    def test_replacement_reserve(self):
        r = Recovery(128)
        for role, cost in (("console", 48), ("launcher", 80), ("files", 128)):
            r.replace(role, "startup", cost)
            del r.in_use[role]  # verification and safe release
        with self.assertRaisesRegex(Refused, "spent"):
            r.replace("launcher", "startup", 80)
        r.replace("launcher", "running", 80)
        with self.assertRaisesRegex(Refused, "workspace"):
            r.replace("files", "running", 128)
        self.assertNotIn(("files", "running"), r.spent)
        del r.in_use["launcher"]
        r.replace("files", "running", 128)
        del r.in_use["files"]
        with self.assertRaisesRegex(Refused, "spent"):
            r.replace("files", "running", 128)
        with self.assertRaisesRegex(Refused, "boot recovery"):
            r.replace("files", "running", 128, admin=True, safe=False)
        r.replace("files", "running", 128, admin=True)
        with self.assertRaisesRegex(Refused, "boot recovery"):
            r.replace("supervisor", "running", 1)

    def test_recovery_objects(self):
        r = Recovery(128, object_bytes=2)
        first = bytearray(b"A")
        r.publish("files", first, sealed=True)
        first[:] = b"X"
        with self.assertRaisesRegex(Refused, "incomplete"):
            r.publish("files", b"B", sealed=False)
        with self.assertRaisesRegex(Refused, "retained capacity"):
            r.publish("files", b"BC", sealed=True)
        self.assertEqual(r.objects, {"files": b"A"})
        r.publish("files", b"B", sealed=True)
        self.assertEqual(r.objects["files"], b"B")
        self.assertEqual(Recovery(128).objects, {})

    def test_concurrent_recovery_charges(self):
        for capacity, enough in ((204, False), (208, True)):
            r = Recovery(capacity)
            r.replace("launcher", "running", 80)
            if enough:
                with self.assertRaisesRegex(Refused, "serialize"):
                    r.replace("files", "running", 128)
                r.replace("files", "running", 128, overlap=True)
                self.assertEqual(sum(r.in_use.values()), capacity)
            else:
                with self.assertRaisesRegex(Refused, "workspace"):
                    r.replace("files", "running", 128, overlap=True)
                self.assertEqual(r.spent, {("launcher", "running")})


if __name__ == "__main__":
    unittest.main()
