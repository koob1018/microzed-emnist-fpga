"""USB-UART tools for the factory MicroZed U-Boot. Never writes QSPI."""
import argparse
import binascii
from pathlib import Path
import sys
import time
import re
import serial
from serial.tools import list_ports
from bit_to_pcap import convert

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

def collect(s, seconds=1):
    end = time.monotonic() + seconds
    result = bytearray()
    while time.monotonic() < end:
        result.extend(s.read(max(s.in_waiting, 1)))
    return bytes(result)

def command(s, text, seconds=1):
    s.write(text.encode("ascii") + b"\r")
    result = collect(s, seconds)
    print(result.decode("utf-8", errors="replace"), end="", flush=True)
    return result

def prepare_application(s):
    """Invalidate stale instructions before go; reserve 0x0f000000..0x0f000fff."""
    helper = Path(__file__).resolve().parents[1] / 'build/cache_sync.bin'
    upload(s, helper, 0x0f000000)
    result = command(s, 'go f000000')
    if not re.search(rb'Application terminated, rc = 0x0\s', result) or b'zynq-uboot>' not in result:
        raise RuntimeError('Cache synchronization failed: requires factory MMU-off/D-cache-off state.')


def run_application(s):
    prepare_application(s)
    s.write(b'go 10000000\r')
    end = time.monotonic() + 60
    result = bytearray()
    while time.monotonic() < end:
        chunk = s.read(max(s.in_waiting, 1))
        result.extend(chunk)
        if chunk:
            print(chunk.decode('utf-8', errors='replace'), end='', flush=True)
        if b'Application terminated' in result and b'zynq-uboot>' in result:
            return bytes(result)
    raise TimeoutError('ARM did not return to U-Boot within 60 seconds; inspect output before retry/reset.')

def enter_uboot(s):
    s.reset_input_buffer()
    # An empty line repeats the last U-Boot command, which could program or run.
    output=command(s,'echo USB_UART_PROBE',.5)
    if b'zynq-uboot>' in output: return
    if b'zynq>' not in output:
        raise RuntimeError('No recognized prompt. Press RST/SW2 and retry, or capture the boot log.')
    s.write(b'sync; reboot\r')
    end=time.monotonic()+25
    output=bytearray()
    interrupted=False
    while time.monotonic()<end:
        output.extend(s.read(max(s.in_waiting,1)))
        if not interrupted and b'Hit any key' in output:
            s.write(b' '); interrupted=True
        if b'zynq-uboot>' in output:
            print(output.decode(errors='replace'),flush=True)
            return
    print(output.decode(errors='replace'),flush=True)
    raise RuntimeError('Could not enter U-Boot. Physical reset may be required.')

def expect(s, accepted, timeout=15):
    end = time.monotonic()+timeout
    seen=bytearray()
    while time.monotonic()<end:
        b=s.read(1)
        if b:
            seen.extend(b)
            if b[0] in accepted: return b[0]
    raise TimeoutError(f"Expected {accepted}, received {seen!r}")

def packet(s, number, payload):
    size=128 if len(payload)<=128 else 1024
    payload=payload.ljust(size,b'\x1a')
    raw=bytes([1 if size==128 else 2,number&255,255-(number&255)])+payload
    raw+=binascii.crc_hqx(payload,0).to_bytes(2,'big')
    for attempt in range(10):
        s.write(raw); s.flush()
        reply=expect(s,{6,21,24},10)
        if reply==6: return
        if reply==24: raise RuntimeError('Receiver cancelled')
    raise RuntimeError('Repeated YMODEM NAK')

def upload(s,path,address):
    path=Path(path); data=path.read_bytes()
    if not data or address < 0x100000 or address+len(data) > 0x1f000000:
        raise ValueError('Use nonempty data in initialized DDR [0x00100000,0x1f000000); reserve the top 16 MiB for U-Boot.')
    if address < 0x0f001000 and address+len(data) > 0x0f000000:
        helper = Path(__file__).resolve().parents[1] / 'build/cache_sync.bin'
        if address != 0x0f000000 or path.resolve() != helper.resolve():
            raise ValueError('0x0f000000..0x0f000fff is reserved for the immutable cache synchronization helper.')
    s.reset_input_buffer()
    s.write(f'loady {address:x}\r'.encode())
    expect(s,{67})
    header=path.name.encode('ascii')+b'\0'+str(len(data)).encode()+b'\0'
    if len(header)>128: raise ValueError('Filename too long')
    packet(s,0,header.ljust(128,b'\0'))
    expect(s,{67})
    for idx,offset in enumerate(range(0,len(data),1024),1):
        packet(s,idx,data[offset:offset+1024])
        if idx%128==0: print(f'Transferred {min(offset+1024,len(data))}/{len(data)}',flush=True)
    s.write(b'\x04')
    reply=expect(s,{6,21})
    if reply==21:
        s.write(b'\x04'); expect(s,{6})
    expect(s,{67})
    packet(s,0,b'\0'*128)
    output=collect(s,1)
    print(output.decode(errors='replace'))
    crc=binascii.crc32(data)&0xffffffff
    check=command(s,f'crc32 {address:x} {len(data):x}')
    if f'{crc:08x}'.encode() not in check.lower():
        raise RuntimeError(f'CRC mismatch; expected {crc:08x}')
    print(f'UPLOAD VERIFIED: {len(data)} bytes; CRC32={crc:08x}',flush=True)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--port', help='Serial port; otherwise detect one CP210x automatically')
    sub=ap.add_subparsers(dest='action',required=True)
    c=sub.add_parser('cmd'); c.add_argument('commands',nargs='+'); c.add_argument('--seconds',type=float,default=1)
    u=sub.add_parser('upload'); u.add_argument('file'); u.add_argument('--address',type=lambda x:int(x,0),default=0x10000000)
    sub.add_parser('uboot')
    sub.add_parser('demo')
    args=ap.parse_args()
    if args.port is None:
        ports = [p.device for p in list_ports.comports() if p.vid == 0x10c4 and p.pid == 0xea60]
        if len(ports) != 1:
            raise RuntimeError('Expected exactly one CP210x device. Install its driver/connect the board, or specify --port COMx. Found: '+str(ports))
        args.port = ports[0]
    print(f'Using {args.port}, 115200 baud. Close other serial terminals.', flush=True)
    with serial.Serial(args.port,115200,timeout=.1,write_timeout=10) as s:
        if args.action=='cmd':
            for text in args.commands: command(s,text,args.seconds)
        elif args.action=='uboot': enter_uboot(s)
        elif args.action=='upload':
            enter_uboot(s)
            upload(s,args.file,args.address)
        elif args.action=='demo':
            root=Path(__file__).resolve().parents[1]
            enter_uboot(s)
            identity=command(s,'md.l f8000530 1')
            if b'23727093' not in identity:
                raise RuntimeError('This demonstration is validated only for the connected XC7Z020 (IDCODE 23727093).')
            size=convert(root/'build/usb_probe.bit',root/'build/usb_probe.pcap.bin')
            upload(s,root/'build/usb_probe.pcap.bin',0x04000000)
            # The factory bootcmd clears PCAP loopback before loading its raw
            # image. Its old `fpga loadb` also mishandles modern .bit buffers.
            state=command(s,'md.l f8007080 1')
            match=re.search(rb'f8007080:\s*([0-9a-fA-F]{8})',state)
            if not match: raise RuntimeError('Cannot read PCAP MCTRL')
            mctrl=int(match[1],16)&~0x10
            command(s,f'mw.l f8007080 {mctrl:x} 1')
            result=command(s,f'fpga load 0 4000000 {size:x}',3)
            if b'error' in result.lower() or b'fail' in result.lower():
                raise RuntimeError('FPGA programming failed')
            upload(s,root/'build/hello.bin',0x10000000)
            result=run_application(s)
            for expected in (b'MICROZED USB-ONLY ARM TEST: PASS', b'bank2=0xeef85532',b'bank3=0xb3d58bbe', b'LED GPIO READBACK: PASS',b'rc = 0x0'):
                if expected not in result: raise RuntimeError(f'Missing verification: {expected!r}')
            print('USB-ONLY ARM + FPGA END-TO-END TEST: PASS')

if __name__=='__main__':
    try:
        main()
    except (RuntimeError, ValueError, TimeoutError, OSError, serial.SerialException) as exc:
        print(f'\nFAILED: {exc}', file=sys.stderr)
        sys.exit(1)
