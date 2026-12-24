// SPDX-License-Identifier: Apache-2.0
// Private J72t trial only. Load the original Orchard recovery image in RAM.
#define _GNU_SOURCE
#include <err.h>
#include <fcntl.h>
#include <linux/kexec.h>
#include <linux/reboot.h>
#include <stdio.h>
#include <string.h>
#include <sys/reboot.h>
#include <sys/syscall.h>
#include <unistd.h>

static int open_input(const char *path) {
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) err(1, "%s", path);
    return fd;
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "return")) {
        if (getpid() != 1 || access("/orchard/armed", F_OK)) return 2;
        reboot(LINUX_REBOOT_CMD_KEXEC);
        err(1, "Orchard return failed");
    }
    if (strcmp(argv[1], "load")) return 2;
    char args[2048] = {0};
    int fd = open_input("cmdline");
    ssize_t len = read(fd, args, sizeof(args));
    if (len <= 1 || len >= (ssize_t)sizeof(args) || args[len-1] != '\n') return 2;
    args[len-1] = 0;
    if (!strstr(args,"root=") || !strstr(args," rootwait") || strstr(args,"rdinit=") ||
        strlen(args) != (size_t)len-1) return 2;
    char state = 0;
    if (read(open_input("/sys/kernel/kexec/loaded"), &state, 1) != 1 || state != '0')
        errx(1, "Refusing to replace a loaded kernel");
    if (syscall(SYS_kexec_file_load, open_input("Image"), open_input("initrd"),
                (unsigned long)len, args, 0UL) < 0) err(1, "Orchard load failed");
    return 0;
}
