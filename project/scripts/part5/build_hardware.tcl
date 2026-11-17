set root [file normalize [file join [file dirname [info script]] ../..]]
set out [file join $root build part5]
file mkdir $out
set_param board.repoPaths [list [file join $root boards]]
create_project matmul_accel [file join $out vivado] -part xc7z020clg400-1 -force
set boards [get_board_parts *microzed_7020*]
if {[llength $boards] != 1} {error "Expected one MicroZed board preset"}
set_property board_part [lindex $boards 0] [current_project]
add_files -norecurse [file join $root rtl matmul_axis.v]
update_compile_order -fileset sources_1
create_bd_design system
create_bd_cell -type ip -vlnv xilinx.com:ip:processing_system7:* ps7
apply_bd_automation -rule xilinx.com:bd_rule:processing_system7 -config {make_external "FIXED_IO, DDR" apply_board_preset "1" Master "Disable" Slave "Disable"} [get_bd_cells ps7]
set_property -dict [list CONFIG.PCW_USE_M_AXI_GP0 {1} CONFIG.PCW_USE_S_AXI_HP0 {1} CONFIG.PCW_S_AXI_HP0_DATA_WIDTH {64} CONFIG.PCW_EN_CLK0_PORT {1} CONFIG.PCW_FPGA0_PERIPHERAL_FREQMHZ {100} CONFIG.PCW_GPIO_EMIO_GPIO_ENABLE {1} CONFIG.PCW_GPIO_EMIO_GPIO_IO {64}] [get_bd_cells ps7]
create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:* signature
set_property -dict [list CONFIG.CONST_WIDTH {64} CONFIG.CONST_VAL {0x50415254354D4143}] [get_bd_cells signature]
connect_bd_net [get_bd_pins signature/dout] [get_bd_pins ps7/GPIO_I]
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_dma:* dma
set_property -dict [list CONFIG.c_include_sg {0} CONFIG.c_include_mm2s_dre {1} CONFIG.c_include_s2mm_dre {1} CONFIG.c_m_axi_mm2s_data_width {32} CONFIG.c_m_axi_s2mm_data_width {32} CONFIG.c_m_axis_mm2s_tdata_width {32} CONFIG.c_s_axis_s2mm_tdata_width {32} CONFIG.c_sg_length_width {23} CONFIG.c_mm2s_burst_size {16} CONFIG.c_s2mm_burst_size {16}] [get_bd_cells dma]
create_bd_cell -type ip -vlnv xilinx.com:ip:axis_data_fifo:* loop_fifo
set_property -dict [list CONFIG.TDATA_NUM_BYTES {4} CONFIG.FIFO_DEPTH {512} CONFIG.HAS_TKEEP {1} CONFIG.HAS_TLAST {1} CONFIG.IS_ACLK_ASYNC {0}] [get_bd_cells loop_fifo]
create_bd_cell -type module -reference matmul_axis core
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:* control_bus
set_property CONFIG.NUM_MI {1} [get_bd_cells control_bus]
create_bd_cell -type ip -vlnv xilinx.com:ip:axi_interconnect:* memory_bus
set_property -dict [list CONFIG.NUM_SI {2} CONFIG.NUM_MI {1}] [get_bd_cells memory_bus]
connect_bd_intf_net [get_bd_intf_pins ps7/M_AXI_GP0] [get_bd_intf_pins control_bus/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins control_bus/M00_AXI] [get_bd_intf_pins dma/S_AXI_LITE]
connect_bd_intf_net [get_bd_intf_pins dma/M_AXI_MM2S] [get_bd_intf_pins memory_bus/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins dma/M_AXI_S2MM] [get_bd_intf_pins memory_bus/S01_AXI]
connect_bd_intf_net [get_bd_intf_pins memory_bus/M00_AXI] [get_bd_intf_pins ps7/S_AXI_HP0]
connect_bd_intf_net [get_bd_intf_pins dma/M_AXIS_MM2S] [get_bd_intf_pins loop_fifo/S_AXIS]
connect_bd_intf_net [get_bd_intf_pins loop_fifo/M_AXIS] [get_bd_intf_pins core/S_AXIS]
connect_bd_intf_net [get_bd_intf_pins core/M_AXIS] [get_bd_intf_pins dma/S_AXIS_S2MM]
create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset:* reset
# Reset polarity is propagated from PS FCLK_RESET0_N (active low).
create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant:* one
set_property CONFIG.CONST_VAL {1} [get_bd_cells one]
connect_bd_net [get_bd_pins one/dout] [get_bd_pins reset/dcm_locked]
connect_bd_net [get_bd_pins ps7/FCLK_RESET0_N] [get_bd_pins reset/ext_reset_in]
foreach pin {ps7/M_AXI_GP0_ACLK ps7/S_AXI_HP0_ACLK dma/s_axi_lite_aclk dma/m_axi_mm2s_aclk dma/m_axi_s2mm_aclk loop_fifo/s_axis_aclk core/aclk reset/slowest_sync_clk control_bus/ACLK control_bus/S00_ACLK control_bus/M00_ACLK memory_bus/ACLK memory_bus/S00_ACLK memory_bus/S01_ACLK memory_bus/M00_ACLK} {
    connect_bd_net [get_bd_pins ps7/FCLK_CLK0] [get_bd_pins $pin]
}
foreach pin {dma/axi_resetn loop_fifo/s_axis_aresetn core/aresetn control_bus/ARESETN control_bus/S00_ARESETN control_bus/M00_ARESETN memory_bus/ARESETN memory_bus/S00_ARESETN memory_bus/S01_ARESETN memory_bus/M00_ARESETN} {
    connect_bd_net [get_bd_pins reset/peripheral_aresetn] [get_bd_pins $pin]
}
assign_bd_address
set_property offset 0x40400000 [get_bd_addr_segs ps7/Data/SEG_dma_Reg]
set_property range 64K [get_bd_addr_segs ps7/Data/SEG_dma_Reg]
validate_bd_design
save_bd_design
write_bd_tcl -force [file join $out system_bd.tcl]
generate_target all [get_files system.bd]
add_files -norecurse [make_wrapper -files [get_files system.bd] -top]
set_property top system_wrapper [current_fileset]
launch_runs impl_1 -to_step write_bitstream -jobs 4
wait_on_run impl_1
if {[get_property PROGRESS [get_runs impl_1]] ne "100%"} {error "Implementation failed"}
open_run impl_1
report_timing_summary -file [file join $out timing.rpt]
if {[get_property SLACK [get_timing_paths -delay_type max -max_paths 1]] < 0} {error "Setup timing failed"}
if {[get_property SLACK [get_timing_paths -delay_type min -max_paths 1]] < 0} {error "Hold timing failed"}
report_utilization -file [file join $out utilization.rpt]
report_drc -file [file join $out drc.rpt]
set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]
write_bitstream -force [file join $out system.bit]
write_hw_platform -fixed -include_bit -force -file [file join $out system.xsa]
puts "PART5_HARDWARE_BUILD_PASS"
