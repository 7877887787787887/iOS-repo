/* Private VM-only test input; not the Android property service. */
#include <stdio.h>
#include <string.h>
#include <sys/system_properties.h>
extern int __system_property_area_init(void);
extern int __system_property_add(const char*, unsigned, const char*, unsigned);
int main(void) {
 int rc=__system_property_area_init();
 printf("PROPERTY_AREA_INIT=%d\n",rc);
 if(rc) return 2;
 const char *name="servicemanager.ready",*value="true";
 rc=__system_property_add(name,(unsigned)strlen(name),value,(unsigned)strlen(value));
 printf("PROPERTY_READY_ADD=%d\n",rc);
 if(rc) return 3;
 char buf[PROP_VALUE_MAX]={0};
 rc=__system_property_get(name,buf);
 printf("PROPERTY_READY_READ=%d:%s\n",rc,buf);
 return rc==4 && !strcmp(buf,"true")?0:4;
}
