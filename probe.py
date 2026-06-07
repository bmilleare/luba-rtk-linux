#!/usr/bin/env python3
"""
SAFE read-only comms probe for the Mammotion LUBA1 RTK base station (Linux).

What it does:
  * lists serial ports (or uses the one you pass),
  * opens it at 230400 baud (exactly like the vendor tool),
  * sends ONLY the "get MCU version" command (0xC5) using the vendor's own
    msgbus.Message framing,
  * reads and prints whatever the station replies.

What it does NOT do:
  * it never sends the flash/transmit command (0xC4),
  * it never writes anything to the station's flash.

So running it cannot brick the device — it only asks "who are you?". Use it to
confirm the cable, the CH341 serial port, and two-way communication BEFORE you
ever run the real flashing GUI (run.py).

Usage:
    python probe.py                 # auto-detect / prompt for a port
    python probe.py /dev/ttyUSB0    # use a specific port
"""
import os
import sys
import time
import asyncio

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

# Same Windows-compat shims as run.py, so importing the vendor msgbus succeeds.
if not hasattr(asyncio, "WindowsSelectorEventLoopPolicy"):
    asyncio.WindowsSelectorEventLoopPolicy = asyncio.DefaultEventLoopPolicy
os.environ.setdefault("APPDATA", os.path.expanduser("~/.local/share"))

import serial
from serial.tools import list_ports
from msgbus import Message, Device  # vendor framing (CRC16-CCITT, A55A sync word)

BAUD = 230400
GET_VERSION_CMD = 197  # 0xC5  (read-only). Flash uses 196/0xC4 — never sent here.


def pick_port(argv):
    if len(argv) > 1:
        return argv[1]
    # The RTK base station enumerates through a CH341 USB-serial bridge, so it is
    # always a /dev/ttyUSB* (or /dev/ttyACM*) device. Built-in /dev/ttyS* ports
    # are never the station — ignore them as candidates.
    ports = list(list_ports.comports())
    usb = [p for p in ports if "ttyUSB" in p.device or "ttyACM" in p.device
           or "ch341" in (p.description or "").lower()]
    if not usb:
        sys.exit("No USB-serial port found. Plug the RTK station into USB, then run "
                 "`dmesg | tail` — you should see `ch341 ... now attached to ttyUSB0`.")
    if len(usb) == 1:
        print(f"Auto-selecting {usb[0].device}  ({usb[0].description})")
        return usb[0].device
    print("Multiple USB-serial ports found:")
    for i, p in enumerate(usb):
        print(f"  [{i}] {p.device}  ({p.description})")
    return usb[int(input("Pick a port number: ").strip())].device


def parse_reply(buf):
    """Best-effort decode of a reply frame: A5 5A sndr rcvr cmd sub len_lo len_hi
    seq_lo seq_hi <data...> crc_lo crc_hi. Returns the data payload bytes or None."""
    i = buf.find(b"\xa5\x5a")
    if i < 0 or len(buf) - i < 11:
        return None
    hdr = buf[i:i + 10]
    data_len = hdr[6] | (hdr[7] << 8)
    data = buf[i + 10:i + 10 + data_len]
    return data


def main():
    port = pick_port(sys.argv)
    frame = Message(Device.USB_HOST, Device.BASE_STATION).set_cmd(GET_VERSION_CMD).set_hex_data([0]).create()
    print(f"\nOpening {port} @ {BAUD} 8N1 (xonxoff=off, rtscts=off) ...")
    with serial.Serial(port, baudrate=BAUD, timeout=0.1, xonxoff=False, rtscts=False) as ser:
        print("TX get-version (cmd 0xC5):", bytes(frame).hex(" "))
        ser.reset_input_buffer()
        ser.write(bytes(frame))
        ser.flush()
        deadline = time.time() + 2.0
        resp = bytearray()
        while time.time() < deadline:
            chunk = ser.read(256)
            if chunk:
                resp += chunk
                deadline = time.time() + 0.3  # keep reading while data flows
    if not resp:
        print("\nNo response within 2s.")
        print("Comms NOT confirmed. Check: cable seated, correct port, station powered,")
        print("and that your user is in the 'dialout' group (see README).")
        sys.exit(2)
    print("\nRX:", bytes(resp).hex(" "))
    data = parse_reply(resp)
    if data is not None:
        ascii_ver = "".join(chr(b) if 32 <= b < 127 else "." for b in data)
        print(f"Parsed payload ({len(data)} bytes): {bytes(data).hex(' ')}")
        print(f"As text (likely version): {ascii_ver!r}")
        print("\n✅ Two-way communication confirmed. The station is talking.")
    else:
        print("\nGot bytes back but couldn't frame them. Comms exist; parser is best-effort.")


if __name__ == "__main__":
    main()
