import json
import tempfile
import unittest
from pathlib import Path

from gogogo.controller import CommandController
from gogogo.tracing import TraceRecorder, backend_events


class TracingTests(unittest.TestCase):
    def test_backend_view_excludes_local_actions_and_parse_errors(self):
        controller = CommandController()
        controller.execute('new go 8')
        before = backend_events(controller.trace.events)
        self.assertTrue(any(e.layer == 'RESULT' for e in before))
        self.assertTrue(any(e.layer == 'STATE' for e in before))
        self.assertFalse(any(e.layer in ('CLIENT', 'CALL') for e in before))
        for command in ('help', 'hints off', 'show', 'play invalid 1', 'play 1', 'load "broken'):
            controller.execute(command)
            self.assertEqual(backend_events(controller.trace.events), before)
        controller.notice('已取消新对局，当前棋局保持不变。')
        self.assertEqual(backend_events(controller.trace.events), before)

    def test_backend_error_filter_and_export_keep_actual_rejection_and_state(self):
        controller = CommandController()
        for command in ('new go 8', 'play 1 1', 'play 1 1'):
            controller.execute(command)
        before = controller.snapshot
        failed_request = controller.trace.events[-1].request
        controller.execute('help')
        controller.execute('play 2 2')
        failed = backend_events(controller.trace.events, errors_only=True)
        self.assertTrue(failed)
        self.assertEqual({e.request for e in failed}, {failed_request})
        self.assertTrue(any(e.layer == 'RESULT' and e.level == 'error' for e in failed))
        self.assertEqual(failed[-1].layer, 'STATE')
        exported = controller.trace.text(failed)
        self.assertIn('该位置已有棋子', exported)
        self.assertIn('状态未改变', exported)
        self.assertNotIn('CLIENT', exported)
        self.assertNotIn('CALL', exported)
        self.assertNotIn('操作说明', exported)
        self.assertEqual(before.move_count, 1)

    def test_backend_view_retains_results_when_request_start_is_evicted(self):
        controller = CommandController(trace=TraceRecorder(2))
        controller.execute('new go 8')
        events = backend_events(controller.trace.events)
        self.assertEqual([e.layer for e in events], ['RESULT', 'STATE'])
        before = controller.snapshot
        controller.trace.clear()
        self.assertEqual(backend_events(controller.trace.events), ())
        self.assertEqual(controller.snapshot, before)

    def test_capture_and_rejection_trace_actual_steps_without_mutation(self):
        controller = CommandController()
        for command in ('new go 8', 'play 1 2', 'play 1 1', 'play 8 8', 'play 7 7', 'play 2 1'):
            controller.execute(command)
        request = controller.trace.events[-1].request
        events = [e for e in controller.trace.events if e.request == request]
        text = '\n'.join(e.message for e in events)
        self.assertIn('统一移除无气敌子：1 子', text)
        self.assertIn('检查全局同形', text)
        self.assertEqual(events[-1].layer, 'STATE')
        self.assertLess(len(events), 30)  # 合法落点枚举不会刷出规则探测日志。
        before = controller.snapshot
        controller.execute('play 1 1')
        self.assertEqual(before, controller.snapshot)
        self.assertEqual(controller.trace.events[-2].level, 'error')
        self.assertIn('禁止自杀', controller.trace.events[-2].message)
        self.assertIn('状态未改变', controller.trace.events[-1].message)

    def test_parse_error_and_local_cancel_do_not_claim_backend_call(self):
        controller = CommandController()
        for command in ('not-a-command', 'play invalid 1', 'new go invalid', 'play 1', 'load "broken'):
            controller.execute(command)
            self.assertTrue(controller.feedback.startswith('错误：'))
            self.assertFalse(any(e.layer in ('CALL', 'BACKEND') for e in controller.trace.events))
        controller.trace.clear()
        controller.notice('认负已取消。')
        self.assertTrue(all(e.layer == 'CLIENT' for e in controller.trace.events))
        self.assertEqual(controller.feedback, '认负已取消。')

    def test_load_is_validated_in_isolation_and_failed_load_retains_state(self):
        controller = CommandController()
        controller.execute('new go 8')
        controller.execute('play 2 3')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'game.json'
            controller.execute(f'save "{path}"')
            controller.trace.clear()
            controller.execute(f'load "{path}"')
            text = controller.trace.text()
            self.assertIn('独立会话重放 1 个动作', text)
            self.assertIn('整体替换当前会话', text)
            self.assertFalse(any(e.layer == 'RULES' for e in controller.trace.events))
            data = json.loads(path.read_text())
            data['events'][0]['row'] = 'invalid'
            path.write_text(json.dumps(data))
            before = controller.snapshot
            self.assertIn('错误', controller.execute(f'load "{path}"'))
            self.assertEqual(controller.snapshot, before)

    def test_recorders_are_isolated_bounded_and_clear_preserves_identifiers(self):
        first, second = CommandController(trace=TraceRecorder(5)), CommandController()
        first.execute('new gomoku 8')
        first.execute('play 1 1')
        self.assertEqual(len(first.trace.events), 5)
        self.assertEqual(second.trace.events, ())
        previous_id = first.trace.events[-1].request
        previous_seq = first.trace.events[-1].sequence
        first.trace.clear()
        first.execute('help')
        self.assertGreater(first.trace.events[0].request, previous_id)
        self.assertGreater(first.trace.events[0].sequence, previous_seq)

    def test_invalid_typed_coordinate_still_raises_domain_error(self):
        from gogogo.model import Board, GameError, Stone
        from gogogo.rules import GoRules
        with self.assertRaises(GameError):
            GoRules().place(Board.empty(8), Stone.BLACK, 'bad', 0, set(), trace=TraceRecorder())
