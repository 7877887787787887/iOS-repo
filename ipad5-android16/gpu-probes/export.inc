 DEV(GetMemoryFdKHR);
 VkMemoryGetFdInfoKHR info={.sType=VK_STRUCTURE_TYPE_MEMORY_GET_FD_INFO_KHR,.memory=alloc,.handleType=VK_EXTERNAL_MEMORY_HANDLE_TYPE_DMA_BUF_BIT_EXT};
 int dmabuf=-1;OK(GetMemoryFdKHR(dev,&info,&dmabuf));
 printf("Exported %llu bytes\n",(unsigned long long)lseek(dmabuf,0,SEEK_END));
 int fd=open("/dev/dri/card1",O_RDWR|O_CLOEXEC);
 if(fd<0){perror("open");return 21;}
 struct drm_prime_handle prime={.fd=dmabuf};
 if(ioctl(fd,DRM_IOCTL_PRIME_FD_TO_HANDLE,&prime)){perror("import");return 22;}
 puts("ADBE imported");
 struct drm_mode_fb_cmd2 fb={.width=1536,.height=2048,.pixel_format=DRM_FORMAT_XRGB8888,.handles={prime.handle},.pitches={6144}};
 if(ioctl(fd,DRM_IOCTL_MODE_ADDFB2,&fb)){perror("register");return 23;}
 puts("ADBE framebuffer registered without presentation");
 if(ioctl(fd,DRM_IOCTL_MODE_RMFB,&fb.fb_id)){perror("unregister");return 24;}
 close(fd);close(dmabuf);
