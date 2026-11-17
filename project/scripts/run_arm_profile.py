"""RAM-only board profiling and numerical checks; no PL or flash programming."""
import argparse
import csv
import hashlib
import json
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent/'microzed/scripts'))
from serial_tool import enter_uboot,upload,command,prepare_application
import serial
from serial.tools import list_ports

def analyze(text):
    if 'PROFILE_PASS' not in text or 'rc = 0x0' not in text:
        raise RuntimeError('Profile did not complete normally')
    records=[line.strip().split(',') for line in text.splitlines() if line.strip()]
    model={int(r[1]):{'operator':r[2],'inputs':r[3],'outputs':r[4]} for r in records if r[0]=='MODEL'}
    totals={(int(r[1]),int(r[2])):int(r[3]) for r in records if r[0]=='TOTAL'}
    expected={(s,r) for s in range(5) for r in range(4)}
    if set(totals)!=expected or any(t<=0 for t in totals.values()):
        raise RuntimeError('Missing/invalid invocation measurements')
    layers={}
    for r in records:
        if r[0]=='LAYER':
            key=tuple(map(int,r[1:4]))
            if key in layers: raise RuntimeError('Duplicate layer record')
            layers[key]=(r[4],int(r[5]))
    if set(layers)!={(s,r,i) for s in range(5) for r in range(1,4) for i in model}:
        raise RuntimeError('Missing layer measurements')
    scores={}
    for r in records:
        if r[0]=='SCORE':
            key=tuple(map(int,r[1:4]))
            if key in scores: raise RuntimeError('Duplicate score')
            scores[key]=float(r[4])
    if set(scores)!={(s,r,c) for s,r in expected for c in range(36)}:
        raise RuntimeError('Missing prediction outputs')
    reference={int(r[0]):list(map(float,r[1:])) for r in csv.reader((root/'logs/emnist-diagnosis/tflm-O2.csv').open())}
    error=max(abs(v-reference[s][c]) for (s,r,c),v in scores.items())
    if error>0.000005: raise RuntimeError(f'Numerical mismatch: {error}')
    config=re.search(r'CONFIG,SCTLR=([\da-fA-F]+),ARM_PLL=([\da-fA-F]+),ARM_CLK=([\da-fA-F]+)',text)
    if not config: raise RuntimeError('Missing hardware configuration')
    sctlr,pll,clock=(int(x,16) for x in config.groups())
    timer_check=int(next(r[1] for r in records if r[0]=='TIMER_CHECK'))
    if timer_check<=0: raise RuntimeError('PMU counter not advancing')
    profiled=[v*64 for (s,r),v in totals.items() if r]
    plain=[v*64 for (s,r),v in totals.items() if not r]
    mean_total=statistics.mean(profiled)
    results=[]
    for i,meta in model.items():
        values=[layers[s,r,i][1]*64 for s in range(5) for r in range(1,4)]
        for s in range(5):
            for r in range(1,4):
                if layers[s,r,i][0]!=meta['operator']: raise RuntimeError('Operator order mismatch')
        entry={'index':i,**meta,'mean_cycles':statistics.mean(values),'median_cycles':statistics.median(values),
               'min_cycles':min(values),'max_cycles':max(values),'percent_total':statistics.mean(values)/mean_total*100}
        # MAC counts include padded positions, matching the dense mathematical work.
        shape=lambda t:list(map(int,t.split(':')[1].split('x')))
        outs=shape(meta['outputs'].split(';')[0])
        inputs=meta['inputs'].split(';')
        count=0
        if meta['operator']=='CONV_2D':
            w=shape(inputs[1]);count=outs[0]*outs[1]*outs[2]*outs[3]*w[1]*w[2]*w[3]
        elif meta['operator']=='DEPTHWISE_CONV_2D':
            w=shape(inputs[1]);count=outs[0]*outs[1]*outs[2]*outs[3]*w[1]*w[2]
        elif meta['operator']=='FULLY_CONNECTED':
            w=shape(inputs[1]);count=w[0]*w[1]
        entry['nominal_macs']=count
        results.append(entry)
    for s in range(5):
        for r in range(1,4):
            if sum(layers[s,r,i][1] for i in model)>totals[s,r]:
                raise RuntimeError('Nested or inconsistent timing events')
    return {'status':'PASS','captured_utc':datetime.now(timezone.utc).isoformat(),
            'samples':list(range(5)),'warmups_per_sample':1,'profiled_repeats_per_sample':3,
            'unprofiled_repeats_per_sample':1,'counter':'Cortex-A9 PMCCNTR / 64','cycles_per_tick':64,
            'timer_min_read_ticks':int(next(r[1] for r in records if r[0]=='TIMER_READ_MIN')),
            'max_output_error':error,'sctlr':hex(sctlr),'icache_enabled':bool(sctlr&(1<<12)),
            'dcache_enabled':bool(sctlr&4),'mmu_enabled':bool(sctlr&1),
            'arm_pll_ctrl':hex(pll),'arm_clk_ctrl':hex(clock),
            'mean_profiled_invoke_cycles':mean_total,'mean_unprofiled_invoke_cycles':statistics.mean(plain),
            'profiled_invoke_range_cycles':[min(profiled),max(profiled)],
            'profiling_difference_percent':(mean_total/statistics.mean(plain)-1)*100,
            'layers':results,'totals':[{'sample':s,'repeat':r,'cycles':v*64} for (s,r),v in sorted(totals.items())],
            'limitations':['Five samples only; not full dataset board accuracy.',
              'Invoke timing excludes setup, input copy, UART output and host transfer.',
              'Profiling callbacks remain present but return immediately in unprofiled runs.',
              'Warm-up means repeated invocation; it does not imply caches are enabled.',
              'Each measurement must be shorter than 2^32 PMU ticks; cycles are authoritative, no assumed clock-to-seconds conversion.',
              'Nominal MAC counts include zero-padding positions; implementation may skip these.']}

def main():
    p=argparse.ArgumentParser();p.add_argument('--port');p.add_argument('--analyze-only',action='store_true');p.add_argument('--timeout',type=float,default=600)
    args=p.parse_args();out=root/'logs/arm-profile';out.mkdir(parents=True,exist_ok=True)
    log=out/'session.txt'
    if not args.analyze_only:
        ports=[x.device for x in list_ports.comports() if x.vid==0x10c4 and x.pid==0xea60]
        port=args.port or (ports[0] if len(ports)==1 else None)
        if not port:raise RuntimeError(f'Choose a port: {ports}')
        binary=root/'build/arm-profile/emnist.bin'
        print(f'Profiling on {port}; RAM-only; {binary.stat().st_size} bytes',flush=True)
        with serial.Serial(port,115200,timeout=.1,write_timeout=10) as s:
            enter_uboot(s)
            if b'23727093' not in command(s,'md.l f8000530 1'): raise RuntimeError('Wrong silicon')
            upload(s,binary,0x10000000);prepare_application(s)
            s.write(b'go 10000000\r');output=bytearray();end=time.monotonic()+args.timeout
            while time.monotonic()<end:
                chunk=s.read(max(s.in_waiting,1));output.extend(chunk)
                if chunk:print(chunk.decode(errors='replace'),end='',flush=True)
                if b'ARM FAULT' in output:break
                if b'Application terminated' in output and b'zynq-uboot>' in output:break
            log.write_text(output.decode(errors='replace'),encoding='utf-8')
    result=analyze(log.read_text(encoding='utf-8'))
    result['binary_sha256']=hashlib.sha256((root/'build/arm-profile/emnist.bin').read_bytes()).hexdigest()
    result['model_sha256']=hashlib.sha256((root/'source/project_dnns_cpp_code/project_dnns_cpp_code/st_emnist_cnn/st_mnistv1_28_tfs_int8.tflite').read_bytes()).hexdigest()
    (out/'results.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print('\nPROFILE VERIFIED:',json.dumps({k:v for k,v in result.items() if k not in ('layers','totals','limitations')}))

if __name__=='__main__':main()
