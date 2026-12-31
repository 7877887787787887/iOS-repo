/* Private VM-only test input; not the Android property service. */
#include <property_info_serializer/property_info_serializer.h>
#include <cstdio>
#include <string>
#include <vector>
namespace android::base {
std::vector<std::string> Split(const std::string& s,const std::string& delims) {
 std::vector<std::string> v; size_t start=0;
 while (true) { auto n=s.find_first_of(delims,start); v.push_back(s.substr(start,n-start)); if(n==std::string::npos)break; start=n+1; }
 return v;
}
}
int main(int argc,char**argv) {
 if(argc!=2)return 2;
 std::vector<android::properties::PropertyInfoEntry> v;
 std::string bytes,err;
 if(!android::properties::BuildTrie(v,"u:object_r:default_prop:s0","string",&bytes,&err)){fprintf(stderr,"%s\n",err.c_str());return 3;}
 FILE*f=fopen(argv[1],"wb");if(!f)return 4;
 bool ok=fwrite(bytes.data(),1,bytes.size(),f)==bytes.size() && fclose(f)==0;
 return ok?0:5;
}
