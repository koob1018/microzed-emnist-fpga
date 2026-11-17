from pathlib import Path
import json,re
root=Path(__file__).resolve().parents[2];out=root/'build/part5'
r=json.loads((root/'logs/part5/results.json').read_text());assert r['status']=='PASS'
timing=(out/'timing.rpt').read_text();assert 'All user specified timing constraints are met.' in timing
util=(out/'utilization.rpt').read_text()
metrics={name:float(re.search(r'\| '+re.escape(name)+r'\s*\|\s*([\d.]+)',util).group(1)) for name in ('Slice LUTs','Slice Registers','Block RAM Tile','DSPs')}
lines=[
'Part 5 — FPGA 矩阵乘加核心上板验证',
'=================================',
f'状态：PASS；串口 {r["port"]}；UTC {r["captured_utc"]}。',
f'上板 {len(r["cases"])} 组测试，核对 {r["output_words_checked"]:,} 个输出，其中矩阵结果 {r["mathematical_outputs"]:,} 个、错误响应 3 个。',
f'正常测试累计 {r["total_macs"]:,} 次乘加。',
'',
'实现路径：DDR -> DMA MM2S -> FIFO -> matmul_axis -> DMA S2MM -> DDR。',
'计算：C[M,N] = A[M,K] × B[K,N]；传输权重使用转置布局 BT[N,K]。',
'范围：1<=M<=196，1<=K<=144，1<=N<=64。',
'A 为有符号 16 位（可容纳量化输入加 offset），B 为有符号 8 位，累加和输出均为有符号 32 位。',
'在最大 K=144 和完整输入位宽下，累加结果仍在 INT32 范围内。',
'顺序乘加实现：同步 BRAM 读取一拍、乘加一拍；每个输出结果按 AXI-Stream 握手发送。',
'输出受背压时，TDATA/TLAST 保持稳定；状态机只在实际握手后推进。',
'这是正确性优先的首版计算核心，并行度和数据打包可在后续优化。',
'',
'AXI-Stream 数据包协议（每个字段一个 32 位字，TKEEP=0xf）：',
'  请求：[0x4d415435, M, K, N, A 的 M*K 个值, BT 的 N*K 个值]',
'  A 按行排列，BT 按输出通道排列；数值在低 16 / 8 位，两补码表示。',
'  响应：M*N 个 INT32 结果，按行排列；输入和输出均只在最后一个字置 TLAST。',
'  DMA 收发字节数不同：发送 4*(4+M*K+N*K)，接收 4*M*N。',
'  非法 magic、维度、TKEEP、帧长：消费至 TLAST 后返回单字 0xbad00001。',
'  若请求永远不提供 TLAST，软件需超时后复位 PL；仅复位 DMA 不会清除核心的半包状态。',
'  硬件 EMIO 标识：0x50415254354d4143；DMA 控制地址保持 0x40400000。',
'',
'验证证据：',
'  仿真使用独立 NumPy INT64 矩阵乘法生成每个期望值，逐个核对。',
'  仿真含随机输入间隔、重复输出背压、稳定性断言、TLAST 检查和中途复位。',
'  ARM 对板端每个结果用 INT64 软件点积逐项核对，并检查缓冲区保护区和发送数据完整性。',
'  电脑再次用独立 NumPy oracle 核对每组输出的 FNV-1a 校验和。',
'  覆盖负数、零、INT16/INT8 极值、非方阵、最大尺寸、连续包、延迟接收、DMA 复位和坏包恢复。',
'',
'各测试（维度顺序 M,K,N）：',
]
for c in r['cases']:
    lines.append(f'  case {c["index"]}: ({c["m"]},{c["k"]},{c["n"]}), kind={c["kind"]}, outputs={c["output_words"]}, FNV={c["fnv1a"]}, PASS')
lines += [
'kind=0 为矩阵计算；1 为错误 magic；2 为超限维度；3 为提前结束的数据包。',
'case 4 对应主瓶颈卷积的完整矩阵尺寸 196×144 × 144×32，共 6,272 个结果。',
'case 5 对应 1×1 卷积的矩阵尺寸 49×32 × 32×64，共 3,136 个结果。',
'测试使用合成操作数；这些尺寸测试不等于已经接入真实神经网络层。',
'',
f'资源：LUT={metrics["Slice LUTs"]:g}，寄存器={metrics["Slice Registers"]:g}，BRAM tile={metrics["Block RAM Tile"]:g}，DSP={metrics["DSPs"]:g}。',
'100 MHz 实现时序通过；报告 timing.rpt / utilization.rpt / drc.rpt 保留完整检查结果。',
'MMU/D-cache 关闭；仅更新易失性 PL 配置、在 RAM 中运行程序，未写 Flash。',
'DMA 周期记录包含启动、数据传输、计算、轮询；case 7 还包含人为延迟接收，不能当作性能基准。',
'本次不报告完整网络加速比；bias、逐通道 requantization、激活截断和 TFLM 接入属于 Part 6。',
'',
'重建与重跑（fpga 工作目录）：',
'  python project/scripts/part5/vectors.py',
'  python project/scripts/part5/simulate.py',
"  & 'D:/software/AMD/2025.2/Vivado/bin/vivado.bat' -mode batch -source project/scripts/part5/build_hardware.tcl -log project/logs/part5-vivado.log -journal project/logs/part5-vivado.jou",
'  python project/scripts/part5/build_software.py',
'  python project/scripts/part5/run_matmul.py --port COM4',
'  python project/scripts/part5/report.py',
'同一硬件仍有效时可用 --software-only 仅重跑 ARM 验证。',
'',
'核心文件：rtl/matmul_axis.v；仿真：rtl/matmul_axis_tb.sv；ARM：arm/matmul_test.c。',
'证据：logs/part5-simulation.txt；logs/part5/session.txt；logs/part5/results.json。',
'硬件与软件产物：build/part5/system.bit、system.xsa、matmul_test.elf、matmul_test.bin。',
]
(root/'PART5_RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('Report:',root/'PART5_RESULTS.txt')
