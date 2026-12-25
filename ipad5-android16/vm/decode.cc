#include <zstd.h>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <algorithm>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
struct __attribute__((packed)) Log { uint32_t uid,pid,tid;uint64_t seq;uint32_t sec,ns;uint16_t size;};
static_assert(sizeof(Log)==30);
int readone(const char* data,size_t len){
 if(len<35)return 0;
 Log l;memcpy(&l,data,30);auto p=data+30;
 if(l.pid==0||l.pid>4194304||l.tid==0||l.tid>4194304||l.uid>200000||l.seq==0||l.seq>10000000||l.ns>=1000000000||l.sec>2000000000||l.size<5||l.size>4068||l.size+30>len||*p<2||*p>7||p[l.size-1])return 0;
 int n=1;
 while(n<l.size&&p[n]>=32&&p[n]<=126)n++;
 if(n<2||n>80||n>=l.size-1||p[n]!=0)return 0;
 auto m=p+n+1;
 for(int j=n+1;j<l.size-1;j++)if(!p[j])return 0;
 printf("%08lu %u.%03u %d %d %c %s: ",(unsigned long)l.seq,l.sec,l.ns/1000000,l.pid,l.tid,"..VDIWEF"[(int)*p],p+1);
 for(;m<p+l.size-1;m++)putchar(*m>=0&&*m<32?' ':*m);
 puts("");return l.size+30;
}
static char tmp[1024*1024];
int main(int argc,char**argv){
 if(argc!=2)return 1;
 int fd=open(argv[1],O_RDONLY);struct stat st;if(fstat(fd,&st))return 1;
 size_t len=st.st_size;const char* data=(const char*)mmap(0,len,PROT_READ,MAP_PRIVATE,fd,0);
 if(data==MAP_FAILED)return 2;
 for(size_t i=0;i+35<=len;i++){
   auto p=data+i;
   if(p[0]==40&&!memcmp(p,"\x28\xb5\x2f\xfd",4)){
    auto n=ZSTD_getFrameContentSize(p,len-i);
    if(n<=sizeof(tmp)&&n>=35){
     auto z=ZSTD_findFrameCompressedSize(p,len-i);
     if(!ZSTD_isError(z)&&ZSTD_decompress(tmp,n,p,z)==n){
      for(size_t j=0;j<n;){int r=readone(tmp+j,n-j);if(!r)break;j+=r;}
     }
    }
   }
   if(p[17]||p[18]||p[19]||p[30]<2||p[30]>7)continue;
   int r=readone(p,len-i);if(r)i+=r-1;
 }
}
