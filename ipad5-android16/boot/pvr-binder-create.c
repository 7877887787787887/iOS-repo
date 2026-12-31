#include <fcntl.h>
#include <linux/android/binderfs.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>
int main(void) {
  int fd=open("/dev/binderfs/binder-control",O_RDWR|O_CLOEXEC);
  if(fd<0) { perror("binder-control"); return 1; }
  struct binderfs_device device={0};
  strcpy(device.name,"binder");
  int r=ioctl(fd,BINDER_CTL_ADD,&device);
  if(r) perror("BINDER_CTL_ADD");
  close(fd);
  return r ? 2 : 0;
}
