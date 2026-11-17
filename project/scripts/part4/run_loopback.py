"""Load Part 4 DMA hardware and validate PS->PL->PS transfers using USB-UART."""
import argparse
import hashlib
import json
import re
import sys
import time
from datetime import datetime,timezone
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root.parent/'microzed/scripts'))
from serial_tool import enter_uboot,upload,command,prepare_application
from bit_to_pcap import convert
import serial
from serial.tools import list_ports

def read(s,address):
    reply=command(s,f'md.l {address:x} 1')
    found=re.search(fr'{address:08x}:\s*([0-9a-fA-F]{{8}})'.encode(),reply)
    if not found:raise RuntimeError(f'Cannot read {address:#x}')
    return int(found[1],16)

def write(s,address,value):
    command(s,f'mw.l {address:x} {value:x} 1')

def main():
    p=argparse.ArgumentParser();p.add_argument('--port');p.add_argument('--software-only',action='store_true')
    args=p.parse_args();out=root/'build/part4';logs=root/'logs/part4';logs.mkdir(parents=True,exist_ok=True)
    ports=[p.device for p in list_ports.comports() if p.vid==0x10c4 and p.pid==0xea60]
    port=args.port or (ports[0] if len(ports)==1 else None)
    if not port:raise RuntimeError(f'Choose a port: {ports}')
    # Invalidate the latest status first; a failed rerun must not leave a stale PASS.
    status=logs/'results.json'
    status.write_text(json.dumps({'status':'RUNNING','port':port}),encoding='utf-8')
    with serial.Serial(port,115200,timeout=.1,write_timeout=10) as s:
        enter_uboot(s)
        if read(s,0xf8000530)!=0x23727093:raise RuntimeError('Unexpected silicon')
        config_before={hex(a):read(s,a) for a in (0xf8000108,0xf8000170,0xf8000240,0xf8000900)}
        if not args.software_only:
            count=convert(out/'system.bit',out/'system.pcap.bin')
            upload(s,out/'system.pcap.bin',0x04000000)
            # Keep factory DDR/CPU/UART configuration. Only configure PL clock/reset.
            # Matches generated ps7_init.c: IO PLL / (5 * 2) -> 100 MHz.
            if config_before['0xf8000108']!=0x0001e008:
                raise RuntimeError('IO PLL differs from verified 1 GHz factory configuration')
            if config_before['0xf8000170']&0x30:
                raise RuntimeError('FCLK0 is not sourced from IO PLL')
            write(s,0xf8000008,0xdf0d)
            reset=read(s,0xf8000240)
            write(s,0xf8000240,reset|1)
            clock=(config_before['0xf8000170']&~0x03f03f30)|0x00200500
            write(s,0xf8000170,clock)
            write(s,0xf8000900,config_before['0xf8000900']|0xf)
            write(s,0xf8007080,read(s,0xf8007080)&~0x10)
            loaded=command(s,f'fpga load 0 4000000 {count:x}',5)
            if b'zynq-uboot>' not in loaded or re.search(rb'error|fail',loaded,re.I):
                raise RuntimeError('FPGA configuration failed')
            write(s,0xf8000240,reset|1)
            write(s,0xf8000240,reset&~1)
            write(s,0xf8000004,0x767b)
        if read(s,0xe000a068)!=0x34444d41 or read(s,0xe000a06c)!=0x50415254:
            raise RuntimeError('Part 4 hardware signature missing')
        config_after={hex(a):read(s,a) for a in (0xf8000170,0xf8000240,0xf8000900)}
        if config_after['0xf8000170']&0x03f03f30!=0x00200500 or config_after['0xf8000240']&1:
            raise RuntimeError('PL clock/reset differs from Part 4 configuration')
        # Verify register bus and expected direct-register DMA reset state before CPU code.
        dma_before={hex(a):read(s,a) for a in (0x40400000,0x40400004,0x40400030,0x40400034)}
        if any(v&0x770 for a,v in dma_before.items() if a.endswith(('04','34'))):
            raise RuntimeError('DMA starts with an error status')
        upload(s,out/'dma_loopback.bin',0x10000000)
        prepare_application(s)
        s.write(b'go 10000000\r');output=bytearray();end=time.monotonic()+120
        while time.monotonic()<end:
            chunk=s.read(max(s.in_waiting,1));output.extend(chunk)
            if chunk:print(chunk.decode(errors='replace'),end='',flush=True)
            if b'ARM FAULT' in output:break
            if b'Application terminated' in output and b'zynq-uboot>' in output:break
        text=output.decode(errors='replace')
        (logs/'session.txt').write_text(text,encoding='utf-8')
        for marker in ('PART4_DMA_PASS','PL_SIGNATURE_PASS','INVALID_LENGTH_REJECTED','RESET_RECOVERY_PASS','rc = 0x0'):
            if marker not in text:raise RuntimeError('Missing '+marker)
        if 'FAIL,' in text:raise RuntimeError('Device reported a failure')
        rows=re.findall(r'CASE_PASS,(\d+),(\d+),(\d+),(\d+),([0-9a-fA-F]+)',text)
        sizes=[1,2,3,4,7,31,64,255,784,3136,4608,6272,28224,65536]
        if len(rows)!=56:raise RuntimeError(f'Expected 56 cases, got {len(rows)}')
        cases=[]
        for i,(test,length,offset,delayed,checksum) in enumerate(rows):
            n=int(length);o=int(offset);delay=int(delayed)
            if (int(test),n,o,delay)!=(i,sizes[i%14],i//14,int(i%14==13 and i//14%2==1)):
                raise RuntimeError('Unexpected test coverage/order')
            def pattern(j):
                if i%4==0:return 0
                if i%4==1:return 255
                if i%4==2:return (j^(j>>8)^i)&255
                x=((j+1)*0x9e3779b9+i*0x85ebca6b)&0xffffffff
                x^=x>>16;x=(x*0x7feb352d)&0xffffffff;x^=x>>15
                return x&255
            expected=2166136261
            for j in range(n):expected=((expected^pattern(j))*16777619)&0xffffffff
            if int(checksum,16)!=expected:raise RuntimeError('Host checksum mismatch')
            cases.append({'index':i,'bytes':n,'offset':o,'delayed_receiver':bool(delay),'fnv1a':checksum})
        if len(re.findall('BACKPRESSURE_OBSERVED',text))!=2:raise RuntimeError('Missing backpressure checks')
        report={'status':'PASS','captured_utc':datetime.now(timezone.utc).isoformat(),'port':port,
                'path':'DDR -> AXI DMA MM2S -> AXIS FIFO -> AXI DMA S2MM -> DDR',
                'dma_base':'0x40400000','fclk0_nominal_hz':100000000,'software_only':args.software_only,
                'cases':cases,'total_payload_bytes':sum(x['bytes'] for x in cases),
                'guard_bytes_checked':True,'source_unchanged_checked':True,'host_checksum_checked':True,
                'backpressure_tests':2,'dma_reset_recovery':True,'invalid_sizes_rejected':True,
                'cache_policy':'MMU and D-cache disabled, DSB barriers; CPU code rejects incompatible state',
                'config_before':config_before,'config_after':config_after,'dma_before':dma_before,'flash_written':False,
                'hashes':{n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in ('system.bit','system.xsa','dma_loopback.bin')}}
        status.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print('\nHOST_VERIFIED_PART4_PASS',report['total_payload_bytes'],'payload bytes; 56 cases')

if __name__=='__main__':
    try:main()
    except Exception as exc:
        dest=root/'logs/part4/results.json';dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps({'status':'FAIL','error':str(exc)}),encoding='utf-8')
        raise
