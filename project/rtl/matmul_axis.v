`timescale 1ns/1ps
// Packet: 0x4d415435, M, K, N, A[M*K], BT[N*K]. One value per 32-bit beat.
// A = signed low 16 bits; BT = signed low 8 bits. Output C[M*N] signed INT32.
// 1<=M<=196, 1<=K<=144, 1<=N<=64. TLAST only on final input/output beat.
// Bad packets are drained to TLAST and return one word 0xbad00001.
module matmul_axis (
 (* X_INTERFACE_INFO = "xilinx.com:signal:clock:1.0 aclk CLK", X_INTERFACE_PARAMETER = "ASSOCIATED_BUSIF S_AXIS:M_AXIS, ASSOCIATED_RESET aresetn" *) input wire aclk,
 (* X_INTERFACE_INFO = "xilinx.com:signal:reset:1.0 aresetn RST", X_INTERFACE_PARAMETER = "POLARITY ACTIVE_LOW" *) input wire aresetn,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TDATA" *) input wire [31:0] s_axis_tdata,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TKEEP" *) input wire [3:0] s_axis_tkeep,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TLAST" *) input wire s_axis_tlast,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TVALID" *) input wire s_axis_tvalid,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 S_AXIS TREADY" *) output wire s_axis_tready,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TDATA" *) output wire [31:0] m_axis_tdata,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TKEEP" *) output wire [3:0] m_axis_tkeep,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TLAST" *) output wire m_axis_tlast,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TVALID" *) output wire m_axis_tvalid,
 (* X_INTERFACE_INFO = "xilinx.com:interface:axis:1.0 M_AXIS TREADY" *) input wire m_axis_tready
);
 localparam MAGIC=0, DIM_M=1, DIM_K=2, DIM_N=3, LOAD_A=4, LOAD_B=5,
            READ=6, MAC=7, SEND=8, DRAIN=9, ERROR=10;
 reg [3:0] state;
 reg [7:0] rows, depth, cols, row, col, inner;
 reg [15:0] count, total_a, total_b, base_a, base_b;
 (* ram_style="block" *) reg signed [15:0] a_mem [0:28223];
 (* ram_style="block" *) reg signed [7:0] b_mem [0:9215];
 reg signed [15:0] a_value;
 reg signed [7:0] b_value;
 (* use_dsp="yes" *) wire signed [23:0] product = a_value * b_value;
 reg signed [31:0] accumulator;
 assign s_axis_tready=(state<=LOAD_B || state==DRAIN);
 assign m_axis_tvalid=(state==SEND || state==ERROR);
 assign m_axis_tdata=(state==ERROR)?32'hbad00001:accumulator;
 assign m_axis_tkeep=4'hf;
 assign m_axis_tlast=(state==ERROR) || (row==rows-1 && col==cols-1);

 // Separate synchronous RAM reads permit block-RAM inference.
 always @(posedge aclk) begin
   if(state==LOAD_A && s_axis_tvalid && s_axis_tready)
     a_mem[count]<=s_axis_tdata[15:0];
   if(state==LOAD_B && s_axis_tvalid && s_axis_tready)
     b_mem[count]<=s_axis_tdata[7:0];
   if(state==READ) begin
     a_value<=a_mem[base_a+inner];
     b_value<=b_mem[base_b+inner];
   end
 end
 always @(posedge aclk) begin
   if(!aresetn) begin
     state<=MAGIC; rows<=0;depth<=0;cols<=0;
     row<=0;col<=0;inner<=0;count<=0;total_a<=0;total_b<=0;
     base_a<=0;base_b<=0;accumulator<=0;
   end else begin
     if(s_axis_tvalid && s_axis_tready) begin
       case(state)
         MAGIC: begin
           if(s_axis_tdata!=32'h4d415435 || s_axis_tkeep!=15 || s_axis_tlast)
             state<=s_axis_tlast?ERROR:DRAIN;
           else state<=DIM_M;
         end
         DIM_M: begin
           if(s_axis_tdata<1 || s_axis_tdata>196 || s_axis_tkeep!=15 || s_axis_tlast)
             state<=s_axis_tlast?ERROR:DRAIN;
           else begin rows<=s_axis_tdata[7:0];state<=DIM_K;end
         end
         DIM_K: begin
           if(s_axis_tdata<1 || s_axis_tdata>144 || s_axis_tkeep!=15 || s_axis_tlast)
             state<=s_axis_tlast?ERROR:DRAIN;
           else begin depth<=s_axis_tdata[7:0];state<=DIM_N;end
         end
         DIM_N: begin
           if(s_axis_tdata<1 || s_axis_tdata>64 || s_axis_tkeep!=15 || s_axis_tlast)
             state<=s_axis_tlast?ERROR:DRAIN;
           else begin
             cols<=s_axis_tdata[7:0];total_a<=rows*depth;
             total_b<=s_axis_tdata[7:0]*depth;count<=0;state<=LOAD_A;
           end
         end
         LOAD_A: begin
           if(s_axis_tkeep!=15 || s_axis_tlast) state<=s_axis_tlast?ERROR:DRAIN;
           else if(count==total_a-1) begin count<=0;state<=LOAD_B;end
           else count<=count+1;
         end
         LOAD_B: begin
           if(s_axis_tkeep!=15 || s_axis_tlast!=(count==total_b-1)) state<=s_axis_tlast?ERROR:DRAIN;
           else if(count==total_b-1) begin
             row<=0;col<=0;inner<=0;base_a<=0;base_b<=0;accumulator<=0;state<=READ;
           end else count<=count+1;
         end
         DRAIN: if(s_axis_tlast) state<=ERROR;
       endcase
     end
     case(state)
       READ: state<=MAC;
       MAC: begin
         accumulator<=accumulator+{{8{product[23]}},product};
         if(inner==depth-1) state<=SEND;
         else begin inner<=inner+1;state<=READ;end
       end
       SEND: if(m_axis_tready) begin
         if(row==rows-1 && col==cols-1) state<=MAGIC;
         else begin
           inner<=0;accumulator<=0;state<=READ;
           if(col==cols-1) begin col<=0;row<=row+1;base_a<=base_a+depth;base_b<=0;end
           else begin col<=col+1;base_b<=base_b+depth;end
         end
       end
       ERROR: if(m_axis_tready) state<=MAGIC;
     endcase
   end
 end
endmodule
