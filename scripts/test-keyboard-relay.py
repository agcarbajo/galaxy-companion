#!/usr/bin/python3
"""Synthetic cover loss, dropped events and kernel/virtual-key reconciliation."""
import os
os.environ.setdefault('GALAXY_COMPANION_DEVICE', 'gts9uwifi')
from pathlib import Path
import runpy
from unittest.mock import Mock, patch

source = Path(__file__).resolve().parents[1] / 'packaging/galaxy-companion/usr/libexec/galaxy-companion-hardware'
module = runpy.run_path(str(source))
Service = module['HardwareService']
s = Service.__new__(Service)
s.keyboard_forwarded = {30, 31}
s.keyboard_dropped = False
s.virtual_keyboard = Mock()
s.keyboard_fd = None
s._close_keyboard_reader()
assert not s.keyboard_forwarded
assert s.virtual_keyboard.emit.call_args_list[0].args == (1, 30, 0)
assert s.virtual_keyboard.emit.call_args_list[1].args == (1, 31, 0)

s.keyboard_fd = 123
s.keyboard_forwarded = {30, 31}
s.virtual_keyboard.reset_mock()
def kernel_keys(_fd, _request, keys, _mutate):
    keys[31 // 8] |= 1 << (31 % 8)
with patch.object(module['fcntl'], 'ioctl', side_effect=kernel_keys):
    s._reconcile_keyboard_keys()
assert s.keyboard_forwarded == {31}, 'Held keys must keep working normally'
assert s.virtual_keyboard.emit.call_args_list[0].args == (1, 30, 0)

pack = module['INPUT_EVENT'].pack
s.keyboard_capture = Mock()
s._mapping_for_code = lambda _code: None
s.keyboard_forwarded = {31}
s.virtual_keyboard.reset_mock()
data = b''.join(pack(0, 0, *event) for event in
    ((0, 3, 0), (1, 32, 1), (0, 0, 0), (1, 33, 1), (0, 0, 0)))
with patch.object(module['os'], 'read', return_value=data):
    s._keyboard_event(None, module['GLib'].IO_IN)
assert s.keyboard_forwarded == {33}
assert (1, 32, 1) not in [call.args for call in s.virtual_keyboard.emit.call_args_list]

# The relay runs on its own thread, so a busy main loop cannot hold back a
# release; special keys still reach the main loop for their actions.
import threading
import time
cover_r, cover_w = os.pipe()
stop_r, stop_w = os.pipe()
s.keyboard_fd = cover_r
s.keyboard_stop = (stop_r, stop_w)
s.keyboard_forwarded = set()
s.keyboard_dropped = False
s.virtual_keyboard.reset_mock()
s._mapping_for_code = lambda code: 'key-x' if code == 40 else None
s.keyboard_suppressed = frozenset({'key-x'})
idle = []
module['GLib'].idle_add = lambda *args: idle.append(args)
relay = threading.Thread(target=s._keyboard_relay, args=(cover_r, stop_r), daemon=True)
s.keyboard_watch = relay
relay.start()
os.write(cover_w, pack(0, 0, 1, 30, 1) + pack(0, 0, 0, 0, 0) + pack(0, 0, 1, 40, 1) + pack(0, 0, 0, 0, 0))
deadline = time.monotonic() + 5
while (30 not in s.keyboard_forwarded or not idle) and time.monotonic() < deadline:
    time.sleep(0.01)
assert s.keyboard_forwarded == {30}, s.keyboard_forwarded
assert (1, 40, 1) not in [call.args for call in s.virtual_keyboard.emit.call_args_list]
assert idle and idle[0][1:] == ('key-x', 40, True), idle
s._close_keyboard_reader()
relay.join(2)
assert not relay.is_alive(), 'The relay thread must stop when the reader closes'
assert s.keyboard_fd is None and not s.keyboard_forwarded
assert (1, 30, 0) in [call.args for call in s.virtual_keyboard.emit.call_args_list]
os.close(cover_w)
print('PASS cover disconnect, stale release, held key, SYN_DROPPED, recovery and threaded relay; no input devices opened')
