"""Load Part 5 DMA hardware and validate PS->PL->PS transfers using USB-UART."""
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
    args=p.parse_args();out=root/'build/part5';logs=root/'logs/part6';logs.mkdir(parents=True,exist_ok=True)
    ports=[p.device for p in list_ports.comports() if p.vid==0x10c4 and p.pid==0xea60]
    port=args.port or (ports[0] if len(ports)==1 else None)
    if not port:raise RuntimeError(f'Choose a port: {ports}')
    # Invalidate the latest status first; a failed rerun must not leave a stale PASS.
    if 'All user specified timing constraints are met.' not in (out/'timing.rpt').read_text():
        raise RuntimeError('Hardware timing has not passed')
    if 'PART5_SIM_PASS' not in (root/'logs/part5-simulation.txt').read_text():
        raise RuntimeError('RTL simulation has not passed')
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
        if read(s,0xe000a068)!=0x354d4143 or read(s,0xe000a06c)!=0x50415254:
            raise RuntimeError('Part 5 hardware signature missing')
        config_after={hex(a):read(s,a) for a in (0xf8000170,0xf8000240,0xf8000900)}
        if config_after['0xf8000170']&0x03f03f30!=0x00200500 or config_after['0xf8000240']&1:
            raise RuntimeError('PL clock/reset differs from Part 5 configuration')
        # Verify register bus and expected direct-register DMA reset state before CPU code.
        dma_before={hex(a):read(s,a) for a in (0x40400000,0x40400004,0x40400030,0x40400034)}
        if any(v&0x770 for a,v in dma_before.items() if a.endswith(('04','34'))):
            raise RuntimeError('DMA starts with an error status')
        upload(s,root/'build/part6/emnist.bin',0x10000000)
        prepare_application(s)
        s.write(b'go 10000000\r');output=bytearray();end=time.monotonic()+120
        while time.monotonic()<end:
            chunk=s.read(max(s.in_waiting,1));output.extend(chunk)
            if chunk:print(chunk.decode(errors='replace'),end='',flush=True)
            if b'ARM FAULT' in output:break
            if b'Application terminated' in output and b'zynq-uboot>' in output:break
        text=output.decode(errors='replace')
        (logs/'session.txt').write_text(text,encoding='utf-8')
        for marker in ('PART6_PASS,calls=10,intermediate_values=62720,errors=0','rc = 0x0'):
            if marker not in text:raise RuntimeError('Missing '+marker)
        if 'FAIL,' in text:raise RuntimeError('Device reported failure')
        import numpy as np
        reference=np.loadtxt(root/'logs/emnist-diagnosis/tflm-O2.csv',delimiter=',')
        scores=re.findall(r'SCORE,(\d+),(\d+),(\d+),([^\r\n]+)',text)
        if len(scores)!=720:raise RuntimeError('Expected 720 scores')
        seen=set();maximum=0.0
        for sample,mode,index,value in scores:
            key=tuple(map(int,(sample,mode,index)))
            if key in seen:raise RuntimeError('Duplicate score')
            seen.add(key)
            if not (0<=key[0]<10 and 0<=key[1]<2 and 0<=key[2]<36):raise RuntimeError('Invalid score index')
            error=abs(float(value)-reference[key[0],key[2]+1]);maximum=max(maximum,error)
            if not np.isfinite(error) or error!=0:raise RuntimeError('Reference score mismatch')
        totals=re.findall(r'TOTAL,(\d+),(\d+),(\d+)',text)
        if len(totals)!=20:raise RuntimeError('Missing timings')
        cpu=[int(t)*64 for _,m,t in totals if m=='0'];hw=[int(t)*64 for _,m,t in totals if m=='1']
        report={'status':'PASS','captured_utc':datetime.now(timezone.utc).isoformat(),'samples':10,
                'final_scores_checked':720,'intermediate_int8_values_checked':62720,'max_score_error':maximum,
                'hardware_calls_measured':10,'warmup_calls':2,'cpu_cycles':cpu,'hybrid_cycles':hw,
                'cpu_mean_ms':float(np.mean(cpu)/666666.667),'hybrid_mean_ms':float(np.mean(hw)/666666.667),
                'speedup':float(np.mean(cpu)/np.mean(hw)),
                'scope':'Operator 3 MAC on PL; im2col, bias, per-channel fixed-point requantization, activation clipping and remaining operators on ARM',
                'cache_policy':'MMU and D-cache off, I-cache on; DSB; validation overhead included',
                'flash_written':False,'config_after':config_after,
                'hashes':{str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in
                 [root/'build/part6/emnist.bin',out/'system.bit',root/'arm/part6_conv.cc',root/'arm/part6_main.cc']}}
        status.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print('HOST_VERIFIED_PART6_PASS',json.dumps(report))

if __name__=='__main__':
    try:main()
    except Exception as exc:
        dest=root/'logs/part6/results.json';dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_text(json.dumps({'status':'FAIL','error':str(exc)}),encoding='utf-8')
        raise
