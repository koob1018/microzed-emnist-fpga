"""Launch the course demo through JTAG and check every score received on UART."""
import argparse
import csv
import os
from pathlib import Path
import re
import subprocess
import time

import serial

root = Path(__file__).resolve().parents[3]
project = root / "project"
parser = argparse.ArgumentParser()
parser.add_argument("mode", choices=["demo", "measure", "verify"], default="demo", nargs="?")
parser.add_argument("--port", default="COM4")
args = parser.parse_args()
out = project / "logs/course-final" / args.mode
out.mkdir(parents=True, exist_ok=True)
amd = Path(os.environ.get("AMD_ROOT", "D:/software/AMD/2025.2"))
tc = amd / "gnu/aarch32/nt/gcc-arm-none-eabi/bin"
elf = project / "build/demo/emnist.elf"
symbols = subprocess.check_output([tc/"arm-none-eabi-nm.exe", elf], text=True)
mode_addr = re.search(r"^(\w+) D demo_mode$", symbols, re.M)[1]
assembly = subprocess.check_output([tc/"arm-none-eabi-objdump.exe", "-d", "--disassemble=entry", elf], text=True)
return_addr = re.search(r"bl\s+\w+ <arm_main>\s*\n\s*([0-9a-f]+):", assembly)[1]
mode = {"demo":1, "measure":2, "verify":3}[args.mode]
cmd = [amd/"Vitis/bin/xsdb.bat", Path(__file__).with_name("course_jtag.tcl"),
       "0x"+mode_addr, str(mode), "0x"+return_addr]
with serial.Serial(args.port, 115200, timeout=.1) as uart, (out/"xsdb.txt").open("w") as log:
    process = subprocess.Popen(cmd, cwd=root, stdout=log, stderr=subprocess.STDOUT)
    data = bytearray()
    while process.poll() is None:
        data.extend(uart.read(max(uart.in_waiting, 1)))
    time.sleep(.2)
    data.extend(uart.read(uart.in_waiting))
session = data.decode(errors="replace")
(out/"session.txt").write_text(session, encoding="utf-8")
debugger_log = (out/"xsdb.txt").read_text(errors="replace")
if process.returncode or "JTAG_RETURN_OK" not in debugger_log:
    raise SystemExit((out/"xsdb.txt").read_text()[-2000:])
with (project/"logs/emnist-diagnosis/tflm-O2.csv").open() as f:
    reference = [list(map(float, row[1:])) for row in csv.reader(f)]
if mode == 3:
    rows = re.findall(r"SCORE,(\d+),(\d+),(\d+),([^\r\n]+)", session)
    keys = {(int(i),int(m),int(j)) for i,m,j,v in rows}
    assert len(rows)==720 and keys=={(i,m,j) for i in range(10) for m in range(2) for j in range(36)}
    assert all(float(v)==reference[int(i)][int(j)] for i,m,j,v in rows)
    assert "PART6_PASS,calls=10,intermediate_values=62720,errors=0" in session
else:
    records = [list(map(int, row.split(","))) for row in re.findall(r"^BATCH,([0-9,]+)", session, re.M)]
    schedule = [(1,0),(0,0)]*6 + [(1,1)] if mode == 2 else [(1,0)]
    if [(row[0], row[1]) for row in records] != schedule:
        raise RuntimeError("Incomplete batch schedule")
    for accelerated, profiled, elapsed, calls, pack, transfer, finish in records:
        if elapsed <= 0 or calls != 10*accelerated:
            raise RuntimeError("Elapsed time or hardware invocation count invalid")
        if profiled and (min(pack,transfer,finish)<=0 or pack+transfer+finish>=elapsed):
            raise RuntimeError("Invalid stage timings")
    lines = re.findall(r"OUTPUT,(\d+),([^\r\n]+)", session)
    batches = 13 if mode == 2 else 1
    assert len(lines)==10*batches and "DEMO_PASS" in session
    for index,(sample,values) in enumerate(lines):
        assert int(sample)==index%10 and list(map(float,values.split(",")))==reference[int(sample)]
    if mode == 1:
        for sample, values in lines:
            scores = list(map(float, values.split(",")))
            prediction = scores.index(max(scores))
            print(f"input_{sample}: {'0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'[prediction]} ({max(scores):.3f})")
print(f"Host verification passed ({args.mode}): {out}")
