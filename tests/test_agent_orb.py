"""Run with: python3 -m unittest discover tests"""
import fcntl
import importlib.machinery
import importlib.util
import json
import math
import os
import pty
import random
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
import unittest
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent.parent / "agent-orb"
sys.dont_write_bytecode = True
_loader = importlib.machinery.SourceFileLoader("agent_orb", str(PROGRAM))
orb = importlib.util.module_from_spec(importlib.util.spec_from_loader("agent_orb", _loader))
sys.modules["agent_orb"] = orb
_loader.exec_module(orb)

PENDIN = 0x20000000 if sys.platform == "darwin" else 0
NOON = orb.day_start(time.time()) - 12 * 3600       # yesterday, so that files written now are newer


def stamp(at):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(at)) + ".250Z"


class Film(unittest.TestCase):
    def test_bare_silicon_is_nearly_grey(self):
        self.assertLess(math.hypot(*orb.film_tint(0)), .05)

    def test_colours_come_in_the_order_of_the_wafer_chart(self):
        # first order: brown, then blue near a quarter wave, then yellow
        brown, blue, yellow = orb.film_tint(45), orb.film_tint(85), orb.film_tint(155)
        self.assertGreater(brown[1], .05)
        self.assertLess(blue[1], -.05)
        self.assertGreater(yellow[1], .05)

    def test_every_depth_gives_a_full_table(self):
        for depth, form in ((1 << 24, r"\x1b\[38;2;\d+;\d+;\d+m"), (256, r"\x1b\[38;5;\d+m"), (0, "")):
            table = orb.film_palette(depth=depth)
            self.assertEqual(len(table), orb.FILM_MAX // orb.FILM_STEP)
            self.assertTrue(all(re.fullmatch(form, ink) for row in table for ink in row))


class Waves(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wave = orb.Wave()

    def peak_angle(self, age):
        height = self.wave.at(age)[0]
        k = max(range(len(height)), key=lambda i: abs(height[i]))
        return math.acos(max(-1, min(1, k / self.wave.half - 1)))

    def test_a_drop_adds_no_film(self):
        for age in (0, .5, 1.7, 3):
            height = self.wave.at(age)[0]
            self.assertAlmostEqual(sum(height) / len(height), 0, delta=.002)

    def test_the_ring_closes_up_at_the_opposite_point(self):
        self.assertAlmostEqual(self.peak_angle(math.pi / self.wave.SPEED), math.pi, delta=.08)

    def test_the_ring_travels_at_the_speed_of_the_wave(self):
        for age in (.5, 1.0):
            self.assertAlmostEqual(self.peak_angle(age), age * self.wave.SPEED, delta=.12)

    def test_slope_is_the_derivative_of_height(self):
        height, slope = self.wave.at(.6)
        for k in range(100, 540, 40):
            self.assertAlmostEqual((height[k + 1] - height[k - 1]) * self.wave.half / 2, slope[k], delta=.02 + abs(slope[k]) * .05)


class Sphere(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.view = orb.View()
        cls.view.fit(100, 46, 2.0)

    def test_a_click_finds_the_spot_it_hit(self):
        for spin in (0, 1.3, 40):
            for x, y in ((50, 20), (30, 12), (66, 30)):
                site = self.view.hit(x, y, spin)
                self.assertEqual(self.view.orb.project(orb.to_view(site, spin)), (x, y))
        self.assertIsNone(self.view.hit(0, 0, 0))

    def test_it_draws_at_any_size(self):
        world = orb.World()
        world.feed(orb.Event(NOON, "prompt", "a", "/x"), 0.0)
        for cols, rows in ((1, 1), (2, 3), (20, 8), (30, 14), (81, 24), (300, 90)):
            view = orb.View()
            view.fit(cols, rows, 2.0)
            canvas = view.draw(world, NOON, .5, 1.0)
            self.assertEqual(len(canvas.chars), cols * rows)

    def test_a_drop_changes_the_picture_only_while_it_lives(self):
        o, palette = self.view.orb, self.view.palette
        still = o.draw(palette, 200, 0, 0, [], 0)
        drop = orb.Drop((.2, 0), 0.0, 1.0)
        self.assertNotEqual(o.draw(palette, 200, 0, 0, [drop], .5), still)
        self.assertEqual(o.draw(palette, 200, 0, 0, [drop], orb.Wave.LIFE + 1), still)

    def test_it_turns_to_face_whoever_is_waiting(self):
        for lon in (-3, 0, 2, 9):
            spin = orb.Spin()
            for _ in range(200):
                spin.step(.04, 0, (.3, lon))
            self.assertGreater(orb.to_view((0, lon), spin.angle)[2], .9)


class Logs(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.home = Path(self.dir.name)
        self.old = {k: os.environ.get(k) for k in ("CLAUDE_CONFIG_DIR", "CODEX_HOME")}
        os.environ["CLAUDE_CONFIG_DIR"], os.environ["CODEX_HOME"] = str(self.home / "claude"), str(self.home / "codex")
        self.addCleanup(lambda: [os.environ.pop(k) if v is None else os.environ.__setitem__(k, v) for k, v in self.old.items()])
        self.watcher = orb.Watcher(NOON - 3600)

    def claude(self, name, *records, mode="a"):
        path = self.home / "claude/projects/-work-thing" / (name + ".jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, mode) as f:
            f.writelines(r if isinstance(r, str) else json.dumps(r) + "\n" for r in records)
        return path

    @staticmethod
    def said(at, ident, tokens, *blocks, stop="tool_use"):
        return {"type": "assistant", "timestamp": stamp(at), "cwd": "/work/thing",
                "message": {"id": ident, "stop_reason": stop, "usage": {"output_tokens": tokens}, "content": list(blocks)}}

    def read(self):
        self.watcher.discover()
        return self.watcher.poll()

    def test_a_message_logged_in_several_lines_counts_once(self):
        call = {"type": "tool_use", "id": "t1", "name": "Bash"}
        self.claude("s", self.said(NOON, "m1", 70, {"type": "text", "text": "hm"}), self.said(NOON, "m1", 90, call))
        self.claude("resumed", self.said(NOON, "m1", 90, call))
        world = orb.World()
        for e in self.read():
            world.feed(e, None)
        self.assertEqual((world.tokens, world.messages), (90, 1))

    def test_a_turn_from_prompt_to_waiting(self):
        self.claude("s", {"type": "user", "timestamp": stamp(NOON), "cwd": "/work/thing", "message": {"content": "go"}},
                    self.said(NOON + 1, "m1", 9, {"type": "tool_use", "id": "t1", "name": "Edit"}),
                    {"type": "user", "timestamp": stamp(NOON + 2), "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True}]}},
                    self.said(NOON + 3, "m2", 9, {"type": "text", "text": "done"}, stop="end_turn"))
        events = [e for e in self.read() if e.kind != "tokens"]
        self.assertEqual([e.kind for e in events], ["prompt", "call", "done", "end"])
        self.assertEqual((events[1].tool, events[2].ref, events[2].ok), ("Edit", "t1", False))
        self.assertAlmostEqual(events[0].at, NOON + .25, places=3)

    def test_a_copied_transcript_adds_no_calls(self):
        for name in ("s", "copy"):
            self.claude(name, self.said(NOON, "m1", 9, {"type": "tool_use", "id": "t1", "name": "Edit"}))
        self.assertEqual([e.kind for e in self.read()].count("call"), 1)

    def test_local_commands_are_not_prompts(self):
        for text in ("<command-name>/model</command-name>", "<local-command-stdout>ok</local-command-stdout>", "<bash-input>ls</bash-input>"):
            self.claude("s", {"type": "user", "timestamp": stamp(NOON), "message": {"content": text}})
        self.assertEqual(self.read(), [])

    def test_a_cut_off_answer_ends_the_turn_too(self):
        self.claude("s", self.said(NOON, "m1", 0, stop="max_tokens"), self.said(NOON, "m2", 0, stop=None), self.said(NOON, "m3", 0, stop="pause_turn"))
        self.assertEqual([e.kind for e in self.read()], ["end", "say", "say"])

    def test_one_absurd_line_does_not_stop_the_rest(self):
        self.claude("s", "[" * 200_000 + "\n", self.said(NOON, "m1", 0, stop="end_turn"))
        self.assertEqual([e.kind for e in self.read()], ["end"])

    def test_it_does_not_say_that_nobody_works_before_it_has_looked(self):
        live, view, until = orb.Live(), orb.View(), time.time() + 5
        self.addCleanup(live.close)
        view.fit(100, 40, 2.0)
        self.assertTrue(live.reading)
        shown = view.draw(orb.World(), NOON, 0, 0, reading=True).text()
        self.assertIn("Reading today's logs", shown)
        self.assertNotIn("No agents", shown)
        while live.reading and time.time() < until:
            self.assertEqual(live.pull(0), [])
            time.sleep(.01)
        self.assertFalse(live.reading)          # there are no logs at all here
        self.assertIn("No agents at work", view.draw(orb.World(), NOON, 0, 0).text())

    def test_leaving_live_mode_stops_its_thread(self):
        before = threading.active_count()
        live = orb.Live()
        self.assertEqual(threading.active_count(), before + 1)
        live.close()
        until = time.time() + 5
        while threading.active_count() > before and time.time() < until:
            time.sleep(.01)
        self.assertEqual(threading.active_count(), before)

    def test_an_interrupted_agent_waits(self):
        self.claude("s", {"type": "user", "timestamp": stamp(NOON), "message": {"content": [{"type": "text", "text": "[Request interrupted by user]"}]}})
        self.assertEqual([e.kind for e in self.read()], ["end"])

    def test_a_subagent_knows_its_parent(self):
        self.claude("boss/subagents/agent-1", self.said(NOON, "m1", 5, {"type": "tool_use", "id": "t", "name": "Read"}))
        self.assertEqual({(e.agent, e.parent) for e in self.read()}, {("agent-1", "boss")})

    def test_half_a_line_is_left_for_later(self):
        whole = json.dumps(self.said(NOON, "m1", 5, stop="end_turn")) + "\n"
        self.claude("s", whole[:40])
        self.assertEqual(self.read(), [])
        self.claude("s", whole[40:])
        self.assertEqual([e.kind for e in self.read()], ["tokens", "end"])
        self.assertEqual(self.read(), [])

    def test_a_replay_fits_a_day_in_a_minute(self):
        day = orb.day_start(NOON)
        self.claude("s", self.said(NOON, "m1", 5, stop="end_turn"), self.said(NOON + 3600, "m2", 5, stop="end_turn"),
                    self.said(day + 86400 + 60, "m3", 5, stop="end_turn"))
        replay, seen = orb.Replay(day), []
        for clock in range(100, 200):
            seen += [(clock - 100, e.ref) for e, _ in replay.pull(clock) if e.kind == "tokens"]
            if replay.over(clock):
                break
        self.assertEqual(seen, [(0, "m1"), (60, "m2")])
        self.assertEqual((clock, replay.label), (164, "13:00"))

    def test_a_replay_cuts_silences_short(self):
        self.claude("s", *(self.said(NOON + at, "m%d" % at, 5) for at in (0, 60, 7260, 7320)))
        replay = orb.Replay(orb.day_start(NOON))
        self.assertEqual(sorted(set(replay.mark)), [0, 60, 150, 210])
        replay.pull(0)
        replay.pull(30)
        self.assertAlmostEqual(replay.now(30), NOON + .25 + 105, places=3)
        replay.pull(60)
        self.assertAlmostEqual(replay.now(60), NOON + .25 + 7320, places=3)

    def test_an_empty_replay_is_over_at_once(self):
        replay = orb.Replay(orb.day_start(NOON))
        self.assertEqual(replay.pull(5), [])
        self.assertTrue(replay.over(5))

    def test_a_shortened_file_is_read_again(self):
        self.claude("s", self.said(NOON, "m1", 5, stop="end_turn"), self.said(NOON, "m2", 5, stop="end_turn"))
        self.assertEqual(len(self.read()), 4)
        self.claude("s", self.said(NOON, "m3", 5, stop="end_turn"), mode="w")
        self.assertEqual(len(self.read()), 2)

    def test_what_it_does_not_understand_is_skipped(self):
        self.claude("s", "not json\n", "[1, 2]\n", "null\n", {"type": "assistant"}, {"type": "assistant", "message": {}},
                    {"type": "assistant", "timestamp": "yesterday", "message": {}}, {"type": "user", "timestamp": stamp(NOON), "message": 7},
                    self.said(NOON, "m1", 5, None, "text", {"type": "new"}, stop="end_turn"))
        self.assertEqual([e.kind for e in self.read()], ["tokens", "end"])

    def test_yesterday_is_left_out(self):
        self.claude("s", self.said(NOON - 7200, "m1", 500), self.said(NOON, "m2", 5))
        self.assertEqual(sum(e.tokens for e in self.read()), 5)

    def test_codex(self):
        # shapes from codex-rs/history/src/rollout_payload.rs and protocol.rs
        path = self.home / "codex/sessions/2026/12/26/rollout-2026-12-26T12-00-00-abc.jsonl"
        path.parent.mkdir(parents=True)

        def line(kind, at=NOON, **payload):
            return json.dumps({"timestamp": stamp(at), "type": kind, "payload": payload}) + "\n"

        def count(n):
            return line("event_msg", type="token_count", info={"total_token_usage": {"output_tokens": n}})
        path.write_text(line("session_meta", id="abc", cwd="/work/codex") + line("event_msg", type="user_message", message="go")
                        + line("response_item", type="function_call", name="exec_command", call_id="c1", arguments="{}") + count(40)
                        + line("response_item", type="function_call_output", call_id="c1", output="ok") + count(40) + count(100)
                        + line("event_msg", type="token_count", info=None) + line("event_msg", type="task_complete"))
        events = self.read()
        self.assertEqual([e.kind for e in events], ["prompt", "call", "tokens", "done", "tokens", "end"])
        self.assertEqual([e.tokens for e in events if e.kind == "tokens"], [40, 60])
        self.assertEqual({e.cwd for e in events}, {"/work/codex"})


class Agents(unittest.TestCase):
    def setUp(self):
        self.world = orb.World()

    def feed(self, kind, agent="a", at=NOON, clock=None, **more):
        self.world.feed(orb.Event(at, kind, agent, "/work/" + agent, **more), clock)

    def state(self, at, agent="a"):
        return self.world.agents[agent].state(at)

    def test_states(self):
        self.feed("prompt")
        self.assertEqual(self.state(NOON + 5), "thinking")
        self.feed("call", tool="Bash", ref="1")
        self.assertEqual(self.state(NOON + 900), "running")
        self.feed("done", ref="1")
        self.feed("end")
        self.assertEqual(self.state(NOON + 5), "waiting")
        self.assertEqual(self.state(NOON + orb.WAIT + 1), "gone")

    def test_a_question_waits_for_you(self):
        self.feed("call", tool="AskUserQuestion", ref="1")
        self.assertEqual(self.state(NOON + 3600), "waiting")
        self.assertEqual(self.state(NOON + orb.ASKED), "gone")

    def test_a_call_that_cannot_be_matched_is_not_left_open(self):
        self.feed("prompt")
        self.feed("call", tool="web_search")
        self.assertEqual((self.state(NOON + 1), self.world.calls), ("thinking", 1))

    def test_a_parent_stays_while_its_subagents_work(self):
        self.feed("prompt")
        self.feed("end")
        later = NOON + orb.WAIT + 5
        self.feed("call", "sub", at=later, tool="Read", ref="1", parent="a")
        self.world.step(later, 0)
        self.assertEqual({a.ident: a.number for a in self.world.leads()}, {"a": 1})
        self.feed("end", "sub", at=later, parent="a")
        self.world.step(later, 0)
        self.assertEqual(self.world.agents, {})

    def test_a_finished_subagent_leaves_quietly(self):
        self.feed("prompt")
        self.feed("call", "sub", tool="Read", ref="1", parent="a")
        self.feed("end", "sub", parent="a")
        self.world.step(NOON + 1, 0)
        self.assertEqual(list(self.world.agents), ["a"])

    def test_numbers_are_reused_and_stay_put(self):
        for name in "abc":
            self.feed("prompt", name)
        self.world.step(NOON, 0)
        self.feed("end", "b")
        self.world.step(NOON + orb.WAIT + 1, 0)
        self.feed("prompt", "d", at=NOON + orb.WAIT + 2)
        self.world.step(NOON + orb.WAIT + 2, 0)
        self.assertEqual({a.ident: a.number for a in self.world.agents.values()}, {"a": 1, "c": 3, "d": 2})

    def test_history_counts_but_makes_no_waves(self):
        self.feed("call", tool="Bash", ref="1")
        self.assertEqual((self.world.calls, self.world.drops), (1, []))
        self.feed("call", tool="Bash", ref="2", clock=1.0)
        self.feed("done", ref="2", clock=1.0, ok=False)
        self.assertEqual([d.weight > 0 for d in self.world.drops], [True, False])

    def test_drops_are_limited(self):
        for k in range(100):
            self.world.drop((0, k), k * .01, 1.0)
        self.assertEqual(len(self.world.drops), orb.MAX_DROPS)
        self.assertEqual(self.world.drops[-1].site, (0, 99))

    def test_tokens_etch_the_film_and_wafers_run_out(self):
        self.feed("tokens", tokens=100_000, ref="m")
        self.assertEqual((self.world.film, self.world.wafer), (200, 1))
        self.feed("tokens", tokens=250_000, ref="n")
        self.assertEqual((self.world.film, self.world.wafer), (250, 2))

    def test_midnight_brings_a_fresh_wafer(self):
        self.feed("tokens", tokens=100_000, ref="m")
        self.feed("tokens", at=NOON + 86400, tokens=1000, ref="n")
        self.assertEqual((self.world.film, self.world.messages), (299, 1))

    def test_midnight_comes_without_events_too(self):
        self.feed("tokens", tokens=100_000, ref="m")
        self.world.step(NOON + 11 * 3600, 0)
        self.assertEqual(self.world.film, 200)
        self.world.step(orb.day_start(time.time()) + 1, 0)
        self.assertEqual(self.world.film, 300)


class Keys(unittest.TestCase):
    def setUp(self):
        self.term = orb.Terminal.__new__(orb.Terminal)
        self.term.fd, self.write = os.pipe()
        self.addCleanup(os.close, self.term.fd)
        self.addCleanup(os.close, self.write)
        self.term.pending, self.term.heard, self.term.pasting = b"", 0.0, False

    def keys(self, *chunks):
        """What is read of each chunk; None is a second of silence."""
        out = []
        for chunk in chunks:
            if chunk is None:
                self.term.heard -= 1
            else:
                os.write(self.write, chunk)
            out.append([k for k in self.term.keys(0) if not k.startswith("\x1b") or "<" in k])
        return out

    def test_escape_does_not_repeat_the_next_key(self):
        self.assertEqual(self.keys(b"\x1bp"), [[]])                 # Alt-p is another key
        self.assertEqual(self.keys(b"\x1b", None, b"p"), [[], [], ["p"]])
        self.assertEqual(self.keys(b"\x1b" * 40 + b"[Ad"), [["d"]])

    def test_sequences_may_arrive_in_pieces(self):
        self.assertEqual(self.keys(b"a\x1b[<0;4", b"5;15", b"Mb"), [["a"], [], ["\x1b[<0;45;15M", "b"]])
        self.assertEqual(self.keys(b"\x1b]11;rgb:dddd/dd", b"dd/dddd\x1b", b"\\q"), [[], [], ["q"]])
        self.assertEqual(self.keys(b"\x1b[3~\x1bOPx\x1b[1;5Cy"), [["x", "y"]])

    def test_pasted_text_is_not_typed(self):
        self.assertEqual(self.keys(b"a\x1b[200~quit ", b"d" * 9000, b"\x1b[20", b"1~b"), [["a"], [], [], ["b"]])


class Emulator:
    """Just enough of a terminal to check what Canvas.update sends."""

    def __init__(self, cols, rows):
        self.cols, self.grid, self.x, self.y, self.pen = cols, [[(" ", "")] * cols for _ in range(rows)], 0, 0, ""

    def feed(self, text):
        for esc, args, end, char in re.findall(r"(\x1b\[([\d;?]*)([A-Za-z]))|([^\x1b])", text):
            if end == "H":
                self.y, self.x = (int(v) - 1 for v in args.split(";"))
            elif end == "J":
                self.grid = [[(" ", "")] * self.cols for _ in self.grid]
            elif end == "m":
                self.pen = "" if args == "0" else esc if args.startswith("0") or not self.pen.startswith("\x1b[0") else self.pen + esc
            elif char:
                wide = len(orb.cells(char))
                self.grid[self.y][self.x] = (char, self.pen)
                if wide == 2:
                    self.grid[self.y][self.x + 1] = ("", self.pen)
                self.x += wide


class Drawing(unittest.TestCase):
    def test_updates_reproduce_the_canvas(self):
        rng, inks = random.Random(1), ["", "\x1b[38;2;1;2;3m", "\x1b[38;2;4;5;6m", orb.BOLD, orb.BADGE, orb.DIM]
        screen, shown = Emulator(24, 6), None
        for _ in range(200):
            canvas = orb.Canvas(24, 6)
            if shown:
                canvas.chars, canvas.styles = shown.chars[:], shown.styles[:]
            for _ in range(rng.randint(0, 9)):
                canvas.put(rng.randrange(18), rng.randrange(6), orb.cells(rng.choice(["a", "bcd", "  ", "x y", "."])), rng.choice(inks))
            screen.feed(canvas.update(shown))
            for y in range(6):
                for x in range(24):
                    char, pen = screen.grid[y][x]
                    self.assertEqual(char, canvas.chars[y * 24 + x])
                    if char != " " or "7m" in pen:
                        self.assertEqual(pen.replace(orb.PLAIN, ""), canvas.styles[y * 24 + x])
            shown = canvas

    def test_nothing_is_sent_when_nothing_changed(self):
        a, b = orb.Canvas(9, 2), orb.Canvas(9, 2)
        self.assertEqual(b.update(a), "")

    def test_names_cannot_send_escapes_and_wide_names_keep_the_grid(self):
        self.assertEqual("".join(orb.cells("a\x1b]0;x\x07\nb")), "a]0;xb")
        self.assertEqual(orb.cells("カ\u3099"), ["ガ", ""])
        self.assertEqual(orb.cells("球x"), ["球", "", "x"])
        for width in range(1, 9):
            self.assertLessEqual(len(orb.clip("球体の名前", width)), width)


class Program(unittest.TestCase):
    ENV = dict(os.environ, COLORTERM="truecolor", TERM="xterm-256color", PYTHONDONTWRITEBYTECODE="1")

    def test_one_frame_for_a_pipe(self):
        env = dict(self.ENV, COLUMNS="90", LINES="40")
        out = subprocess.run([sys.executable, str(PROGRAM), "--once", "--demo"], env=env, capture_output=True, text=True, timeout=30, check=True).stdout
        plain = re.sub(r"\x1b\[[\d;]*m", "", out)
        self.assertIn("compiler", plain)
        self.assertLessEqual(max(map(len, plain.split("\n"))), 90)
        self.assertNotIn("\x1b[?", out)

    def test_a_reader_that_leaves_early_is_no_error(self):
        program = subprocess.Popen([sys.executable, str(PROGRAM), "--once", "--demo"], env=self.ENV, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        program.stdout.close()
        self.addCleanup(program.stderr.close)
        self.assertEqual((program.stderr.read(), program.wait(20)), (b"", 0))

    def run_in_pty(self, act):
        nothing = tempfile.TemporaryDirectory()
        self.addCleanup(nothing.cleanup)
        env = dict(self.ENV, CLAUDE_CONFIG_DIR=nothing.name, CODEX_HOME=nothing.name)
        fd, tty = pty.openpty()
        self.addCleanup(os.close, fd)
        self.addCleanup(os.close, tty)
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 90, 0, 0))
        before, during, seen, until = termios.tcgetattr(tty), None, b"", time.time() + 20
        program = subprocess.Popen([sys.executable, str(PROGRAM), "--demo"], env=env, stdin=tty, stdout=tty, start_new_session=True)
        self.addCleanup(program.kill)
        while time.time() < until and orb.Terminal.LEAVE.encode() not in seen:
            if select.select([fd], [], [], .1)[0]:
                data = os.read(fd, 65536)
                seen += data
                if b"\x1b[c" in data:
                    os.write(fd, b"\x1b]11;rgb:ffff/ffff/ffff\x07\x1b[?62c")
            if during is None and b"q quit" in seen:
                during = termios.tcgetattr(tty)
                act(program.pid, fd)
        self.assertEqual(program.wait(5), 0)
        self.assertTrue(seen.endswith(orb.Terminal.LEAVE.encode()), seen[-80:])
        self.assertFalse(during[3] & (termios.ICANON | termios.ECHO))
        after = termios.tcgetattr(tty)
        before[3] |= PENDIN                    # macOS sets this one by itself on the way back
        after[3] |= PENDIN
        self.assertEqual(after, before)

    def test_q_leaves_the_terminal_as_it_was(self):
        self.run_in_pty(lambda pid, fd: os.write(fd, b"\x1b[<0;45;15Mp\x1b[<64;45;15Mrq"))

    def test_so_does_being_terminated(self):
        self.run_in_pty(lambda pid, fd: os.kill(pid, signal.SIGTERM))
        self.run_in_pty(lambda pid, fd: os.kill(pid, signal.SIGQUIT))      # what Ctrl-\\ sends


if __name__ == "__main__":
    unittest.main()
