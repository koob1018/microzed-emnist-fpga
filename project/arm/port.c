#include <stdint.h>
#include <stddef.h>
#include <sys/stat.h>
#include <errno.h>

static void uart_char(char c) {
 volatile uint32_t *uart=(volatile uint32_t *)0xe0001000;
 while (uart[0x2c/4] & 0x10) {}
 uart[0x30/4]=(unsigned char)c;
}
void uart_text(const char *s) { while (*s) uart_char(*s++); }
static void uart_hex(uint32_t v) {
 const char *digits="0123456789abcdef";
 for (int i=7;i>=0;--i) uart_char(digits[(v>>(i*4))&15]);
}
void arm_fault(uint32_t type,uint32_t lr,uint32_t status,uint32_t address) {
 uart_text("\r\nARM FAULT type=");uart_hex(type);
 uart_text(" lr=");uart_hex(lr);uart_text(" dfsr=");uart_hex(status);
 uart_text(" dfar=");uart_hex(address);uart_text("\r\nPress RST/SW2 to recover.\r\n");
 for (;;) {}
}
int _write(int fd,const void *buffer,size_t size) {
 (void)fd; const char *p=buffer;
 for(size_t i=0;i<size;++i) uart_char(p[i]);
 return (int)size;
}
extern char __heap_start[],__heap_end[];
void *_sbrk(ptrdiff_t increment) {
 static char *cursor=__heap_start;
 if (increment<0 || (size_t)increment>(size_t)(__heap_end-cursor)) {errno=ENOMEM;return (void *)-1;}
 char *previous=cursor;cursor+=increment;return previous;
}
int _close(int fd) {(void)fd;return -1;}
int _fstat(int fd,struct stat *st) {(void)fd;st->st_mode=S_IFCHR;return 0;}
int _isatty(int fd) {(void)fd;return 1;}
int _lseek(int fd,int offset,int whence) {(void)fd;(void)offset;(void)whence;return 0;}
int _read(int fd,void *buffer,size_t size) {(void)fd;(void)buffer;(void)size;return 0;}
int _getpid(void) {return 1;}
int _kill(int pid,int sig) {(void)pid;(void)sig;errno=EINVAL;return -1;}
void _exit(int code) {uart_text("\r\nUnexpected exit: ");uart_hex(code);for(;;){}}
void _init(void) {}
void _fini(void) {}
/* Conservative byte accesses under the factory U-Boot memory attributes. */
void *memcpy(void *dst,const void *src,size_t n) {unsigned char *d=dst;const unsigned char *s=src;while(n--)*d++=*s++;return dst;}
void *memset(void *dst,int c,size_t n) {unsigned char *d=dst;while(n--)*d++=(unsigned char)c;return dst;}
void *memmove(void *dst,const void *src,size_t n) {unsigned char *d=dst;const unsigned char *s=src;if(d<s){while(n--)*d++=*s++;}else{while(n){--n;d[n]=s[n];}}return dst;}
