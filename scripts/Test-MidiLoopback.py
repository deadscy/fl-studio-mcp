"""Check a real loopMIDI cable WITHOUT claiming to exercise FL Studio.

Pass exact RtMidi names for the output and input of the SAME loopMIDI cable.
Only sends a read-only capability request; requires no FL controller to be selected.
"""
import argparse
import json
import time
import uuid

import mido

from flstudio_mcp.client import backend
from flstudio_mcp.controller import decode_frame, encode_frame


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--send-port", required=True)
    parser.add_argument("--receive-port", required=True)
    args = parser.parse_args()
    midi = backend()
    if args.send_port not in midi.get_output_names():
        parser.error("Exact output port not found")
    if args.receive_port not in midi.get_input_names():
        parser.error("Exact input port not found")
    request = {"kind": "request", "id": uuid.uuid4().hex, "op": "capabilities", "args": {},
               "expires_at": time.time() + 3}
    frame = encode_frame(request)
    with midi.open_input(args.receive_port) as receive, midi.open_output(args.send_port) as send:
        send.send(mido.Message("sysex", data=frame[1:-1]))
        start = time.monotonic()
        while time.monotonic() - start < 3:
            for message in receive.iter_pending():
                if time.monotonic() - start >= 3:
                    break
                if message.type != "sysex":
                    continue
                try:
                    value = decode_frame(message.bytes())
                except ValueError:
                    continue
                if value == request:
                    print(json.dumps({"midi_sysex_loopback": "passed", "bytes": len(frame),
                                      "send_port": args.send_port,
                                      "receive_port": args.receive_port,
                                      "fl_api_verified": False}, indent=2))
                    return 0
            time.sleep(0.01)
    print(json.dumps({"midi_sysex_loopback": "timeout", "fl_api_verified": False}))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
