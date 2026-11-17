"""Generate the Part 1-3 checkpoint from validated on-board measurements."""
import json
from pathlib import Path

root=Path(__file__).resolve().parents[1]
r=json.loads((root/'logs/arm-profile/results.json').read_text())
assert r['status']=='PASS' and r['max_output_error']<=0.000005
ranked=sorted(r['layers'],key=lambda x:x['mean_cycles'],reverse=True)
top=ranked[0];fraction=top['percent_total']/100
lines=[
'Part 1–3 完成记录 — 2026-11-16',
'========================================',
'Part 1：工程梳理完成。MicroZed XC7Z020；当前串口 COM4。',
'现有 full-flow 硬件是 PL 常量 -> EMIO -> PS GPIO，尚不是 AXI/DMA 加速器。',
'神经网络当前由 Cortex-A9 执行；本次未更改 PL 配置或写入 Flash。',
'',
'Part 2：本次重新运行原始 input_0，36 个输出与电脑参考一致（打印误差范围内）。',
'证据：logs/arm-emnist-verification.json、logs/arm-emnist-run.txt。',
'额外验证 input_0..4，每张 4 次计时推理，全部 720 个输出与电脑参考核对通过。',
f'最大输出误差：{r["max_output_error"]}。这不是板上全 1000 张准确率测试。',
'input_0 原模型误分类 I 为 1 已有独立诊断，不改模型或标签。',
'',
'Part 3：逐层性能分析完成（当前运行环境的初始基线）。',
'每张图片预热 1 次；关闭逐层记录测 1 次；逐层记录测 3 次，共 15 组逐层结果。',
'PMCCNTR 每 64 个 CPU 周期计数一次；计时边界含 ISB。',
'TFLM 回调覆盖算子执行与其临时分配器清理，不能等同于纯 MAC 内核时间。',
'所有串口打印与输入复制均在计时区间之外，Invoke 不含初始化、上传和打印。',
'每次调用前重新复制输入，防止 TFLM arena 复用输入缓冲区影响重复推理。',
f'CPU 配置：SCTLR={r["sctlr"]}，I-cache={r["icache_enabled"]}，D-cache={r["dcache_enabled"]}，MMU={r["mmu_enabled"]}。',
f'时钟寄存器：ARM_PLL_CTRL={r["arm_pll_ctrl"]}，ARM_CLK_CTRL={r["arm_clk_ctrl"]}。',
'编译：GCC ARM 13.3 工具链，-O2，Cortex-A9，软件浮点；课程模型和 TFLM 源码保持不变。',
'主结果以 CPU 周期报告，未使用未经实测校准的频率将周期冒充毫秒。',
f'关闭逐层记录平均 Invoke：{r["mean_unprofiled_invoke_cycles"]:,.0f} CPU 周期。',
f'开启逐层记录平均 Invoke：{r["mean_profiled_invoke_cycles"]:,.0f} CPU 周期。',
f'两组均值差：{r["profiling_difference_percent"]:.5f}%；包含测量波动，不能完全归因于探针开销。',
'关闭记录时回调仍存在，仅立即返回；它不是完全移除回调的独立编译版本。',
'',
'逐层结果（序号为模型中从 0 开始的 operator index；Mcycles = 百万 CPU 周期）：',
'序号 | 算子 | 平均 Mcycles | 占 Invoke % | 名义 MAC 数 | 输入 -> 输出',
]
for x in r['layers']:
    lines.append(f'{x["index"]:2} | {x["operator"]:18} | {x["mean_cycles"]/1e6:10.6f} | {x["percent_total"]:8.4f} | {x["nominal_macs"]:8} | {x["inputs"]} -> {x["outputs"]}')
lines += [
'',
f'优先目标：operator {top["index"]}，{top["operator"]}，占当前 Invoke 的 {top["percent_total"]:.2f}%。',
'具体为第二个普通卷积：14x14x16 输入，32 个 3x3x16 卷积核，14x14x32 输出。',
'名义 903,168 MAC/图片（包括 padding 位置；软件实现可能跳过边界零填充）。',
'单个输出的点积长度 3x3x16 = 144；共 196 个空间位置、32 个输出通道。',
'可映射为 A[196,144] × B[144,32]，再加 bias、逐通道重定标、输出偏移和激活截断。',
'这是数学映射，不代表必须一次性展开整个 im2col；后续设计优先考虑分块。',
'输入/权重为 INT8，累加为 INT32；input + input_offset 的中间值需足够位宽，不能直接截成 INT8。',
'需要位精确对齐量化舍入、padding 与有符号计算。',
'',
'备选／调通目标：operator 5 的 1x1 Conv，49x32 × 32x64，100,352 MAC。',
'它更容易映射为矩阵乘法，但应以主瓶颈层作为性能优化重点。',
'最后的 FullyConnected 只有 2,304 MAC，不建议因为容易实现而把它作为唯一加速目标。',
f'若主瓶颈整层耗时被完全消除，其他开销不变，当前基线的理论上限约 {1/(1-fraction):.2f}x。',
f'若主瓶颈整层快 10 倍且传输开销为零，理论整体约 {1/(1-fraction+fraction/10):.2f}x。',
'这些是 Amdahl 理想估计，不是已获得的加速效果；只加速 MAC 时还要保留重定标等成本。',
'',
'下一步 Part 4：先做 AXI 控制寄存器与数据回环，再接计算核心。',
'控制至少包括 start/status，数据通路需检查长度、顺序、TLAST、背压与超时。',
'Lab 2 的方阵/32 位接口不能直接当作当前 INT8 非方阵计算的最终实现。',
'正式比较 PS 与 PL 前，应统一编译选项、输入、缓存策略与内存属性。',
'当前 D-cache/MMU 关闭，不能将本报告宣传成优化后的 ARM 最佳性能。',
'',
'复现（工作目录 fpga；先关闭占用串口的软件）：',
'  python project/scripts/run_arm_emnist.py --port COM4',
'  python project/scripts/build_arm_emnist.py --profile',
'  python project/scripts/run_arm_profile.py --port COM4',
'  python project/scripts/report_part3.py',
'串口变化时替换 COM4；不指定 --port 时会自动发现唯一 CP210x。',
'',
'关键文件：',
'  arm/profile_main.cc：PMU 计时、模型结构和重复推理测试。',
'  scripts/run_arm_profile.py：串口加载、完整性检查、数值对照、结果归档。',
'  logs/arm-profile/session.txt：完整板端串口记录。',
'  logs/arm-profile/results.json：逐层统计、模型与二进制 SHA-256。',
'  logs/arm-profile/rejected-before-input-refresh.txt：首次未通过数值验证的诊断记录，不纳入统计。',
'计数器参考：Arm Cortex-A9 TRM，PMCR.D / PMCCNTR。',
'https://documentation-service.arm.com/static/5e8e2743fd977155116a5ea9',
]
(root/'PART1-3_RESULTS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print('\n'.join(lines[:23]))
print('Report:',root/'PART1-3_RESULTS.txt')

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
fig,ax=plt.subplots(figsize=(10,5.8),layout='constrained')
labels=[f'Op {x["index"]}: {x["operator"]}' for x in ranked]
values=[x['mean_cycles']/1e6 for x in ranked]
ax.barh(labels,values,color=['#176B87']+['#8BB6C6']*(len(values)-1))
ax.invert_yaxis()
ax.set_xlim(0,max(values)*1.27)
for i,x in enumerate(ranked):
    ax.text(values[i]+max(values)*.015,i,f'{x["percent_total"]:.2f}%',va='center',fontsize=10)
ax.set_xlabel('Mean CPU cycles (millions); labels = share of total Invoke')
ax.set_title('MicroZed EMNIST: measured layer bottlenecks\n5 images x 3 profiled runs; Cortex-A9, -O2, D-cache / MMU disabled',loc='left')
ax.spines[['top','right']].set_visible(False)
ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True)
fig.savefig(root/'logs/arm-profile/layer-profile.png',dpi=160)
plt.close(fig)
