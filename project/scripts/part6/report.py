from pathlib import Path
import json
root=Path(__file__).resolve().parents[2]
r=json.loads((root/'logs/part6/results.json').read_text())
assert r['status']=='PASS'
text=f'''Part 6 — 真实 EMNIST 神经网络上板推理
=======================================
状态：PASS；UTC {r['captured_utc']}。

第二个普通卷积（operator 3，14×14×16 -> 14×14×32）已接入 Part 5 FPGA 核心。
ARM：im2col、输入零点修正、padding、INT32 bias、逐输出通道整数 multiplier/shift、输出零点、激活截断。
FPGA：196×144 与 144×32 矩阵乘加，INT16×INT8 -> INT32。
其余网络算子继续在 ARM TFLM 上执行；模型和课程源文件未修改。
构建时生成隔离头文件 overlay，调用原版 CPU kernel 或 FPGA 路径。
量化完全复用 TFLM MultiplyByQuantizedMultiplier 的整数舍入规则，不使用浮点近似。

板端验证：input_0..9，共 10 张真实 EMNIST 输入。
每张分别执行纯 ARM 与混合推理；每次 Invoke 前重新拷贝输入，避免 tensor arena 复用污染。
逐张保存纯 ARM 目标层输出，与 FPGA+偏置+量化结果比较，共 {r['intermediate_int8_values_checked']:,} 个 INT8 值，零差异。
板端最终 36 个 float 输出逐字节比较；电脑核对两条路径共 {r['final_scores_checked']} 个输出，最大误差 {r['max_score_error']}。
电脑参考为此前与独立 LiteRT 完全一致的 tflm-O2.csv。
成功的计时 FPGA 调用 {r['hardware_calls_measured']} 次；另有 1 次 ARM 和 1 次 FPGA 热身。
检查 DMA 错误/完成/实际字节数、发送数据完整性和收发缓冲区保护区；任何错误都不能报告 PASS。
这是实现等价性验证，不代表模型分类准确率为 100%；例如 input_0 原模型已存在误分类。
本次未在板上重跑全部 1000 张数据。

整网 Invoke 平均耗时（10 张、每条路径每张 1 次、两条路径先热身）：
  纯 ARM：{r['cpu_mean_ms']:.3f} ms
  ARM + FPGA：{r['hybrid_mean_ms']:.3f} ms
  加速比：{r['speedup']:.3f} 倍
计时包含 im2col、打包、传输、计算、偏置、量化、其余算子以及验证检查开销。
不包含输入拷贝、UART 打印与程序上传；CPU/FPGA 时钟名义值 666.666667/100 MHz。
MMU/D-cache 关闭、I-cache 开启；该 ARM 基线不是启用缓存并优化后的最佳性能。
使用 PMCCNTR /64，以实际计数换算；样本量有限，不是稳定性/长时间性能评估。

复现（fpga 工作目录）：
  python project/scripts/build_arm_emnist.py --part6
  python project/scripts/part6/run_network.py --software-only
  python project/scripts/part6/report.py
若板卡复位后尚未加载 Part 5 PL，则去掉 --software-only，脚本会先加载既有 system.bit。
串口需空闲；出现上传超时且 U-Boot 不响应时需按物理 RST/SW2。

源码：arm/part6_conv.cc、arm/part6_main.cc、scripts/part6/overlay.py。
证据：logs/part6/results.json、session.txt；构建日志 logs/part6-build.txt。
可执行文件 build/part6/emnist.bin；复用硬件 build/part5/system.bit。
板卡已返回 U-Boot；只使用 RAM/易失性 PL，未写 Flash。
'''
(root/'PART6_RESULTS.txt').write_text(text,encoding='utf-8')
p=root/'README.txt';old=p.read_text(encoding='utf-8')
heading='最新进展：Part 6 真实神经网络已上板验证（2026-11-16）'
block=f'''{heading}
- 第二个普通卷积的矩阵乘加在 FPGA 执行，ARM 完成偏置和逐通道整数再量化；完整网络推理已跑通。
- 10 张真实输入：62,720 个中间层值及 720 个最终输出核对通过，最大差异 0。
- 整网平均 {r['cpu_mean_ms']:.1f} ms -> {r['hybrid_mean_ms']:.1f} ms，加速 {r['speedup']:.2f} 倍；当前 MMU/D-cache 关闭，含验证开销。
- 报告 PART6_RESULTS.txt；证据 logs/part6/results.json、session.txt；复现脚本 scripts/part6/。
- 板卡已返回 U-Boot，未写 Flash。

'''
if heading not in old:
 old=old.replace('最新进展：Part 5','Part 5',1)
 pos=old.index('Part 5 矩阵计算核心')
 old=old[:pos]+block+old[pos:]
 p.write_text(old,encoding='utf-8')
print(text)
