#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>
int main(int argc,char **argv) {
 if(argc!=2)return 2;
 int in=open(argv[1],O_RDONLY|O_CLOEXEC),out=-1;
 struct stat st;
 if(in<0||fstat(in,&st)||st.st_size<=0||st.st_size>32*1024*1024){perror("policy input");return 3;}
 size_t n=(size_t)st.st_size,pos=0;
 char *buf=malloc(n); if(!buf)return 4;
 while(pos<n){ssize_t r=read(in,buf+pos,n-pos);if(r<=0){perror("policy read");return 5;}pos+=(size_t)r;}
 out=open("/sys/fs/selinux/load",O_WRONLY|O_CLOEXEC);if(out<0){perror("policy open");return 6;}
 ssize_t w=write(out,buf,n);if(w<0||(size_t)w!=n){perror("policy write");return 7;}
 printf("policy bytes loaded %zu\n",n);free(buf);close(in);close(out);return 0;
}
