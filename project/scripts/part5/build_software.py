from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[2]
out=root/'build/part5';out.mkdir(parents=True,exist_ok=True)
tools=Path('D:/software/AMD/2025.2/gnu/aarch32/nt/gcc-arm-none-eabi/bin')
flags=['-mcpu=cortex-a9','-marm','-mfloat-abi=soft','-mno-unaligned-access','-O2','-I'+str(out),'-g','-fno-builtin','-ffunction-sections','-fdata-sections','-fno-unwind-tables']
objects=[]
for name in ('matmul_test.c','port.c','start.S'):
    obj=out/(name+'.o');objects.append(str(obj))
    subprocess.run([str(tools/'arm-none-eabi-gcc.exe'),*flags,'-c',str(root/'arm'/name),'-o',str(obj)],check=True)
subprocess.run([str(tools/'arm-none-eabi-gcc.exe'),*flags,'-nostartfiles',*objects,'-Wl,-T,'+str(root/'arm/ram.ld'),'-Wl,--gc-sections','-Wl,--build-id=none','-Wl,-Map,'+str(out/'matmul_test.map'),'-o',str(out/'matmul_test.elf'),'-lm'],check=True)
subprocess.run([str(tools/'arm-none-eabi-objcopy.exe'),'-O','binary',str(out/'matmul_test.elf'),str(out/'matmul_test.bin')],check=True)
subprocess.run([str(tools/'arm-none-eabi-size.exe'),str(out/'matmul_test.elf')],check=True)
print('PART5_SOFTWARE_BUILD_PASS')
