#include <cstdio>
#include "run_nn.hh"
extern "C" void uart_text(const char *);
extern "C" int arm_main() {
 uart_text("\r\nMICROZED ARM EMNIST: START (PS only, input_0)\r\n");
 setvbuf(stdout,nullptr,_IONBF,0);
 setvbuf(stderr,nullptr,_IONBF,0);
 int result=work(); // Original course implementation, model and sample unchanged.
 printf("EMNIST WORK RETURN=%d\r\n",result);
 uart_text("MICROZED ARM EMNIST: END\r\n");
 return result;
}
