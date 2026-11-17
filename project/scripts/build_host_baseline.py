"""Build the supplied EMNIST baseline on Windows without changing course sources."""
import concurrent.futures
import hashlib
from pathlib import Path
import shutil
import re
import subprocess

root=Path(__file__).resolve().parents[1]
source=root/'source/project_dnns_cpp_code/project_dnns_cpp_code'
tflm=source/'tflite-micro'
model=source/'st_emnist_cnn'
out=root/'build/host'
out.mkdir(parents=True,exist_ok=True)
compiler=shutil.which('g++')
if not compiler: raise SystemExit('A host g++ compiler supporting C++17 is required.')
folders=['','arena_allocator','c','memory_planner','schema','kernels/internal',
         'kernels/internal/reference','kernels/internal/reference/integer_ops','kernels']
micro=tflm/'tensorflow/lite/micro'
files=[model/'run_nn.cc']
for folder in folders:
    files += sorted(p for p in (micro/folder).glob('*.cc')
                    if not p.name.endswith(('_test.cc','_test_common.cc')))
flags=['-O0','-g','-std=c++17','-fno-rtti','-fno-exceptions','-fno-threadsafe-statics',
       '-fno-unwind-tables','-ffunction-sections','-fdata-sections','-fmessage-length=0',
       '-DTF_LITE_STATIC_MEMORY','-DTF_LITE_DISABLE_X86_NEON','-DTF_LITE_USE_CTIME',
       '-I'+str(model),'-I'+str(tflm),
       '-I'+str(micro/'tools/make/downloads/flatbuffers/include')]
def compile_one(path):
    obj=out/(hashlib.sha1(str(path.relative_to(source)).encode()).hexdigest()[:16]+'.o')
    proc=subprocess.run([compiler,*flags,'-c',str(path),'-o',str(obj)],capture_output=True,text=True)
    if proc.returncode:
        raise RuntimeError(str(path)+'\n'+proc.stdout+proc.stderr)
    return obj
print(f'Compiling {len(files)} translation units with {compiler}',flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    objects=list(pool.map(compile_one,files))
rsp=out/'objects.rsp'
rsp.write_text('\n'.join('"'+str(p).replace('\\','/')+'"' for p in objects),encoding='utf-8')
exe=out/'run_emnist.exe'
subprocess.run([compiler,'@'+str(rsp),'-o',str(exe),'-Wl,--stack,8388608'],check=True)
result=subprocess.run([str(exe)],capture_output=True,text=True,timeout=60)
(root/'logs/host-baseline.txt').write_text(result.stdout+result.stderr,encoding='utf-8')
print(result.stdout+result.stderr)
if result.returncode: raise SystemExit(result.returncode)
rows=[]
for line in (result.stdout+result.stderr).splitlines():
    fields=line.split()
    if len(fields)==2:
        try: rows.append((int(fields[0]),float(fields[1])))
        except ValueError: pass
if [r[0] for r in rows] != list(range(36)): raise RuntimeError('Expected 36 class outputs')
print('HOST BASELINE PASS: 36 outputs; top class =',max(rows,key=lambda r:r[1]))
expected=int(re.search(r'label\s*=\s*(\d+)',(model/'inputs/input_0.h').read_text()).group(1))
print('Sample label:',expected,'; prediction matches:',max(rows,key=lambda r:r[1])[0]==expected)
print('This is a host smoke test, not a board execution or full-dataset accuracy test.')
