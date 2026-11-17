"""Convert a Vivado .bit to little-endian PCAP words for old MicroZed U-Boot."""
from pathlib import Path
import argparse

def convert(source, target):
    data=Path(source).read_bytes()
    if len(data)<16: raise ValueError('Truncated bitstream')
    offset=2+int.from_bytes(data[:2],'big')
    if data[offset:offset+3]!=b'\x00\x01a': raise ValueError('Invalid .bit header')
    offset+=2
    for tag in b'abcde':
        if offset>=len(data) or data[offset]!=tag: raise ValueError('Invalid .bit field')
        offset+=1
        width=4 if tag==ord('e') else 2
        length=int.from_bytes(data[offset:offset+width],'big');offset+=width
        if offset+length>len(data): raise ValueError('Truncated .bit field')
        if tag==ord('e'):
            raw=data[offset:offset+length]
            if length%4 or b'\xaa\x99\x55\x66' not in raw[:256]:
                raise ValueError('Expected word-aligned big-endian Zynq bitstream')
            Path(target).write_bytes(b''.join(raw[i:i+4][::-1] for i in range(0,length,4)))
            return length
        offset+=length
    raise ValueError('Missing payload')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source');ap.add_argument('target');args=ap.parse_args()
    print(f'Wrote {convert(args.source,args.target)} PCAP bytes')
