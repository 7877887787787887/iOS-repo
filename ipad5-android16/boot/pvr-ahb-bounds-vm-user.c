// Disposable ARM64 VM only. Run the fixed probes as Android graphics services.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <grp.h>
#include <linux/capability.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

int main(int argc, char **argv) {
    if (argc != 2 || getppid() != 1) return 64;
    const gid_t drmrpc = 1026;
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        setgroups(1, &drmrpc) || setresgid(1003, 1003, 1003) ||
        setresuid(1000, 1000, 1000)) {
        perror("graphics credentials");
        return 65;
    }
    gid_t group;
    struct __user_cap_header_struct header = { .version = _LINUX_CAPABILITY_VERSION_3 };
    struct __user_cap_data_struct caps[2] = {0};
    if (getuid() != 1000 || geteuid() != 1000 || getgid() != 1003 ||
        getegid() != 1003 || getgroups(1, &group) != 1 || group != drmrpc ||
        prctl(PR_GET_NO_NEW_PRIVS, 0, 0, 0, 0) != 1 ||
        syscall(SYS_capget, &header, caps)) return 66;
    for (int i = 0; i < 2; ++i)
        if (caps[i].effective || caps[i].permitted || caps[i].inheritable) return 67;

    const char *node = "/dev/dri/card0";
    struct stat st;
    if (stat(node, &st) || !S_ISCHR(st.st_mode) || st.st_uid != 0 || st.st_gid != 1003)
        return 68;
    int fd = open(node, O_RDWR | O_CLOEXEC);
    if (!strcmp(argv[1], "deny")) {
        if (fd >= 0 || errno != EACCES || (st.st_mode & 07777) != 0600) return 69;
        puts("PASS graphics denied EACCES 0600");
        return 0;
    }
    if (fd < 0 || (st.st_mode & 07777) != 0666) return 70;
    close(fd);
    if (strcmp(argv[1], "/data/gralloc-ipc") && strcmp(argv[1], "/data/adbe-buffers") &&
        strcmp(argv[1], "/data/ipc-flip") && strcmp(argv[1], "/data/pvr-hal-smoke"))
        return 71;
    fprintf(stderr, "PASS uid=1000 gid=1003 groups=1026 caps=0 nnp=1 %s\n", argv[1]);
    execl("/system/bin/linker64", "linker64", argv[1], (char *)0);
    perror("linker64");
    return 72;
}
