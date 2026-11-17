from pathlib import Path
import json
import re
root=Path(__file__).resolve().parents[2]
r=json.loads((root/'logs/part4/results.json').read_text())
assert r['status']=='PASS'
out=root/'build/part4'
timing=(out/'timing.rpt').read_text()
assert 'All user specified timing constraints are met.' in timing
assert 'checking unconstrained_internal_endpoints (0)' in timing
util=(out/'utilization.rpt').read_text()
metrics={name:int(re.search(r'\| '+re.escape(name)+r'\s*\|\s*(\d+)',util).group(1)) for name in ('Slice LUTs','Slice Registers','Block RAM Tile','DSPs')}
lines=[
'Part 4 — ARM / FPGA 数据传输验证',
'================================',
f'板端测试：PASS；UTC 时间 {r["captured_utc"]}；串口 {r["port"]}。',
'',
'已实现硬件路径：',
'  ARM --M_AXI_GP0 / AXI-Lite--> AXI DMA 控制寄存器',
'  DDR --HP0 / DMA MM2S--> FPGA AXI-Stream FIFO --DMA S2MM / HP0--> DDR',
'',
'Vivado 2025.2，MicroZed XC7Z020，FCLK0 100 MHz。',
'DMA 使用 simple mode（非 scatter-gather），32 位流，读写两路均启用 DRE。',
'HP0 为 64 位接口，AXI Interconnect 完成协议和宽度转换。',
'FIFO 深度 512 个 32 位数据字，保留 TKEEP / TLAST，支持背压。',
'DMA 控制地址：0x40400000；EMIO 硬件标识：0x5041525434444D41。',
'实现检查：100 MHz 时序满足要求，无未约束内部端点；详细结果见 timing.rpt。',
f'资源：LUT {metrics["Slice LUTs"]}，寄存器 {metrics["Slice Registers"]}，BRAM tile {metrics["Block RAM Tile"]}，DSP {metrics["DSPs"]}。',
'DRC 无错误；厂商 IP 的 LUT/BRAM/无负载警告与建议保留在 drc.rpt 中，未通过降级规则隐藏。',
'',
'本次实际验证：',
f'  {len(r["cases"])} 组传输，累计有效载荷 {r["total_payload_bytes"]:,} 字节。每个字节经过发送和接收两程。',
'  长度：1、2、3、4、7、31、64、255、784、3136、4608、6272、28224、65536 字节。',
'  每种长度分别测试地址偏移 0、1、2、3 字节，覆盖非对齐地址及非完整末拍。',
'  数据模式包含全零、全一、递增混合和确定性伪随机。',
'  ARM 逐字节比较发送和接收数据，验证原发送区未被修改。',
'  检查接收区首尾和未使用部分，确认没有越界写入。',
'  电脑独立生成每组数据并核对 FNV-1a 校验和。',
'  2 次 64 KiB 延迟接收测试：先启动发送，确认尚未完成，再启动接收并验证全部数据。',
'  完成多包连续传输和中途 DMA 软件复位后的恢复测试。',
'  软件拒绝 0 字节和超出测试缓冲区大小的请求。',
'  MM2S / S2MM 完成状态、错误位和实际接收长度均检查通过。',
'',
'运行环境和范围：',
'  复用原厂 U-Boot 初始化的 DDR、CPU、UART；仅设置 PL 所需时钟与复位。',
'  程序、发送区和接收区均位于现有链接脚本预留的低地址 DDR 范围。',
'  MMU 和 D-cache 关闭，使用 DSB 内存屏障；程序会拒绝不兼容的缓存状态。',
'  本次验证轮询模式，未测试中断、scatter-gather 或开启缓存后的 DMA 一致性。',
'  FPGA 当前只做 FIFO 回环；没有接入卷积或改变神经网络。',
'  未写 Flash；测试完成后 ARM 返回 U-Boot，PL 保留本次设计。',
'',
'构建与重跑（工作目录 fpga）：',
"  & 'D:/software/AMD/2025.2/Vivado/bin/vivado.bat' -mode batch -source project/scripts/part4/build_hardware.tcl -log project/logs/part4-vivado.log -journal project/logs/part4-vivado.jou",
'  python project/scripts/part4/build_software.py',
'  python project/scripts/part4/run_loopback.py --port COM4',
'  python project/scripts/part4/report.py',
'同一硬件已配置且仍有效时，仅重跑软件：',
'  python project/scripts/part4/run_loopback.py --port COM4 --software-only',
'',
'文件：',
'  scripts/part4/build_hardware.tcl：可重建的完整硬件设计。',
'  arm/dma_loopback.c：ARM 侧 DMA 驱动与验收用例。',
'  build/part4/system.bit、system.xsa：硬件产物。',
'  build/part4/dma_loopback.elf、dma_loopback.bin：匹配的软件产物。',
'  build/part4/timing.rpt、utilization.rpt、drc.rpt：实现检查。',
'  logs/part4/session.txt、results.json：板端原始记录和验收结果。',
'',
'下一步 Part 5：在 FIFO 数据通路中接入计算核心，保留已验证的控制与传输部分。',
'参考：课程 materials/PS_PL_communication.pdf；AMD AXI DMA PG021：',
'https://docs.amd.com/r/en-US/pg021_axi_dma/Direct-Register-Mode-Simple-DMA',
]
(root/'PART4_RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('Report:',root/'PART4_RESULTS.txt')
