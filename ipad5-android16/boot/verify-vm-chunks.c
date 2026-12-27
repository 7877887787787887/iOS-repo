// SPDX-License-Identifier: Apache-2.0
// Disposable ARM64 VM only. The host checks the entire pinned image before
// generating a separate SHA-256 digest per 32 MiB range for the guest.
#include <fcntl.h>
#include <openssl/evp.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define CHUNK (32u << 20)
#define WORKERS 6
#define MAX_CHUNKS 64
static unsigned char hashes[MAX_CHUNKS][32];
static int fd;
static off_t size;

static void *worker(void *arg) {
    unsigned char buf[131072], out[EVP_MAX_MD_SIZE];
    EVP_MD_CTX *ctx = EVP_MD_CTX_new();
    int failed = 1;
    if (!ctx) return (void *)1;
    for (uintptr_t i = (uintptr_t)arg; i * CHUNK < (uintptr_t)size; i += WORKERS) {
        off_t pos = i * CHUNK, end = pos + CHUNK;
        if (end > size) end = size;
        if (EVP_DigestInit_ex(ctx, EVP_sha256(), NULL) != 1) goto done;
        while (pos < end) {
            size_t n = (size_t)(end - pos);
            if (n > sizeof buf) n = sizeof buf;
            if (pread(fd, buf, n, pos) != (ssize_t)n ||
                EVP_DigestUpdate(ctx, buf, n) != 1) goto done;
            pos += n;
        }
        unsigned int len = 0;
        if (EVP_DigestFinal_ex(ctx, out, &len) != 1 || len != 32 ||
            memcmp(out, hashes[i], 32)) goto done;
    }
    failed = 0;
done:
    EVP_MD_CTX_free(ctx);
    return failed ? (void *)1 : NULL;
}

int main(void) {
    const char *names[] = {"system.img", "vendor.img"};
    FILE *manifest = fopen("/vm-chunks", "rb");
    if (!manifest) return 1;
    for (int k = 0; k < 2; k++) {
        struct stat st;
        pthread_t threads[WORKERS];
        fd = open(names[k], O_RDONLY | O_NOFOLLOW | O_NONBLOCK);
        if (fd < 0 || fstat(fd, &st) || !S_ISREG(st.st_mode) ||
            fread(&size, sizeof size, 1, manifest) != 1 || st.st_size != size ||
            size <= 0 || size > (off_t)MAX_CHUNKS * CHUNK) return 1;
        size_t count = (size + CHUNK - 1) / CHUNK;
        if (fread(hashes, 32, count, manifest) != count) return 1;
        for (uintptr_t i = 0; i < WORKERS; i++)
            if (pthread_create(&threads[i], NULL, worker, (void *)i)) return 1;
        for (int i = 0; i < WORKERS; i++) {
            void *result;
            if (pthread_join(threads[i], &result) || result) return 1;
        }
        if (close(fd)) return 1;
        printf("%s: OK\n", names[k]);
    }
    return fgetc(manifest) != EOF || ferror(manifest) || fclose(manifest);
}
