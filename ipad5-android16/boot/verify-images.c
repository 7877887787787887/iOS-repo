// SPDX-License-Identifier: Apache-2.0
// Verify the exact two-line manifest from the private read-only trial initrd.
#include <errno.h>
#include <fcntl.h>
#include <openssl/crypto.h>
#include <openssl/evp.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static unsigned char buf[256 * 1024];

static int regular(const char *name) {
    struct stat st;
    int fd = open(name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return -1;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0) {
        close(fd);
        return -1;
    }
    return fd;
}

static ssize_t get_bytes(int fd) {
    ssize_t n;
    do {
        n = read(fd, buf, sizeof(buf));
    } while (n < 0 && errno == EINTR);
    return n;
}

static int check(const char *name, const unsigned char *line) {
    static const char hex[] = "0123456789abcdef";
    unsigned char actual[EVP_MAX_MD_SIZE];
    unsigned int len = 0;
    int ok = 0;
    int fd = regular(name);
    if (fd < 0) return 0;
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    if (!ctx || EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1) goto out;
    for (;;) {
        ssize_t n = get_bytes(fd);
        if (n < 0) goto out;
        if (!n) break;
        if (EVP_DigestUpdate(ctx, buf, (size_t)n) != 1) goto out;
    }
    if (EVP_DigestFinal_ex(ctx, actual, &len) != 1 || len != 32) goto out;
    for (unsigned i = 0; i < len; ++i) {
        if (line[2*i] != hex[actual[i] >> 4] ||
            line[2*i+1] != hex[actual[i] & 15]) goto out;
    }
    ok = 1;
out:
    EVP_MD_CTX_free(ctx);
    if (close(fd)) return 0;
    if (ok) printf("%s: OK\n", name);
    return ok;
}

#ifdef VERIFY_VOLATILE
static int template_check(const char *path, const char *name) {
    int fd = regular(path);
    if (fd < 0) return 0;
    ssize_t n = get_bytes(fd);
    size_t size = strlen(name);
    if (close(fd) || n != (ssize_t)(67 + size) ||
        memcmp(buf + 64, "  ", 2) || memcmp(buf + 66, name, size) ||
        buf[66 + size] != '\n') return 0;
    unsigned char digest[64];
    memcpy(digest, buf, sizeof(digest));
    return check(name, digest);
}
#endif

int main(int argc, char **argv) {
#ifdef VERIFY_VOLATILE
    if (argc == 4 && !strcmp(argv[1], "--volatile")) {
        if (OPENSSL_init_crypto(OPENSSL_INIT_NO_LOAD_CONFIG, NULL) != 1) return 2;
        return !(template_check(argv[2], "data.img") &&
                 template_check(argv[3], "metadata.img"));
    }
#endif
    const size_t row = 64 + sizeof("  system.img\n") - 1;
    unsigned char manifest[2 * (64 + sizeof("  system.img\n") - 1)];
    if (argc != 2 || OPENSSL_init_crypto(OPENSSL_INIT_NO_LOAD_CONFIG, NULL) != 1) return 2;
    int fd = regular(argv[1]);
    if (fd < 0) return 2;
    ssize_t n = get_bytes(fd);
    if (close(fd) || n != (ssize_t)sizeof(manifest)) return 2;
    memcpy(manifest, buf, sizeof(manifest));
    if (memcmp(manifest + 64, "  system.img\n", row - 64) ||
        memcmp(manifest + row + 64, "  vendor.img\n", row - 64)) return 2;
    if (!check("system.img", manifest) || !check("vendor.img", manifest + row)) {
        fputs("J72t image verification failed\n", stderr);
        return 1;
    }
    return 0;
}
