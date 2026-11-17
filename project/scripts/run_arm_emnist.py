"""Load only the ARM EMNIST program through USB-UART; leave PL and QSPI untouched."""
import argparse,json,re,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent/'microzed/scripts'))
import serial
from serial.tools import list_ports
from serial_tool import enter_uboot,upload,command,prepare_application

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port')
    parser.add_argument('--timeout',type=float,default=180)
    args=parser.parse_args()
    reference=json.loads((root/'logs/emnist-diagnosis/independent-results.json').read_text())['sample0']['scores']
    binary=root/'build/arm-emnist/emnist.bin'
    if not binary.is_file():raise RuntimeError('Build first: python project/scripts/build_arm_emnist.py')
    port=args.port
    if not port:
        ports=[p.device for p in list_ports.comports() if p.vid==0x10c4 and p.pid==0xea60]
        if len(ports)!=1:raise RuntimeError('Expected one CP210x USB-UART device; found '+str(ports))
        port=ports[0]
    print('Using',port,'115200 baud; PS-only inference; no PL or flash programming.',flush=True)
    with serial.Serial(port,115200,timeout=.1,write_timeout=10) as s:
        enter_uboot(s)
        identity=command(s,'md.l f8000530 1')
        if b'23727093' not in identity:raise RuntimeError('Expected validated XC7Z020 IDCODE 23727093')
        upload(s,binary,0x10000000)
        prepare_application(s)
        s.write(b'go 10000000\r')
        output=bytearray();deadline=time.monotonic()+args.timeout
        while time.monotonic()<deadline:
            data=s.read(max(s.in_waiting,1))
            output.extend(data)
            if data:print(data.decode(errors='replace'),end='',flush=True)
            if b'ARM FAULT' in output:
                output.extend(s.read(512))
                break
            if b'Application terminated' in output and b'zynq-uboot>' in output:break
    text=output.decode(errors='replace')
    (root/'logs/arm-emnist-run.txt').write_text(text,encoding='utf-8')
    for marker in ['MICROZED ARM EMNIST: START','EMNIST WORK RETURN=0','MICROZED ARM EMNIST: END','rc = 0x0']:
        if marker not in text:raise RuntimeError('Missing completion marker: '+marker+'; see arm-emnist-run.txt')
    rows=re.findall(r'^\s*(\d+)\s+([-+]?\d+\.\d+)\s*$',text,re.MULTILINE)
    if [int(i) for i,_ in rows]!=list(range(36)):raise RuntimeError('Expected exactly 36 class scores')
    scores=[float(v) for _,v in rows]
    difference=max(abs(a-b) for a,b in zip(scores,reference))
    if difference>0.000005:raise RuntimeError(f'Board/reference score mismatch: max error {difference}')
    report={'result':'PASS','port':port,'input':'input_0','label':18,
            'prediction':max(range(36),key=lambda i:scores[i]),'scores':scores,
            'max_abs_error_vs_host':difference,'pl_programmed':False,'flash_written':False}
    (root/'logs/arm-emnist-verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('\nMICROZED PS-ONLY EMNIST: PASS (36 scores match host reference)',flush=True)

if __name__=='__main__':
    try:main()
    except (RuntimeError,OSError,ValueError,TimeoutError) as e:
        print('\nFAILED:',e,file=sys.stderr);sys.exit(1)
