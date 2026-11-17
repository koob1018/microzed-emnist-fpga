`timescale 1ns/1ps
module matmul_axis_tb;
 reg clk=0;always #5 clk=~clk;
 reg resetn=0;
 reg [31:0] in_data=0;reg [3:0] in_keep=15;reg in_last=0,in_valid=0;
 wire in_ready;wire [31:0] out_data;wire [3:0] out_keep;wire out_last,out_valid;
 reg out_ready=0;
 matmul_axis dut(clk,resetn,in_data,in_keep,in_last,in_valid,in_ready,out_data,out_keep,out_last,out_valid,out_ready);
 reg [31:0] packet[0:40000],expected[0:13000];
 integer expected_count=0,received=0,cycles=0,fd,rc,total_tests,tx_count,test_id,j;
 reg held=0;reg [31:0] held_data;reg held_last;
 always @(negedge clk) begin
   cycles=cycles+1;
   out_ready=resetn && ((cycles%11)>3); // Repeated output backpressure.
 end
 always @(posedge clk) begin
   if(!resetn)held<=0;
   else begin
     if(held && (!out_valid || out_data!==held_data || out_last!==held_last))
       $fatal(1,"Output changed under backpressure");
     held<=out_valid && !out_ready;held_data<=out_data;held_last<=out_last;
     if(out_valid && out_ready) begin
       if(received>=expected_count)$fatal(1,"Unexpected output");
       if(out_data!==expected[received] || out_keep!==15 || out_last!==(received==expected_count-1))
         $fatal(1,"Mismatch case=%0d index=%0d got=%h expected=%h last=%b",test_id,received,out_data,expected[received],out_last);
       received=received+1;
     end
   end
   if(cycles>12000000)$fatal(1,"Simulation timeout");
 end
 task send_word(input [31:0] value,input last);
   begin
     repeat($urandom_range(0,2))@(negedge clk);
     @(negedge clk);in_data=value;in_last=last;in_valid=1;
     @(posedge clk);while(!in_ready)@(posedge clk);
     @(negedge clk);in_valid=0;
   end
 endtask
 initial begin
   repeat(5)@(negedge clk);resetn=1;
   // Abort a partially received header, then start a fresh transaction.
   send_word(32'h4d415435,0);send_word(1,0);
   @(negedge clk);resetn=0;repeat(5)@(negedge clk);resetn=1;
   fd=$fopen("sim_vectors.txt","r");if(!fd)$fatal(1,"Cannot open vectors");
   rc=$fscanf(fd,"%d\n",total_tests);
   for(test_id=0;test_id<total_tests;test_id=test_id+1) begin
     @(negedge clk);received=0;
     rc=$fscanf(fd,"%d %d\n",tx_count,expected_count);if(rc!=2)$fatal(1,"Bad vector header");
     for(j=0;j<tx_count;j=j+1)rc=$fscanf(fd,"%h\n",packet[j]);
     for(j=0;j<expected_count;j=j+1)rc=$fscanf(fd,"%h\n",expected[j]);
     for(j=0;j<tx_count;j=j+1)send_word(packet[j],j==tx_count-1);
     wait(received==expected_count);repeat(4)@(negedge clk);
     $display("SIM_CASE_PASS,%0d,%0d",test_id,received);
   end
   $fclose(fd);$display("PART5_SIM_PASS");$finish;
 end
endmodule
