"""Build course EMNIST for RAM-only execution under MicroZed's factory U-Boot."""
import concurrent.futures,hashlib,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
source=root/'source/project_dnns_cpp_code/project_dnns_cpp_code'
model=source/'st_emnist_cnn';tflm=source/'tflite-micro';micro=tflm/'tensorflow/lite/micro'
profile='--profile' in sys.argv
demo='--demo' in sys.argv
part6=demo or '--part6' in sys.argv
out=root/('build/demo' if demo else 'build/part6' if part6 else 'build/arm-profile' if profile else 'build/arm-emnist');out.mkdir(parents=True,exist_ok=True)
tools=Path('D:/software/AMD/2025.2/gnu/aarch32/nt/gcc-arm-none-eabi/bin')
arch=['-mcpu=cortex-a9','-marm','-mfloat-abi=soft','-mno-unaligned-access']
common=arch+['-O2','-g','-fno-builtin','-ffunction-sections','-fdata-sections','-fno-unwind-tables']
cpp=common+['-std=c++17','-fno-rtti','-fno-exceptions','-fno-threadsafe-statics',
 '-isystem',str(tools.parent/'aarch32-xilinx-eabi/usr/include/c++/13.3.0/arm-xilinx-eabi'),
 '-DTF_LITE_STATIC_MEMORY','-DTF_LITE_DISABLE_X86_NEON',
 '-I'+str(model),'-I'+str(tflm),'-I'+str(micro/'tools/make/downloads/flatbuffers/include')]
folders=['','arena_allocator','c','memory_planner','schema','kernels/internal',
 'kernels/internal/reference','kernels/internal/reference/integer_ops','kernels']
files=[root/('arm/profile_main.cc' if profile else 'arm/main.cc'),root/'arm/port.c',root/'arm/start.S']
if demo: cpp.append('-DEMNiST_DEMO')
if part6:
 exec((root/'scripts/part6/overlay.py').read_text())
 cpp += ['-I'+str(root/'arm')]
 cpp.insert(cpp.index('-I'+str(tflm)), '-I'+str(out/'overlay'))
 files[0]=root/'arm/part6_main.cc'
 files.append(root/'arm/part6_conv.cc')
for folder in folders:
 files+=sorted(p for p in (micro/folder).glob('*.cc') if not p.name.endswith(('_test.cc','_test_common.cc')))
def compile_one(path):
 obj=out/(hashlib.sha1(str(path).encode()).hexdigest()[:16]+'.o')
 cxx=path.suffix=='.cc'
 compiler=tools/('arm-none-eabi-g++.exe' if cxx else 'arm-none-eabi-gcc.exe')
 result=subprocess.run([str(compiler),*(cpp if cxx else common),'-c',str(path),'-o',str(obj)],capture_output=True,text=True)
 if result.returncode:raise RuntimeError(str(path)+'\n'+result.stdout+result.stderr)
 return obj
print('Compiling ARM program:',len(files),'translation units',flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:objects=list(pool.map(compile_one,files))
rsp=out/'objects.rsp';rsp.write_text('\n'.join('"'+str(p).replace('\\','/')+'"' for p in objects))
elf=out/'emnist.elf';binary=out/'emnist.bin'
command=[str(tools/'arm-none-eabi-g++.exe'),*arch,'-nostartfiles','@'+str(rsp),
 '-Wl,-T,'+str(root/'arm/ram.ld'),'-Wl,--gc-sections','-Wl,--build-id=none',
 '-Wl,-Map,'+str(out/'emnist.map'),'-o',str(elf),'-lm']
link=subprocess.run(command,capture_output=True,text=True)
(root/('logs/demo-build.txt' if demo else 'logs/part6-build.txt' if part6 else 'logs/arm-profile-build.txt' if profile else 'logs/arm-emnist-build.txt')).write_text(link.stdout+link.stderr,encoding='utf-8')
if link.returncode:raise RuntimeError(link.stdout+link.stderr)
subprocess.run([str(tools/'arm-none-eabi-objcopy.exe'),'-O','binary',str(elf),str(binary)],check=True)
subprocess.run([str(tools/'arm-none-eabi-size.exe'),str(elf)],check=True)
print('ARM BUILD PASS:',binary,'bytes=',binary.stat().st_size)
