 GET(EnumerateDeviceExtensionProperties);
 VkExtensionProperties props[512];uint32_t extCount=512;
 assert(EnumerateDeviceExtensionProperties(gpu,NULL,&extCount,props)==VK_SUCCESS);
 for(uint32_t j=0;j<extCount;j++)if(strstr(props[j].extensionName,"external")||strstr(props[j].extensionName,"drm")||strstr(props[j].extensionName,"ANDROID"))puts(props[j].extensionName);
