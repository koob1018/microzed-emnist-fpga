connect
after 1200
targets -set -filter {name =~ "*Cortex-A9*#0"}
catch {stop}
rst -system
after 1000
targets -set -filter {name =~ "*Cortex-A9*#0"}
catch {stop}
targets -set -filter {name =~ "*Cortex-A9*#1"}
catch {stop}
targets -set -filter {name =~ "*Cortex-A9*#0"}
rst -processor
after 300
catch {stop}
source project/build/part5/vivado/matmul_accel.gen/sources_1/bd/system/ip/system_ps7_0/ps7_init.tcl
ps7_init
fpga -file project/build/part5/system.bit
ps7_post_config
puts "PL signature: [mrd 0xe000a068 2]"
dow project/build/demo/emnist.elf
rwr sp 0x10ffff00
lassign $argv mode_addr mode return_addr
mwr $mode_addr $mode
bpadd -addr $return_addr
con -block -timeout 420
puts "STOP [rrd pc] RETURN [rrd r0]"
scan [rrd pc] "pc: %x" stopped_pc
scan [rrd r0] "r0: %x" result
if {$stopped_pc != $return_addr || $result != 0} {error "Application did not return success"}
puts JTAG_RETURN_OK
exit

