from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[2];out=root/'build/part5';out.mkdir(parents=True,exist_ok=True)
tools=Path('D:/software/AMD/2025.2/Vivado/bin')
steps=[['xvlog.bat','--sv',str(root/'rtl/matmul_axis.v'),str(root/'rtl/matmul_axis_tb.sv')],
       ['xelab.bat','matmul_axis_tb','-s','matmul_test','-debug','typical'],
       ['xsim.bat','matmul_test','-runall']]
log=[]
for tool,*args in steps:
    p=subprocess.run([str(tools/tool),*args],cwd=out,capture_output=True,text=True)
    text=p.stdout+p.stderr;log.append(text);print(text,flush=True)
    if p.returncode:
        (root/'logs/part5-simulation.txt').write_text('\n'.join(log));raise SystemExit(p.returncode)
(root/'logs/part5-simulation.txt').write_text('\n'.join(log))
if 'PART5_SIM_PASS' not in log[-1] or 'Fatal:' in log[-1]:raise RuntimeError('Simulation did not pass')
