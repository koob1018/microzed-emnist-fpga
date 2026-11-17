from pathlib import Path
import subprocess
root=Path(__file__).resolve().parents[2]
out=root/'build/part4';out.mkdir(parents=True,exist_ok=True)
tools=Path('D:/software/AMD/2025.2/gnu/aarch32/nt/gcc-arm-none-eabi/bin')
flags=['-mcpu=cortex-a9','-marm','-mfloat-abi=soft','-mno-unaligned-access','-O2','-g','-fno-builtin','-ffunction-sections','-fdata-sections','-fno-unwind-tables']
objects=[]
for name in ('dma_loopback.c','port.c','start.S'):
    obj=out/(name+'.o');objects.append(str(obj))
    subprocess.run([str(tools/'arm-none-eabi-gcc.exe'),*flags,'-c',str(root/'arm'/name),'-o',str(obj)],check=True)
subprocess.run([str(tools/'arm-none-eabi-gcc.exe'),*flags,'-nostartfiles',*objects,'-Wl,-T,'+str(root/'arm/ram.ld'),'-Wl,--gc-sections','-Wl,--build-id=none','-Wl,-Map,'+str(out/'dma_loopback.map'),'-o',str(out/'dma_loopback.elf'),'-lm'],check=True)
subprocess.run([str(tools/'arm-none-eabi-objcopy.exe'),'-O','binary',str(out/'dma_loopback.elf'),str(out/'dma_loopback.bin')],check=True)
subprocess.run([str(tools/'arm-none-eabi-size.exe'),str(out/'dma_loopback.elf')],check=True)
print('PART4_SOFTWARE_BUILD_PASS')
