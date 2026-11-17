"""Compare course TFLM at O0/O2 with independent LiteRT outputs on 1000 samples."""
import concurrent.futures,hashlib,json,shutil,subprocess
from pathlib import Path
import numpy as np
root=Path(__file__).resolve().parents[1]
source=root/'source/project_dnns_cpp_code/project_dnns_cpp_code'
model=source/'st_emnist_cnn';tflm=source/'tflite-micro';micro=tflm/'tensorflow/lite/micro'
out=root/'logs/emnist-diagnosis';build=root/'build/emnist-diagnosis'
build.mkdir(parents=True,exist_ok=True)
compiler=shutil.which('g++')
flags=['-std=c++17','-fno-rtti','-fno-exceptions','-fno-threadsafe-statics',
 '-fno-unwind-tables','-ffunction-sections','-fdata-sections','-fmessage-length=0',
 '-DTF_LITE_STATIC_MEMORY','-DTF_LITE_DISABLE_X86_NEON','-DTF_LITE_USE_CTIME',
 '-I'+str(model),'-I'+str(tflm),'-I'+str(micro/'tools/make/downloads/flatbuffers/include')]
folders=['','arena_allocator','c','memory_planner','schema','kernels/internal',
 'kernels/internal/reference','kernels/internal/reference/integer_ops','kernels']
files=[]
for folder in folders:
 files+=sorted(p for p in (micro/folder).glob('*.cc') if not p.name.endswith(('_test.cc','_test_common.cc')))
reference=np.load(out/'litert_outputs.npy');labels=np.load(out/'dataset.npz')['labels']
summary={}
for optimization in ['O0','O2']:
 dest=build/optimization;dest.mkdir(exist_ok=True)
 def compile_file(path):
  name=hashlib.sha1(str(path.relative_to(source)).encode()).hexdigest()[:16]+'.o'
  obj=dest/name
  if optimization=='O0':
   cached=root/'build/host'/name
   if cached.exists():return cached
  result=subprocess.run([compiler,'-'+optimization,*flags,'-c',str(path),'-o',str(obj)],capture_output=True,text=True)
  if result.returncode:raise RuntimeError(result.stdout+result.stderr)
  return obj
 print('Building',optimization,flush=True)
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  objects=list(pool.map(compile_file,files))
 main=dest/'probe.o'
 subprocess.run([compiler,'-'+optimization,*flags,'-c',str(root/'scripts/emnist_batch_probe.cc'),'-o',str(main)],check=True)
 objects.append(main)
 rsp=dest/'objects.rsp';rsp.write_text('\n'.join('"'+str(p).replace('\\','/')+'"' for p in objects))
 exe=dest/'probe.exe'
 subprocess.run([compiler,'@'+str(rsp),'-o',str(exe)],check=True)
 run=subprocess.run([str(exe),str(out/'inputs.bin')],capture_output=True,text=True,timeout=120)
 if run.returncode:raise RuntimeError(str(run.returncode)+'\n'+run.stderr)
 csv=out/f'tflm-{optimization}.csv';csv.write_text(run.stdout,encoding='utf-8')
 values=np.loadtxt(csv,delimiter=',')[:,1:]
 assert values.shape==(1000,36)
 pred=values.argmax(1)
 summary[optimization]={'correct':int((pred==labels).sum()),'samples':1000,
  'sample0_prediction':int(pred[0]),'max_abs_diff_from_litert':float(np.abs(values-reference).max()),
  'predictions_differ_from_litert':int((pred!=reference.argmax(1)).sum()),'runtime_info':run.stderr.strip()}
 print(optimization,summary[optimization],flush=True)
(out/'compiler-comparison.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
